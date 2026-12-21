"""Fast scene search, weather drafts and background custom image validation."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import scene_ui
import scenery


class SceneBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.dialog = scene_ui.SceneDialog(None, scenery.SCENES[0])

    def flush(self):
        self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
        self.app.processEvents()

    def tearDown(self):
        self.dialog.reject()
        self.dialog.deleteLater()
        self.flush()

    def test_search_and_no_matches(self):
        d = self.dialog
        d.search.setText('LIBRARY rainy')
        self.assertEqual(d.spec.key, 'study')
        d.group.setCurrentText('Night skies')
        self.assertFalse(d.no_matches.isHidden())
        self.assertFalse(d.submit.isEnabled())
        d.accept()
        self.assertFalse(d.result())
        d.search.clear()
        self.assertTrue(d.submit.isEnabled())
        self.assertEqual(d.spec.group, 'Night skies')
        d.search.setText('rockies')
        self.assertEqual(d.spec.key, 'tarn')
        d.replace.setChecked(True)
        self.assertEqual(d.submit.text(), 'Replace timeline')
        d.replace.setChecked(False)
        self.assertEqual(d.submit.text(), 'Add scene')

    def test_live_slider_preview_defers_layered_stream(self):
        d = self.dialog
        d.show()
        frame = QImage(96, 54, QImage.Format_RGB32)
        frame.fill(0)
        with patch.object(scene_ui.scenery_native, 'Preview') as render:
            render.return_value.frame.return_value = frame
            d.intensity.setSliderDown(True)
            for n in range(15, 31):
                d.intensity.setValue(n)
            self.assertFalse(d.preview.delay.isActive())
            self.flush()
            self.flush()
            self.assertLessEqual(render.return_value.frame.call_count, 2)
            self.assertEqual(render.return_value.frame.call_args.args[5], .3)
            self.assertEqual(d.preview.screen.frame.size(), frame.size())
            d.intensity.setSliderDown(False)
            self.assertTrue(d.preview.delay.isActive())
            self.assertEqual(d.room['clips'][0]['animation']['intensity'], .3)
            self.assertEqual(d.preview.project['clips'][1]['track'], 'T1')

    def test_move_replacement_and_reopen_mirrored_scene(self):
        d = self.dialog
        d.select(scenery.BY_KEY['chalet'])
        self.assertTrue(d.framing.isHidden())
        d.show()
        with patch.object(scene_ui.ScenePreview, 'draw_draft'):
            d.view.setCurrentIndex(d.view.findData('arches'))
            self.assertTrue(d.framing.isVisible())
            d.weather.setCurrentText('Rain')
            d.aurora.setCurrentText('Violet')
            d.mirror.setChecked(True)
            d.framing.slider.setValue(200)
            screen = d.preview.screen
            start = screen.rect().center()
            end = start + QPoint(24, 18)
            QTest.mousePress(screen, Qt.LeftButton, pos=start)
            QTest.mouseMove(screen, end)
            self.assertFalse(d.preview.delay.isActive())
            QTest.mouseRelease(screen, Qt.LeftButton, pos=end)
            self.assertTrue(d.preview.delay.isActive())
        saved = d.room['clips'][0]
        settings = saved['animation']
        self.assertEqual(settings, d.preview.project['clips'][0]['animation'])
        self.assertEqual(settings['view_zoom'], 2)
        self.assertLess(settings['view_x'], 0)
        self.assertGreater(settings['view_y'], 0)
        edit = scene_ui.SceneDialog(None, d.spec, clip=saved, layers=d.room['clips'])
        self.addCleanup(edit.deleteLater)
        self.addCleanup(edit.reject)
        self.assertEqual(edit.framing.settings(), d.framing.settings())
        edit.framing.reset.click()
        self.assertNotIn('view_zoom', edit.clip['animation'])
        self.assertEqual(edit.clip['animation']['view'], 'arches')
        self.assertEqual(edit.weather.currentText(), 'Rain')
        self.assertEqual(edit.aurora.currentText(), 'Violet')
        self.assertEqual(saved['animation']['view_zoom'], 2)

    def test_first_drag_makes_room_on_the_fitted_axis(self):
        d = self.dialog
        d.select(scenery.BY_KEY['chalet'])
        d.show()
        with patch.object(scene_ui.ScenePreview, 'draw_draft'), patch.object(
                scene_ui.scenery_native, 'view_travel',
                side_effect=lambda index,view,w,h,zoom:(100, 100*(zoom-1))):
            d.view.setCurrentIndex(d.view.findData('arches'))
            screen = d.preview.screen
            start = screen.rect().center()
            end = start + QPoint(28, -15)
            QTest.mousePress(screen, Qt.LeftButton, pos=start)
            QTest.mouseMove(screen, end)
            QTest.mouseRelease(screen, Qt.LeftButton, pos=end)
            self.assertGreater(d.framing.zoom.value(), 100)
            self.assertGreater(d.framing.x.value(), 0)
            self.assertLess(d.framing.y.value(), 0)
            d.framing.reset.click()
            self.assertEqual(d.framing.settings(), {})
            d.framing.y.setValue(25)
            self.assertGreater(d.framing.zoom.value(), 100)

    def test_bad_custom_photo_cannot_apply_or_override_new_choice(self):
        d = self.dialog
        with tempfile.TemporaryDirectory() as root:
            photo = Path(root)/'sunset.jpg'
            photo.write_bytes(b'bad data')
            d.set_view(str(photo))
            d.update_preview()
            self.assertFalse(d.submit.isEnabled())
            self.flush()
            self.assertFalse(d.submit.isEnabled())
            self.assertIn('Could not read', d.hint.text())
            d.update_preview()
            d.view.setCurrentIndex(0)
            self.flush()
            self.assertTrue(d.submit.isEnabled())
            self.assertEqual(d.clip['animation']['view'], 'original')
            image = QImage(160,90,QImage.Format_RGB32)
            image.fill(0)
            self.assertTrue(image.save(str(photo)))
            d.set_view(str(photo))
            d.update_preview()
            self.flush()
            self.assertTrue(d.submit.isEnabled())
            self.assertEqual(d.clip['animation']['view'], str(photo))
