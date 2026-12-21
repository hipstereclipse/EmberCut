"""Offline regression checks for the procedural generator and packaged sample."""
# First: keeps tests out of the user's data, settings and temp folders.
if __package__:
    from . import user_sandbox
else:
    import user_sandbox
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage

if __package__:
    from . import landscape as l
else:
    import landscape as l


class LandscapeTest(unittest.TestCase):
    def test_period_and_motion(self):
        scene = l.Landscape("Aurora lake", 25)
        def frame_at(t):
            frame = scene.frame(t)
            self.assertIsInstance(frame, QImage)
            self.assertEqual((frame.width(), frame.height()), (1920, 1080))
            return np.asarray(frame.constBits()).reshape(l.H, l.W, 4)[::3, ::3, :3].astype(np.int16)

        tick = 1 / (l.SECONDS * l.FPS)
        first, last, second = frame_at(0), frame_at(1 - tick), frame_at(tick)
        self.assertTrue(np.array_equal(first, frame_at(1)))
        middle = frame_at(.5)
        self.assertGreater(np.mean(abs(first[:120] - middle[:120])), 2.)
        self.assertGreater(np.mean(abs(first[250:] - middle[250:])), 1.)
        seam = np.mean(abs(first - last))
        self.assertGreater(seam, .05)
        self.assertLess(seam, np.mean(abs(first - second)) * 1.3)

    def test_invalid_theme(self):
        with self.assertRaises(ValueError):
            l.still("Unknown preset", 25)

    def test_cancellation_preserves_destination(self):
        with tempfile.TemporaryDirectory() as folder:
            dst = Path(folder) / "old.mp4"
            dst.write_bytes(b"previous clip")
            with patch.object(l, "Landscape") as factory:
                l.generate(l.THEMES[0], 25, str(dst), cancelled=lambda: True)
                factory.assert_not_called()
                frame = QImage(l.W, l.H, QImage.Format.Format_RGB32)
                frame.fill(0xff405060)
                factory.return_value.frame.return_value = frame
                progress = []
                l.generate(l.THEMES[0], 25, str(dst), progress.append,
                           cancelled=lambda: len(progress) > 1)
                self.assertGreater(progress[-1], 0.)
                self.assertLess(progress[-1], 1.)
            self.assertEqual(dst.read_bytes(), b"previous clip")
            self.assertEqual(list(Path(folder).iterdir()), [dst])

    def test_sample_movie(self):
        path = Path(__file__).resolve().parent / "library" / "Northern Lights.mp4"
        data = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-of", "json", "-show_streams", str(path)]))
        video = data["streams"][0]
        self.assertEqual(video["codec_name"], "h264")
        self.assertEqual(video["pix_fmt"], "yuv420p")
        self.assertEqual((video["width"], video["height"]), (1920, 1080))
        self.assertGreaterEqual(float(video["duration"]), 12)
        self.assertEqual(int(video["nb_frames"]), l.FPS * l.SECONDS)


if __name__ == "__main__":
    unittest.main()
