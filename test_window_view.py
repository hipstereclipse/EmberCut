"""Offline coverage for the swaying forests and replaceable animated exteriors."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

import engine
import scenery
import scenery_native
import window_view


class SceneWindowTests(unittest.TestCase):
    def image(self, scene):
        return QImage(str(scene.path)).scaled(480, 270, Qt.IgnoreAspectRatio,
                                               Qt.SmoothTransformation).convertToFormat(QImage.Format_RGBA8888)

    def test_view_catalogue_and_validation(self):
        self.assertIn('original', window_view.VIEWS)
        for name in ('highlands', 'arches', 'solstice', 'rose'):
            self.assertIn(name, window_view.VIEWS)
            image, index, *_ = window_view.exterior(name, 120, 140)
            self.assertGreaterEqual(image.width(), 120)
            self.assertGreaterEqual(image.height(), 140)
            self.assertEqual(index, 0 if name == 'rose' else scenery.BY_KEY[name].index)
        for name in ('chalet', 'parlor', 'bulbs', '../image.png', 'https://example.com/x.jpg',
                     '/tmp/a.png\x00.jpg', None, ['highlands']):
            self.assertFalse(window_view.valid(name))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'renamed.jpg'
            path.write_text('not an image')
            with self.assertRaises(ValueError):
                window_view.exterior(str(path), 120, 140)

    def test_wind_and_storm_are_behind_the_glass(self):
        scene = scenery.BY_KEY['chalet']
        original = self.image(scene)
        preview = scenery_native.Preview(original, scene.index, 73, 'highlands')
        a = preview.frame(0, 0, 0, 0)
        b = preview.frame(2.25, 0, 0, 0)
        storm = preview.frame(2.25, 0, 0, 0, 5, 1)
        self.assertNotEqual(a, b)
        self.assertNotEqual(b, storm)
        self.assertEqual(b, preview.frame(18.25, 0, 0, 0))
        for frame in (a, b, storm):
            self.assertEqual(frame.copy(0, 0, 280, 270), original.copy(0, 0, 280, 270))
            self.assertEqual(frame.copy(400, 185, 80, 70), original.copy(400, 185, 80, 70))

    def test_gusts_move_the_leaders_but_leave_roots_and_ridges_fixed(self):
        for key, tip, foot in (('highlands', (58, 31, 40, 50), (59, 218, 30, 30)),
                               ('larches', (186, 8, 44, 54), (192, 198, 28, 25))):
            with self.subTest(scene=key):
                scene = scenery.BY_KEY[key]
                source = self.image(scene)
                preview = scenery_native.Preview(source, scene.index, 73)
                self.assertEqual(source, preview.frame(1.25, 0, 0, 0))
                a = preview.frame(1.25, scene.strength, 0, 0)
                b = preview.frame(3.75, scene.strength, 0, 0)
                self.assertNotEqual(a.copy(*tip), b.copy(*tip))
                for frame in (a, b):
                    self.assertEqual(frame.copy(*foot), source.copy(*foot))
                    self.assertEqual(frame.copy(357, 5, 120, 60), source.copy(357, 5, 120, 60))
                self.assertEqual(a, preview.frame(17.25, scene.strength, 0, 0))
                other = scenery_native.Preview(source, scene.index, 182)
                self.assertNotEqual(a, other.frame(1.25, scene.strength, 0, 0))

    def test_frame_core_and_soft_glass_shadow(self):
        # Flat colours isolate the glass from any texture in the source photograph.
        room = QImage(1600, 900, QImage.Format_RGBA8888)
        room.fill(QColor('#161616'))
        view = QImage(240, 130, QImage.Format_RGBA8888)
        view.fill(QColor('#f6f6f6'))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'daylight.png'
            self.assertTrue(view.save(str(path)))
            preview = scenery_native.Preview(room, scenery.BY_KEY['loft'].index, 73, str(path))
            frame = preview.frame(0, 0, 0, 0)
            # Thin metal strip, thick post, crossbar and the leather sofa.
            for x, y in [(1002, 100), (1100, 100), (1130, 257), (1440, 560)]:
                self.assertEqual(frame.pixel(x, y), room.pixel(x, y))
            profile = [frame.pixelColor(x, 100).red() for x in range(1100, 1140)]
            self.assertGreater(profile[-1], 220)
            self.assertLess(max(abs(b-a) for a, b in zip(profile, profile[1:])), 120)
            self.assertGreater(profile[-1]-profile[12], 10)

    def test_custom_view_crop_and_export_without_other_motion(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "my [local] view; it's blue.png"
            portrait = QImage(100, 500, QImage.Format_RGB32)
            portrait.fill(QColor('yellow'))
            with QPainter(portrait) as p:
                p.fillRect(0, 200, 100, 100, QColor('blue'))
            self.assertTrue(portrait.save(str(path)))
            scene = scenery.BY_KEY['adobe']
            clip = scene.clip()
            clip['animation'].update(view=str(path), weather=0)
            preview = scenery_native.Preview(self.image(scene), scene.index, 73, str(path))
            frame = preview.frame(0, 0, 0, 0)
            project = dict(width=480, height=270, fps=24, clips=[clip])
            output = Path(root) / 'test.jpg'
            with self.assertRaises(ValueError):
                engine.still(project, 0, path)
            engine.still(project, 0, output)
            for image in (frame, QImage(str(output))):
                for x, y in ((300, 70), (360, 110), (410, 150)):
                    color = image.pixelColor(x, y)
                    self.assertGreater(color.blue(), 210)
                    self.assertLess(color.red(), 35)


if __name__ == '__main__':
    unittest.main()
