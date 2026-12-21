"""Light and Match light for every prop, from the inspector to the rendered frame."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import atelier
import engine
import flight
from layers import LayerEditor
import nature
import props
import scenery
import util


def pixels(image):
    image = image.convertToFormat(QImage.Format_RGBA8888)
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    # Copy: the converted image is freed when this function returns.
    return rows[:, :image.width()*4].reshape(image.height(), image.width(), 4).copy()


def plain_props():
    return [key for key, *_ in props.STYLES
            if props.relightable(dict(layer='prop', prop=key))]


class PropLight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def editor(self):
        p = util.baseproject()
        p['clips'].append(scenery.BY_KEY['ryokan'].clip())
        with patch.object(LayerEditor, 'load_frame'):
            d = LayerEditor(None, p, 0, 'browse')
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        self.enterContext(patch.object(d.shelf, 'record_add'))
        return d

    def test_saved_props_render_unchanged(self):
        self.assertIn('stone', plain_props())
        self.assertIn('beeswax', plain_props())
        self.assertIn('curtain', plain_props())
        for key in plain_props():
            c = dict(layer='prop', prop=key)
            self.assertIsNone(props.gain(c))
            self.assertEqual(props.exposure(c), 1.)
            self.assertIsNone(props.gain(dict(c, exposure=1.)))
            self.assertEqual(props.gain(dict(c, exposure=.7)), .7)
            self.assertEqual(props.gain(dict(c, exposure='bad')), None)
            self.assertEqual(props.gain(dict(c, exposure=9)), 1.5)
        # The fitted mantel wall reaches the engine as an image layer.
        self.assertIsNone(props.gain(dict(layer='image', prop=None, exposure=.6)))
        for key in (*flight.MOTIONS, next(iter(atelier.ITEMS)), next(iter(nature.ITEMS)), 'cat'):
            self.assertIsNone(props.gain(dict(layer='prop', prop=key, exposure=.6)))

    def test_preview_matches_ffmpeg(self):
        ramp = np.zeros((2, 256, 4), np.uint8)
        ramp[..., 0] = np.arange(256)
        ramp[..., 1] = np.arange(256)[::-1]
        ramp[..., 2] = 90
        ramp[..., 3] = np.arange(256)
        for level in (.5, .8, 1.25, 1.5):
            with self.subTest(level=level):
                out = subprocess.run(
                    ['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pixel_format', 'rgba',
                     '-video_size', '256x2', '-i', '-', '-vf', 'format=rgba,'+props.curve(level),
                     '-f', 'rawvideo', '-pixel_format', 'rgba', '-'],
                    input=ramp.tobytes(), capture_output=True, check=True).stdout
                rendered = np.frombuffer(out, np.uint8).reshape(2, 256, 4).astype(int)
                data = ramp.tobytes()  # QImage wraps the buffer: keep it alive
                image = QImage(data, 256, 2, 1024, QImage.Format_RGBA8888).copy()
                preview = pixels(props.relight(image, level)).astype(int)
                self.assertLessEqual(np.abs(rendered[..., :3]-preview[..., :3]).max(), 1)
                self.assertTrue((preview[..., 3] == ramp[..., 3]).all())
                self.assertTrue((np.diff(preview[0, :, 0]) >= 0).all())
                # Highlights such as flames stay close to their own level.
                self.assertGreaterEqual(preview[0, 250, 0], 240)

    def test_every_prop_matches_light_in_the_editor(self):
        d = self.editor()
        dark, bright = (QImage(640, 360, QImage.Format_RGBA8888) for _ in range(2))
        dark.fill(0xff1c1c1c)
        bright.fill(0xffd8d8d8)
        for key in plain_props():
            with self.subTest(key=key):
                d.canvas.frame = dark
                d.add_prop(d.prop_choice.findData(key), position=(.5, .6))
                c = d.current()
                self.assertEqual(c['prop'], key)
                low = c['exposure']
                self.assertLess(low, 1)
                self.assertFalse(d.lighting_box.isHidden())
                self.assertFalse(d.light_match.isHidden())
                self.assertTrue(d.contact.isHidden())
                self.assertEqual(d.exposure.value(), round(low*100))
                d.canvas.frame = bright
                d.light_match.click()
                self.assertGreater(c['exposure'], low)
                d.exposure.setValue(60)
                self.assertEqual(c['exposure'], .6)
                lit, plain = d.art(c), d.plain_art(c)
                if not plain.isNull():
                    self.assertFalse(lit.isNull())
                    self.assertNotEqual(lit.cacheKey(), plain.cacheKey())

    def test_atelier_and_nature_keep_their_scale(self):
        d = self.editor()
        dark = QImage(640, 360, QImage.Format_RGBA8888)
        dark.fill(0xff1c1c1c)
        d.canvas.frame = dark
        cup = next(iter(atelier.ITEMS))
        d.add_prop(d.prop_choice.findData(cup), position=(.5, .6))
        c = d.current()
        self.assertEqual(c['exposure'], nature.match_light(c, dark))
        self.assertFalse(d.light_match.isHidden())
        self.assertFalse(d.contact.isHidden())
        flyer = next(iter(flight.MOTIONS))
        d.add_prop(d.prop_choice.findData(flyer))
        self.assertNotIn('exposure', d.current())

    def test_rendered_prop_follows_its_light(self):
        def frame(exposure):
            project = util.baseproject()
            project.update(width=320, height=180)
            p = next(r for r in props.catalog() if r['id'] == 'books')
            clip = dict(track='T1', layer='prop', prop='books', name=p['name'], start=0., duration=2.,
                        path=p['path'], x=.5, y=.5, w=.5, opacity=1., rotation=0., program=[])
            if exposure is not None:
                clip['exposure'] = exposure
            project['clips'] = [clip]
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)/'frame.png'
                engine.still(project, .5, str(out))
                return pixels(QImage(str(out)))[..., :3].astype(float)
        legacy, unchanged, dim = frame(None), frame(1.), frame(.6)
        self.assertTrue((legacy == unchanged).all())
        body = legacy.max(axis=2) > 24
        self.assertGreater(body.sum(), 500)
        self.assertLess(dim[body].mean(), legacy[body].mean()*.85)


if __name__ == '__main__':
    unittest.main()
