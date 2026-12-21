"""Check the glowing coal bed with real frames from the native fire pass."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import shutil
import unittest
from unittest.mock import patch

import numpy as np

import behavior
import firelight
from test_log_motion import frames, insert


def hearth():
    project = insert('hickory', 1, simulated=True)
    clip = project['clips'][0]
    clip['duration'] = 43200
    clip['burn'].update(coals=300, end='embers')
    # Isolate the bed and its reflected light from sparks, smoke and room light.
    clip['firelight'].update(light=0)
    project['wind'] = dict(gust=0)
    return project


def patches(frame):
    # The 320px insert puts the bed above row 289. Average the warm channels
    # over 12px squares so a few bright pixels cannot stand in for a live coal.
    bed = frame[230:278, 40:280, :2]
    return bed.reshape(4, 12, 20, 12, 2).mean(axis=(1, 3, 4))


class EmberGlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('ffprobe') or not firelight.native_hearth(hearth()['clips'][0]):
            raise unittest.SkipTest('Requires the native fireplace renderer and FFmpeg')

    def assert_local_glow(self, project, time):
        first, last = frames(project, time, 13)[[0, -1]]
        change = patches(last) - patches(first)
        self.assertGreater(np.count_nonzero(change > 3), 2)
        self.assertGreater(np.count_nonzero(change < -3), 2)
        # Even within a single column, front and back can change in opposite
        # directions. A whole-bed fade or a sideways sweep would miss this.
        self.assertTrue(((change.max(axis=0) > 3) & (change.min(axis=0) < -3)).any())
        ledge = np.s_[290:300, 40:280, 0]
        self.assertGreater(np.abs(last[ledge].astype(float) - first[ledge]).mean(), .1)

    def test_standalone_embers_without_scene_simulation(self):
        project = hearth()
        clip = project['clips'][0]
        del clip['burn']
        clip.update(wood='embers', firelight={})
        self.assert_local_glow(project, 3.)

    def test_standalone_ember_color_mix_reaches_the_ledge(self):
        project = hearth()
        clip = project['clips'][0]
        del clip['burn']
        clip.update(wood='embers', firelight={}, flame_color='blue')

        images = []
        for mix in (0, .5, 1):
            clip['color_strength'] = mix
            images.append(frames(project, 3.)[0])
        # Check the bed and reflected light separately as the mix increases.
        for rows in (slice(240, 278), slice(290, 300)):
            amber, blend, blue = (image[rows, 40:280].mean(axis=(0, 1)) for image in images)
            self.assertGreater(amber[0], amber[2])
            self.assertLess(amber[2], blend[2])
            self.assertLess(blend[2], blue[2])
            self.assertGreater(blue[2], blue[0])

    def test_coals_continue_after_warm_finish_but_cold_ash_stays_still(self):
        project = hearth()
        self.assert_local_glow(project, 12.)
        self.assert_local_glow(project, 37100.)  # Hours beyond the five-minute burn.
        project['clips'][0]['burn']['end'] = 'cold'
        cold = frames(project, 37100.)[0]
        self.assertGreater(patches(cold).mean(), 5)  # Visible ash, no hot spots.
        self.assertLess(cold.max(), 150)
        np.testing.assert_array_equal(cold, frames(project, 41200.)[0])
        project['clips'][0]['burn']['flame_color'] = 'blue'
        np.testing.assert_array_equal(cold, frames(project, 37100.)[0])

    def test_draft_changes_which_coals_are_hot(self):
        project = hearth()

        def bed(wind):
            project['wind']['strength'] = wind
            return patches(frames(project, 81.)[0])[1:]

        calm, left, right = bed(0), bed(-1), bed(1)
        self.assertGreater(min(left.mean(), right.mean()), calm.mean() + 1)
        self.assertGreater((left - right).max(), 5)
        self.assertGreater((right - left).max(), 5)

    def test_glow_control_changes_coals_without_resizing_flames(self):
        project = hearth()
        clip = project['clips'][0]
        def sample(t, gain):
            clip['firelight']['ember_glow'] = gain
            return frames(project, t)[0]

        dim, normal, bright = [patches(sample(12, gain)).mean() for gain in (0, 1, 2)]
        self.assertGreater(normal, dim+3)
        self.assertGreater(bright, normal+3)
        np.testing.assert_array_equal(sample(1.1, 0)[:155], sample(1.1, 2)[:155])
        clip['burn']['end'] = 'cold'
        np.testing.assert_array_equal(sample(400, 0), sample(400, 2))

    def test_impact_briefly_exposes_hot_coals(self):
        project = hearth()
        # Once collapse is complete the logs are gone in both renders.
        # Remove only the impact cues and compare at identical source times.
        with patch.object(behavior, 'break_events', return_value=[]):
            quiet = patches(frames(project, 3.05)[0])
            settled = frames(project, 4.5)
        self.assertGreater(patches(frames(project, 3.05)[0]).mean(), quiet.mean() + 2)
        np.testing.assert_array_equal(settled, frames(project, 4.5))

    def test_direct_seek_matches_retimed_overnight_aurora_coals(self):
        project = hearth()
        clip = project['clips'][0]
        clip['burn'].update(coals=36000, flame_color='aurora')
        clip.update(start=7.5, speed=1.5, offset=150.25, duration=25000)
        start = 14550.75
        sequence = frames(project, start, 7)
        self.assertGreater(np.abs(patches(sequence[0]) - patches(sequence[-1])).mean(), .2)
        seek = start + 6/project['fps']
        np.testing.assert_array_equal(sequence[-1], frames(project, seek)[0])
        source_time = behavior.time_in(clip, seek)
        clip.update(start=0, speed=1, offset=0, duration=43200)
        np.testing.assert_array_equal(sequence[-1], frames(project, source_time)[0])
        # Aurora moves from violet to turquoise over this part of the burn.
        earlier = frames(project, source_time-2.5)[0]
        self.assertGreater(earlier[..., 0].mean(), earlier[..., 1].mean())
        self.assertGreater(sequence[-1, ..., 1].mean(), sequence[-1, ..., 0].mean())


if __name__ == '__main__':
    unittest.main()
