"""The same attachments should remain usable after choosing a different frame."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import math
import unittest

import room_data as data
import room_surfaces as surfaces
import room_swap


class FurnitureSwapTests(unittest.TestCase):
    def test_tabletop_prop_on_new_surface(self):
        for source, targets in (('table', ('tambourcoffee', 'sledcoffee')),
                               ('side', ('tulipside', 'caneside')),
                               ('dining', ('rounddining', 'crossdining')),
                               ('desk', ('scandidesk', 'campaign')),
                               ('console', ('brassconsole',))):
            room = data.default_room(False)
            table = data.model(source, 3, 3, 31, z=.025)
            books = data.model('books', 0, 0, 72)
            room['objects'] = [table, books]
            surfaces.attach(room, books, 0, 0, 5, 7, fit=True)
            before = deepcopy(room)
            choices = {c[1]: c for c in room_swap.choices(table)}
            for target in targets:
                with self.subTest(target=target):
                    candidate = room_swap.preview(room, 0, choices[target])
                    base, child = candidate['objects']
                    self.assertEqual(room, before)
                    self.assertEqual(child['support'], [0,0])
                    self.assertAlmostEqual(child['z'], base['z']+base['h'])
                    if target in ('tambourcoffee', 'tulipside', 'rounddining'):
                        for x in (-.5,.5):
                            for y in (-.5,.5):
                                corner = surfaces.world(child, x*child['w'], y*child['d'])
                                u,v = surfaces.local(base, *corner)
                                self.assertLessEqual(math.hypot(2*u/base['w'], 2*v/base['d']), 1+1e-9)

    def test_fitted_bay_preserves_custom_tiers(self):
        room = data.default_room(False)
        case = data.model('shelf', 2.1, 5.38, bay=[2,0,2], w=1.81, h=2.64,
                          shelves=7, seed=42, rows=['folios','plants','tomes'])
        vase = data.model('vase', 0, 0)
        room['objects'] = [case, vase]
        surfaces.attach(room, vase, 0, 2, 2.42, 5.38, fit=True)
        choices = {c[1]: c for c in room_swap.choices(case)}
        for kind in ('provencal','bauhaus','deco','scaffold','artsandcrafts','cane'):
            with self.subTest(kind=kind):
                trial = room_swap.preview(room, 0, choices[kind])
                base, child = trial['objects']
                self.assertEqual(base['kind'], kind)
                self.assertEqual(child, vase)
                for key in ('bay','w','d','h','shelves','seed','rows','empty'):
                    self.assertEqual(base[key], case[key])
                self.assertAlmostEqual(surfaces.heights(base)[2], child['z'])
