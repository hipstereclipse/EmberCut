"""Click exterior thumbnails, review a draft and apply or cancel the room edit."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QWidget

import embercut
import scene_ui
import scenery
import timeline
import util
import window_view


class WindowSelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.scene = scenery.BY_KEY['keep']
        self.room = scenery.fireplace_project(self.scene.clip())
        self.original = deepcopy(self.room)
        self.enterContext(patch.object(scene_ui.ScenePreview, '_start'))
        self.render = self.enterContext(patch.object(scene_ui.scenery_native, 'Preview'))
        self.frame = QImage(96, 54, QImage.Format_RGB32)
        self.frame.fill(QColor('#86cfee'))
        self.render.return_value.frame.return_value = self.frame

    def flush(self):
        self.assertTrue(QThreadPool.globalInstance().waitForDone(8000))
        self.app.processEvents()

    def editor(self, parent=None):
        clips = self.room['clips']
        d = scene_ui.SceneDialog(parent, self.scene, clip=clips[0], layers=clips)
        self.addCleanup(d.deleteLater)
        self.addCleanup(self.flush)
        self.addCleanup(d.reject)
        d.resize(1004, 630)
        d.show()
        self.flush()
        return d

    def click(self, d, key):
        row = d.view.findData(key)
        self.assertGreaterEqual(row, 0)
        item = d.outside.item(row)
        self.assertEqual(item.data(Qt.UserRole), key)
        d.outside.scrollToItem(item)
        point = d.outside.visualItemRect(item).center()
        QTest.mouseClick(d.outside.viewport(), Qt.LeftButton, Qt.NoModifier, point)
        self.assertEqual(d.view.currentData(), key)
        self.assertEqual(d.outside.currentRow(), row)

    def test_preview_latest_choice_and_cancel(self):
        self.room['clips'][0]['animation']['view'] = 'dawn'
        self.original = deepcopy(self.room)
        d = self.editor()
        self.assertEqual(self.render.call_args.args[3], 'dawn')
        self.assertEqual(d.outside.currentItem().data(Qt.UserRole), 'dawn')
        self.assertEqual(d.outside.count(), len(window_view.VIEWS))
        self.assertTrue(d.outside.isVisible())
        self.assertLessEqual(d.width(), 1004)
        self.assertLessEqual(d.height(), 630)
        for i, (key, name) in enumerate(window_view.VIEWS.items()):
            item = d.outside.item(i)
            self.assertEqual((item.data(Qt.UserRole), item.text()), (key, name))
            self.assertFalse(item.icon().isNull())
        self.click(d, 'aurora')
        self.click(d, 'fjord')
        self.flush()
        self.flush()
        self.assertEqual(self.render.call_args.args[3], 'fjord')
        self.assertEqual(d.preview.screen.frame.size(), self.frame.size())
        self.assertEqual(d.preview.screen.frame.pixelColor(0, 0), self.frame.pixelColor(0, 0))
        self.assertEqual(d.preview.project['clips'][0]['animation']['view'], 'fjord')
        self.assertEqual(d.preview.project['clips'][1]['track'], 'T1')
        self.assertEqual(self.room, self.original)
        d.reject()
        self.assertEqual(self.room, self.original)
        self.assertIsNone(d.preview.project)

    def test_both_previews_include_placed_objects_at_playhead(self):
        parent = QWidget()
        self.addCleanup(parent.deleteLater)
        parent.t = 7.5
        parent.p = self.room
        tile = QImage(40, 40, QImage.Format_RGB32)
        tile.fill(Qt.red)
        path = str(self.folder/'tile.png')
        self.assertTrue(tile.save(path))
        placed = dict(track='T1', layer='image', name='Tile', path=path,
                      x=.6, y=.2, w=.12, start=6, duration=4, fade=.25)
        self.room['clips'].extend([placed, dict(placed, x=.2, hidden=True),
                                   dict(placed, x=.8, start=0)])
        before = deepcopy(self.room)
        d = self.editor(parent)
        self.click(d, 'peaks')
        self.flush()
        clips = d.preview.project['clips']
        self.assertEqual(len(clips), 3)
        self.assertEqual(clips[0]['offset'], parent.t)
        self.assertEqual(clips[1]['prop'], 'inset')
        self.assertEqual((clips[2]['name'], clips[2]['phase']), ('Tile', 1.5))
        frame = d.preview.screen.frame
        self.assertEqual(frame.pixelColor(58, 11), QColor(Qt.red))
        self.assertNotEqual(frame.pixelColor(19, 11), QColor(Qt.red))
        self.assertNotEqual(frame.pixelColor(77, 11), QColor(Qt.red))
        self.assertNotEqual(self.frame.pixelColor(58, 11), QColor(Qt.red))
        d.reject()
        self.assertEqual(self.room, before)
        self.room['mix']['T1'] = dict(off=True)
        d = self.editor(parent)
        self.click(d, 'peaks')
        self.flush()
        self.assertEqual(len(d.preview.project['clips']), 1)
        self.assertEqual(d.preview.screen.frame, self.frame)

    def test_combo_custom_image_and_reset_follow_selection(self):
        d = self.editor()
        d.view.setCurrentText('Lake Como')
        self.assertEqual(d.outside.currentItem().data(Qt.UserRole), 'bellagio')
        photo = str(self.folder/'Garden.png')
        self.assertTrue(self.frame.save(photo))
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(photo, '')):
            d.custom()
        self.flush()
        self.assertTrue(d.submit.isEnabled())
        self.assertEqual(d.outside.currentItem().text(), 'Garden.png')
        self.assertEqual(d.clip['animation']['view'], photo)
        self.click(d, 'original')
        self.click(d, photo)
        d.select(d.spec, reset=True)
        self.assertEqual(d.outside.count(), len(window_view.VIEWS))
        self.assertEqual(d.outside.currentItem().data(Qt.UserRole), 'original')
        self.assertEqual(self.room, self.original)

    def test_apply_once_and_undo_in_studio(self):
        self.enterContext(patch('timeline.preview_data', return_value=None))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.enterContext(patch('player.Transport.seek'))
        w = embercut.Studio()
        w.autosave.blockSignals(True)
        try:
            w.switch(deepcopy(self.room))
            def pick(dialog):
                dialog.show()
                self.app.processEvents()
                self.click(dialog, 'peaks')
                self.assertEqual(w.p, self.original)
                dialog.submit.click()
                return dialog.result()
            with patch.object(scene_ui.SceneDialog, 'exec', pick):
                w.scene_settings(0)
            self.assertEqual(w.p['clips'][0]['animation']['view'], 'peaks')
            self.assertEqual(w.p['clips'][1:], self.original['clips'][1:])
            self.assertEqual(len(w.back), 1)
            path = self.folder/'Mountain view.ember'
            util.savejson(path, w.p)
            self.assertEqual(util.loadproject(path), w.p)
            w.undo()
            self.assertEqual(w.p, self.original)
        finally:
            w.dirty = False
            w.close()
            w.deleteLater()
            timeline._envelopes.waitForDone(4000)
            self.flush()

    def test_gallery_and_outdoor_clip_have_no_second_list(self):
        for spec, clip in ((self.scene, None), (scenery.BY_KEY['fjord'], scenery.BY_KEY['fjord'].clip())):
            d = scene_ui.SceneDialog(None, spec, clip=clip)
            self.assertIsNone(d.outside)
            d.reject()
            d.deleteLater()


if __name__ == '__main__':
    unittest.main()
