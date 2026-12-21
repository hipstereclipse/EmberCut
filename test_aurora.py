"""The aurora shares the window mask and clock, independently of weather."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

import engine
import scenery
import scenery_native


class AuroraTests(unittest.TestCase):
    scene = scenery.BY_KEY['loft']

    @classmethod
    def setUpClass(cls):
        image = QImage(str(cls.scene.path)).scaled(480, 270, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        cls.source = image.convertToFormat(QImage.Format_RGBA8888)

    def test_original_view_loops_and_respects_frames_and_furniture(self):
        preview = scenery_native.Preview(self.source, self.scene.index, 73)
        lit = preview.frame(1.25, 0, 0, 0, aurora=1)
        self.assertNotEqual(lit.copy(276, 0, 204, 76), self.source.copy(276, 0, 204, 76))
        # The fireplace, a steel mullion between panes and the back of the sofa.
        for rect in ((0, 0, 270, 270), (413, 0, 10, 150), (400, 160, 80, 110)):
            self.assertEqual(lit.copy(*rect), self.source.copy(*rect))
        self.assertNotEqual(lit, preview.frame(6.25, 0, 0, 0, aurora=1))
        self.assertEqual(lit, preview.frame(17.25, 0, 0, 0, aurora=1))
        other = scenery_native.Preview(self.source, self.scene.index, 182)
        self.assertNotEqual(lit, other.frame(1.25, 0, 0, 0, aurora=1))
        self.assertEqual(self.source, preview.frame(1.25, 0, 0, 0, aurora=1, aurora_strength=0))
        self.assertEqual(self.source, preview.frame(1.25, 0, 0, 0))

    def test_replaced_view_keeps_weather_and_aurora_independent(self):
        preview = scenery_native.Preview(self.source, self.scene.index, 73, 'tarn')
        snow = dict(weather=1, intensity=.65)
        baseline = preview.frame(2, 0, 0, 0, **snow)
        violet = preview.frame(2, 0, 0, 0, aurora=2, **snow)
        self.assertNotEqual(violet, baseline)
        self.assertNotEqual(violet, preview.frame(2, 0, 0, 0, aurora=2))
        self.assertNotEqual(violet, preview.frame(2, 0, 0, 0, aurora=3, **snow))
        self.assertEqual(baseline, preview.frame(2, 0, 0, 0, aurora=2, aurora_strength=0, **snow))

    def test_built_palettes_color_each_curtain_and_loop(self):
        import aurora_palette
        preview = scenery_native.Preview(self.source, self.scene.index, 73)
        window = (276, 0, 204, 76)
        def frame(t, **colors):
            settings = dict(aurora=aurora_palette.CUSTOM_INDEX, aurora_strength=1., aurora_colors=colors)
            return preview.frame(t, 0, 0, 0, aurora=settings['aurora'], aurora_strength=1., framing=settings)
        def mean(image):
            import numpy as np
            crop = image.copy(*window).convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(crop.constBits(), np.uint8).reshape(76, 204, 4)[..., :3].mean((0, 1))
        red = dict(front=['#ff0000'], back=['#ff0000'], crown='#ff0000', flow=0)
        blue = dict(red, front=['#0000ff'], back=['#0000ff'], crown='#0000ff')
        r, b = mean(frame(2, **red)), mean(frame(2, **blue))
        self.assertGreater(r[0]-b[0], 3)
        self.assertGreater(b[2]-r[2], 3)
        # Foreground and background curtains are coloured independently.
        split = dict(red, back=['#0000ff'])
        self.assertNotEqual(frame(2, **split), frame(2, **red))
        self.assertNotEqual(frame(2, **split), frame(2, **dict(red, front=['#0000ff'])))
        # Flowing colours move along the sheet and still loop every 16 seconds.
        flowing = dict(front=['#ff0000', '#00ff00', '#0000ff'], back=['#ffff00'], crown='#ff00ff', flow=1)
        self.assertEqual(frame(1.5, **flowing), frame(17.5, **flowing))
        self.assertNotEqual(frame(1.5, **flowing), frame(1.5, **dict(flowing, flow=0)))
        # The fireplace and furniture stay untouched by any palette.
        self.assertEqual(frame(2, **flowing).copy(0, 0, 270, 270), self.source.copy(0, 0, 270, 270))
        # A new preset draws without stored colours.
        spectrum = aurora_palette.NAMES.index('Polar spectrum')
        lit = preview.frame(2, 0, 0, 0, aurora=spectrum, aurora_strength=1.)
        self.assertNotEqual(lit, preview.frame(2, 0, 0, 0, aurora=1, aurora_strength=1.))
        self.assertNotEqual(lit.copy(*window), self.source.copy(*window))

    def test_export_animates_an_otherwise_static_room(self):
        clip = self.scene.clip()
        clip['animation'].update(weather=0, aurora=3, aurora_strength=.8)
        project = dict(width=480, height=270, fps=24, clips=[clip])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'frame.jpg'
            engine.still(project, 1, path)
            first = QImage(str(path))
            engine.still(project, 5, path)
            second = QImage(str(path))
            self.assertFalse(first.isNull() or second.isNull())
            self.assertNotEqual(first, second)

