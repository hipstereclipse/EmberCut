"""End-to-end raster overlay tests against the installed FFmpeg."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import engine
except ImportError:
    import engine


def ffmpeg(*args, data=None):
    return subprocess.run(
        ['ffmpeg', '-v', 'error', '-nostdin', *map(str, args)],
        input=data, stdout=subprocess.PIPE, check=True, timeout=30,
    ).stdout


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class OverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix='embercut-overlay-')
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name)
        cls.red = cls.dir / "card [50%] 'special' , ;.png"
        cls.green = cls.dir / 'green.webp'
        cls.marker = cls.dir / 'two colors.png'
        cls.rim = cls.dir / 'invisible border.png'
        cls.alpha = cls.dir / 'half-transparent.webp'
        cls.mov = cls.dir / 'five fps.mov'
        cls.mkv = cls.dir / 'five fps.mkv'
        cls.tone = cls.dir / 'sound.wav'
        cls.blue = cls.dir / 'blue.png'
        red = bytes((255, 0, 0, 255))
        blue = bytes((0, 0, 255, 255))
        green = bytes((0, 255, 0, 255))
        transparent = bytes((255, 0, 255, 0))
        args = ('-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', '40x20', '-r', '5', '-i', '-')
        ffmpeg(*args, '-frames:v', 1, cls.red, data=red * 800)
        ffmpeg(*args, '-frames:v', 1, cls.blue, data=blue * 800)
        ffmpeg(*args, '-frames:v', 1, cls.marker, data=(red * 20 + green * 20) * 20)
        ffmpeg(*args, '-frames:v', 1, cls.rim, data=(transparent * 10 + green * 20 + transparent * 10) * 20)
        ffmpeg(*args, '-lossless', 1, cls.green, data=green * 800)
        ffmpeg(*args, '-lossless', 1, cls.alpha, data=bytes((255, 0, 0, 128)) * 800)
        frames = b''.join(
            (bytes((k*40, 0, 0, 255))*28 + transparent*12)*20 for k in range(1, 6)
        )
        ffmpeg('-f', 'lavfi', '-i', 'sine=frequency=440:duration=1', cls.tone)
        ffmpeg(*args, '-i', cls.tone, '-c:a', 'pcm_s16le', '-pix_fmt', 'argb',
               '-c:v', 'qtrle', cls.mov, data=frames)
        ffmpeg(*args, '-pix_fmt', 'yuva444p', '-c:v', 'ffv1', cls.mkv, data=frames)

    def layer(self, path, **values):
        return dict(dict(track='T1', layer='image', path=str(path), x=.5, y=.5,
                         w=.5, duration=1., start=0.), **values)

    @staticmethod
    def project(*clips, width=160, height=96, fps=12):
        return dict(width=width, height=height, fps=fps, clips=list(clips))

    def raw(self, p, start=0, duration=None, preview=True):
        with tempfile.TemporaryDirectory(dir=self.dir) as d:
            args = engine.command(p, d, start=start, duration=duration, preview=preview, audio=False)
            return subprocess.check_output(
                [*args, '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'], cwd=d, timeout=20)

    @staticmethod
    def pixel(data, x=80, y=48, frame=0, width=160, height=96):
        i = ((frame*height + y)*width + x)*3
        return tuple(data[i:i+3])

    def near(self, value, target, tol=4):
        self.assertEqual(len(value), 3)
        for a, b in zip(value, target):
            self.assertAlmostEqual(a, b, delta=tol, msg=f'{value} versus {target}')

    def test_stacked_titles_images_and_legacy(self):
        # Video tracks always precede T1, whose own project order is stable.
        base = dict(track='V1', path=str(self.blue), start=0., duration=1.)
        title = self.layer(self.red, layer='text', opacity=.5, text='Do not draw this')
        top = self.layer(self.green, w=.25)
        p = self.project(title, top, base)
        original = deepcopy(p)
        f = self.raw(p, duration=.03)
        self.assertEqual(p, original)
        self.near(self.pixel(f), (0, 255, 0))
        self.near(self.pixel(f, 51), (127, 0, 127))
        self.near(self.pixel(f, 30), (0, 0, 255))
        reverse = self.raw(self.project(top, title), duration=.03)
        self.near(self.pixel(reverse), (127, 127, 0))
        top['hidden'] = True
        self.near(self.pixel(self.raw(p, duration=.03)), (127, 0, 127))
        old = dict(track='T1', text='Legacy', duration=1, size=16, position='Center')
        self.assertGreater(max(self.raw(self.project(old), duration=.03)), 180)

    def test_alpha_and_interpolation(self):
        p = self.project(self.layer(self.blue), self.layer(self.alpha, opacity=.5))
        self.near(self.pixel(self.raw(p, duration=.03)), (64, 0, 191))
        for preview in (True, False):
            # Transparent magenta cannot bleed into visible green while scaling.
            layer = self.layer(self.rim, w=.75, rotation=29)
            f = self.raw(self.project(layer), duration=.03, preview=preview)
            self.assertGreater(max(f[1::3]), 246)
            self.assertLess(max(f[0::3]), 8)
            self.assertLess(max(f[2::3]), 8)
            self.near(self.pixel(f, 20, 18), (0, 0, 0))
            self.near(self.pixel(f), (0, 255, 0))

    def test_normalized_geometry_and_clockwise_rotation(self):
        clip = self.layer(self.marker, x=.75, y=.5, w=.25)
        for angle, left, right in (
                (0, (108, 48), (132, 48)), (90, (120, 36), (120, 60)),
                (-90, (120, 60), (120, 36)), (180, (132, 48), (108, 48)),
                (405, (111, 39), (129, 57))):
            with self.subTest(angle=angle):
                clip['rotation'] = angle
                f = self.raw(self.project(clip), duration=.03)
                self.near(self.pixel(f, *left), (255, 0, 0))
                self.near(self.pixel(f, *right), (0, 255, 0))
                self.near(self.pixel(f, 120, 21), (0, 0, 0))
                self.near(self.pixel(f, 93, 48), (0, 0, 0))
        edge = self.raw(self.project(self.layer(self.red, x=0, y=1, w=.25)), duration=.03)
        self.near(self.pixel(edge, 0, 95), (255, 0, 0))
        self.near(self.pixel(edge, 20, 95), (0, 0, 0))
        self.near(self.pixel(edge, 10, 85), (0, 0, 0))

    def test_preview_and_export_preserve_ratio_on_portrait(self):
        p = self.project(self.layer(self.red, x=.3, y=.7, w=.4), width=1000, height=2000)
        for preview in (True, False):
            w, h = engine.dimensions(p, preview)
            f = self.raw(p, duration=.03, preview=preview)
            self.assertEqual(len(f), w*h*3)
            left, top = round(.1*w), round(.7*h-.1*w)
            for x, y in ((left, top), (left+round(.4*w)-1, top+round(.2*w)-1)):
                self.near(self.pixel(f, x, y, width=w, height=h), (255, 0, 0))
            self.near(self.pixel(f, left-1, top, width=w, height=h), (0, 0, 0))
            self.near(self.pixel(f, left, top-1, width=w, height=h), (0, 0, 0))

    def test_timing_fades_and_seeks(self):
        clip = self.layer(self.red, start=.131, duration=1.257, fade=.34, opacity=.8)
        padding = dict(track='T1', duration=1.67, hidden=True)
        p = self.project(clip, padding)
        f = self.raw(p)
        for i in range(21):
            relative = i/12 - clip['start']
            scale = min(1, max(0, min(relative, clip['duration']-relative)/clip['fade']))
            self.near(self.pixel(f, frame=i), (round(204*scale), 0, 0))
        for i in (0, 2, 4, 8, 14, 16, 17):
            self.near(self.pixel(self.raw(p, i/12, 1/12)), self.pixel(f, frame=i))
        # Splitting does not repeat a fade on either side of the cut.
        before = dict(clip, duration=.198, phase_length=clip['duration'])
        after = dict(clip, start=clip['start']+.198, duration=clip['duration']-.198,
                     phase=.198, phase_length=clip['duration'])
        self.assertEqual(f, self.raw(self.project(before, after, padding)))

    def test_animated_offsets_loop_and_split(self):
        for path, speed in ((self.mov, 1.5), (self.mkv, .75)):
            with self.subTest(file=path):
                c = self.layer(path, layer='prop', start=.131, duration=3, offset=8.36,
                               speed=speed, rotation=13, w=.443)
                p = self.project(c)
                f = self.raw(p)
                self.assertEqual(len(f), 38*160*96*3)
                for i in range(38):
                    t = i/12-c['start']
                    n = math.floor((c['offset']+t*speed)*5+1e-7) % 5
                    self.near(self.pixel(f, frame=i), (0 if t<0 else 40*(n+1), 0, 0))
                    self.near(self.pixel(f, 106, 54, i), (0, 0, 0))
                for i in (2, 11, 20, 37):
                    self.near(self.pixel(self.raw(p, i/12, 1/12)), self.pixel(f, frame=i))
                cut = .846
                a = dict(c, duration=cut, phase_length=3.)
                b = dict(c, start=c['start']+cut, duration=3.-cut, phase=cut,
                         phase_length=3., offset=c['offset']+cut*speed)
                self.assertEqual(f, self.raw(self.project(a, b)))

    def test_prop_seek_past_keyframe_preserves_first_wrap(self):
        path = self.dir/'six seconds.mov'
        frames = b''.join(bytes((i + 32, 0, 0, 255)) * 40 * 20 for i in range(144))
        ffmpeg('-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', '40x20', '-r', '24',
               '-i', '-', '-g', '12', '-pix_fmt', 'argb', '-c:v', 'qtrle', path, data=frames)
        # An offset of 78 frames should leave 66 before the first wrap.
        p = self.project(self.layer(path, layer='prop', duration=14, offset=3.25),
                         width=80, height=48, fps=24)
        f = self.raw(p)
        values = f[(24*80+40)*3::80*48*3]
        self.assertEqual(list(values), [32+(i+78)%144 for i in range(336)])
        for i in (65, 66, 67, 232):
            self.assertEqual(self.raw(p, i/24, 1/24), f[i*80*48*3:(i+1)*80*48*3])

    def test_still_export_and_no_prop_sound(self):
        p = self.project(self.layer(self.mov, layer='prop', start=.25, rotation=90,
                                    offset=.2, duration=1.5))
        jpg, movie = self.dir/'frame.jpg', self.dir/'export.mp4'
        engine.still(p, .5, jpg, full=True)
        engine.render(p, movie)
        for path, pos in ((jpg, 0), (movie, .5)):
            f = ffmpeg('-ss', pos, '-i', path, '-frames:v', 1, '-pix_fmt', 'rgb24',
                       '-f', 'rawvideo', '-')
            self.near(self.pixel(f), (120, 0, 0), tol=10)
        sound = ffmpeg('-i', movie, '-vn', '-f', 's16le', '-')
        self.assertGreater(len(sound), 48000)
        self.assertFalse(any(sound))

    def test_invalid_and_protected_sources(self):
        for path in ('relative.png', 'https://example.invalid/image.png', self.tone):
            with self.assertRaises(ValueError):
                self.raw(self.project(self.layer(path)))
        for field in ('rotation', 'x', 'y', 'opacity', 'w'):
            with self.assertRaises(ValueError):
                self.raw(self.project(self.layer(self.red, **{field: 'nan'})))
        missing = self.dir/'missing.png'
        with self.assertRaises(FileNotFoundError):
            self.raw(self.project(self.layer(missing)))
        self.assertFalse(any(self.raw(self.project(self.layer(missing, hidden=True)))))
        self.assertFalse(any(self.raw(self.project(self.layer(self.red, opacity=0)))))
        p = self.project(self.layer(self.red, hidden=True))
        alias, hardlink = self.dir/'symbolic.mov', self.dir/'hard.mov'
        alias.symlink_to(self.red)
        hardlink.hardlink_to(self.red)
        original = self.red.read_bytes()
        for dest in (self.red, alias, hardlink):
            with self.assertRaises(ValueError):
                engine.render(p, dest)
            with self.assertRaises(ValueError):
                engine.still(p, 0, dest)
        self.assertEqual(original, self.red.read_bytes())


if __name__ == '__main__':
    unittest.main()
