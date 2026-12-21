"""Exercise the native log fractures with real FFmpeg frames."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import behavior
import engine
import firelight
import props


def insert(wood, collapse, simulated=False):
    burn = dict(wood=wood, ignite=1, blaze=1, collapse=collapse, coals=1, cool=1)
    clip = dict(track='T1', layer='prop', prop='inset', path=str(props.asset('inset')),
                start=0., duration=collapse+4, w=2., x=.5, y=.25, burn=burn,
                firelight=dict(enabled=simulated, density=0, sparks=0))
    return dict(width=320, height=320, fps=24, clips=[clip])


def frames(project, time, count=1):
    with tempfile.TemporaryDirectory() as folder:
        cmd = engine.command(project, folder, start=time, duration=count/project['fps'],
                             audio=False, preview=False)
        raw = subprocess.check_output([*cmd, '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'],
                                      cwd=folder, timeout=45)
    return np.frombuffer(raw, dtype=np.uint8).reshape(count, project['height'], project['width'], 3)


class LogMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('ffprobe') or not firelight.native_hearth(insert('oak', 1)['clips'][0]):
            raise unittest.SkipTest('Requires the native fireplace renderer and FFmpeg')

    def test_shared_impact_clock_in_an_overnight_burn(self):
        # Delay one sound cue while keeping the flame, exposure, erosion
        # and particle clocks identical. Even over a two-hour collapse the
        # fall should happen within a fraction of a second of the impact.
        for wood in ('oak', 'birch', 'pine'):
            with self.subTest(wood=wood):
                project = insert(wood, 7200, simulated=wood != 'oak')
                events = behavior.break_events(project['clips'][0]['burn'])
                impact, piece, _ = max(events, key=lambda event: event[2])
                delayed = [(t + 1 if i == piece else t, i, f) for t, i, f in events]

                def difference(time):
                    normal = frames(project, time)
                    with patch.object(behavior, 'break_events', return_value=delayed):
                        moved = frames(project, time)
                    # Just the rows occupied by the stack and its coal bed.
                    return np.abs(normal[0, 185:295].astype(float) - moved[0, 185:295]).mean()

                self.assertLess(difference(impact - .25), .05)
                self.assertGreater(difference(impact + .125), 1.)

    def test_seeking_into_flying_chips_on_a_retimed_clip(self):
        project = insert('oak', 2)
        clip = project['clips'][0]
        clip.update(start=.2, offset=.12, speed=1.5)
        events = behavior.break_events(clip['burn'])
        impact = max(events, key=lambda event: event[2])[0]
        time = clip['start'] + (impact - clip['offset']) / clip['speed']
        sequence = frames(project, time - 3/24, 7)
        np.testing.assert_array_equal(sequence[-1], frames(project, time + 3/24)[0])


if __name__ == '__main__':
    unittest.main()
