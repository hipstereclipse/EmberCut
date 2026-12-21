"""Offline checks for the complete 3D starter catalog and its staged props."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import unittest

import room_balconies
import room_curves
import room_data as data
import room_looks
import room_stairs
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

    def test_foyer_wings_reach_gallery_and_upper_doors(self):
        room = make('foyer')
        items = room['objects']
        stair = next(o for o in items if o['kind'] == 'imperial')
        deck = next(o for o in items if o['kind'] == 'balcony_twin')
        light = next(o for o in items if o['kind'] == 'chandelier')
        self.assertAlmostEqual(light['z'] + light['h'], room['height'])
        height = room_surfaces.heights(deck)[0]
        self.assertAlmostEqual(stair['z'] + stair['h'] - room_stairs.GUARD, height)
        offset, width = room_stairs.exit_edge(stair)
        scale = deck['w'] / data.MODELS[deck['kind']][2]
        opening = room_balconies.gap(deck['kind'], deck.get('access', 'Stair opening'))
        self.assertLessEqual(width, scale * opening)
        doors = sorted((o for o in items if o['kind'] == 'door' and o['z']), key=lambda o: o['x'])
        for sign, door in zip((-1, 1), doors, strict=True):
            x, y = room_surfaces.world(stair, sign*offset, stair['d']/2)
            u, v = room_surfaces.local(deck, x, y)
            self.assertAlmostEqual(u, sign*room_balconies.TWIN_OFFSET*scale)
            self.assertAlmostEqual(v, -deck['d']/2)
            self.assertAlmostEqual(x, door['x'])
            self.assertAlmostEqual(y + deck['d'], door['y'])
            self.assertAlmostEqual(height, door['z'])

    def test_spiral_hall_landing(self):
        room = make('stairhall')
        items = room['objects']
        stairs = next(i for i, o in enumerate(items) if o['kind'] == 'spiral')
        balcony = next(i for i, o in enumerate(items) if o['kind'] == 'balcony_bow')
        stair, deck = items[stairs], items[balcony]
        offset, width = room_stairs.exit_edge(stair)
        exit_point = room_surfaces.world(stair, offset, stair['d']/2)
        entry = room_surfaces.world(deck, 0, -deck['d']/2)
        for actual, expected in zip(exit_point, entry):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(stair['z'] + stair['h'] - room_stairs.GUARD,
                               room_surfaces.heights(deck)[0])
        opening = room_balconies.gap(deck['kind'], deck.get('access', 'Stair opening'))
        self.assertLessEqual(width, opening * deck['w'] / data.MODELS[deck['kind']][2])
        self.assertEqual({o['kind'] for o in items if o.get('support') == [balcony, 0]},
                         {'chair', 'plant'})
        view = room_view.Projection(room, 'camera', 320, 180)
        _, ids = room_view.draw(room, view, 'camera')
        self.assertIn(stairs, ids)
        self.assertIn(balcony, ids)

    def test_opening_shots_show_their_decorations(self):
        for key, accents in [('foyer', ('imperial', 'balcony_twin', 'chandelier')),
                             ('yuletide', ('sofa', 'tree', 'wreath', 'stocking')),
                             ('diwali', ('diya', 'rangoli')),
                             ('hanukkah', ('dreidel', 'menorah')),
                             ('easter', ('tulips', 'bunny', 'eggbasket'))]:
            with self.subTest(starter=key):
                room = make(key)
                view = room_view.Projection(room, 'camera', 320, 180)
                _, ids = room_view.draw(room, view, 'camera')
                visible = {obj['kind'] for i, obj in enumerate(room['objects']) if i in ids}
                self.assertTrue(set(accents).issubset(visible), set(accents) - visible)
