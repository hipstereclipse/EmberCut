"""Wall trim and soft ornaments share geometry in placement and Cycles."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
import unittest

import numpy as np

import room_seasonal
import room_wall
from room_mesh import GENERATORS
from room_models import parts
from room_view import _landscape


class WallTests(unittest.TestCase):
    def test_shapes(self):
        closed = {'ogee','silvering','stocking','ribbed_cuff','tassel','lantern','marigold','ray'}
        closed.update(room_seasonal.SHAPES)
        shapes = set(room_wall.SHAPES) | set(room_seasonal.SHAPES)
        for detail in (False, True):
            tested = set()
            for kind in ('art','mirror','blackboard','wreath','stocking','redlantern','marigold',
                         'starburst','advent','menorah','pie','harvest'):
                for shape, _, dims, *_ in parts(kind,detail=detail):
                    if shape not in shapes or shape in tested:
                        continue
                    tested.add(shape)
                    with self.subTest(shape=shape, detail=detail):
                        points,faces,*smooth = GENERATORS[shape](shape,dims,draft=not detail)
                        if smooth:
                            self.assertEqual(len(smooth[0]),len(faces))
                        xyz = np.asarray(points)[faces]
                        self.assertTrue(np.isfinite(xyz).all())
                        a,b,c,*d = xyz.transpose(1,0,2)
                        normals = np.cross(b-a,c-a)
                        self.assertTrue((np.linalg.norm(normals,axis=1)>0).all())
                        if d:
                            other = np.cross(c-a,d[0]-a)
                            self.assertTrue((np.sum(normals*other,axis=1)>0).all())
                            normals += other
                        if shape in closed:
                            self.assertGreater(np.sum(a*normals),0)
                            edges = Counter((x,y) for f in faces for x,y in zip(f,f[1:]+f[:1]))
                            self.assertTrue(all(n==1 and edges[y,x]==1 for (x,y),n in edges.items()))
            self.assertEqual(tested,shapes)

    def test_adaptive_draft_print(self):
        _,centre,size,*_ = next(p for p in parts('art') if p[4]=='art')
        print_mesh = _landscape(centre,size)
        self.assertLess(len(print_mesh),25000)
        a,b,c = print_mesh[:,:9].reshape(-1,3,3).transpose(1,0,2)
        areas = np.cross(b-a,c-a)
        self.assertTrue((areas[:,1]<0).all())
        self.assertAlmostEqual(float(-areas[:,1].sum()/2),size[0]*size[2],places=6)
        self.assertGreater(np.ptp(print_mesh[:,9]),100)
