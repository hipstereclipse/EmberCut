"""Scene extension is a single non-destructive edit across the timeline."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import behavior
import engine
import firelight
import flight
import props
import scenery
from scene_timing import extend_scene, map_time, max_duration
import transitions
import util


class SceneTimingTests(unittest.TestCase):
    def test_middle_room_owns_its_layers_and_ripples_following_edit(self):
        room = dict(scenery.BY_KEY['keep'].clip(), start=8, duration=4, scene_id='room',
                    fade=.125, transition=dict(kind='dissolve', duration=1))
        clips = [
            dict(track='V1', start=0, duration=8), room,
            scenery.decoration(room, 'yule'),
            dict(track='T1', layer='prop', prop='inset', scene_id='room', start=8, duration=4),
            dict(track='A1', bed=True, start=8, duration=4, volume=.6),
            dict(track='A2', start=8, duration=4, fade=.25),
            dict(track='V2', start=8, duration=4, opacity=.3),
            dict(track='V2', start=10, duration=2),
            dict(track='T1', layer='prop', scene_id='elsewhere', start=8, duration=4),
            dict(track='T1', layer='text', text='Welcome', start=8, duration=1),
            dict(track='T1', text='Goodnight', start=11, duration=1),
            dict(track='A5', start=9, duration=.5),
            dict(track='V1', start=12, duration=10, offset=.5, scene_id='last'),
            dict(track='T1', layer='image', scene_id='last', start=12, duration=10),
            dict(track='A1', bed=True, start=12, duration=10),
            dict(track='A3', start=0, duration=22, playlist=[dict(volume=.5)], cuts=[5.5]),
        ]
        p = dict(clips=clips, markers=[1, 8, 8.5, 10, 11.5, 12, 13],
                 wind=dict(keys=[[0, .1], [10, -.8], [15, 0]]))
        original = deepcopy(p)
        result = extend_scene(p, 1, 3600)
        rows = result['clips']
        self.assertEqual(p, original)
        self.assertEqual(len(rows), len(clips))
        self.assertEqual(engine.length(result), 3618)
        self.assertEqual(rows[0], clips[0])
        for i in range(1, 7):
            self.assertEqual(rows[i], dict(clips[i], duration=3600))
        self.assertEqual(rows[7:10], clips[7:10])
        self.assertEqual(rows[10], dict(clips[10], start=3607))
        self.assertEqual(rows[11], clips[11])
        for i in range(12, 15):
            self.assertEqual(rows[i], dict(clips[i], start=3608))
        self.assertEqual(rows[-1], dict(clips[-1], duration=3618))
        self.assertEqual(result['markers'], [1, 8, 8.5, 1808, 3607.5, 3608, 3609])
        self.assertEqual(result['wind']['keys'], [[0, .1], [1808, -.8], [3611, 0]])
        join = transitions.joins(result)[1]
        self.assertEqual((join.right, join.cut, join.settings['duration']), (12, 3608, 1))
        self.assertEqual([map_time(p, 1, 3600, t) for t in (4, 10, 12, 16)],
                         [4, 1808, 3608, 3612])
        rows[-1]['playlist'][0]['volume'] = 1
        self.assertEqual(p, original)

    def test_overnight_burn_wind_and_snuff_follow_each_other(self):
        p = firelight.example()
        p['clips'][2]['burn'] = dict(wood='oak', ignite=1, blaze=5, collapse=2, coals=3,
                                     cool=1, end='cold', sound=True)
        result = extend_scene(p, 0, 43200)
        room, bed, fire, candle, cat = result['clips']
        self.assertEqual([c['duration'] for c in result['clips']], [43200] * 5)
        self.assertEqual(bed['fade'], .42)
        self.assertEqual(behavior.burn_times(fire['burn']), [0, 3600, 21600, 28800, 39600, 43200])
        self.assertEqual(behavior.burn_stage(fire, 43199), 4)
        self.assertEqual(candle['firelight']['snuff'], 25200)
        self.assertIn([25200, .84], result['wind']['keys'])
        self.assertIn(25200, result['markers'])
        self.assertEqual(result['wind']['period'], p['wind']['period'])
        self.assertEqual(behavior.action_at(cat, 36007)['state'], 'ear-flick')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'overnight.ember'
            util.savejson(path, result)
            self.assertEqual(util.loadproject(path), result)

    def test_offsets_and_source_speeds(self):
        p = props.winter_scene(start=10, duration=12)
        p['clips'][0].update(phase=8, phase_length=20, offset=8, motion='Drift')
        p['clips'][2].update(speed=.5, offset=2, burn=dict(wood='oak', ignite=2, blaze=3,
                                                        collapse=1, coals=1, cool=1))
        p['clips'][3].update(speed=1.5, offset=2, firelight=dict(enabled=True, snuff=8))
        room, _, fire, candle, _ = extend_scene(p, 0, 1200)['clips']
        self.assertEqual((room['phase'], room['phase_length'], room['offset']), (8, 1208, 8))
        self.assertEqual(behavior.burn_times(fire['burn']), [0, 2, 302, 402, 502, 602])
        self.assertEqual(candle['firelight']['snuff'], 602)

    def test_real_time_flights_and_sound_cues(self):
        p = flight.example()
        p['clips'].extend([
            dict(track='T1', layer='prop', prop='ufo', start=0, duration=16),
            dict(track='T1', layer='prop', prop='meteor', start=0, duration=16,
                 flight=dict(mode='whole')),
        ])
        result = extend_scene(p, 0, 7200)
        rows = result['clips']
        for i in (2, 4, 5, 6, 8):
            self.assertEqual(rows[i], p['clips'][i])
        self.assertEqual(result['markers'], p['markers'])
        self.assertEqual(flight.visits(rows[7]), [(0, 7200)])
        old = flight.visits(p['clips'][3])
        visits = flight.visits(rows[3])
        self.assertEqual(visits[:len(old)], old)
        self.assertGreater(visits[-1][0], 7180)

    def test_extension_scales_only_the_unplayed_part_of_smolder(self):
        p = props.winter_scene(duration=12)
        clip = p['clips'][2]
        clip.update(offset=1, burn=dict(wood='oak', ignite=5, smolder=3, blaze=3,
                                       collapse=2, coals=2, cool=1))
        result = extend_scene(p, 0, 24)['clips'][2]['burn']
        self.assertEqual(result['smolder'], 5)
        self.assertEqual(result['ignite'], 9)
        self.assertEqual(behavior.burn_times(result)[-1], 25)
        clip['offset'] = 4
        self.assertEqual(extend_scene(p, 0, 24)['clips'][2]['burn']['smolder'], 3)

    def test_v2_cutaway_keeps_continuous_backing_and_preserves_titles(self):
        clips = [dict(track='V1', start=0, duration=60, scene_id='back'),
                 dict(track='V2', start=8, duration=2),
                 dict(track='V2', start=25, duration=4),
                 dict(track='T1', layer='text', start=5, duration=12),
                 dict(track='T1', layer='image', start=0, duration=60, scene_id='back')]
        result = extend_scene(dict(clips=clips), 1, 3600)['clips']
        self.assertEqual(result, [dict(clips[0], duration=3658), dict(clips[1], duration=3600),
                                  dict(clips[2], start=3623), clips[3], dict(clips[4], duration=3658)])

    def test_limits_reserve_later_edits(self):
        p = props.winter_scene(start=10, duration=12)
        p['clips'].append(dict(track='A1', start=30, duration=8))
        self.assertEqual(max_duration(p, 0), 43200 - 26)
        self.assertEqual(engine.length(extend_scene(p, 0, max_duration(p, 0))), 43200)
        for i, seconds in [(-1, 3600), (1, 3600), (6, 3600), (0, 43200), (0, 0),
                           (0, 12), (0, None), (0, float('nan')), (0, float('inf'))]:
            with self.subTest(i=i, seconds=seconds), self.assertRaises(ValueError):
                extend_scene(p, i, seconds)


if __name__ == '__main__':
    unittest.main()
