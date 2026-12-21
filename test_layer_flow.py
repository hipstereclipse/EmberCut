"""Layers can be edited and auditioned without committing a project."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from actions import Actions
from burn_ui import BurnDialog
from layers import LayerEditor
import props
import util


class LayerFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def editor(self, project, mode='edit', index=-1, show=True):
        d = LayerEditor(None, project, 0, mode, index)
        self.addCleanup(d.deleteLater)
        self.addCleanup(lambda: None if d.closed else d.reject())
        if show:
            d.resize(1024, 600)
            d.show()
            self.app.processEvents()
        return d

    def tearDown(self):
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()

    def test_click_or_enter_inserts_without_other_dialog(self):
        project = util.baseproject()
        with patch.object(LayerEditor, 'browse_prop') as browse:
            d = self.editor(project, 'browse')
            self.assertTrue(d.search.hasFocus())
            d.search.setText('NO MATCH')
            self.assertTrue(d.no_matches.isVisible())
            QTest.keyClick(d.search, Qt.Key_Return)
            self.assertFalse(d.layers)
            d.search.setText('Animal cat')
            QTest.keyClick(d.search, Qt.Key_Return)
            self.assertEqual(d.current()['prop'], 'cat')
            d.undo()
            self.assertFalse(d.layers)
            d.search.setText('candle')
            item = d.prop_list.currentItem()
            QTest.mouseClick(d.prop_list.viewport(), Qt.LeftButton, pos=d.prop_list.visualItemRect(item).center())
            self.assertEqual(d.current()['prop'], 'beeswax')
            self.assertTrue(d.current()['firelight']['enabled'])
            self.assertEqual(len(d.history), 1)
            self.assertLessEqual(d.width(), 1024)
            browse.assert_not_called()
            d.accept()
        self.assertEqual(len(d.project['clips']), 1)
        self.assertFalse(project['clips'])

    def test_direct_actions_preserve_interleaved_clips_and_cancel(self):
        p = props.winter_scene()
        p['clips'].insert(1, p['clips'].pop())
        original = deepcopy(p)
        with patch.object(LayerEditor, 'load_frame') as load, patch.object(Actions, 'exec', return_value=0):
            d = self.editor(p, index=1, show=False)
            self.assertFalse(d.run_action('actions'))
            self.assertEqual(d.project, p)
            self.assertIsNone(d.thumbnails.job)
            load.assert_not_called()

        def use_rate(d):
            d.rate.setValue(1.5)
            d.accept()
            return d.result()

        with patch.object(Actions, 'exec', use_rate):
            d = self.editor(p, index=1, show=False)
            self.assertTrue(d.run_action('actions'))
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertTrue(d.closed)
        self.assertEqual(d.idx, 1)
        self.assertEqual(d.project['clips'][1]['speed'], 1.5)
        self.assertEqual(d.project['clips'][2:], p['clips'][2:])
        self.assertEqual(original, p)

    def test_direct_burn_extends_the_picture_and_layers(self):
        p = props.winter_scene(duration=40)
        p['clips'].pop(1)
        original = deepcopy(p)
        def use_schedule(d):
            d.presets[3600].click()
            d.apply.click()
            return d.result()
        with patch.object(BurnDialog, 'exec', use_schedule):
            d = self.editor(p, index=1, show=False)
            self.assertTrue(d.run_action('burn'))
        self.assertEqual(d.idx, 1)
        self.assertTrue(d.project['clips'][1]['burn'])
        self.assertTrue(all(clip['duration'] == 3600 for clip in d.project['clips']))
        if hasattr(BurnDialog, 'new_bed'):
            self.assertTrue(d.project['clips'][-1]['bed'])
            self.assertIn(d.project['clips'][-1]['path'], d.project['media'])
        self.assertEqual(original, p)

    def test_drags_and_overlay_undo_reuse_background(self):
        with patch.object(LayerEditor, 'load_frame') as load:
            d = self.editor(props.winter_scene(), index=2)
            with patch.object(d, 'sync') as sync:
                for i in range(30):
                    d.change('drag', x=.3+i/100)
                self.assertAlmostEqual(d.fields['x'].value(), 59.)
                self.assertEqual(len(d.history), 1)
                sync.assert_not_called()
            d.undo()
            d.redo()
            self.assertEqual(load.call_count, 1)
            d.base[0]['brightness'] = .5
            d.seek(0, now=True)
            self.assertEqual(load.call_count, 2)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
    def test_play_draft_title_then_edit_or_close(self):
        project = util.baseproject()
        d = self.editor(project, 'text')
        d.text.setPlainText('Evening')
        d.play.click()
        stream = d.player.stream
        path = Path(stream.project['clips'][0]['path'])
        self.assertTrue(path.exists())
        deadline = time.monotonic() + 12
        while d.canvas.playback.isNull() and time.monotonic() < deadline and d.preview_dir is not None:
            self.app.processEvents()
            time.sleep(.01)
        self.assertFalse(d.canvas.playback.isNull(), d.hint.text())
        d.change(x=.7)
        self.assertTrue(stream.cancel.is_set())
        self.assertTrue(d.canvas.playback.isNull())
        stream.join(3)
        self.assertFalse(stream.is_alive())
        self.assertNotIn('path', d.current())
        self.assertFalse(path.exists())
        d.play.click()
        stream = d.player.stream
        d.reject()
        self.assertTrue(stream.cancel.is_set())
        stream.join(3)
        self.assertFalse(stream.is_alive())
        self.assertFalse(project['clips'])
