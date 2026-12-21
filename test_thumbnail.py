"""Offscreen thumbnail composition and dialog integration tests."""
# First: keeps tests out of the user's data, settings and temp folders.
if __package__:
    from . import user_sandbox
else:
    import user_sandbox
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSize, QThreadPool
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog

if __package__:
    from . import thumbnail
    from .style import STYLE
else:
    import thumbnail
    from style import STYLE


class ThumbnailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.photo = cls.root / "source.png"
        cls.img = QImage(640, 360, QImage.Format_RGB32)
        cls.img.fill(QColor("#386799"))
        cls.img.save(str(cls.photo))
        cls.project = dict(width=640, height=360, fps=24, title="Stormy night",
                           clips=[dict(track='V1', path=str(cls.photo), start=0., duration=2.)])

    def dialog(self, project):
        d = thumbnail.ThumbnailDialog(None, project, .5)
        self.addCleanup(d.reject)
        d.show()
        return d

    def tearDown(self):
        QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()

    def wait(self, fn):
        deadline = time.monotonic() + 15
        while not fn() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(fn())

    def test_layout_and_crop(self):
        clean = thumbnail.compose(self.img, 640, preset='None', title="Ignored")
        self.assertEqual(clean, self.img)
        for style in ('Atmospheric', 'Modern', 'Editorial'):
            styled = thumbnail.compose(self.img, 640, preset=style,
                                       title="Dawn over the eastern ridges", subtitle="A summer morning")
            self.assertNotEqual(styled, clean)
            self.assertEqual(styled.size(), QSize(640, 360))
        crop = thumbnail._crop(QSize(1000, 2000), 1., .5, 1.)
        self.assertAlmostEqual(crop.width()/crop.height(), 16/9)
        self.assertAlmostEqual(crop.bottom(), 2000)

    def test_samples_avoid_empty_timeline_segments(self):
        project = dict(clips=[dict(start=5, duration=1, track="V1"),
                              dict(start=50, duration=1, track="V2"),
                              dict(start=0, duration=1000, track="A1")])
        points = thumbnail._sample_frames(project, 0, 23999, 24)
        self.assertEqual(len(points), 5)
        self.assertTrue(all(120 <= x < 144 or 1200 <= x < 1224 for x in points[1:]))

    def test_real_frame_capture_and_jpeg_export(self):
        d = self.dialog(self.project)
        self.wait(lambda: d.export_button.isEnabled() and all(not c.thumb.isNull() for c in d.samples))
        self.assertEqual(d.background.size(), QSize(640, 360))
        d.samples[-1].click()
        self.assertEqual(d.seek.value(), d.points[-1])
        self.wait(lambda: d.export_button.isEnabled())
        d.preset.setCurrentText("Modern")
        d.subtitle.setText("A night in the city")
        d.zoom.setValue(155)
        d.pan(.2, -.2)
        self.assertLess(d.fx, .5)
        self.assertGreater(d.fy, .5)
        d.reset_crop()
        self.assertEqual(d.zoom.value(), 100)
        out = self.root / "thumbnail.jpg"
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(out), '')):
            d.export_image()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(d.output, str(out))
        self.assertLessEqual(out.stat().st_size, 2_000_000)
        self.assertEqual(QImage(str(out)).size(), QSize(1280, 720))

    def test_image_only_project_and_png_export(self):
        d = self.dialog(dict(title="Podcast", clips=[]))
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(self.photo), '')):
            d.import_image()
        self.assertTrue(d.export_button.isEnabled())
        d.preset.setCurrentText("None")
        d.resolution.setCurrentIndex(1)
        d.format.setCurrentIndex(1)
        out = self.root / "png thumbnail"
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(out), '')):
            d.export_image()
        self.assertEqual(d.output, str(out) + '.png')
        frame = QImage(d.output)
        self.assertEqual(frame.size(), QSize(1920, 1080))
        self.assertEqual(frame.pixelColor(450, 640), self.img.pixelColor(10, 10))

    def test_cancelling_dialog_stops_background_work(self):
        started, stopped = threading.Event(), threading.Event()
        def load(project, timecode, job):
            started.set()
            deadline = time.monotonic() + 5
            while not job.cancel and time.monotonic() < deadline:
                time.sleep(.01)
            if job.cancel:
                stopped.set()
            return self.img
        with patch.object(thumbnail, "_capture", side_effect=load):
            d = self.dialog(self.project)
            self.wait(started.is_set)
            d.reject()
            self.wait(stopped.is_set)
            self.assertIsNone(d.output)


if __name__ == "__main__":
    unittest.main()

