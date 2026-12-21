"""Handrail joins, guard placement and shared procedural mesh contracts."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from math import cos, radians, sin
import unittest

import numpy as np

from room_mesh import GENERATORS
from room_models import _Model, parts
import room_rails as rails


def helix(hand, style, detail):
    m = _Model(detail)
    points = [(cos(i*.42),hand*sin(i*.42),.18*i) for i in range(17)]
    rails.rail(m,points,'#613421',style)
    return m.items


class RailTests(unittest.TestCase):
    def test_closed_profiles(self):
        for detail in (False,True):
            checked = set()
            for style in rails.RAIL[1]:
                for hand in (-1,1):
                    for shape,_,size,*_ in helix(hand,style,detail):
                        if shape not in rails.SHAPES or shape in checked:
                            continue
                        checked.add(shape)
                        with self.subTest(detail=detail,shape=shape):
                            points,faces,*flags = GENERATORS[shape](shape,size,draft=not detail)
                            if flags:
                                self.assertEqual(len(flags[0]),len(faces))
                            a,b,c,d = np.asarray(points)[faces].transpose(1,0,2)
                            first,second = np.cross(b-a,c-a),np.cross(c-a,d-a)
                            self.assertTrue((np.sum(first*second,axis=1)>0).all())
                            self.assertGreater(np.sum(a*(first+second)),0)
                            edges = Counter((i,j) for f in faces for i,j in zip(f,f[1:]+f[:1]))
                            self.assertTrue(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()))
            self.assertEqual(checked,set(rails.SHAPES))

    def test_both_winding_directions_share_end_rings(self):
        for hand in (-1,1):
            for detail in (False,True):
                for style in ('Turned wood','Modern steel'):
                    spans = []
                    for shape,pos,size,_,_,angles,*_ in helix(hand,style,detail):
                        if not shape.startswith(('rail_grip','rail_tube')):
                            continue
                        pts = rails.mesh(shape,size,draft=not detail)[0]
                        a = radians(angles[2])
                        rot = ((cos(a),sin(a),0),(-sin(a),cos(a),0),(0,0,1))
                        spans.append(np.asarray(pts)@rot+pos)
                    self.assertEqual(len(spans),16)
                    for a,b in zip(spans,spans[1:]):
                        # The entire mitre coincides, even across the yaw wrap.
                        join = ((a[:,None,:]-b)**2).sum(axis=-1)<1.e-12
                        self.assertGreaterEqual(join.sum(),10 if not detail else 24)

    def test_straight_grip_and_shared_corner(self):
        points = [(0,.2*i,.16*i) for i in range(7)]
        m = _Model(True)
        rails.rail(m,points,'#845531','Wrought iron')
        rails.rail(m,[points[-1],(.2,1.2,.96)],'#845531','Wrought iron',start=False)
        self.assertEqual(sum(p[0].startswith('rail_grip') for p in m.items),2)
        caps = [p for p in m.items if p[0]=='rail_finial']
        self.assertEqual(len(caps),3)
        self.assertAlmostEqual(max(p[1][2]+p[2][2]/2 for p in caps),.96+1.10)

    def test_extra_spindles_stand_on_treads(self):
        posts = [p for p in helix(1,'Turned wood',False) if p[0]=='newel']
        self.assertGreater(len(posts),17)
        for _,(_,_,z),(_,_,height),*_ in posts:
            base = (z-height/2)/.18
            self.assertAlmostEqual(base,round(base))

    def test_last_half_step_ends_at_the_landing(self):
        for kind in ('spiral','well_spiral'):
            for turn in ('Left','Right'):
                opts = (('steps',8),('rise',1.6),('turn',turn),('railing','Turned wood'))
                posts = [p for p in parts(kind,decor=opts) if p[0]=='newel']
                top = [y for _,(_,y,z),(_,_,h),*_ in posts if abs(z-h/2-1.6)<1e-6]
                self.assertTrue(top)
                self.assertGreaterEqual(min(top),0)
