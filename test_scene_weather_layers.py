"""Stacked scene weather: settings, the frei0r stream, depth, masks and the editor."""
import user_sandbox  # noqa: F401
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PySide6.QtWidgets import QApplication

import scenery
import scenery_native

app = QApplication.instance() or QApplication([])
LEFT = [dict(id='sofa', name='Sofa', polygons=[[[0, 0], [.5, 0], [.5, 1], [0, 1]]])]


def pixels(image):
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).astype(int)


class SettingsTests(unittest.TestCase):
    def test_old_scenes_keep_their_settings_and_stream(self):
        clip = scenery.BY_KEY['chalet'].clip()
        clip['animation'].update(weather=1, intensity=.6)
        data = scenery.settings(clip)
        self.assertFalse({'weather_depth', 'weather_wind', 'weather_layers'} & set(data))
        self.assertEqual(scenery.weather_layers(data), [[1, .6, 0, 0.]])
        self.assertNotIn('_W_', scenery_native.filter_expression(15, data, 0, 1))

    def test_layers_are_bounded_and_clear_layers_dropped(self):
        clip = scenery.BY_KEY['chalet'].clip()
        clip['animation'].update(weather=2, intensity=.5, weather_depth=9, weather_wind=-3, weather_layers=[
            dict(weather=3, intensity=2, depth=1, wind=.25), dict(weather=0), 'junk',
            dict(weather=99, intensity=.4, depth=2), dict(weather=1), dict(weather=10)])
        data = scenery.settings(clip)
        self.assertEqual(data['weather_depth'], 2)
        self.assertEqual(data['weather_wind'], -1)
        self.assertEqual(len(data['weather_layers']), scenery.MAX_WEATHER-1)
        self.assertEqual(data['weather_layers'][0], dict(weather=3, intensity=1, depth=1, wind=.25))
        self.assertEqual(data['weather_layers'][1]['weather'], len(scenery.WEATHER)-1)
        self.assertTrue(scenery.weather_active(dict(weather=0, intensity=0, weather_layers=[
            dict(weather=3, intensity=.5, depth=0, wind=0)])))

    def test_stream_carries_layers_and_writes_a_flipped_mask(self):
        data = dict(scenery.settings(scenery.BY_KEY['chalet'].clip()), weather=1, intensity=.5,
                    weather_layers=[dict(weather=3, intensity=.4, depth=1, wind=0)])
        with tempfile.TemporaryDirectory() as folder:
            text = scenery_native.filter_expression(15, data, 0, 1, folder, 4, 64, 36,
                                                    foreground_masks=LEFT, mirror=True)
            tail = text.split('_W_')[1].split('_')
            self.assertEqual(tail[0], '2')
            self.assertEqual(tail[-1], '4')
            raw = (Path(folder) / 'weather-4.mask').read_bytes()
            header, body = raw.split(b'\n', 1)
            self.assertEqual(header, b'64 36')
            mask = np.frombuffer(body, np.uint8).reshape(36, 64)
            # Mirrored, so the traced left half now covers the right.
            self.assertGreater(mask[:, 40:].mean(), 200)
            self.assertLess(mask[:, :24].mean(), 10)
        # Layers in front never need the mask.
        front = dict(data, weather_layers=[dict(weather=3, intensity=.4, depth=2, wind=0)], weather_depth=2)
        self.assertTrue(scenery_native.filter_expression(15, front, 0, 1, None, 4, 64, 36,
                                                         foreground_masks=LEFT).endswith('_-1'))


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scene_ui import _plate
        cls.spec = scenery.BY_KEY['chalet']
        cls.preview = scenery_native.Preview(_plate(cls.spec.path, 384), cls.spec.index, 73)
        cls.clean = pixels(cls.preview.frame(3, 0, 0, 0))

    def changed(self, settings, t=3, **kw):
        image = self.preview.frame(t, 0, 0, 0, settings['weather'], settings['intensity'], framing=settings, **kw)
        return np.abs(pixels(image)-self.clean).sum(2) > 6

    def test_depth_moves_weather_from_glass_into_the_room(self):
        outside = self.changed(dict(weather=1, intensity=.9))
        room = self.changed(dict(weather=1, intensity=.9, weather_depth=1))
        self.assertGreater(room.mean(), 2*outside.mean())
        # The stone chimney on the left has no glass: only the room layer reaches it.
        self.assertFalse(outside[:, :100].any())
        self.assertTrue(room[:, :100].any())

    def test_traced_shapes_hide_room_weather_but_not_weather_in_front(self):
        room = self.changed(dict(weather=1, intensity=1, weather_depth=1), foreground_masks=LEFT)
        front = self.changed(dict(weather=1, intensity=1, weather_depth=2), foreground_masks=LEFT)
        self.assertFalse(room[:, :180].any())
        self.assertTrue(room[:, 200:].any())
        self.assertTrue(front[:, :180].any())

    def test_layers_stack_and_every_kind_loops(self):
        snow = dict(weather=1, intensity=.7, weather_depth=1)
        both = dict(snow, weather_layers=[dict(weather=3, intensity=.6, depth=2, wind=0)])
        self.assertGreater(self.changed(both).mean(), self.changed(snow).mean())
        for kind in range(1, len(scenery.WEATHER)):
            for depth in range(3):
                settings = dict(weather=kind, intensity=.8, weather_depth=depth, weather_wind=.4)
                a = self.preview.frame(2.5, 0, 0, 0, kind, .8, framing=settings)
                self.assertEqual(a, self.preview.frame(18.5, 0, 0, 0, kind, .8, framing=settings),
                                 scenery.WEATHER[kind])
                if depth:
                    self.assertTrue(self.changed(settings, 2.5).any(), scenery.WEATHER[kind])


