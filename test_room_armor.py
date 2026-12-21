"""The fitted plate parts stay closed at both mesh resolutions."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
import unittest

import room_armor
from room_mesh import GENERATORS
from room_models import MODELS, parts


class ArmorTests(unittest.TestCase):
    def test_harness(self):
        width, depth, height = MODELS['armor'][2:5]
        for draft in (True, False):
            meshes = {}
            for shape, center, size, *_ in parts('armor', detail=not draft):
                if shape not in room_armor.SHAPES:
                    continue
                with self.subTest(shape=shape, draft=draft):
                    points, faces, *flags = GENERATORS[shape](shape, size, draft=draft)
                    if draft:
                        self.assertTrue(all(len(face) == 3 for face in faces))
                    else:
                        self.assertEqual(len(flags[0]), len(faces))
                    # All edges have one neighbour traversing in reverse.
                    edges = Counter((a,b) for face in faces for a,b in zip(face, face[1:]+face[:1]))
                    self.assertTrue(all(n == 1 and a != b and edges[b,a] == 1
                                        for (a,b),n in edges.items()))
                    self.assertEqual({a for a,b in edges}, set(range(len(points))))
                    for axis, offset, extent, limit in zip(zip(*points), center, size,
                                                            (width/2, depth/2, height)):
                        self.assertAlmostEqual(max(axis), extent/2)
                        self.assertAlmostEqual(min(axis), -extent/2)
                        self.assertLessEqual(abs(offset)+extent/2, limit+1e-8)
                    meshes[shape] = len(faces)
            self.assertEqual(set(meshes), set(room_armor.SHAPES))
            if draft:
                self.assertLess(sum(meshes.values()), 16000)
