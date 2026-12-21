"""Pixel-level checks of the native Firelight pass in actual FFmpeg graphs."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import numpy as np
from PySide6.QtGui import QImage

import engine
import firelight
import props


def prop(name, x=.5, y=.65, w=.24, **settings):
    return dict(track='T1', layer='prop', prop=name, path=str(props.asset(name)),
                start=0., duration=4., x=x, y=y, w=w, firelight=dict(enabled=True, **settings))


def scene(*clips, **wind):
    return dict(width=384, height=216, fps=12, clips=list(clips), wind=dict(gust=0, **wind))


def frames(project, start=0, count=1, preview=False):
    with tempfile.TemporaryDirectory(prefix='embercut-firelight-') as directory:
        args = engine.command(project, directory, start=start, duration=count/project['fps'],
                              audio=False, preview=preview)
        raw = subprocess.check_output([*args, '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'],
                                      cwd=directory, timeout=30)
    w, h = engine.dimensions(project, preview)
    return np.frombuffer(raw, np.uint8).reshape(count, h, w, 3).astype(np.int16)


def center_x(pixels):
    energy = pixels.sum(axis=(0, 2))
    return np.average(np.arange(len(energy)), weights=energy)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and (os.name == 'nt' or shutil.which('c++')),
                     'Requires FFmpeg and a C++17 compiler')
class FirelightEngineTests(unittest.TestCase):
    def test_snuff_stops_flame_then_smoke_disperses(self):
        candle = prop('beeswax', snuff=1, linger=1.5, density=1, turbulence=.2, light=0, flicker=0)
        project = scene(candle, strength=.2)
        # The wick is at y=136. Above it the plate is transparent, so we
        # can measure the moving flame and the airborne trail separately.
        video = frames(project, .5, 27)
        before, after, tail, settled = video[0], video[6], video[17], video[-1]
        self.assertGreater(before[114:134].sum(), 2*after[114:134].sum())
        self.assertGreater(tail[:114].sum(), settled[:114].sum()+1000)
        np.testing.assert_array_equal(settled, video[-2])
        candle['firelight']['linger'] = .5
        short = frames(project, .5+17/12)[0]
        np.testing.assert_array_equal(short, settled)

    def test_smoke_keeps_history_when_wind_drops_to_zero(self):
        candle = prop('beeswax', density=1, light=0, turbulence=0, flicker=0)
        def blown(direction):
            project = scene(candle, keys=[[0, direction], [1, direction], [1.25, 0]])
            return frames(project, 1.5)[0]
        left, right = blown(-.8), blown(.8)
        # By now the near-wick flame sees calm air in both takes. Smoke
        # further up the frame was emitted before the wind died down.
        self.assertGreater(center_x(right[:94])-center_x(left[:94]), 20)
        self.assertLess(np.abs(right[118:134]-left[118:134]).mean(), 1)

    def test_fireplace_deflection_is_confined_to_the_firebox(self):
        hearth = prop('stone', y=.5, w=.56, light=0, density=0, sparks=0, turbulence=0)
        left = frames(scene(hearth, strength=-1), .75)[0]
        right = frames(scene(hearth, strength=1), .75)[0]
        # Identical decoded log and stone plates. Only the flame should bend.
        opening = np.s_[91:133, 153:231]
        self.assertGreater(center_x(right[opening])-center_x(left[opening]), 3)
        np.testing.assert_array_equal(left[:80], right[:80])
        np.testing.assert_array_equal(left[149:], right[149:])
        np.testing.assert_array_equal(left[:, :135], right[:, :135])

    def test_lighting_reaches_backdrop_and_books_cast_a_shadow(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp)/'wall.png')
            wall = QImage(384, 216, QImage.Format_RGB32)
            wall.fill(0xff646464)
            self.assertTrue(wall.save(path))
            candle = prop('beeswax', x=.32, y=.52, w=.27, light=0, density=0,
                          radius=1.8, flicker=0, shadows=0)
            books = prop('books', x=.57, y=.58, w=.15)
            project = scene(dict(track='V1', path=path, start=0., duration=4.), candle, books)
            baseline = frames(project, 1)[0]
            candle['firelight']['light'] = 1
            lit = frames(project, 1)[0]
            candle['firelight']['shadows'] = 1
            shaded = frames(project, 1)[0]
            # Sample beyond both source plates. The region to the right of
            # the books should be shadowed only while the books are visible.
            self.assertGreater((lit-baseline)[80:120, 43:65].mean(), 1)
            behind = np.s_[120:200, 250:330]
            self.assertGreater((lit-shaded)[behind].sum(), 500)
            books['hidden'] = True
            removed = frames(project, 1)[0]
            np.testing.assert_array_equal(removed[behind], lit[behind])

    def test_retimed_split_fades_and_seek_share_the_same_clocks(self):
        candle = prop('candlestick', density=.85, snuff=1.8, linger=1.5)
        candle.update(start=.25, duration=2., offset=.31, speed=1.5, fade=.5, rotation=-8)
        project = scene(candle, keys=[[0, -.4], [1, .7], [2, -.1]])
        original = deepcopy(project)
        continuous = frames(project, 0, 27)
        self.assertEqual(project, original)
        self.assertFalse(continuous[:4].any())
        self.assertGreater(continuous[9].sum(), continuous[5].sum())
        cut = .75
        a = dict(candle, duration=cut, phase_length=2.)
        b = dict(candle, start=candle['start']+cut, duration=2.-cut, phase=cut,
                 phase_length=2., offset=candle['offset']+cut*candle['speed'])
        split = dict(project, clips=[a, b])
        edited = frames(split, 0, 27)
        self.assertLess(np.abs(continuous-edited).max(), 3)
        # Seek to a moving trail after the cut and after the wick goes out.
        seek = frames(split, 1.5, 3)
        self.assertLess(np.abs(seek-continuous[18:21]).max(), 3)

    def test_disabled_hidden_and_transparent_sources_leave_no_light(self):
        candle = prop('beeswax', x=0, y=.5, w=.4, density=1, light=1)
        candle['rotation'] = 40
        active = frames(scene(candle), 1, preview=True)[0]
        self.assertGreater(active.sum(), 0)
        self.assertFalse(frames(scene(dict(candle, opacity=0)), 1, preview=True).any())
        self.assertFalse(frames(scene(dict(candle, hidden=True)), 1, preview=True).any())
        # Disabled effects leave the original loop and all its settings intact.
        candle['firelight']['enabled'] = False
        legacy = deepcopy(candle)
        del legacy['firelight']
        np.testing.assert_array_equal(frames(scene(candle), 1), frames(scene(legacy), 1))

    def test_untrusted_control_ranges_and_duplicate_keys(self):
        candle = prop('beeswax', linger=1e6, density=-4, light='bad', power=float('nan'))
        normalized = firelight.settings(candle)
        self.assertEqual(normalized['linger'], 12)
        self.assertEqual(normalized['density'], 0)
        self.assertTrue(np.isfinite(normalized['power']))
        wind = firelight.wind(scene(candle, keys=[[3, 5], [1, 0], [1, -2], None]))
        self.assertEqual(wind['keys'], [[1., -1.], [3., 1.]])


if __name__ == '__main__':
    unittest.main()
