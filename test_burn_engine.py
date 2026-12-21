"""Render the installed oak fireplace through the real editor and FFmpeg pipeline."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from burn_ui import BurnDialog, STAGES
import behavior
import engine
import firelight
import props

HOURS = 43200


def winter_burn(span=HOURS, end='embers'):
    """Use exactly the settings a user gets from the native fire editor."""
    project = props.winter_scene()
    for c in project['clips']:
        c['duration'] = HOURS
    hearth = project['clips'][2]
    dialog = BurnDialog(None, hearth)
    dialog.wood_buttons['oak'].click()
    dialog.presets[span].click()
    dialog.end.setCurrentIndex(dialog.end.findData(end))
    dialog.apply.click()
    assert dialog.burn and sum(dialog.burn[k] for k in STAGES) == span
    hearth.update(burn=dialog.burn)
    dialog.deleteLater()
    return project


def fireplace_pixels(project, jpg):
    """Use the fireplace's 960×960 source coordinates to isolate flame and fuel."""
    image = QImage(str(jpg)).convertToFormat(QImage.Format_RGB888)
    assert (image.width(), image.height()) == engine.dimensions(project, preview=False)
    c = project['clips'][2]
    width = image.width() * c['w']
    left = image.width() * c['x'] - width / 2
    top = image.height() * c['y'] - width / 2
    pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
    rgb = pixels[:, :image.width()*3].reshape(image.height(), image.width(), 3)

    def sample(y1, y2):
        a, b = (round(left + width*x/960) for x in (306, 654))
        i, j = (round(top + width*y/960) for y in (y1, y2))
        return rgb[i:j, a:b].astype(np.float32)
    return sample(455, 627), sample(636, 770)


