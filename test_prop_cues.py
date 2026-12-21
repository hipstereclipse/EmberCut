"""Source clock, non-destructive editing and timeline interaction tests."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QPoint, QThreadPool, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu, QPushButton
import atelier
from cue_ui import CueDialog
import embercut
import prop_cues
from test_firelight_engine import frames
from timeline import Timeline
import util

LAMP = next(key for key, item in atelier.ITEMS.items() if item['kind'] == 'lamp')


def clip(**settings):
    c = dict(name=atelier.ITEMS[LAMP]['name'], track='T1', prop=LAMP, layer='prop',
             path=str(atelier.asset(LAMP)), start=3., duration=30., speed=1.5, offset=12.)
    return dict(c, **settings)


class CueTests(unittest.TestCase):
    def test_sanitize_overlap_and_resume(self):
        a = dict(state='surge', start=17, duration=6)
        b = dict(state='still', start=19, duration=1.5)
        c = clip(cues=[b, dict(a, extra='ignored'), [], {}, None, dict(a, start=-1),
                       dict(a, start=float('nan')), dict(a, state='unknown'), dict(a, state=[]),
                       dict(a, duration=float('inf')), dict(a, duration=0), dict(a, start=10**500)])
        self.assertEqual(prop_cues.cues(c), [a, b])
        self.assertIsNone(prop_cues.active(c, 16.99))
        self.assertEqual(prop_cues.active(c, 17), a)
        self.assertEqual(prop_cues.active(c, 19), b)
        self.assertEqual(prop_cues.active(c, 20.5), a)
        self.assertIsNone(prop_cues.active(c, 23))
        self.assertEqual(prop_cues.cues(dict(c, prop='cat')), [])
        self.assertEqual(prop_cues.cues(dict(c, cues={'bad': 1})), [])

    def test_trigger_at_fractional_frame_and_move(self):
        c = clip()
        when = 12 + 1/24
        c['cues'] = prop_cues.trigger(c, when, 'beacon')
        c['cues'] = prop_cues.trigger(c, when, 'surge')
        self.assertEqual(c['cues'], [dict(state='surge', start=12+(when-3)*1.5, duration=6)])
        a, b, _ = next(prop_cues.sections(dict(c, start=6.)))
        self.assertAlmostEqual(a, when+3)
        self.assertAlmostEqual(b, when+7)
        with self.assertRaises(ValueError):
            prop_cues.trigger(c, 33, 'beacon')
        with self.assertRaises(ValueError):
            prop_cues.trigger(c, 12, 'invalid')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and shutil.which('c++'),
                         'Requires FFmpeg and C++17')
    def test_native_overlap_seek_and_split(self):
        c = clip(start=.125, duration=3.625, offset=.625, w=.42, x=.5, y=.5)
        c['cues'] = prop_cues.trigger(c, 8/24, 'surge')
        c['cues'][0]['duration'] = 2.625
        c['cues'] = prop_cues.trigger(c, 1., 'still')
        c['cues'][1]['duration'] = .75
        p = dict(util.baseproject(), width=240, height=160, fps=24, clips=[c])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'scheduled.ember'
            util.savejson(path, p)
            project = util.loadproject(path)
        # Frame 8 switches the lamp off before it warms up. A short hold
        # interrupts the longer surge on frames 24–35, then the surge resumes.
        movie = frames(project, 0, 55)
        self.assertGreater(movie[7].sum(), movie[8].sum())
        self.assertGreater(movie[23].sum(), movie[24].sum())
        np.testing.assert_array_equal(movie[24], movie[35])
        self.assertGreater(movie[36].sum(), movie[35].sum())
        np.testing.assert_array_equal(frames(project, 23/24, 29), movie[23:52])
        elapsed = 1.25-c['start']
        left = dict(c, duration=elapsed)
        right = dict(c, start=1.25, duration=c['duration']-elapsed, offset=c['offset']+elapsed*c['speed'])
        cut = dict(project, clips=[left, right])
        np.testing.assert_array_equal(frames(cut, 0, 55), movie)
        np.testing.assert_array_equal(frames(cut, 34/24, 6, preview=True),
                                      frames(project, 34/24, 6, preview=True))


class CueEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def test_add_edit_move_remove_cancel(self):
        c = clip()
        original = deepcopy(c)
        d = CueDialog(None, c, 4, 24)
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.close)
        self.assertEqual(d.rows, [dict(state='surge', start=13.5, duration=6.)])
        d.add.click()
        self.assertEqual(d.current['start'], 19.5)
        d.state.setCurrentIndex(d.state.findData('still'))
        d.duration.setValue(1.25)
        d.start.setValue(3.5)
        self.assertEqual(d.rows[0], dict(state='still', start=12.75, duration=1.875))
        self.assertEqual(d.list.currentRow(), 0)
        self.assertEqual(d.preview.project['clips'][0]['program'][0]['state'], 'still')
        self.assertEqual(d.preview.project['clips'][0]['cues'], [])
        d.here.click()
        self.assertFalse(d.apply.isEnabled())
        d.remove.click()
        self.assertTrue(d.apply.isEnabled())
        d.remove.click()
        self.assertFalse(d.rows)
        d.reject()
        self.assertEqual(c, original)

    def test_edit_before_trim_without_quantization(self):
        before = dict(state='surge', start=9.123456, duration=6.)
        later = dict(state='beacon', start=36., duration=1.)
        c = clip(cues=[before, later])
        original = deepcopy(c)

        def apply(dialog):
            self.assertEqual(dialog.current, before)
            dialog.state.setCurrentIndex(dialog.state.findData('still'))
            dialog.apply.click()
            return dialog.result()

        with patch.object(CueDialog, 'exec', apply):
            result = prop_cues.edit(None, c, 19., 24, selected_start=before['start'])
        self.assertEqual(result, [dict(before, state='still'), later])
        self.assertEqual(c, original)

    def test_new_cue_in_a_short_clip(self):
        d = CueDialog(None, clip(duration=2), 3., 24)
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.close)
        d.add.click()
        self.assertEqual([r['start'] for r in d.rows], [12., 13.5])
        self.assertAlmostEqual(d.start.value(), 4.)
        self.assertTrue(d.apply.isEnabled())

    def test_timeline_trigger_seek_and_marker(self):
        p = util.baseproject()
        c = clip()
        p['clips'] = [c]
        widget = Timeline()
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)
        widget.resize(1000, 340)
        widget.load(p, 0)
        widget.playhead(5.)
        widget.show()
        self.app.processEvents()
        calls, jumps, edits = [], [], []
        widget.triggerCue.connect(lambda state, t: calls.append((state, t)))
        widget.seek.connect(jumps.append)
        widget.editCue.connect(edits.append)
        menu = QMenu(widget)
        widget.cue_menu(menu, c)
        submenu = menu.findChild(QMenu)
        self.assertEqual(submenu.title(), 'Trigger at playhead')
        submenu.actions()[1].trigger()
        self.assertEqual(calls, [('surge', 5.)])
        c['cues'] = prop_cues.trigger(c, 5., 'surge')
        c['cues'] = prop_cues.trigger(c, 13., 'beacon')
        widget.load(p, 0)
        self.assertFalse(widget.grab().isNull())
        menu = QMenu(widget)
        widget.cue_menu(menu, c)
        next(a for a in menu.actions() if a.text() == 'Jump to next cue').trigger()
        self.assertEqual(jumps, [13.])
        pt = QPoint(widget.xpos(13.)+2, widget.rect_for(c, 0).bottom()-6)
        QTest.mouseDClick(widget, Qt.LeftButton, pos=pt)
        self.assertEqual(edits, [27.])

    def test_studio_roundtrip_and_split(self):
        w = embercut.Studio()
        try:
            p = util.baseproject()
            p['clips'] = [clip()]
            with patch.object(w.player, 'seek'):
                w.switch(p)
                w.seek(5.)
                w.timeline.triggerCue.emit('surge', 5.)
                self.assertEqual(w.p['clips'][0]['cues'][0]['start'], 15.)
                w.undo()
                self.assertEqual(w.p, p)
                w.redo()
                w.seek(7.)
                w.command('split')
                a, b = w.p['clips']
                self.assertEqual(next(prop_cues.sections(a))[:2], (5., 7.))
                self.assertEqual(next(prop_cues.sections(b))[:2], (7., 9.))
                with tempfile.TemporaryDirectory() as folder:
                    path = Path(folder)/'saved.ember'
                    util.savejson(path, w.p)
                    self.assertEqual(util.loadproject(path), w.p)
                schedule = next(bt for bt in w.insp.scroll.widget().findChildren(QPushButton)
                                if bt.text() == 'Schedule cues…')
                with patch.object(prop_cues, 'edit', return_value=[]):
                    schedule.click()
                self.assertNotIn('cues', w.p['clips'][1])
                self.assertIn('cues', w.p['clips'][0])
                w.undo()
                self.assertEqual(w.p['clips'][1], b)
        finally:
            w.autosave.stop()
            w.dirty = False
            w.close()
            w.deleteLater()
            QThreadPool.globalInstance().waitForDone()


if __name__ == '__main__':
    unittest.main()
