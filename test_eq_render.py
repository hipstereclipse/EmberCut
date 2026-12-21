"""Measure per-placement EQ in the live FFmpeg graph, exported AAC and music queues."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

import engine
import sounds
import style
import util


RATE = 48000
FREQUENCIES = np.array([80, 200, 500, 1250, 3150, 8000, 14000])


def eq(band, db, enabled=True):
    gains = [0] * 7
    gains[band] = db
    return dict(enabled=enabled, gains=gains)


def tones(samples, start):
    # Each test frequency completes a whole number of cycles in 200 ms.
    offset = round(start * RATE)
    block = samples[offset:offset + RATE // 5]
    return np.abs(np.fft.rfft(block)[FREQUENCIES // 5]) * 2 / len(block)


def pcm(args, cwd=None):
    raw = subprocess.check_output([*args, '-f', 'f32le', 'pipe:1'], cwd=cwd, timeout=20)
    return np.frombuffer(raw, '<f4').reshape(-1, 2)[:, 0]


class EqualizerRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.path = str(cls.root / 'tones.wav')
        t = np.arange(RATE) / RATE
        source = np.rint(700 * sum(np.sin(2 * np.pi * f * t) for f in FREQUENCIES)).astype('<i2')
        cls.reference = tones(source / 32768., 0)
        with wave.open(cls.path, 'wb') as stream:
            stream.setparams((2, 2, RATE, 0, 'NONE', ''))
            stream.writeframes(source.repeat(2).tobytes())

    def preview(self, project):
        cmd = engine.command(project, self.root, preview=True)
        # Send the picture to the null muxer and collect the player's separate audio map.
        return pcm([*cmd[:-2], '-f', 'null', '-', *cmd[-2:]], self.root)

    def test_same_file_and_lane_in_preview_and_export(self):
        clip = dict(path=self.path, track='A1', duration=.5, volume=.5)
        clips = [dict(clip, start=0), dict(clip, start=.5, eq=eq(2, 12, False)),
                 dict(clip, start=1, eq=eq(3, 0))]
        gains = [10, -10, 10, -10, 10, -10, 10]
        for i, db in enumerate(gains):
            clips.append(dict(clip, start=len(clips) / 2, eq=eq(i, db)))
        # Two copies sound together. At the bell center their amplitudes add in phase.
        clips.extend(dict(clip, start=5, volume=v, eq=eq(3, db)) for v, db in [(.25, 6), (.75, -6)])
        project = util.mixed(dict(width=160, height=90, fps=24, clips=clips, mix={'A1': {'level': .8}}))
        preview = self.preview(project)
        legacy, bypass, flat = preview[:3*RATE//2].reshape(3, -1)
        np.testing.assert_array_equal(bypass, legacy)
        np.testing.assert_array_equal(flat, legacy)
        output = self.root / 'mix.mp4'
        engine.render(project, output)
        exported = pcm(['ffmpeg', '-v', 'error', '-i', str(output), '-vn'])
        for name, audio in [('preview', preview), ('export', exported)]:
            with self.subTest(output=name):
                levels = [tones(audio, i/2 + .15) / self.reference for i in range(11)]
                np.testing.assert_allclose(levels[:3], .4, rtol=.05)
                # Shelves reach half their gain in dB at the corner frequency.
                for i, db in enumerate(gains):
                    actual = 20 * np.log10(levels[i+3][i] / .4)
                    self.assertAlmostEqual(actual, db/2 if i in (0, 6) else db, delta=.8)
                    # A broadband gain change would move the opposite end too.
                    self.assertAlmostEqual(levels[i+3][6 if i < 4 else 0], .4, delta=.025)
                expected = .8 * (.25 * 10**.3 + .75 * 10**-.3)
                self.assertAlmostEqual(levels[-1][3], expected, delta=.03)

    def test_queue_eq_precedes_both_crossfades_and_clip_volume(self):
        row = dict(path=self.path, duration=1, level=.5)
        rows = [dict(row, volume=.75, eq=eq(3, 6)), dict(row, volume=.5, eq=eq(3, -6))]
        with patch.object(util, 'DATA', self.root):
            path, length, _ = sounds.sequence(rows, .2, style.Job(None))
        self.assertAlmostEqual(length, 1.6)
        clip = dict(path=path, track='A3', start=0, duration=length, playlist=rows, volume=.25)
        audio = self.preview(dict(width=160, height=90, clips=[clip]))
        a, b = .25 * .5 * .75 * 10**.3, .25 * .5 * .5 * 10**-.3
        # Both the interior join and the wrap use quarter-sine fades, mean gain 2/pi.
        join = (a + b) * 2 / np.pi
        measured = [tones(audio, t)[3] / self.reference[3] for t in (.2, .6, 1., 1.4)]
        np.testing.assert_allclose(measured, [a, join, b, join], rtol=.02)