def heat(pixels):
    """Fraction of a region occupied by orange or yellow flame."""
    r, g, b = np.moveaxis(pixels, -1, 0)
    return np.mean((r > 160) & (g > 30) & (r - b > 55))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class BurnEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory(prefix='embercut-fire-schedule-')
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)

    def sample(self, project, time):
        path = self.root / 'full-resolution.jpg'
        engine.still(project, time, path, full=True)
        return fireplace_pixels(project, path)

    def insert(self, **burn):
        schedule = dict(wood='oak', ignite=2, blaze=4, collapse=2, coals=2, cool=1,
                        smoke='wisp', density=.7, end='cold')
        schedule.update(burn)
        clip = dict(track='T1', layer='prop', prop='inset', path=str(props.asset('inset')),
                    start=0., duration=15., w=2., x=.5, y=.25, burn=schedule)
        return dict(width=320, height=320, fps=24, clips=[clip])

    def frames(self, p, time=0, count=1, *, preview=False, playback=False):
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            cmd = engine.command(p, tmp, start=time, duration=count/p['fps'], audio=False,
                                 preview=preview, playback=playback)
            raw = subprocess.check_output([*cmd, '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'],
                                          cwd=tmp, timeout=45)
        w,h = engine.dimensions(p, preview)
        return np.frombuffer(raw, dtype=np.uint8).reshape(count, h, w, 3).astype(float)

    def test_large_fire_playback_keeps_framing_and_full_detail_on_export(self):
        p = self.insert(skip_ignite=True)
        if not firelight.native_hearth(p['clips'][0]):
            self.skipTest('Requires native fire renderer')
        p.update(width=640, height=360)
        p['clips'][0].update(w=2.6, y=.07, skew=.04, rotation=-4)
        full = self.frames(p)
        np.testing.assert_array_equal(full, self.frames(p, playback=True))
        still = self.frames(p, preview=True)
        fast = self.frames(p, preview=True, playback=True)
        self.assertGreater(heat(fast[0]), .04)
        self.assertLess(np.abs(fast-still).mean(), 8)

    def test_already_lit_first_frame_and_cold_finish(self):
        if not firelight.native_hearth(self.insert()['clips'][0]):
            self.skipTest('Requires native fire renderer')
        for simulated in (False, True):
            with self.subTest(simulated=simulated):
                p = self.insert()
                c = p['clips'][0]
                c['firelight'] = dict(enabled=simulated, density=.7)
                opening = self.frames(p)[0]
                c['burn']['skip_ignite'] = True
                hot = self.frames(p, 0, 6)
                self.assertLess(heat(opening[50:170]), .001)
                self.assertGreater(heat(hot[0, 50:170]), .05)
                self.assertGreater(np.abs(hot[0, 200:275]-hot[-1, 200:275]).mean(), 1.)
                self.assertLess(heat(self.frames(p, 13)[0]), .001)
                np.testing.assert_array_equal(hot[4], self.frames(p, 4/24)[0])

    def test_original_plates_can_also_skip_ignition(self):
        with patch.object(firelight, '_supported', return_value=False):
            p = self.insert(skip_ignite=True)
            self.assertGreater(heat(self.frames(p)[0, 50:170]), .01)
            self.assertLess(heat(self.frames(p, 12)[0]), .001)

    def test_smolder_flames_and_live_coals_share_the_chosen_color(self):
        p = self.insert(smolder=1.25, smoke='none')
        c = p['clips'][0]
        if not firelight.native_hearth(c):
            self.skipTest('Requires native fire renderer')
        # Neither lingering smoke nor stray sparks obscure the upper sheets.
        c['firelight'] = dict(enabled=True, density=0, sparks=0, light=0)
        burn = c['burn']
        smolder = self.frames(p, 1.2)[0]
        natural = self.frames(p, 3)[0]
        coals = self.frames(p, 9.75)[0]
        for color, channel in [('blue', 2), ('green', 1), ('violet', 2), ('crimson', 0)]:
            with self.subTest(color=color):
                burn['flame_color'] = color
                early = self.frames(p, 1.2)[0]
                self.assertLess(early[50:165].max(), 12)
                image = self.frames(p, 3)[0]
                for region in (image[55:127], image[127:185]):
                    avg = region.mean(axis=(0,1))
                    self.assertGreater(avg[channel], avg[0 if channel == 1 else 1]*1.12)
                    if color == 'violet':
                        self.assertGreater(avg[0], avg[1])
                # Sample the same incandescent spots before ignition and
                # after collapse. A different flame or halo alone won't pass.
                late = self.frames(p, 9.75)[0]
                for reference, tinted in ((smolder, early), (coals, late)):
                    hot = reference[..., 0] - reference[..., 2] > 90
                    rgb = tinted[hot].mean(axis=0)
                    if color == 'crimson':
                        # Both are red-dominant. Amber also has a stronger yellow component.
                        amber = reference[hot].mean(axis=0)
                        self.assertGreater(rgb[0], rgb[1])
                        self.assertLess(rgb[1]-rgb[2], .8*(amber[1]-amber[2]))
                    else:
                        self.assertGreater(rgb[channel], rgb[0])
        burn['color_strength'] = 0
        np.testing.assert_array_equal(self.frames(p, 3)[0], natural)
        np.testing.assert_array_equal(self.frames(p, 9.75)[0], coals)
        burn.update(color_strength=1, flame_color='aurora')
        frames = self.frames(p, 2.5, 5)
        np.testing.assert_array_equal(frames[4], self.frames(p, 2.5+4/24)[0])

    def test_smoke_presets_move_during_ignition_and_can_be_switched_off(self):
        p = self.insert(smoke='billow', density=1)
        if not firelight.native_hearth(p['clips'][0]):
            self.skipTest('Requires native fire renderer')
        for name in behavior.SMOKE:
            with self.subTest(smoke=name):
                p['clips'][0]['burn']['smoke'] = name
                original = deepcopy(p)
                # Sample the air above the logs, inside the lit jambs.
                smoke = self.frames(p, 0, 3)[:, 20:170, 80:240]
                self.assertEqual(original, p)
                if name == 'none':
                    self.assertFalse(smoke[0].any())
                else:
                    self.assertGreater(smoke.mean(), .5)
                    self.assertGreater(np.abs(smoke[2]-smoke[0]).max(), 5)

    def test_steady_wood_and_mixed_programs(self):
        p = self.insert()
        c = p['clips'][0]
        del c['burn']
        c.update(duration=30, skew=-.06, rotation=3,
                 program=[dict(state=wood) for wood in ('oak', 'empty', 'birch', 'pine', 'embers')])
        if not firelight.native_hearth(c):
            self.skipTest('Requires native fire renderer')
        oak, empty, birch, pine, bed = [self.frames(p,t)[0] for t in (0, 6, 12, 18, 24)]
        self.assertFalse(empty.any())
        self.assertGreater(heat(bed[205:290]), .01)
        for a,b in ((oak,birch), (birch,pine), (pine,oak)):
            self.assertGreater(heat(a[40:180]), .03)
            self.assertGreater(np.abs(a[205:260]-b[205:260]).mean(), 10.)
        for wood in firelight.fuels(c):
            with self.assertRaises(ValueError):
                engine._destination(p, behavior.texture_path(wood))

    def test_distinct_textures_share_log_motion_in_a_mixed_program(self):
        p = self.insert()
        c = p['clips'][0]
        if not firelight.native_hearth(c):
            self.skipTest('Requires native fire renderer')
        del c['burn']
        for wood, shape in behavior.PHOTO_WOODS.items():
            with self.subTest(wood=wood):
                c['program'] = [dict(state=wood), dict(state=shape)]
                self.assertEqual(firelight.fuels(c), {wood, shape})
                with self.assertRaises(ValueError):
                    engine._destination(p, behavior.texture_path(wood))
                # Compare at the same clock so a flickering flame cannot
                # disguise two cues accidentally reusing one fuel texture.
                photo = self.frames(p)[0]
                c['program'].reverse()
                original = self.frames(p)[0]
                self.assertGreater(heat(photo[40:180]), .03)
                self.assertGreater(np.abs(photo[205:260]-original[205:260]).mean(), 3.)

    def test_mantel_poster_and_scheduled_fire(self):
        for prop, wood in behavior.MANTELS.items():
            with self.subTest(prop=prop):
                p = self.insert(wood=wood)
                c = p['clips'][0]
                if not firelight.native_hearth(c):
                    self.skipTest('Requires native fire renderer')
                self.assertGreater(heat(self.frames(p, 3)[0, 50:170]), .03)
                self.assertGreater(heat(self.frames(p, 9)[0, 205:290]), .001)
                self.assertLess(heat(self.frames(p, 13)[0]), .001)
                clip = dict(prop=prop, layer='prop', wood='default')
                poster = firelight.poster(clip, 3)
                self.assertEqual((poster.width(), poster.height()), (960, 960))
                self.assertEqual(poster, firelight.poster(dict(clip, wood=wood), 3))

    def test_twelve_hour_direct_jumps_through_all_phases(self):
        p = winter_burn()
        saved = deepcopy(p)
        fire = p['clips'][2]['burn']
        start = fire['ignite']
        collapse = start + fire['blaze']
        coals = collapse + fire['collapse']
        hot, _ = self.sample(p, start + fire['blaze'] * .65)
        early, _ = self.sample(p, 0)
        late, late_bed = self.sample(p, HOURS - 1 / p['fps'])
        falling, _ = self.sample(p, collapse + fire['collapse'] * .85)
        reduced, _ = self.sample(p, coals + fire['coals'] * .5)
        self.assertGreater(heat(hot), .01)
        self.assertGreater(heat(hot), heat(early) + .01)
        self.assertGreater(heat(hot), heat(falling))
        self.assertLess(heat(reduced), heat(hot)/3)
        self.assertLess(heat(late), heat(hot)/3)
        self.assertGreater(heat(late_bed), .001)
        self.assertEqual(p, saved)

    def test_finished_burn_stays_cold_or_glowing_without_reignition(self):
        cold = winter_burn(3600, 'cold')
        warm = winter_burn(3600, 'embers')
        # Both times would fall within the blaze if the one-hour burn repeated.
        for timestamp in (4500, 11*3600 + 900):
            with self.subTest(seconds=timestamp):
                flames, dark = self.sample(cold, timestamp)
                low, glow = self.sample(warm, timestamp)
                self.assertLess(heat(flames), .001)
                self.assertLess(heat(low), .005)
                self.assertLess(heat(dark), .001)
                self.assertGreater(heat(glow), heat(dark) + .001)
                self.assertGreater(glow[..., 0].mean(), dark[..., 0].mean() + 3)

    def test_seek_halfway_through_clip_fades(self):
        fading = winter_burn()
        static = deepcopy(fading)
        fading['clips'][2]['fade'] = 4
        static['clips'][2]['opacity'] = .5
        # A seek halfway through either outer envelope should match half alpha
        # on the same log pose. All other layers remain at the same instant.
        for t in (2, HOURS - 2):
            with self.subTest(seconds=t):
                fade = self.sample(fading, t)
                half = self.sample(static, t)
                for actual, reference in zip(fade, half):
                    self.assertLess(np.abs(actual - reference).mean(), 2)

    def test_seek_across_collapse_boundary_matches_continuous_video(self):
        p = winter_burn()
        p.update(width=384, height=216)
        fire = p['clips'][2]['burn']
        # The room movie wraps at the same instant. Check both it and the
        # fireplace, including the moving parts and independent alpha ramps.
        crossing = fire['ignite'] + fire['blaze']
        fps = p['fps']

        continuous = self.frames(p, crossing-4/fps, 10)
        direct = self.frames(p, crossing+2/fps, 1)
        np.testing.assert_array_equal(continuous[6], direct[0])


if __name__ == '__main__':
    unittest.main()
