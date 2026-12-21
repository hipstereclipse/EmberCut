"""Exercise the real compositor, including the alternate film and room paths."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage

import behavior
import engine
import fire_fit
import firelight
import occlusion
import props


LEFT = [[-.3, -.15], [0., -.15], [0., .36], [-.3, .36]]


class FireMatte(unittest.TestCase):
    def test_feathered_cutoff_outside_frame_is_transparent(self):
        for x, y in ((1., .5), (.5, 1.)):
            clip = dict(x=x, y=y, w=.5,
                        fire_fit=dict(cutoff=[[.1, .1], [.3, .1], [.3, .3]], feather=24))
            matte = occlusion.mask(fire_fit.region(clip, 16/9), 320, 180)
            self.assertFalse(any(bytes(matte.constBits())))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class FireFitRender(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = directory / 'room.png'
        image = QImage(320, 180, QImage.Format_RGB32)
        image.fill(0xff736888)
        self.assertTrue(image.save(str(path)))
        self.room = dict(track='V1', start=0, duration=2, path=str(path))
        self.fire = dict(track='T1', layer='prop', prop='inset', path=str(props.asset('inset')),
                         start=0, duration=2, x=.5, y=.36, w=.5, wood='tavern')

    def render(self, *clips, preview=False, count=1, start=0, size=(320, 180)):
        width, height = size
        project = dict(width=width, height=height, fps=12, clips=list(clips))
        saved = deepcopy(project)
        with tempfile.TemporaryDirectory() as folder:
            command = engine.command(project, folder, start=start, duration=count/12, audio=False,
                                     preview=preview)
            pixels = subprocess.check_output(
                [*command, '-pix_fmt', 'rgba', '-f', 'rawvideo', 'pipe:1'], cwd=folder, timeout=30)
        self.assertEqual(project, saved)
        array = np.frombuffer(pixels, np.uint8).reshape(count, height, width, 4)
        self.assertTrue((array[..., 3] == 255).all())
        return array[..., :3].astype(np.int16)

    def test_filmed_fire_and_fallback_cutoff_do_not_move_the_mantel(self):
        hearth = dict(self.fire, prop='stone', path=str(props.asset('stone')))
        empty = self.render(self.room, dict(hearth, wood='empty'))
        with patch.object(firelight, '_supported', return_value=False):
            for wood in ('tavern', 'pine'):
                with self.subTest(wood=wood):
                    edited = dict(hearth, wood=wood, fire_fit=dict(dx=.05, cutoff=LEFT))
                    # The surround is fixed. Only the photographed grate or
                    # bundled wood loop moves eight pixels to the right.
                    reference = self.render(self.room, dict(hearth, wood='empty'),
                                            dict(self.fire, wood=wood, x=.525))
                    cut = self.render(self.room, edited)
                    np.testing.assert_array_equal(cut[:, 60:112, 124:160], reference[:, 60:112, 124:160])
                    np.testing.assert_array_equal(cut[:, :, 160:], empty[:, :, 160:])
                    self.assertGreater(np.abs(cut-empty).max(), 75)
                    self.assertIn(behavior.surround('stone'), engine.source_paths(dict(clips=[edited])))

    @unittest.skipUnless(firelight._supported(), 'Requires native Firelight')
    def test_burn_offset_and_scale_follow_the_baseline_and_seek(self):
        burn = dict(wood='oak', ignite=.3, blaze=.8, collapse=.4, coals=.3, cool=.2)
        fire = dict(self.fire, burn=burn, firelight=dict(enabled=True, sparks=.8, density=.7))
        # Scaling by 25% lifts the pivot .075 plate widths. Compensate
        # vertically so the manually positioned reference matches exactly.
        offset = dict(dx=.125, dy=.075, scale=1.25)
        fitted = dict(fire, fire_fit=offset)
        reference = self.render(self.room, dict(fire, w=.625, x=.5625), start=.5)
        np.testing.assert_array_equal(self.render(self.room, fitted, start=.5), reference)
        clean = self.render(self.room)
        bounded = dict(fitted, fire_fit=dict(offset, cutoff=LEFT))
        frames = self.render(self.room, bounded, start=.5, count=3)
        np.testing.assert_array_equal(frames[:1, 60:108, 130:160], reference[:, 60:108, 130:160])
        np.testing.assert_array_equal(frames[:, :, 160:], np.repeat(clean[:, :, 160:], 3, axis=0))
        self.assertGreater(np.abs(frames[0]-frames[2]).max(), 20)
        single = self.render(self.room, bounded, start=8/12, preview=True)
        # Preview uses bilinear sampling where the export uses Lanczos.
        np.testing.assert_allclose(frames[2], single[0], atol=3)

    @unittest.skipUnless(firelight._supported(), 'Requires native Firelight')
    def test_room_shot_cutoff_precedes_letterboxing(self):
        fit = dict(dx=.05)
        obj = dict(name='Fireplace', kind='fireplace', power=1., fire=dict(wood='oak', fire_fit=fit))
        pose = dict(object=0, x=.5, y=.36, w=.5, skew=0., rotation=0.)
        shot = dict(self.room, room3d=dict(objects=[obj], fire_loop=True), room_fires=[pose])
        size = (400, 400)
        whole = self.render(shot, size=size)
        fit.update(cutoff=LEFT)
        cut = self.render(shot, size=size)
        self.assertGreater(np.abs(whole[:, 152:240, 215:248]-cut[:, 152:240, 215:248]).max(), 75)
        np.testing.assert_allclose(whole[:, 152:224, 172:190], cut[:, 152:224, 172:190], atol=3)
        np.testing.assert_array_equal(cut[:, :, 255:320], cut[:, :, 320:385])
        self.assertFalse(cut[:, :80].any())


if __name__ == '__main__':
    unittest.main()
