"""Offline coverage for the swaying forests and replaceable animated exteriors."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import tempfile
import unittest

import numpy as np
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

    def test_shared_exteriors(self):
        import exterior_views
        import room_data
        import room_outside
        import room_sky
        import weather
        for key, name in exterior_views.VIEWS.items():
            with self.subTest(view=key):
                self.assertEqual(window_view.VIEWS[key], name)
                self.assertEqual(room_data.VIEWS[key], name)
                self.assertIn(key, weather.GALLERIES[exterior_views.COLLECTION])
                image, index, *_ = window_view.exterior(key, 320, 180)
                self.assertFalse(image.isNull())
                self.assertEqual(index, 0)
                room = room_data.default_room(False)
                room['outside'] = key
                self.assertEqual(room_data.editable(room)['outside'], key)
                for sky in ('Earth day', 'Earth night'):
                    plate = room_outside._matched(key, room_sky.palette(dict(sky=sky)))
                    self.assertEqual(plate.shape, (941, 1672))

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

    def test_framing_defaults_limits_and_original(self):
        raw = dict(view='tarn', view_zoom=19, view_x=float('nan'), view_y=-12)
        settings = scenery.settings(dict(scene='loft', animation=raw))
        self.assertEqual((settings['view_zoom'], settings['view_y']), (4, -1))
        self.assertNotIn('view_x', settings)
        legacy = scenery.settings(dict(scene='loft', animation=dict(view='tarn')))
        self.assertEqual(legacy, scenery.settings(dict(scene='loft', animation=dict(
            view='tarn', view_zoom=1, view_x=0, view_y=0))))
        for scene, view in [('loft','original'), ('tarn','fjord')]:
            data = scenery.settings(dict(scene=scene, animation=dict(raw, view=view)))
            self.assertNotIn('view_zoom', data)
            self.assertEqual(data['view'], 'original')

    def test_pan_can_recover_cropped_photo_edges_without_oversizing(self):
        scene = scenery.BY_KEY['adobe']
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root)/'portrait.png')
            portrait = QImage(100, 500, QImage.Format_RGB32)
            portrait.fill(Qt.black)
            with QPainter(portrait) as p:
                p.fillRect(0, 0, 100, 100, Qt.red)
                p.fillRect(75, 400, 25, 100, Qt.blue)
            self.assertTrue(portrait.save(path))
            dx, dy = scenery_native.view_travel(scene.index, path, 480, 270, 1)
            self.assertEqual(dx, 0)
            self.assertGreater(dy, 100)
            preview = scenery_native.Preview(self.image(scene), scene.index, 73, path)
            first = preview.frame(0, 0, 0, 0)
            top = preview.frame(0, 0, 0, 0, framing=dict(view_y=1))
            crop = dict(view_zoom=4, view_x=-1, view_y=-1)
            bottom = preview.frame(0, 0, 0, 0, framing=crop)
            self.assertEqual(first, preview.frame(0, 0, 0, 0))
            for x,y in ((300,70), (360,110), (410,150)):
                self.assertLess(first.pixelColor(x,y).red(), 30)
                self.assertGreater(top.pixelColor(x,y).red(), 200)
                self.assertGreater(bottom.pixelColor(x,y).blue(), 200)
            clip = scene.clip()
            clip['animation'].update(view=path, weather=0, **crop)
            output = Path(root)/'crop.png'
            engine.still(dict(width=480, height=270, fps=24, clips=[clip]), 0, output)
            self.assertGreater(QImage(str(output)).pixelColor(360,110).blue(), 200)

    def test_animated_framing_in_preview_and_export(self):
        scene = scenery.BY_KEY['loft']
        source = self.image(scene)
        preview = scenery_native.Preview(source, scene.index, 73, 'fjord')
        crop = dict(view_zoom=2.2, view_x=-.83, view_y=.73)
        normal = preview.frame(2, 0, 0, 0)
        framed = preview.frame(2, 0, 0, 0, framing=crop)
        self.assertEqual(framed, preview.frame(18, 0, 0, 0, framing=crop))
        self.assertNotEqual(framed, preview.frame(4, 0, 0, 0, framing=crop))
        self.assertEqual(normal, preview.frame(2, 0, 0, 0))
        effects = preview.frame(2, 0, 0, 0, 1, .8, 2, .7, framing=crop)
        self.assertNotEqual(framed, effects)
        for rect in ((0, 0, 270, 270), (413, 0, 10, 150), (400, 160, 80, 110)):
            self.assertEqual(source.copy(*rect), effects.copy(*rect))
        def rgb(image):
            image = image.convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(image.constBits(), np.uint8).reshape(270,480,4)[:,:,:3].astype(np.int16)
        with tempfile.TemporaryDirectory() as root:
            clip = scene.clip()
            clip['animation'].update(view='fjord', weather=0, **crop)
            output = Path(root)/'frame.png'
            engine.still(dict(width=480, height=270, fps=24, clips=[clip]), 2, output)
            rendered = rgb(QImage(str(output)))
            changed = np.abs(rgb(normal)-rgb(framed)).mean(axis=2)>15
            self.assertGreater(changed.sum(), 10000)
            self.assertLess(np.abs(rendered-rgb(framed))[changed].mean(), 6)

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
