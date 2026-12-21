"""Exercise the real room dialog, render worker and timeline without Blender."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool, QTimer, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog, QMenu, QMessageBox, QPushButton

import embercut
import engine
import room_render
import room_ui
import room_view
import util


class RoomTimeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()
        room_view._renderer()

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for name in ('util.DATA', 'embercut.DATA', 'room_render.DATA'):
            stack.enter_context(patch(name, self.folder))
        stack.enter_context(patch('player.Transport.seek'))
        stack.enter_context(patch('timeline.preview_data', return_value=None))
        self.warning = stack.enter_context(patch.object(QMessageBox, 'warning'))
        self.studio = embercut.Studio()
        self.addCleanup(self.close_studio)
        self.studio.autosave.blockSignals(True)
        self.studio.switch(dict(util.baseproject('Film'), width=320, height=180))
        self.studio.show()
        self.app.processEvents()

    def close_studio(self):
        self.studio.dirty = False
        self.studio.close()
        self.studio.deleteLater()
        QThreadPool.globalInstance().waitForDone(15000)
        self.app.processEvents()

    def builder(self, launch, configure, discard=False, error=None):
        """Drive the modal dialog and wait for the normal worker completion signal."""
        opened = []

        def execute(dialog):
            opened.append(deepcopy(dialog.room))
            dialog.quality.setCurrentIndex(0)
            configure(dialog)
            label = 'Close' if discard else 'Update shot' if dialog.clip else 'Add to timeline'
            button = next(b for b in dialog.findChildren(QPushButton) if b.text() == label)
            timer = QTimer(dialog)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda: dialog.done(QDialog.Rejected))
            timer.start(15000)
            QTimer.singleShot(0, button.click)
            result = QDialog.exec(dialog)
            if not timer.isActive():
                opened.clear()
            timer.stop()
            return result

        if error:
            self.warning.side_effect = lambda dialog, *_: dialog.reject()
        with patch.object(room_ui.RoomBuilder, 'exec', execute):
            launch()
        if error:
            self.warning.assert_called_once()
            self.assertIn(error, self.warning.call_args.args[-1])
        else:
            self.warning.assert_not_called()
        self.assertEqual(len(opened), 1, 'Room dialog did not open or timed out')
        return opened[0]

    def test_failed_second_camera_does_not_append_partial_scene(self):
        w = self.studio
        before = deepcopy(w.p)
        frame = room_render.frame

        def fail_second(room, *args):
            if room['active'] == 1:
                raise OSError('No space left')
            return frame(room, *args)

        with patch.object(room_render, 'frame', side_effect=fail_second) as render:
            self.builder(w.build_room, lambda d: d.scope.setCurrentIndex(1), error='No space left')
        self.assertEqual(render.call_count, 2)
        self.assertEqual(w.p, before)
        self.assertFalse(w.dirty)
        self.assertFalse(w.back)

    def test_timeline_double_click_and_context_menu_edit_the_hit_shot(self):
        w = self.studio
        self.builder(w.build_room, lambda d: d.scope.setCurrentIndex(1))
        strip = w.timeline
        first, second = (strip.rect_for(c).center() for c in w.p['clips'])

        def double_click(point):
            # QTest leaves the button down after mouseDClick. An unfinished
            # gesture makes MediaTasks defer subsequent imports indefinitely.
            QTest.mouseDClick(strip, Qt.LeftButton, pos=point)
            QTest.mouseRelease(strip, Qt.LeftButton, pos=point)

        opened = self.builder(lambda: double_click(second),
                              lambda d: d.choose_camera(0))
        self.assertEqual(opened['active'], 1)
        self.assertEqual((strip.sel, w.idx), (1, 1))
        self.assertIsNone(strip.drag)
        self.assertEqual(w.p['clips'][1]['room3d']['active'], 0)

        class EditMenu(QMenu):
            def exec(self, _pos):
                next(a for a in self.actions() if a.text() == 'Edit 3D room…').trigger()

        with patch('timeline.QMenu', EditMenu):
            opened = self.builder(lambda: QTest.mouseClick(strip, Qt.RightButton, pos=first),
                                  lambda d: d.choose_camera(1))
        self.assertEqual(opened['active'], 0)
        self.assertEqual((strip.sel, w.idx), (0, 0))
        self.assertEqual([c['room3d']['active'] for c in w.p['clips']], [1, 0])

        # A cut between room shots still opens the transition editor.
        cut = first
        cut.setX(strip.xpos(w.p['clips'][1]['start']))
        with patch.object(w, 'transition') as transition:
            double_click(cut)
        transition.assert_called_once()

    def test_all_cameras_edit_split_shot_roundtrip_and_export(self):
        w = self.studio
        room_file = self.folder / 'Studio.emberroom'

        def create(dialog):
            dialog.add_camera()
            dialog.name.setText('Studio')
            dialog.name.editingFinished.emit()
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(room_file), '')):
                dialog.save_room()
            dialog.scope.setCurrentIndex(1)
            dialog.duration.setValue(.5)

        self.builder(w.build_room, create)
        room = json.loads(room_file.read_text(encoding='utf8'))
        self.assertEqual(room['name'], 'Studio')
        self.assertEqual([c['room3d']['active'] for c in w.p['clips']], [0, 1, 2])
        self.assertEqual([c['start'] for c in w.p['clips']], [0, .5, 1])
        self.assertEqual(len(set(w.p['media'])), 3)
        self.assertEqual(w.p['clips'][2]['room3d'], room)
        self.assertEqual(w.p['title'], 'Film')

        w.timeline.select_clip(1)
        w.t = .75
        w.command('split')
        self.assertEqual(w.idx, 2)
        before = deepcopy(w.p)
        button = next(b for b in w.insp.findChildren(QPushButton)
                      if b.text() == 'Edit 3D room' and b.isVisible())
        opened = self.builder(button.click, lambda dialog: dialog.light_preset(4))
        self.assertEqual(opened, before['clips'][2]['room3d'])
        self.assertEqual(w.p['clips'][:2], before['clips'][:2])
        self.assertEqual(w.p['clips'][3], before['clips'][3])
        clip = w.p['clips'][2]
        self.assertEqual(clip['room3d']['sun'], 0)
        self.assertNotEqual(clip['path'], before['clips'][2]['path'])
        self.assertIn(clip['path'], w.p['media'])
        for key in ('start', 'duration', 'offset', 'phase', 'phase_length'):
            self.assertEqual(clip[key], before['clips'][2][key])
        edited = deepcopy(w.p)
        w.undo()
        self.assertEqual(w.p, before)
        w.redo()
        self.assertEqual(w.p, edited)

        project = self.folder / 'Film.ember'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(project), '')):
            self.assertTrue(w.save())
        w.switch(util.baseproject())
        w.read(project)
        self.warning.assert_not_called()
        self.assertEqual(w.p, edited)
        self.assertFalse(w.dirty)
        video = self.folder / 'Film.mp4'
        engine.render(util.mixed(w.p), str(video))
        info = engine.probe(str(video))
        self.assertEqual((info['width'], info['height']), (320, 180))
        self.assertAlmostEqual(info['duration'], 1.5, delta=.05)

    def test_open_room_append_camera_discard_and_replace(self):
        w = self.studio
        path = self.folder / 'saved.emberroom'

        def first(dialog):
            dialog.choose_camera(1)
            dialog.duration.setValue(.5)
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
                dialog.save_room()

        def second(dialog):
            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path), '')):
                dialog.open_room()
            dialog.duration.setValue(.75)

        self.builder(w.build_room, first)
        self.builder(w.build_room, second)
        self.assertEqual([c['start'] for c in w.p['clips']], [0, .5])
        self.assertEqual([c['room3d']['active'] for c in w.p['clips']], [1, 1])
        self.assertEqual(len(w.p['media']), 1)
        before = deepcopy(w.p)
        rows = w.scene_list.rows
        row = next(rows.item(i) for i in range(rows.count()) if rows.item(i).data(Qt.UserRole) == 1)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Discard) as question:
            opened = self.builder(lambda: rows.itemActivated.emit(row),
                                  lambda dialog: dialog.choose_camera(0), discard=True)
        question.assert_called_once()
        self.assertEqual(opened, before['clips'][1]['room3d'])
        self.assertEqual(w.p, before)
        picture = str(self.folder / 'replacement.png')
        image = QImage(320, 180, QImage.Format_RGB32)
        image.fill(Qt.red)
        self.assertTrue(image.save(picture))
        w.timeline.select_clip(1)
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(picture, '')):
            w.command('replace')
            QThreadPool.globalInstance().waitForDone(15000)
            self.app.processEvents()
        self.assertEqual(w.p['clips'][1]['path'], picture)
        self.assertNotIn('room3d', w.p['clips'][1])
        self.assertNotIn('room_samples', w.p['clips'][1])
        menu = QMenu()
        w.timeline.video_menu(menu, 1)
        self.assertFalse(any(a.text().startswith('Edit 3D room') for a in menu.actions()))
        self.assertEqual(w.p['clips'][0], before['clips'][0])
        w.undo()
        self.assertEqual(w.p, before)
