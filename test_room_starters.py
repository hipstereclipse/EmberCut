"""Offline checks for the complete 3D starter catalog and its staged props."""
from copy import deepcopy
import json
import unittest

import room_curves
import room_data as data
import room_looks
from room_starters import STARTERS, make
import room_surfaces
import room_view


class RoomStarters(unittest.TestCase):
    def test_editable_documents_and_shots(self):
        self.assertGreaterEqual(len(STARTERS), 40)
        self.assertEqual(len({s[0] for s in STARTERS.values()}), len(STARTERS))
        for key, (name, category, caption, look) in STARTERS.items():
            with self.subTest(starter=key):
                room = make(key)
                self.assertEqual(room['name'], name)
                self.assertTrue(caption)
                if look:
                    self.assertIn(look, room_looks.STYLES)
                self.assertEqual(bool(room['objects']), category != 'Empty rooms')
                if room['objects']:
                    self.assertGreaterEqual(len(room['cameras']), 2)
                self.assertEqual(data.validate(json.loads(json.dumps(room)), files=True), room)
                poly = room_curves.boundary(room)
                for cam in room['cameras']:
                    self.assertTrue(data.contains(poly, cam['x'], cam['y']))
                for obj in room['objects']:
                    if 'support' in obj:
                        index, level = obj['support']
                        z = room_surfaces.heights(room['objects'][index])[level]
                        self.assertAlmostEqual(obj['z'], z)

    def test_different_layouts_and_tree_dressing(self):
        footprints, trees, drapes, patterns = set(), set(), set(), set()
        for key, (_, category, _, _) in STARTERS.items():
            room = make(key)
            footprints.add(json.dumps([room['outline'], room.get('curves')]))
            if category == 'Christmas':
                tree = next(obj for obj in room['objects'] if obj['kind'] == 'tree')
                trees.add(tuple(tree[k] for k in ('ornaments','lights','garland','topper','skirt','gifts')))
            for obj in room['objects']:
                if obj.get('throw', 'None') != 'None':
                    drapes.add(obj.get('drape', 'Over back'))
                    patterns.add(obj['throw'])
        self.assertGreaterEqual(len(footprints), 10)
        self.assertGreaterEqual(len(trees), 5)
        self.assertGreaterEqual(len(patterns), 4)
        self.assertEqual(drapes, {'Left arm', 'Right arm', 'Across seat', 'Over back'})

    def test_moving_furniture_and_restarting(self):
        room = make('hanukkah')
        before = deepcopy(room)
        menorah = next(o for o in room['objects'] if o['kind'] == 'menorah')
        table = room['objects'][menorah['support'][0]]
        x, y = menorah['x'], menorah['y']
        table['x'] += .3
        table['y'] -= .4
        room_surfaces.follow(room, before)
        self.assertAlmostEqual(menorah['x'], x + .3)
        self.assertAlmostEqual(menorah['y'], y - .4)
        room['outline'][0][0] += .1
        room['cameras'][0]['lens'] += 5
        self.assertEqual(before, make('hanukkah'))

    def test_opening_shots_show_their_decorations(self):
        for key, accents in [('yuletide', ('sofa', 'tree', 'wreath', 'stocking')),
                             ('diwali', ('diya', 'rangoli')),
                             ('hanukkah', ('dreidel', 'menorah')),
                             ('easter', ('tulips', 'bunny', 'eggbasket'))]:
            with self.subTest(starter=key):
                room = make(key)
                view = room_view.Projection(room, 'camera', 320, 180)
                _, ids = room_view.draw(room, view, 'camera')
                visible = {obj['kind'] for i, obj in enumerate(room['objects']) if i in ids}
                self.assertTrue(set(accents).issubset(visible), set(accents) - visible)
