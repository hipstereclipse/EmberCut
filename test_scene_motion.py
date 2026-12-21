"""Check the actual staged paths and masks, including repeated placements."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import animal_routes
import flight
import nature
import occlusion
import scene_recipes
import util


class InMotion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = {row.mix.slug: row for row in scene_recipes.catalog() if row.group == 'In motion'}

    def test_motion_is_local_to_one_placement(self):
        self.assertGreaterEqual(len(self.cards), 8)
        for card in self.cards.values():
            with self.subTest(card=card.key):
                clips = util.validate_project(card.project())['clips']
                base = clips[0]
                other = card.project()['clips'][0]
                self.assertTrue(any(c.get('keyframes') for c in clips))
                outside = [c for c in clips if nature.outside(c)]
                self.assertEqual(len(outside), len(card.mix.props))
                for layer in outside:
                    self.assertEqual(layer['outside_scene'], base['scene_id'])
                    self.assertFalse(nature.belongs(layer, other))
                    self.assertTrue(flight.enabled(layer) or animal_routes.active(layer))
                    if flight.enabled(layer):
                        self.assertGreater(len(flight.visits(layer)), 0)
                    else:
                        x, y, _ = animal_routes.pose(layer, 2.25, 16/9)
                        self.assertTrue(nature.contains(base, x, y))
                        self.assertTrue(occlusion.visible(base, layer, 2.25, x, y, 16/9))

    def test_deer_crosses_behind_then_in_front_of_same_tree(self):
        base, deer, *_ = self.cards['midwinter'].project()['clips']
        # The same part of the tree must switch sides as the doe circles back.
        x, y = 390/640, 270/360
        far = animal_routes.pose(deer, 6.25, 16/9)
        near = animal_routes.pose(deer, 21.5, 16/9)
        self.assertAlmostEqual(far[0], x, delta=.03)
        self.assertAlmostEqual(near[0], x, delta=.03)
        self.assertLess(far[2], near[2])
        self.assertFalse(occlusion.visible(base, deer, 6.25, x, y, 16/9))
        self.assertTrue(occlusion.visible(base, deer, 21.5, x, y, 16/9))

    def test_arch_hides_meteor_but_leaves_sky_open(self):
        card = self.cards['stonebridge']
        base, meteor, *_ = card.project()['clips']
        self.assertTrue(flight.visible(meteor, 2.25))
        self.assertFalse(occlusion.visible(base, meteor, 2.25, .36, .4, 16/9))
        self.assertTrue(occlusion.visible(base, meteor, 2.25, .36, .55, 16/9))
        base['foreground_masks'][0]['holes'].clear()
        self.assertTrue(card.project()['clips'][0]['foreground_masks'][0]['holes'])
