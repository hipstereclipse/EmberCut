"""The small furnishings share geometry and map placement across renderers."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import numpy as np

import room_tabletop
from room_models import MODELS, SURFACES, parts
from room_view import prototype


class TabletopTests(unittest.TestCase):
    def test_mesh_faces(self):
        checked = set()
        for kind in ('globe','books','inkwell','atlas','clockcase','hourglass','armillary','urn'):
            for draft in (False,True):
                for shape, _, size, *_ in parts(kind,detail=not draft):
                    if shape not in room_tabletop.SHAPES:
                        continue
                    with self.subTest(shape=shape,draft=draft):
                        checked.add(shape)
                        points, faces, *smooth = room_tabletop.mesh(shape, size, draft)
                        if smooth:
                            self.assertEqual(len(smooth[0]),len(faces))
                        a,b,c,d = np.asarray(points)[faces].transpose(1,0,2)
                        # A crease across a diagonal would invert half a face
                        # when the draft splits quads into triangle pairs.
                        n1,n2 = np.cross(b-a,c-a), np.cross(c-a,d-a)
                        self.assertTrue(np.all(np.sum(n1*n2,axis=1)>0))
        self.assertEqual(checked,set(room_tabletop.SHAPES))

    def test_print_follows_binding(self):
        for draft in (False,True):
            for shape, pos, size, *_ in parts('atlas',detail=not draft):
                if shape not in ('chart_east','chart_west'):
                    continue
                points, _ = room_tabletop.mesh(shape,size,draft)
                for x,_,z in points:
                    page = .008+room_tabletop.page_rise(x+pos[0])
                    self.assertAlmostEqual(z+pos[2]-page,.0005)

    def test_map_color_in_draft(self):
        for kind in ('globe','atlas'):
            mesh = prototype(kind,MODELS[kind][-1],0,True,0,(),(),0,'original')
            self.assertGreater(len(np.unique(mesh[:,9:12],axis=0)),100)
            self.assertLess(len(mesh),20000)

    def test_book_foil_stays_below_support(self):
        for detail in (False,True):
            for shape, (_,_,z), size, _, _, angles, *_ in parts('books',detail=detail):
                if not any(angles[:2]):
                    self.assertLessEqual(z+size[2]/2,SURFACES['books']+1.e-8)
