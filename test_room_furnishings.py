"""Shape and placement contracts for the turned and sewn room furnishings."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
import unittest

import numpy as np

import room_furnishings
from room_models import SURFACES, leaf_blade, parts


class Furnishings(unittest.TestCase):
    def test_joined_surfaces(self):
        checked = set()
        for kind in ('bed', 'lamp', 'tablelamp', 'candle', 'pendant', 'vase', 'mirror', 'plant'):
            for shape, _, dims, *_ in parts(kind):
                if shape not in room_furnishings.SHAPES or shape in checked:
                    continue
                checked.add(shape)
                for draft in (True, False):
                    with self.subTest(shape=shape, draft=draft):
                        points, faces = room_furnishings.mesh(shape, dims, draft=draft)
                        # Both renderers need indexed quads with a consistent
                        # winding, including at lathe caps and folded corners.
                        a,b,c,d = np.array(points)[faces].transpose(1,0,2)
                        n1, n2 = np.cross(b-a,c-a), np.cross(c-a,d-a)
                        self.assertTrue((np.sum(n1*n2,axis=1)>0).all())
                        self.assertGreater(np.sum((n1+n2)*a),0)
                        edges = Counter((x,y) for f in faces for x,y in zip(f,f[1:]+f[:1]))
                        self.assertTrue(all(n==1 and edges[y,x]==1 for (x,y),n in edges.items()))
        self.assertEqual(checked,set(room_furnishings.SHAPES))

    def test_leaf_detail_and_midribs(self):
        blades = [p[2] for p in parts('plant') if p[0] == 'leaf_blade']
        self.assertTrue(blades)
        for dims in blades:
            draft = leaf_blade(dims, draft=True)
            full = leaf_blade(dims)
            self.assertLess(len(draft[1]),len(full[1]))
            for points,faces,ribs in (draft,full):
                self.assertEqual(len(faces),len(ribs))
                self.assertEqual(set(ribs),{0,1})
                self.assertAlmostEqual(points[0][0],-dims[0]/2)
                self.assertAlmostEqual(points[-1][0],dims[0]/2)

    def test_clear_flat_tops(self):
        for kind in ('console', 'chest', 'books'):
            for detail in (True,False):
                top = max(z+size[2]/2 for shape, (_,_,z), size, _, _, rot, *_ in
                          parts(kind, detail=detail) if shape=='box' and rot[:2]==(0,0))
                self.assertAlmostEqual(top,SURFACES[kind])
