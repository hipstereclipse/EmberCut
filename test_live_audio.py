"""Exercise the live EQ path against the normal FFmpeg mix without an audio device."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave

import numpy as np

import engine
from live_mixer import LiveMixer


RATE = 48_000
FRAMES = RATE // 100


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class LiveAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.source = str(cls.folder / 'source.wav')
        cls.movie = str(cls.folder / 'movie.mkv')
        # Distinct channels exercise both shelves and all five bells. Each
        # frequency completes an integer number of cycles in 100 ms.
        t = 2 * np.pi * np.arange(RATE) / RATE
        left = sum(np.sin(f*t) for f in (80, 500, 3150, 14000))
        right = sum(np.cos(f*t) for f in (200, 1250, 8000))
        samples = np.rint(1000 * np.column_stack((left, right))).astype('<i2')
        with wave.open(cls.source, 'wb') as wav:
            wav.setparams((2, 2, RATE, 0, 'NONE', ''))
            wav.writeframes(samples.tobytes())
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=96x64:d=1',
                        '-i', cls.source, '-c:v', 'ffv1', '-c:a', 'copy', cls.movie],
                       check=True, timeout=10)

    def render(self, clips, stems=None, start=0):
        project = dict(width=96, height=64, fps=25, clips=clips)
        with tempfile.TemporaryDirectory(dir=self.folder) as folder:
            args = engine.command(project, folder, start=start, stems=stems)
            # Keep both maps active as during playback, discarding only the picture.
            fmt = 's16le' if stems is None else 'f32le'
            data = subprocess.check_output([*args[:-2], '-f', 'null', '-', *args[-2:],
                                            '-ac', '2', '-ar', str(RATE), '-f', fmt, 'pipe:1'],
                                           cwd=folder, timeout=10)
        frames = round((engine.length(project) - start) * RATE)
        if stems is None:
            self.assertEqual(len(data), frames * 4)
            return np.frombuffer(data, '<i2').reshape(-1, 2)
        block_size = max(1, len(stems)) * FRAMES * 2 * 4
        self.assertEqual(len(data), ((frames + FRAMES - 1) // FRAMES) * block_size)
        return [data[i:i+block_size] for i in range(0, len(data), block_size)]

    def mix(self, blocks, curves, changes=None, bounds=None):
        mixer = LiveMixer(curves,bounds=bounds)
        output = bytearray()
        solo = None
        try:
            for i, block in enumerate(blocks):
                if changes and i in changes:
                    curves, solo = changes[i]
                output.extend(mixer.mix(block, curves, solo))
            output.extend(mixer.flush())
            self.assertEqual(mixer.flush(), b'')
        finally:
            mixer.close()
            mixer.close()
        self.assertEqual(len(output), len(blocks) * FRAMES * 4)
        return np.frombuffer(output, '<i2').reshape(-1, 2)

    def parity(self, clips, expected, start=0):
        reference = self.render(clips, start=start)
        stems = []
        blocks = self.render(clips, stems, start)
        self.assertEqual(stems, expected)
        # Check each packed stream before summing. Even a correct sum could
        # hide swapped placements and send edits to the wrong source.
        packed = np.frombuffer(b''.join(blocks), '<f4').reshape(-1, len(stems), FRAMES, 2)
        bounds = []
        for slot, index in enumerate(stems):
            source = packed[:, slot].reshape(-1, 2)
            clip = clips[index]
            begin = max(0, round((clip['start'] - start) * RATE))
            end = round((clip['start'] + clip['duration'] - start) * RATE)
            bounds.append((begin,end))
            self.assertFalse(source[:begin].any())
            self.assertTrue(source[begin:end].any())
            self.assertFalse(source[end:].any())
        audio = self.mix(blocks, [clips[i].get('eq') for i in stems], bounds=bounds)
        self.assertGreater(np.max(np.abs(reference)), 500)
        # Trim padding only at the end. A missing limiter flush or shifted
        # stream would misalign even an otherwise correct frequency response.
        np.testing.assert_allclose(audio[:len(reference)], reference, rtol=0, atol=2)

    def test_static_curves_and_stereo_after_lookahead(self):
        clip = dict(path=self.source, track='A3', start=0, duration=.6, volume=.57)
        self.parity([dict(clip, eq=dict(trim=3.5, gains=[6, -8, 3.5, 8, -2, 6, -7])),
                     dict(clip, eq=dict(trim=-2, gains=[-4, 2, -6, 3, -1, 4, 3]), volume=.26)], [0, 1])

    def test_summed_peaks_trigger_the_same_limiter(self):
        # In phase, six copies exceed full scale. Limiting each independently
        # would produce a different attack and recovery around the peaks.
        clips = [dict(path=self.source, track='A3', start=0, duration=.4, volume=2)
                 for _ in range(6)]
        self.parity(clips, list(range(6)))

    def test_seek_fades_and_original_indices_after_lane_sort(self):
        clip = dict(path=self.source, track='A4', start=0, duration=.877, volume=.65,
                    eq=dict(trim=-2,gains=[9,-3,0,0,0,-3,5]))
        clips = [dict(clip, muted=True), dict(clip, start=.231, duration=.279, fade=.078),
                 dict(clip, path=self.movie, track='V2', start=.35, duration=.425, volume=.2),
                 dict(clip, hidden=True), dict(clip, volume=0), dict(clip, duration=.12),
                 dict(clip, path=self.movie, track='V1', volume=.1, duration=.37),
                 dict(clip, track='A1', offset=.21, fade=.28)]
        self.parity(clips, [6, 2, 1, 7], start=.173)

    def test_one_stem_and_silent_timeline_end_between_blocks(self):
        clip = dict(path=self.source, track='A5', start=.013, duration=.154)
        self.parity([clip], [0])
        stems = []
        blocks = self.render([dict(clip, muted=True)], stems)
        self.assertEqual(stems, [])
        self.assertFalse(any(b''.join(blocks)))
        self.assertFalse(self.mix(blocks, []).any())

    def test_trim_and_solo_ramp_without_clicks(self):
        block = np.full((FRAMES, 2), .1, '<f4').tobytes()
        changes = {2: ([dict(trim=6)], None), 4: ([None], -1), 6: ([None], None)}
        audio = self.mix([block]*8, [None], changes)
        ends = audio[2*FRAMES-1::2*FRAMES, 0]
        expected = .1 * 32768 * np.array([1, 10**.3, 0, 1])
        np.testing.assert_allclose(ends, expected, atol=1)
        # A step on a constant waveform would show up as a large sample jump.
        self.assertLess(np.abs(np.diff(audio[:, 0])).max(), 32)

    def test_player_solo_uses_original_index_and_stops_eq_at_hard_cut(self):
        from player import Stream

        # Seven video frames fit in the player's queue without a GUI.
        clip = dict(path=self.source, track='A1', start=0, duration=.341)
        clips = [dict(clip, muted=True),
                 dict(clip, start=.103, duration=.147, eq=dict(gains=[12, 0, 0, 0, 0, 0, 0])),
                 dict(clip, volume=.75)]
        project = dict(width=96, height=64, fps=25, clips=clips)
        stream = Stream(project, .071, realtime=True)
        self.addCleanup(stream.cancel.set)
        stream.start()
        stream.join(timeout=15)
        self.assertTrue(stream.finished)
        self.assertFalse(stream.error, stream.error)
        self.assertIsNotNone(stream.mixer, stream.static_reason)
        self.addCleanup(stream.mixer.close)
        self.assertEqual(stream.stems, [1, 2])
        stream.solo = 1
        raw = bytearray()
        while data := stream.read_audio(773):  # reads may split a stereo frame
            raw.extend(data)
        audio = np.frombuffer(raw, '<i2').reshape(-1, 2)
        reference = self.render([clips[0], clips[1]], start=.071)
        np.testing.assert_allclose(audio, reference, rtol=0, atol=2)
        # The low shelf must not ring into the rest of the timeline.
        self.assertFalse(audio[round(.179 * RATE):].any())

    def test_same_file_independent_midstream_changes_solo_and_bypass(self):
        boost = dict(trim=3, gains=[0, 0, 6, 0, 0, 0, 0])
        cut = dict(gains=[0, 0, -6, 0, 0, 0, 0])
        dry = dict(boost, enabled=False)
        clips = [dict(path=self.source, track='A1', start=0, duration=1.6, volume=v, eq=eq)
                 for v, eq in ((.25, boost), (.75, cut))]
        stems = []
        blocks = self.render(clips, stems)
        self.assertEqual(stems, [0, 1])
        changes = {20: ([dry, cut], None), 40: ([dry, cut], 0), 60: ([boost, cut], 0),
                   80: ([boost, cut], 1), 100: ([dict(trim=-6), cut], 0),
                   120: ([boost, cut], -1), 140: ([boost, cut], None)}
        audio = self.mix(blocks, [boost, cut], changes)
        # Measure the 500 Hz component after each transition has settled.
        windows = audio[:, 0].reshape(8, RATE // 5)[:, RATE // 10:]
        amplitudes = np.abs(np.fft.rfft(windows)[:, 50]) * 2 / windows.shape[1]
        a, b = .25 * 10**.45, .75 * 10**-.3
        expected = [a+b, .25+b, .25, a, b, .25 * 10**-.3, 0, a+b]
        np.testing.assert_allclose(amplitudes / 1000, expected, atol=.002)


if __name__ == '__main__':
    unittest.main()
