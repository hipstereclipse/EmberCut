"""Listen to a linked bed through the real FFmpeg graph, without a sound card."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

import behavior
import engine


RATE = engine.RATE


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class FireAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        library = cls.root / 'recordings'
        library.mkdir()
        cls.tone = str(library / 'bands.wav')
        cls.silent = str(library / 'silent.wav')
        # Measure the low roar and the high crackles separately, and use
        # silence to hear just the wood. No installed media are required.
        t = np.arange(RATE) * (2 * np.pi / RATE)
        data = np.column_stack((np.sin(80*t), np.sin(5600*t)))
        for path, gain in ((cls.tone, 2400), (cls.silent, 0)):
            with wave.open(path, 'wb') as wav:
                wav.setparams((2, 2, RATE, 0, 'NONE', ''))
                wav.writeframes(np.rint(gain * data).astype('<i2').tobytes())

    def setUp(self):
        self.burn = dict(wood='oak', ignite=2., smolder=1., blaze=1., collapse=4.,
                         coals=1., cool=1., end='cold')
        self.fire = dict(track='T1', prop='inset', layer='prop', opacity=0.,
                         start=0., duration=10., burn=self.burn)
        self.bed = dict(track='A1', bed=True, path=self.silent, start=0., duration=10.)
        self.project = dict(width=64, height=36, fps=4, clips=[self.fire, self.bed])
        self.enterContext(patch.object(behavior, 'LIB', self.root))
        self.enterContext(patch.object(engine.firelight, '_supported', return_value=False))

    def render(self, start=0., duration=None, stems=None):
        original = deepcopy(self.project)
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            args = engine.command(self.project, folder, start=start, duration=duration, stems=stems)
            data = subprocess.check_output([*args[:-2], '-f', 'null', '-', *args[-2:],
                                            '-f', 'f32le', 'pipe:1'], cwd=folder, timeout=15)
        self.assertEqual(original, self.project)
        return np.frombuffer(data, '<f4').reshape(-1, 2)

    def test_fire_tone_changes_from_smolder_through_cooling(self):
        self.bed['path'] = self.tone
        self.burn['break_volume'] = 0
        audio = self.render()

        def level(at):
            a = round(at * RATE)
            return audio[a:a+RATE//10].std(axis=0)

        smoke, catch, blaze, coals, cool = map(level, (.3, 1.47, 2.5, 7.1, 8.67))
        self.assertLess(smoke[0], blaze[0]*.16)
        self.assertLess(smoke[1], smoke[0]*.4)
        self.assertGreater(catch[1], catch[0]*1.4)
        self.assertGreater(coals[1], coals[0]*1.5)
        self.assertTrue((blaze > coals).all() and (coals > cool).all())
        self.assertFalse(audio[9*RATE:].any())
        self.burn.update(skip_ignite=True, end='embers')
        self.assertGreater(self.render(duration=.1).std(), blaze[0]*.9)
        self.assertGreater(self.render(start=9.5).std(), .001)

    def test_log_hits_follow_fire_clock_and_are_one_stem(self):
        self.fire.update(speed=1.5, offset=.375, start=.25)
        self.bed.update(start=.25)
        stems = []
        audio = self.render(stems=stems)
        self.assertEqual(stems, [1])
        first = True
        for impact, _, _ in behavior.break_events(self.burn):
            t = .25 + (impact - .375) / 1.5
            i = round(t * RATE)
            if first:
                split = i - round(.19 * RATE / 1.5)
                self.assertFalse(audio[:split].any())
                self.assertGreater(audio[split:split+960].std(), .005)
                first = False
            self.assertGreater(audio[i:i+960].std(), .02)
        # Seek inside the falling grit, including part of the next break.
        frame = round((t - .3) * RATE)
        seek = self.render(frame/RATE, .52, stems=[])
        np.testing.assert_array_equal(seek, audio[frame:frame+len(seek)])
        self.bed.update(volume=.25)
        np.testing.assert_allclose(self.render(), audio*.25, rtol=0, atol=1e-6)

    def test_mute_unlink_and_effect_level(self):
        self.burn['break_volume'] = 0
        self.assertFalse(self.render(3, 2).any())
        self.burn['break_volume'] = .5
        half = self.render(3, 2)
        self.burn['break_volume'] = 1.
        full = self.render(3, 2)
        self.assertTrue(full.any())
        np.testing.assert_allclose(half, full*.5, rtol=0, atol=1e-6)
        self.burn['sound'] = False
        self.assertFalse(self.render(3, 2).any())
        self.burn['sound'] = True
        for change in ({'muted': True}, {'volume': 0.}, {'bed': False}):
            with patch.dict(self.bed, change):
                self.assertFalse(self.render(3, 2).any())

    def test_alternate_stacks_keep_impact_times_and_stereo_breaks(self):
        for wood, shape in behavior.PHOTO_WOODS.items():
            with self.subTest(wood=wood):
                self.burn['wood'] = wood
                events = behavior.break_events(self.burn)
                self.assertEqual(events, behavior.break_events(dict(self.burn, wood=shape)))
                track = self.render()
                for time, _, _ in events:
                    i = round(time * RATE)
                    self.assertTrue((track[i:i+960].std(axis=0) > .005).all())

    def test_compressed_cold_finish_silences_overlapping_chips(self):
        self.burn.update(wood='pine', collapse=.1, coals=.01, cool=.023)
        end = behavior.burn_times(self.burn)[-1]
        data = self.render(3., .8)
        stop = round((end - 3.) * RATE)
        self.assertGreater(data[stop-960:stop].std(), .005)
        self.assertFalse(data[stop:].any())
        self.assertFalse(self.render(end, .1).any())

    def test_long_burn_only_stages_short_effects(self):
        self.bed['duration'] = self.fire['duration'] = 43200.
        self.burn.update(wood='birch', ignite=4000, blaze=17000, collapse=5000,
                         coals=12000, cool=5200)
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            engine.command(self.project, folder)
            size = sum(p.stat().st_size for p in Path(folder).glob('*.f32'))
            self.assertGreater(size, 0)
            self.assertLess(size, 6*RATE*2*4)
        for t, _, _ in behavior.break_events(self.burn):
            self.assertGreater(self.render(t, .02).std(), .02)


if __name__ == '__main__':
    unittest.main()
