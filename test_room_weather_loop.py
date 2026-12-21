"""A room weather loop preserves the foreground coverage of the original plate."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import math
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QColor, QImage, QPainter

import engine
import room_data
import room_look
import room_weather_loop as loop


class RoomWeatherLoopTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.folder/'Room-test.png'
        self.job = SimpleNamespace(cancel=False)
        self.room = dict(room_data.default_room(False),weather='Cherry blossoms',weather_loop=True,look='Neutral')
        self.plate = QImage(96,54,QImage.Format_ARGB32_Premultiplied)
        self.plate.fill(0)
        with QPainter(self.plate) as painter:
            painter.fillRect(32,0,32,54,QColor(80,80,80,128))
            painter.fillRect(64,0,32,54,QColor(80,80,80))
        self.assertTrue(self.plate.save(str(self.source)))

    def animate(self):
        return loop.animate(self.room,self.source,96,54,self.job)

    def test_alpha_loop_and_cache(self):
        original = self.source.read_bytes()
        phases = []
        def sky(image,room,view,ids,renderer,phase):
            if not phases:
                self.assertEqual(ids.dtype,np.int32)
                self.assertTrue(ids.flags.c_contiguous)
                self.assertTrue((ids[:,:64] == -1).all())
                self.assertTrue((ids[:,64:] != -1).all())
            phases.append(phase)
            value = round(125-100*math.cos(math.tau*phase))
            pixels = np.frombuffer(image.bits(),np.uint32).reshape(ids.shape)
            pixels[ids == -1] = 0xff000000 + value*0x010101

        with patch.object(loop.room_outside,'fill',sky):
            movie = self.animate()
            self.assertEqual(phases,[n/144 for n in range(144)])
            self.assertEqual(self.animate(),movie)
            self.assertEqual(len(phases),144)
            self.room.update(look='Silver screen',grade=.8)
            self.assertNotEqual(self.animate(),movie)
        self.assertEqual(original,self.source.read_bytes())
        info = engine.probe(movie)
        self.assertEqual(info['duration'],6)
        self.assertFalse(info['audio'])
        data = subprocess.check_output(['ffmpeg','-v','error','-i',movie,
                                        '-f','rawvideo','-pix_fmt','gray','-'],timeout=15)
        frames = np.frombuffer(data,np.uint8).reshape(144,54,96)
        # Full sky, half-covered edge and opaque interior, respectively.
        for x,delta in [(12,200),(44,100),(76,0)]:
            values = frames[:,10:44,x:x+8].mean(axis=(1,2))
            self.assertAlmostEqual(values[72]-values[0],delta,delta=5)
            self.assertAlmostEqual(values[-1],values[0],delta=3)

    def test_hidden_sky_finishes_still(self):
        self.plate.fill(0xff556677)
        self.assertTrue(self.plate.save(str(self.source)))
        self.room['look'] = 'Amber print'
        with patch.object(loop,'_encode',side_effect=AssertionError('Encoded a hidden sky')):
            self.assertEqual(self.animate(),room_look.finish(self.source,self.room))

    def test_cancel_during_render(self):
        def stop(*args,**kwargs):
            self.job.cancel = True
        with patch.object(loop.room_outside,'fill',stop), self.assertRaises(engine.Cancelled):
            self.animate()
        self.assertEqual(list(self.folder.iterdir()),[self.source])
        with self.assertRaises(engine.Cancelled):
            self.animate()

    def test_invalid_source_or_movie_cannot_be_published(self):
        with patch.object(loop,'_encode'), self.assertRaisesRegex(RuntimeError,'verify'):
            self.animate()
        self.assertEqual(list(self.folder.iterdir()),[self.source])
        with self.assertRaisesRegex(ValueError,'size'):
            loop.animate(self.room,self.source,98,54,self.job)
