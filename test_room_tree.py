"""Editable Christmas tree options use the same model in draft and Cycles."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
import unittest

import room_data
from room_models import decor_options, parts
from room_tree import OPTIONS


class TreeTests(unittest.TestCase):
    def test_independent_trimmings(self):
        room = room_data.default_room(False)
        room['objects'] = [room_data.model('tree', 1, 2)]
        for key, (_, choices) in OPTIONS.items():
            for detail in (False, True):
                with self.subTest(key=key, detail=detail):
                    variants = set()
                    for choice in choices:
                        room['objects'] = [room_data.model('tree', 1, 2, **{key: choice})]
                        saved = room_data.validate(json.loads(json.dumps(room)))
                        settings = decor_options(saved['objects'][0])
                        variants.add(parts('tree', detail=detail, decor=settings))
                    self.assertEqual(len(variants), len(choices))
                    self.assertIn(parts('tree', detail=detail), variants)
            room['objects'][0][key] = 'invalid'
            with self.assertRaises(ValueError):
                room_data.validate(room)

    def test_lights_without_garland(self):
        bare = {key: choices[-1] for key, (_, choices) in OPTIONS.items()}
        for detail in (False, True):
            for lighting in ('Off', 'Multicolor', 'Warm white'):
                tree = room_data.model('tree', 1, 2, **dict(bare, lights=lighting))
                pieces = parts('tree', detail=detail, decor=decor_options(tree))
                bulbs = {p[3] for p in pieces if p[4] == 'shade'}
                if lighting == 'Off':
                    self.assertFalse(bulbs)
                    self.assertEqual({p[4] for p in pieces}, {'leaf', 'wood', 'metal'})
                else:
                    self.assertEqual(len(bulbs), 5 if lighting == 'Multicolor' else 1)
