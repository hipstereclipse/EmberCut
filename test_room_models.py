"""Contract between the built-in furniture, placement view and Cycles."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from math import cos, hypot, isfinite, radians, sin
import unittest

from room_models import LIGHTS, MODELS, SURFACES, cushion, drape, leaf_blade, parts, shelf_levels
from room_mesh import GENERATORS


class ModelTests(unittest.TestCase):
    def test_finish_and_geometry(self):
        for kind, (_, _, w, d, h, finish) in MODELS.items():
            with self.subTest(kind=kind):
                self.assertGreater(min(w, d, h), 0)
                self.assertEqual(parts(kind), parts(kind, finish))
                for detail in (False, True):
                    pieces = parts(kind, '#badcab', detail=detail)
                    self.assertIn('#badcab', {piece[3] for piece in pieces})
                    for shape, pos, size, tint, family, angles, bevel, taper in pieces:
                        self.assertIn(shape, ('box', 'sphere', 'cylinder', 'drape', 'cushion',
                                              'leaf_blade', *GENERATORS))
                        if shape == 'drape':
                            self.assertTrue(detail)
                        self.assertEqual((len(pos), len(size), len(angles)), (3, 3, 3))
                        self.assertTrue(all(map(isfinite, (*pos, *size, *angles, bevel, taper))))
                        self.assertGreater(min(*size, taper), 0)
                        self.assertTrue(0 <= bevel < min(size)/2)
                        self.assertRegex(tint, '^#[0-9a-fA-F]{6}$')
                        if family in ('shade', 'flame'):
                            self.assertIn(kind, LIGHTS)

    def test_contacts(self):
        # Project each un-bevelled primitive onto Z in its rotated local frame.
        # This catches hovering feet and shelves at the wrong placement height.
        for kind, (_, _, _, _, height, _) in MODELS.items():
            if kind in ('window', 'door', 'glassdoor', 'opening'):
                continue  # Architectural trim extends beyond the opening.
            for detail in (False, True):
                with self.subTest(kind=kind, detail=detail):
                    lo, hi = height, 0.
                    for shape, (_, _, z), (w, d, h), _, _, rot, _, taper in parts(kind, detail=detail):
                        a, b, _ = map(radians, rot)
                        x, y, t = -w*sin(b)/2, d*sin(a)*cos(b)/2, h*cos(a)*cos(b)/2
                        if shape in GENERATORS or shape == 'leaf_blade':
                            if shape == 'leaf_blade':
                                vertices, faces, _ = leaf_blade((w,d,h), draft=not detail)
                            else:
                                vertices, faces = GENERATORS[shape](shape, (w,d,h), draft=not detail)[:2]
                            self.assertTrue(vertices and faces)
                            heights = [z-u*sin(b)+v*sin(a)*cos(b)+s*cos(a)*cos(b)
                                       for u,v,s in vertices]
                            lo, hi = min(lo, min(heights)), max(hi, max(heights))
                        elif shape == 'cylinder':
                            r = hypot(x, y)
                            lo = min(lo, z-t-r, z+t-r*taper)
                            hi = max(hi, z-t+r, z+t+r*taper)
                        else:
                            r = hypot(x, y, t) if shape == 'sphere' else abs(x)+abs(y)+abs(t)
                            lo, hi = min(lo, z-r), max(hi, z+r)
                    self.assertAlmostEqual(lo, -.65 if kind in ('gallery', 'balcony') else 0, delta=.007)
                    self.assertAlmostEqual(hi, height, delta=.02)
                    if kind in ('table', 'desk', 'side', 'dining', 'console', 'chest'):
                        self.assertAlmostEqual(hi, height, delta=.0001)

    def test_shelf_levels(self):
        self.assertEqual(shelf_levels(0), shelf_levels(6))
        for count in (1, 3, 6, 8, 12, 24):
            levels = shelf_levels(count)
            self.assertEqual(len(levels), count)
            with self.subTest(levels=count):
                cabinet = parts('shelf', shelves=count, stocked=False, detail=True)
                actual = [p[1][2]+p[2][2]/2 for p in cabinet if p[2][0] == 1.209]
                for z, expected in zip(actual, levels, strict=True):
                    self.assertAlmostEqual(z, expected)
                stocked = parts('shelf', shelves=count, detail=True)
                first_empty = parts('shelf', shelves=count, empty=(0,), detail=True)
                self.assertTrue(set(cabinet) <= set(first_empty) < set(stocked))
                removed = set(stocked) - set(first_empty)
                for p in removed:
                    self.assertLess(p[1][2]+p[2][2]/2, levels[1] if count > 1 else 2.18)
                self.assertEqual(cabinet, parts('shelf', shelves=count, empty=tuple(range(count)), detail=True))
        with self.assertRaises(ValueError):
            shelf_levels(25)

    def test_globe_tilt_and_deck_plane(self):
        for spin in (0, 34, 90, 177, 321):
            globe = next(p for p in parts('globe', spin=spin) if p[4] == 'globe')
            a,b,c = map(radians, globe[5])
            self.assertAlmostEqual(cos(b)*cos(a), cos(radians(23.4)))
            self.assertAlmostEqual(sin(b)*cos(a)*cos(c) + sin(a)*sin(c), -sin(radians(23.4)))
        for kind in ('gallery', 'balcony'):
            self.assertEqual(SURFACES[kind], 0)
            self.assertTrue(any(p[2][0] == MODELS[kind][2] and p[1][2]+p[2][2]/2 == 0
                                for p in parts(kind, detail=True)))

    def test_lamps_and_fire(self):
        for kind, ((x, y, z), watts, color, radius) in LIGHTS.items():
            with self.subTest(kind=kind):
                _, _, w, d, h, _ = MODELS[kind]
                self.assertTrue(abs(x) <= w/2 and abs(y) <= d/2 and 0 < z < h)
                self.assertGreater(min(watts, radius), 0)
                self.assertRegex(color, '^#[0-9a-fA-F]{6}$')
                for detail in (False, True):
                    self.assertTrue(any(p[4] in ('shade', 'flame') for p in parts(kind, detail=detail)))

    def test_determinism_after_eviction(self):
        first = {kind: parts(kind, detail=True) for kind in MODELS}
        parts.cache_clear()
        for kind in reversed(MODELS):
            self.assertEqual(first[kind], parts(kind, detail=True))

    def test_curtain_mesh(self):
        size = next(p[2] for p in parts('curtains', detail=True) if p[0] == 'drape')
        vertices, faces = drape(size)
        self.assertTrue(vertices and faces)
        for x, y, z in vertices:
            self.assertLessEqual(abs(x), size[0]/2 + .008)
            self.assertLessEqual(abs(y), size[1]/2)
            self.assertLessEqual(abs(z), size[2]/2 + .008)
        for a, b, c, d in faces:
            self.assertLess(vertices[a][0], vertices[b][0])
            self.assertLess(vertices[d][0], vertices[c][0])
            self.assertLess(vertices[a][2], vertices[d][2])

    def test_upholstery_mesh(self):
        for size in ((.48, .46, .181), (.67, .223, .477), (.67, .762, .171)):
            draft, _ = cushion(size, draft=True)
            polished, _ = cushion(size)
            self.assertLess(len(draft), len(polished)//8)
            for low_detail in (True, False):
                vertices, faces = cushion(size, draft=low_detail)
                for v in vertices:
                    self.assertTrue(all(abs(a) < d/2+.011 for a, d in zip(v, size)))
                edges = Counter()
                for quad in faces:
                    self.assertEqual(len(set(quad)), 4)
                    edges.update(zip(quad, quad[1:]+quad[:1]))
                # Every edge is paired and traversed oppositely, including
                # at the seam where both fabric panels share their perimeter.
                self.assertTrue(all(n == 1 and edges[(b,a)] == 1 for (a,b),n in edges.items()))
