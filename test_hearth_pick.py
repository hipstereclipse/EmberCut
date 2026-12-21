"""The fireplace shelf and its fuel have separate edit destinations."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import unittest
from unittest.mock import patch

import behavior
import props
import util
from hearth_pick import hearth_target
from object_pick import pick_layer


class HearthPickTests(unittest.TestCase):
    def test_classic_shelf_fire_logs_and_surround(self):
        for cabin in (False, True):
            p = props.winter_scene(cabin=cabin)
            for x, y, mode in ((.245,.25,'mantel'), (.095,.50,'mantel'),
                               (.245,.51,'fire'), (.245,.65,'logs')):
                index = pick_layer(p, .5, x, y)
                self.assertEqual(index, 2)
                self.assertEqual(hearth_target(p, .5, x, y, index), (2, mode))
            self.assertEqual(hearth_target(p, .5, .73, .30), (-1, ''))

    def test_moved_rotated_and_empty(self):
        p = props.winter_scene()
        for key in behavior.HEARTHS:
            with self.subTest(prop=key):
                fire = p['clips'][2]
                fire.update(prop=key, x=.65, y=.48, w=.32, rotation=90, wood='empty')
                self.assertEqual(hearth_target(p, .5, .58, .48), (2, 'logs'))
                self.assertEqual(hearth_target(p, .5, .63, .48), (2, 'fire'))
                if key != 'inset':
                    self.assertEqual(hearth_target(p, .5, .75, .48, 2), (2, 'mantel'))
                self.assertEqual(hearth_target(p, .5, .245, .65), (-1, ''))

    def test_visibility_and_opaque_overlay(self):
        p = props.winter_scene()
        self.assertEqual(hearth_target(p, .5, .245, .65, 4), (-1, ''))
        self.assertEqual(hearth_target(p, 480, .245, .65), (-1, ''))
        for settings in ({'opacity':0}, {'hidden':True}, {'start':1}):
            clone = deepcopy(p)
            clone['clips'][2].update(settings)
            self.assertEqual(hearth_target(clone, .5, .245, .65), (-1, ''))
        p['mix']['T1'] = dict(off=True)
        self.assertEqual(hearth_target(p, .5, .245, .65), (-1, ''))

    @unittest.skipUnless((util.ROOT/'scenery.py').exists(), 'Classic edition')
    def test_linked_targets_for_every_room_and_mirror(self):
        import scenery
        with patch('engine.probe', side_effect=AssertionError('probe during hover')):
            for key, (cx, cy, width, angle) in scenery.MANTELS.items():
                for mirror in (False, True):
                    with self.subTest(scene=key, mirror=mirror):
                        clip = dict(scenery.BY_KEY[key].clip(), mirror=mirror)
                        p = scenery.fireplace_project(clip, wood='empty', decor='yule')
                        base, _, fire, decoration = p['clips']
                        x, y = (1-cx/640 if mirror else cx/640), cy/360
                        self.assertEqual(hearth_target(p, .5, x, y), (2, 'mantel'))
                        self.assertEqual(hearth_target(p, .5, decoration['x'], decoration['y'], 3),
                                         (2, 'mantel'))
                        for offset, part in ((0., 'fire'), (.23*fire['w']*16/9, 'logs')):
                            self.assertEqual(hearth_target(p, .5, fire['x'], fire['y']+offset),
                                             (2, part))
                        fire['hidden'] = True
                        self.assertEqual(hearth_target(p, .5, x, y), (-1, ''))

    @unittest.skipUnless((util.ROOT/'scenery.py').exists(), 'Classic edition')
    def test_camera_follows_visible_shelf_and_preserves_link(self):
        import scenery
        p = scenery.fireplace_project(scenery.BY_KEY['chalet'].clip())
        p['clips'][0].update(zoom=1.4)
        cx, cy, *_ = scenery.MANTELS['chalet']
        x, y = .5+1.4*(cx/640-.5), .5+1.4*(cy/360-.5)
        p['clips'].append(dict(p['clips'][2], scene_id='other'))
        self.assertEqual(hearth_target(p, .5, x, y), (2, 'mantel'))
        p['clips'].append(dict(track='V2', start=0, duration=1, path='cover.png'))
        self.assertEqual(hearth_target(p, .5, x, y), (-1, ''))
