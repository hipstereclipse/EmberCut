"""Render the installed oak fireplace through the real editor and FFmpeg pipeline."""
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from burn_ui import BurnDialog, STAGES
import engine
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

        def frames(start, count):
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                cmd = engine.command(p, tmp, start=start, duration=count/fps, audio=False, preview=False)
                raw = subprocess.check_output([*cmd, '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'],
                                              cwd=tmp, timeout=45)
            return np.frombuffer(raw, dtype=np.uint8).reshape(count, p['height'], p['width'], 3)

        continuous = frames(crossing-4/fps, 10)
        direct = frames(crossing+2/fps, 1)
        np.testing.assert_array_equal(continuous[6], direct[0])


if __name__ == '__main__':
    unittest.main()
