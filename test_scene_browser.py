"""Fast scene search, weather drafts and background custom image validation."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QImage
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
