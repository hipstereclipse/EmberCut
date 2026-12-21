"""Tabletop contact, footprint, joinery and rendering contracts."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from math import hypot
import unittest

import numpy as np

from room_data import model
from room_models import MODELS, SURFACES, parts
import room_surfaces as surfaces
import room_table_mesh as joinery
from room_view import rotation, solid


TABLES = {k: spec for k,spec in MODELS.items() if spec[1] == 'Tables'}


def bounds(part, draft):
    shape, position, size, _, _, angles, _, taper = part
    if shape in joinery.SHAPES:
        xyz = np.asarray(joinery.mesh(shape, size, draft)[0])
    else:
        xyz = solid(shape, taper).reshape(-1,3)*size
    xyz = xyz @ rotation(*angles).T + position
    return xyz.min(axis=0), xyz.max(axis=0)


class TableTests(unittest.TestCase):
    def test_rotated_items_stay_on_oval_tops(self):
        for kind in ('table','librarytable','gueridon','gateleg','endtable','side'):
            with self.subTest(kind=kind):
                base = model(kind, 3, 4, angle=37, z=.15)
                item = model('books', 0, 0, angle=64)
                surfaces.attach({'objects':[base]}, item, 0, 0, 10, 8, fit=True)
                self.assertAlmostEqual(item['z'], base['z']+base['h'])
                for x in (-.5,.5):
                    for y in (-.5,.5):
                        corner = surfaces.world(item, x*item['w'], y*item['d'])
                        u,v = surfaces.local(base, *corner)
                        self.assertLessEqual(hypot(2*u/base['w'],2*v/base['d']),1+1.e-9)

    def test_closed_profiles(self):
        sizes = {shape: size for kind in TABLES
                 for shape, _, size, *_ in parts(kind, detail=True)
                 if shape in joinery.SHAPES}
        self.assertEqual(set(sizes), set(joinery.SHAPES))
        for shape, size in sizes.items():
            for draft in (True,False):
                with self.subTest(shape=shape, draft=draft):
                    vertices, faces, smooth = joinery.mesh(shape, size, draft)
                    self.assertEqual(len(faces), len(smooth))
                    edges = Counter((i,j) for f in faces for i,j in zip(f,f[1:]+f[:1]))
                    self.assertTrue(all(n == 1 and edges[j,i] == 1 for (i,j),n in edges.items()))
                    # Both triangles of every quad must face the same way.
                    a,b,c,d = np.asarray(vertices)[np.asarray(faces)].transpose(1,0,2)
                    first, second = np.cross(b-a,c-a), np.cross(c-a,d-a)
                    self.assertTrue(np.all(np.sum(first*second, axis=1)>0))
                    self.assertGreater(np.sum(a*(first+second)), 0)  # outward winding

    def test_connected_parts_and_flush_tops(self):
        for kind, (_, _, w, d, h, _) in TABLES.items():
            for draft in (True,False):
                with self.subTest(kind=kind, draft=draft):
                    pieces = parts(kind, detail=not draft)
                    lo, hi = np.asarray([bounds(p,draft) for p in pieces]).transpose(1,0,2)
                    np.testing.assert_allclose(lo.min(axis=0), [-w/2,-d/2,0], atol=.0001)
                    np.testing.assert_allclose(hi.max(axis=0), [w/2,d/2,SURFACES[kind]], atol=.0001)
                    # The frame must reach the same placement plane as any
                    # marble, leather or parquet insert, to within one mm.
                    rim = hi[:,0] >= w/2-.001
                    self.assertLessEqual(h-hi[rim,2].max(), .001)
                    # A disconnected bounding box detects gaps at the top
                    # of a column, under an apron or behind drawer hardware.
                    overlap = np.all(lo[:,None] <= hi[None,:]+1.e-7, axis=2)
                    contact = overlap & overlap.T
                    attached = {0}
                    while True:
                        reached = set(np.where(contact[list(attached)])[1])
                        if reached == attached:
                            break
                        attached = reached
                    self.assertEqual(attached, set(range(len(pieces))))
