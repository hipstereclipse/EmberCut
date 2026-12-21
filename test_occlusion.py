"""Foreground geometry, raster feathering, depth and frame-clock regressions."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PySide6.QtGui import QImage, qAlpha, qRed, qGreen, qBlue

import occlusion


def rect(x, y, width, height):
    return [[x, y], [x+width, y], [x+width, y+height], [x, y+height]]


def region(**options):
    item = dict(id='tree', name='Tree', polygons=[rect(.2, .2, .6, .6)],
                holes=[rect(.4, .4, .2, .2)], feather=0, ground=None, enabled=True)
    item.update(options)
    return item


def outside(**options):
    return dict(dict(track='T1', outside=True, prop='cat', layer='prop',
                     start=5., duration=12., w=.2), **options)


class ForegroundMatte(unittest.TestCase):
    def test_matte_and_hit_test_share_geometry(self):
        data = region()
        data['polygons'].append(list(reversed(rect(.5, .1, .4, .8))))
        base = dict(foreground_masks=[data])
        occlusion.validate(base)
        mask = occlusion.mask(data, 100, 100)
        self.assertEqual(mask.format(), QImage.Format_ARGB32_Premultiplied)
        for x, y, covered in [(10, 10, False), (30, 30, True), (50, 50, False),
                              (65, 30, True), (85, 30, True), (95, 30, False)]:
            with self.subTest(x=x, y=y):
                self.assertEqual(mask.pixelColor(x, y).alpha(), 255 if covered else 0)
                self.assertEqual(occlusion.visible(base, outside(), 7, x/100, y/100, 1), not covered)

    def test_independent_holes_and_overrides(self):
        base = dict(foreground_masks=[region(), region(id='bridge', holes=[])])
        self.assertFalse(occlusion.visible(base, outside(), 7, .5, .5, 1))
        self.assertTrue(occlusion.visible(base, outside(foreground_ignore=['bridge']), 7, .5, .5, 1))
        for c in (outside(in_front=True), outside(outside=False), outside(foreground_ignore=['tree'])):
            self.assertFalse(occlusion.applies(region(), c))
        self.assertFalse(occlusion.applies(region(enabled=False), outside()))
        self.assertTrue(occlusion.visible(None, outside(), 7, .5, .5, 1))

    def test_feather_is_premultiplied_and_scales_with_height(self):
        soft = region(polygons=[rect(.5, 0, .5, 1)], holes=[], feather=40)
        for w, h in ((200, 108), (400, 216)):
            image = occlusion.mask(soft, w, h)
            samples = [image.pixel(x, h//2) for x in range(w)]
            self.assertEqual([qAlpha(c) for c in samples], sorted(qAlpha(c) for c in samples))
            self.assertEqual(qAlpha(samples[0]), 0)
            self.assertEqual(qAlpha(samples[-1]), 255)
            self.assertTrue(0 < qAlpha(samples[w//2-1]) < 255)
            for c in samples:
                self.assertEqual((qRed(c), qGreen(c), qBlue(c)), (qAlpha(c),)*3)
        full = region(polygons=[rect(0, 0, 1, 1)], holes=[], feather=60)
        image = occlusion.mask(full, 133, 71)
        self.assertEqual(qAlpha(image.pixel(0, 0)), 255)
        self.assertEqual(qAlpha(image.pixel(132, 70)), 255)
        self.assertEqual(occlusion.mask(full, 1, 1).pixelColor(0, 0).alpha(), 255)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
    def test_real_render_restores_plate_and_keeps_feather_and_hole(self):
        import engine
        from PySide6.QtCore import Qt
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, color in [('plate', Qt.black), ('object', Qt.white)]:
            image = QImage(320, 180, QImage.Format_RGB32)
            image.fill(color)
            self.assertTrue(image.save(str(folder/(name+'.png'))))
        matte = region(feather=30)
        shot = dict(track='V1', start=0, duration=1, path=str(folder/'plate.png'),
                    scene_id='shot', foreground_masks=[matte])
        layer = dict(track='T1', layer='image', start=0, duration=1, path=str(folder/'object.png'),
                     x=.5, y=.5, w=1., outside=True, outside_scene='shot')
        p = dict(width=320, height=180, fps=10, clips=[shot, layer])

        def frame():
            args = engine.command(p, folder, duration=.1, audio=False, preview=False)
            return subprocess.check_output([*args, '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1'],
                                           cwd=folder, timeout=15)
        pixels = frame()
        self.assertGreater(pixels[90*320+32], 248)
        self.assertLess(pixels[90*320+94], 7)
        self.assertGreater(pixels[90*320+160], 248)
        expected = 255-occlusion.mask(matte, 320, 180).pixelColor(64, 90).alpha()
        self.assertAlmostEqual(pixels[90*320+64], expected, delta=5)
        layer['in_front'] = True
        self.assertGreater(frame()[90*320+94], 248)

    def test_cache_is_geometry_sensitive_and_callers_cannot_corrupt_it(self):
        data = region()
        first = occlusion.mask(data, 205, 137)
        second = occlusion.mask(dict(data, name='Renamed'), 205, 137)
        self.assertEqual(first.cacheKey(), second.cacheKey())
        first.fill(0)
        self.assertEqual(occlusion.mask(data, 205, 137).pixelColor(60, 50).alpha(), 255)
        data['holes'].clear()
        changed = occlusion.mask(data, 205, 137)
        self.assertNotEqual(changed.cacheKey(), second.cacheKey())
        self.assertEqual(changed.pixelColor(100, 70).alpha(), 255)
        self.assertEqual(second.pixelColor(100, 70).alpha(), 0)
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda n: occlusion.mask(data, 111+n, 49), range(60)))
        self.assertEqual(results[-1].width(), 170)
        self.assertLessEqual(len(occlusion._images), 48)
        self.assertLessEqual(occlusion._image_bytes, occlusion._MAX_BYTES)


class ForegroundDepth(unittest.TestCase):
    def setUp(self):
        self.c = outside(animal_path=dict(start=1., duration=4., finish='Hold', pace=1., smooth=False,
                                         points=[[.15, .25, .25], [.85, .75, 1.5]]))
        self.mask = region(ground=.5)

    def test_ground_uses_foot_position_and_original_phase(self):
        # The animal starts walking one second into a shot starting at t=5.
        self.assertTrue(occlusion.hidden(self.mask, self.c, 7.99, 16/9))
        self.assertFalse(occlusion.hidden(self.mask, self.c, 8., 16/9))
        self.assertFalse(occlusion.hidden(self.mask, self.c, 10., 16/9))
        split = dict(self.c, start=7., phase=2.)
        self.assertTrue(occlusion.hidden(self.mask, split, 7.9, 16/9))
        self.assertFalse(occlusion.hidden(self.mask, split, 8., 16/9))
        self.assertTrue(occlusion.hidden(region(), split, 8., 16/9))
        self.assertTrue(occlusion.hidden(self.mask, outside(), 8., 16/9))
        self.assertFalse(occlusion.hidden(self.mask, dict(split, in_front=True), 7.9, 16/9))

    def test_return_and_repeat(self):
        self.c['animal_path']['finish'] = 'Return'
        self.assertFalse(occlusion.hidden(self.mask, self.c, 11., 16/9))
        self.assertTrue(occlusion.hidden(self.mask, self.c, 13., 16/9))
        self.c['animal_path']['finish'] = 'Repeat'
        self.assertTrue(occlusion.hidden(self.mask, self.c, 11., 16/9))
        self.assertFalse(occlusion.hidden(self.mask, self.c, 13., 16/9))


class ForegroundValidation(unittest.TestCase):
    def test_defaults_overrides_and_limits(self):
        occlusion.validate({})
        occlusion.validate(dict(foreground_ignore=['old'], in_front=False))
        occlusion.validate(dict(foreground_masks=[dict(id='1', name='A', polygons=[rect(0, 0, 1, 1)])]))
        for clip in (dict(foreground_masks='bad'), dict(foreground_masks=[region(), region()]),
                     dict(foreground_masks=[region()]*33), dict(foreground_ignore=[1]), dict(in_front=1)):
            with self.subTest(clip=str(clip)[:24]), self.assertRaises(ValueError):
                occlusion.validate(clip)

    def test_geometry_is_finite_normalized_and_bounded(self):
        for updates in (dict(id=''), dict(name=' '), dict(enabled=2), dict(feather=-1), dict(feather=61),
                        dict(ground=float('nan')), dict(ground=True), dict(polygons=[]), dict(holes='x'),
                        dict(polygons=[[[0,0], [1,1], [.5,.5]]]),
                        dict(holes=[[[0,0], [1,0], [0,2]]]),
                        dict(polygons=[[[0,0], [1,0], [0,float('inf')]]]),
                        dict(polygons=[[[0,0], [1,0], [True,1]]]),
                        dict(polygons=[rect(0,0,1,1)*129]),
                        dict(holes=[rect(0,0,1,1)]*65)):
            clip = dict(foreground_masks=[region(**updates)])
            original = deepcopy(clip)
            with self.subTest(value=str(updates)[:24]), self.assertRaisesRegex(ValueError, 'Foreground'):
                occlusion.validate(clip)
            self.assertEqual(original, clip)