class EditorTests(unittest.TestCase):
    def test_stack_round_trip_add_and_remove(self):
        from scene_weather_ui import WeatherStack
        stack = WeatherStack()
        seen = []
        stack.changed.connect(lambda: seen.append(1))
        data = dict(weather=2, intensity=.5, weather_depth=1, weather_wind=-.3,
                    weather_layers=[dict(weather=11, intensity=.7, depth=2, wind=.5)])
        stack.load(data, True)
        self.assertEqual(seen, [])
        self.assertEqual(stack.settings(), data)
        stack.add_layer()
        stack.add_layer()
        self.assertEqual(len(stack.rows), scenery.MAX_WEATHER)
        self.assertFalse(stack.add.isEnabled())
        stack.remove(stack.rows[1])
        self.assertEqual(len(stack.settings()['weather_layers']), 2)
        self.assertTrue(seen)
        stack.weather.setCurrentIndex(0)
        self.assertFalse(stack.intensity.isEnabled())
        # Landscapes offer background and foreground only.
        stack.load(dict(weather=1, intensity=.5, weather_depth=1), False)
        self.assertEqual([stack.rows[0].depth.itemText(i) for i in range(stack.rows[0].depth.count())],
                         ['Background', 'Foreground'])

    def test_scene_studio_applies_layers(self):
        import scene_ui
        clip = scenery.BY_KEY['chalet'].clip()
        clip['animation'].update(weather=1, intensity=.6,
                                 weather_layers=[dict(weather=3, intensity=.4, depth=2, wind=0)])
        dialog = scene_ui.SceneDialog(None, scenery.BY_KEY['chalet'], clip=clip)
        try:
            self.assertEqual(len(dialog.weather_stack.rows), 2)
            dialog.weather_stack.rows[0].depth.setCurrentIndex(1)
            saved = dialog.clip['animation']
            self.assertEqual(saved['weather_depth'], 1)
            self.assertEqual(saved['weather_layers'][0]['weather'], 3)
        finally:
            dialog.done(0)


class ExportTests(unittest.TestCase):
    def test_export_matches_depth_and_masks(self):
        import shutil
        if not (shutil.which('ffmpeg') and shutil.which('c++')):
            self.skipTest('Requires FFmpeg and a C++17 compiler')
        from test_firelight_engine import frames, scene
        c = scenery.BY_KEY['highlands'].clip()
        c['animation'].update(strength=0, atmosphere=0, weather=0)
        p = scene(c)
        clean = frames(p, .5)[0]
        c['foreground_masks'] = LEFT
        c['animation'].update(weather=1, intensity=1, weather_depth=1,
                              weather_layers=[dict(weather=6, intensity=1, depth=1, wind=0)])
        room = np.abs(frames(p, .5)[0]-clean).sum(2) > 12
        c['animation'].update(weather_depth=2, weather_layers=[])
        front = np.abs(frames(p, .5)[0]-clean).sum(2) > 12
        w = room.shape[1]
        self.assertLess(room[:, :w*2//5].mean(), .002)
        self.assertGreater(room[:, w*3//5:].mean(), .01)
        self.assertGreater(front[:, :w*2//5].mean(), .01)


if __name__ == '__main__':
    unittest.main()
