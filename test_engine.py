"""Small, local FFmpeg integration tests. Run python3 -m unittest test_engine."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from array import array
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

try:
    from . import engine
except ImportError:
    import engine


def run_ffmpeg(*args):
    return subprocess.check_output(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *map(str, args)], timeout=30)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires FFmpeg")
class MediaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="embercut-tests-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.dir = Path(cls.temp.name)
        cls.photo = cls.dir / "image '[25%] blue.png"
        cls.movie = cls.dir / "movie.mp4"
        cls.tone = cls.dir / "tone.wav"
        run_ffmpeg("-f", "lavfi", "-i", "color=blue:s=160x90:d=0.1", "-frames:v", 1, cls.photo)
        run_ffmpeg("-f", "lavfi", "-i", "sine=f=640:r=48000:d=0.25", cls.tone)
        run_ffmpeg("-f", "lavfi", "-i", "color=red:s=160x90:r=24:d=0.25",
                   "-i", cls.tone, "-c:a", "aac", "-c:v", "libx264", cls.movie)

    @staticmethod
    def project(*clips):
        return dict(width=160, height=90, fps=24, clips=list(clips))

    def raw(self, project, start=0, duration=None):
        with tempfile.TemporaryDirectory(dir=self.dir) as d:
            args = engine.command(project, d, start=start, audio=False, duration=duration)
            return subprocess.check_output(
                [*args, '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'], cwd=d, timeout=10)

    def test_metadata(self):
        self.assertEqual(engine.length({}), 0)
        self.assertEqual(engine.dimensions(dict(width=2160, height=3840)), (720, 1280))
        self.assertEqual(engine.dimensions(dict(width=3840, height=2160), False), (3840, 2160))
        self.assertEqual(engine.length(self.project(dict(start=3, duration=4), dict(duration=1))), 7)
        self.assertEqual(engine.probe(self.photo), dict(video=True, image=True, audio=False,
                                                       duration=0, width=160, height=90))
        self.assertTrue(engine.probe(self.movie)['audio'])
        self.assertFalse(engine.probe(self.tone)['video'])
        self.assertAlmostEqual(engine.probe(self.tone)['duration'], .25)
        with self.assertRaises(FileNotFoundError):
            engine.probe(self.dir / 'missing.mov')

    def test_layer_order_and_fast_seek(self):
        upper = dict(path=self.photo, track="V2", start=.25, duration=.5)
        project = self.project(upper, dict(path=self.movie, duration=1, speed=2, offset=.5))
        frames = self.raw(project)
        self.assertEqual(len(frames), 24 * 160 * 90 * 3)
        for i in (0, 5, 6, 14, 17, 18, 23):
            off = 160 * 90 * 3 * i
            color = frames[off:off + 3]
            self.assertGreater(color[2 if 6 <= i < 18 else 0], 220)
            self.assertEqual(color, self.raw(project, i/24, 1/24)[:3])
        upper['hidden'] = True
        self.assertGreater(self.raw(project, .5, .05)[0], 220)

    def test_non_frame_aligned_cuts(self):
        clips = [dict(path=self.photo, start=i*.1, duration=.1) for i in range(5)]
        frames = self.raw(self.project(*clips))
        self.assertTrue(all(x > 220 for x in frames[2::160*90*3]))

    def test_caption_literal_text(self):
        text = dict(track='T1', text="It's 50% [done] : #;", start=.125, duration=.25,
                    color="#ffddaa", size=9, position="Center")
        p = self.project(text, dict(track='T1', duration=.50, hidden=True))
        self.assertLess(max(self.raw(p, 0, .08)), 10)
        self.assertGreater(max(self.raw(p, .2, .04)), 150)
        text['hidden'] = True
        self.assertLess(max(self.raw(p, .2, .04)), 10)

    def test_effects_and_motion(self):
        for i, effect in enumerate(('Snow', 'Rain', 'Dust', 'Grain', 'Vignette', 'Mono')):
            with self.subTest(effect=effect):
                motion = ('None', 'Push in', 'Pull out', 'Drift')[i % 4]
                clip = dict(path=self.photo, duration=.5, effect=effect, motion=motion, zoom=1.2)
                data = self.raw(self.project(clip))
                self.assertEqual(len(data), 12*160*90*3)
                if effect == 'Mono':
                    self.assertLess(max(data[:3]) - min(data[:3]), 10)
                if effect in ('Snow', 'Rain', 'Dust', 'Grain'):
                    self.assertNotEqual(data[:43200], data[-43200:])
                if effect == 'Vignette':
                    self.assertLess(data[2], data[3*(45*160+80)+2])

    def test_still_and_fade(self):
        p = self.project(dict(path=self.photo, duration=1, fade=.25))
        self.assertLess(self.raw(p, 0, .04)[2], 10)
        self.assertGreater(self.raw(p, .5, .04)[2], 220)
        self.assertLess(self.raw(p, .925, .04)[2], 110)
        image = self.dir / 'still.jpg'
        engine.still(p, .5, image, full=True)
        self.assertTrue(engine.probe(image)['image'])
        self.assertEqual(image.read_bytes()[:2], b'\xff\xd8')

    def test_five_track_mix_and_video_sound(self):
        base = dict(path=self.movie, duration=.9)
        sound = [dict(path=self.tone, track=f"A{n}", duration=.25, start=.25, volume=.2)
                 for n in range(1, 6)]
        p = self.project(base, *sound)
        out = self.dir / 'mix.mp4'
        engine.render(p, out, preview=True)
        data = array('h', run_ffmpeg('-i', out, '-vn', '-ac', 1, '-f', 's16le', '-'))
        def rms(t):
            x = data[int(t*48000):int((t+.1)*48000)]
            return math.sqrt(sum(i*i for i in x)/len(x))
        self.assertGreater(rms(.05), 1600)
        self.assertGreater(rms(.30), rms(.05)*1.4)
        base["muted"] = True
        engine.render(p, out)
        data = array('h', run_ffmpeg('-i', out, '-vn', '-ac', 1, '-f', 's16le', '-'))
        self.assertLess(rms(.05), 3)
        self.assertGreater(rms(.30), 1600)
        self.assertLess(rms(.60), 3)

    def test_same_lane_same_file_gains(self):
        # Each tone plays alone for 250 ms. In between they add in phase.
        p = self.project(*[dict(path=self.tone, track='A3', duration=.5,
                                start=start, volume=level)
                           for start, level in [(0, .2), (.25, .6)]])
        def check_mix(pcm):
            data = array('h', pcm)
            def rms(t):
                x = data[round(t*48000):round((t+.1)*48000)]
                return math.sqrt(sum(i*i for i in x)/len(x))
            quiet = rms(.07)
            self.assertGreater(quiet, 100)
            self.assertAlmostEqual(rms(.32)/quiet, 4, delta=.12)
            self.assertAlmostEqual(rms(.57)/quiet, 3, delta=.12)

        with tempfile.TemporaryDirectory(dir=self.dir) as d:
            args = engine.command(p,d)
            check_mix(subprocess.check_output(
                [*args[:-2], '-f','null','-',*args[-2:],'-ac','1','-f','s16le','pipe:1'],
                cwd=d,timeout=10))
        output = self.dir / 'overlap.mp4'
        engine.render(p,output)
        check_mix(run_ffmpeg('-i',output,'-vn','-ac',1,'-f','s16le','-'))

    def test_repeat_and_decoded_audio_timing(self):
        p = self.project(dict(path=self.movie, duration=.5))
        for duration in (.28, 3.122, 9):
            with self.subTest(duration=duration):
                output = self.dir / "test.mp4"
                events = []
                engine.render(p, output, progress=events.append, repeat_seconds=duration)
                self.assertEqual(events, sorted(events))
                self.assertEqual((events[0], events[-1]), (0., 1.))
                self.assertAlmostEqual(engine.probe(output)['duration'], duration, places=5)
                pcm = run_ffmpeg('-i', output, '-vn', '-f', 's16le', '-')
                self.assertAlmostEqual(len(pcm)/4/48000, duration, delta=1/48000)

    def test_failure_and_cancellation_leave_destination_untouched(self):
        p = self.project(dict(path=self.movie, duration=10))
        path = self.dir / "existing.mp4"
        path.write_bytes(b'existing')
        tries = 0
        def cancelled():
            nonlocal tries
            tries += 1
            return tries > 2
        with self.assertRaises(engine.Cancelled):
            engine.render(p, path, cancelled=cancelled)
        with self.assertRaises(ValueError):
            engine.render(p, self.movie)
        with self.assertRaises(ValueError):
            engine.render(p, path, repeat_seconds=43201)
        with self.assertRaises(FileNotFoundError):
            engine.render(self.project(dict(path=self.dir / 'lost.avi', duration=1)), path)
        self.assertEqual(path.read_bytes(), b'existing')
        self.assertFalse(list(self.dir.glob('.embercut-*')))

    def test_long_repeat_checks_free_space_before_copy(self):
        path = self.dir / "low-space.mp4"
        path.write_bytes(b'original')
        for duration in (.5, .128):  # Separate audio group and combined MP4.
            p = self.project(dict(path=self.movie, duration=duration))
            with patch.object(engine.shutil, "disk_usage") as disk, patch.object(
                    engine, "_run", wraps=engine._run) as run:
                disk.return_value.free = 1_000_000
                with self.assertRaisesRegex(RuntimeError, "disk space.*1.00 MB.*free"):
                    engine.render(p, path, repeat_seconds=43200)
                args = run.call_args_list[0].args[0]
                self.assertEqual(args[args.index("-g") + 1], str(24 * 8))
                self.assertFalse(any("-bsf:v" in call.args[0] for call in run.call_args_list))
            self.assertEqual(path.read_bytes(), b"original")
            self.assertFalse(list(self.dir.glob(".embercut-*")))


if __name__ == "__main__":
    unittest.main()

