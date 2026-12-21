"""3D action editing, isolated preview and the source clock used by cue bars."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import shutil
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QEventLoop, QPoint, QThreadPool, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

import embercut
import room_cues
import room_data
import room_life
from timeline import Timeline
from util import baseproject


class ModelCues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.cat = room_data.model('wildlife-cat', 2, 2, action='still', pace=.5)
        self.fern = room_data.model('botany-fern', 2, 1, pace=2)
        room = room_data.default_room(False)
        room.update(objects=[self.cat, room_data.model('desk', 3, 4), self.fern], cue_offset=6.)
        self.clip = dict(track='V2', start=15., duration=9., offset=2., speed=1.5, room3d=room)
        self.clock = room_cues.clock(self.clip)

    def test_add_move_remove_apply_cancel(self):
        before = deepcopy(self.clip)

        def apply(dialog):
            self.assertEqual(dialog.rows, [dict(state='breathing', start=11., duration=12.)])
            self.assertEqual(dialog.duration.value(), 8.)
            dialog.add.click()
            dialog.state.setCurrentIndex(dialog.state.findData('tail-flick'))
            dialog.start.setValue(16.)
            dialog.duration.setValue(2.25)
            self.assertEqual(dialog.list.currentRow(), 0)
            row = dict(state='tail-flick', start=9.5, duration=3.375)
            self.assertEqual(dialog.current, row)
            model = dialog.preview.project['clips'][0]['model']
            self.assertEqual(model['cues'], [dict(row, start=0)])
            dialog.here.click()
            self.assertFalse(dialog.apply.isEnabled())
            dialog.remove.click()
            self.assertTrue(dialog.apply.isEnabled())
            dialog.start.setValue(19.)
            dialog.apply.click()
            return dialog.result()

        with patch.object(room_cues.ModelCueDialog, 'exec', apply):
            rows = room_cues.edit(None, self.cat, self.clock, 17.)
        self.assertEqual(rows, [dict(state='breathing', start=14., duration=12.)])
        self.assertEqual(before, self.clip)
        self.cat['cues'] = deepcopy(rows)

        def cancel(dialog):
            dialog.duration.setValue(5.)
            dialog.reject()
            return dialog.result()

        with patch.object(room_cues.ModelCueDialog, 'exec', cancel):
            self.assertIsNone(room_cues.edit(None, self.cat, self.clock, 20.))
        self.assertEqual(self.cat['cues'], rows)

    def test_plant_cues_across_cuts(self):
        before = dict(state='gust', start=7.123456, duration=4.)
        later = dict(state='still', start=30., duration=1.)
        self.fern['cues'] = [before, later]

        def apply(dialog):
            self.assertEqual(dialog.current, before)
            self.assertEqual(dialog.state.currentText(), 'Passing gust')
            dialog.cycle.click()
            self.assertEqual(dialog.duration.value(), 2.)
            dialog.apply.click()
            return dialog.result()

        with patch.object(room_cues.ModelCueDialog, 'exec', apply):
            rows = room_cues.edit(None, self.fern, self.clock, 22., selected_start=before['start'])
        self.assertEqual(rows, [dict(before, duration=3.), later])
        self.assertEqual(before['duration'], 4.)

    def test_multiple_models_bars_and_context_menu(self):
        self.cat['cues'] = room_life.trigger(self.cat, 14., 'ear-flick')
        self.fern['cues'] = room_life.trigger(self.fern, 7., 'rustle')
        self.assertEqual(list(room_cues.models(self.clip)), [(0, self.cat), (2, self.fern)])
        first, second = room_cues.sections(self.clip)
        self.assertEqual(first[0], 15.)
        self.assertAlmostEqual(first[1], 15. + 2/1.5)
        self.assertEqual(first[2]['object'], 2)
        self.assertIn('Rustling leaves', first[2]['title'])
        self.assertEqual(second[:2], (19., 24.))
        self.assertEqual(second[2]['start'], 14.)
        menu = QMenu()
        self.addCleanup(menu.deleteLater)
        calls = []
        room_cues.menu(menu, self.clip, 17., lambda *v: calls.append(v), calls.append, calls.append)
        submenus = {m.title(): m for m in menu.findChildren(QMenu)}
        submenus['Boston fern'].actions()[1].trigger()
        submenus['Schedule cues…'].actions()[0].trigger()
        next(a for a in menu.actions() if a.text() == 'Jump to next cue').trigger()
        self.assertEqual(calls, [(2, 'gust', 17.), 0, 19.])
        self.clip['room3d']['model_motion'] = False
        self.assertFalse(list(room_cues.sections(self.clip)))
        self.assertFalse(list(room_cues.sections({})))
        self.assertFalse(list(room_cues.models({})))

    def test_disabled_trigger_outside_one_model_clip(self):
        self.clip['room3d']['objects'].pop()
        menu = QMenu()
        self.addCleanup(menu.deleteLater)
        calls = []
        room_cues.menu(menu, self.clip, 24., self.fail, calls.append, self.fail)
        trigger, schedule = menu.actions()
        self.assertFalse(trigger.isEnabled())
        schedule.trigger()
        self.assertEqual(calls, [0])

    def test_video_strip_routes_trigger_and_double_click_to_the_right_model(self):
        self.cat['cues'] = room_life.trigger(self.cat, 8., 'nestle')
        self.fern['cues'] = room_life.trigger(self.fern, 14., 'gust')
        self.clip.update(path='shot.mp4', name='Two models')
        strip = Timeline()
        self.addCleanup(strip.deleteLater)
        self.addCleanup(strip.close)
        strip.cache[('shot.mp4', 'V')] = None
        strip.resize(1000, 340)
        strip.load(dict(baseproject(), clips=[self.clip]), 0)
        strip.playhead(17.)
        strip.show()
        self.app.processEvents()
        calls = []
        strip.roomCue.connect(lambda *args: calls.append(args))
        strip.roomTrigger.connect(lambda *args: calls.append(args))
        menu = QMenu(strip)
        strip.video_menu(menu, 0)
        submenus = {m.title(): m for m in menu.findChildren(QMenu)}
        submenus['Sleeping tabby'].actions()[1].trigger()
        point = QPoint(strip.xpos(19.) + 2, strip.rect_for(self.clip, 0).bottom() - 6)
        QTest.mouseDClick(strip, Qt.LeftButton, pos=point)
        QTest.mouseRelease(strip, Qt.LeftButton, pos=point)
        self.assertEqual(calls, [(0, 'ear-flick', 17.), (2, 14.)])

    @unittest.skipUnless(shutil.which('c++') or os.name == 'nt', 'Requires placement renderer')
    def test_real_pose_preview_and_stop(self):
        dialog = room_cues.ModelCueDialog(None, self.fern, self.clock, 16.)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        preview = dialog.preview
        loop = QEventLoop()
        timeout = QTimer(dialog, singleShot=True)
        timeout.timeout.connect(loop.quit)
        preview.screen.frameChanged.connect(lambda image: loop.quit() if not image.isNull() else None)
        timeout.start(60000)
        dialog.show()
        loop.exec()
        self.assertFalse(preview.screen.frame.isNull(), preview.status.toolTip())
        preview.toggle.click()
        self.assertFalse(preview.timer.isActive())
        preview.toggle.click()
        self.assertTrue(preview.timer.isActive())
        dialog.remove.click()
        self.assertTrue(preview.screen.frame.isNull())
        self.assertFalse(preview.timer.isActive())
        QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()
        self.assertTrue(preview.screen.frame.isNull())
