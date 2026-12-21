"""Sight lines and landing alignment in the two-storey starter rooms."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from math import radians, tan
import unittest

import room_balconies
import room_stairs
from room_starters import make
import room_surfaces as surfaces
import room_view


class EstateRooms(unittest.TestCase):
    def test_matching_galleries_and_weather_views(self):
        for key, kind, gallery, weather in (
                ('estate', 'horseshoe', 'balcony_loft', 'Cherry blossoms'),
                ('palace', 'palace', 'balcony_twin', 'Falling leaves')):
            with self.subTest(key=key):
                room = make(key)
                self.assertEqual(room['weather'], weather)
                objects = room['objects']
                stair = next(o for o in objects if o['kind'] == kind)
                deck = next(o for o in objects if o['kind'] == gallery)
                level = surfaces.heights(deck)[0]
                self.assertAlmostEqual(stair['z'] + stair['h'] - room_stairs.GUARD, level)
                offset, width = room_stairs.exit_edge(stair)
                self.assertAlmostEqual(width, room_balconies.gap(gallery, deck['access']))
                doors = sorted((o['x'], o['z']) for o in objects if o['kind'] == 'door' and o['z'])
                offsets = [-offset, offset] if gallery == 'balcony_twin' else [0]
                for (x, z), u in zip(doors, offsets, strict=True):
                    a, b = surfaces.world(stair, u, stair['d']/2)
                    self.assertAlmostEqual(x, a)
                    self.assertAlmostEqual(z, level)
                    self.assertAlmostEqual(b, deck['y'] - deck['d']/2)
                light = next(o for o in objects if o['kind'] == 'chandelier')
                self.assertAlmostEqual(light['z'] + light['h'], room['height'])
                cache = room_view.ViewCache()
                view = room_view.Projection(room, 'camera', 320, 180)
                _, ids = room_view.draw(room, view, 'camera', cache=cache)
                for obj in (stair, deck, light):
                    self.assertIn(objects.index(obj), ids)
                room['active'] = len(room['cameras']) - 1
                view = room_view.Projection(room, 'camera', 320, 180)
                _, ids = room_view.draw(room, view, 'camera', cache=cache)
                self.assertGreater((ids == -1).mean(), .30)

    def test_observatory_faces_the_southern_sky(self):
        room = make('observatory')
        self.assertEqual(room['sky'], 'Earth night')
        view = room_view.Projection(room, 'camera', 320, 180)
        _, ids = room_view.draw(room, view, 'camera')
        self.assertGreater((ids == -1).mean(), .5)
        for altitude in (18, 42):
            x, y = view.screen(*(view.eye + (0, -1, tan(radians(altitude)))))
            self.assertTrue(0 <= x < view.w and 0 <= y < view.h)
            self.assertEqual(ids[int(y), int(x)], -1)
