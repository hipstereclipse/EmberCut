"""Geometry and draft rendering contracts for the holiday rooms and shaped rugs."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from copy import deepcopy
from math import isfinite
import unittest

import room_data as data
import room_evergreen as greenery
import room_models
import room_rugs
import room_starters
import room_view


class SeasonalDetail(unittest.TestCase):
    def test_suspended_boughs(self):
        depths = []
        for i in range(2):
            start,end = greenery._HOOKS[i:i+2]
            path = [greenery._swag((i+j/20)/2) for j in range(21)]
            xs,ys,zs,angles = zip(*path)
            self.assertTrue(all(isfinite(a) for a in angles))
            self.assertTrue(all(x<y for x,y in zip(xs,xs[1:])))
            for a,b in zip((*start,*end), (*path[0][:3],*path[-1][:3])):
                self.assertAlmostEqual(a,b)
            self.assertTrue(all(h<zs[0]+(zs[-1]-zs[0])*j/20 for j,h in enumerate(zs[1:-1],1)))
            slopes = [(d-c)/(b-a) for a,b,c,d in zip(xs,xs[1:],zs,zs[1:])]
            self.assertTrue(all(a<b for a,b in zip(slopes,slopes[1:])))
            depths.append(min(zs))
        self.assertGreater(abs(depths[1]-depths[0]),.01)

    def test_starter_objects_and_closeups(self):
        for key,required in [('yuletide',{'stocking','tree','wreath','garland','nutcracker','advent'}),
                             ('halloween',{'pumpkin','jackolantern','witchhat','ghost'})]:
            room = room_starters.make(key)
            self.assertTrue(required.issubset(o['kind'] for o in room['objects']))
            self.assertEqual(data.editable(deepcopy(room)),room)
            self.assertGreaterEqual(len(room['cameras']),4)
            for kind in required:
                obj = next(o for o in room['objects'] if o['kind']==kind)
                pieces = room_models.parts(kind,obj['color'],decor=room_models.decor_options(obj),detail=True)
                self.assertTrue(any(p[0] in room_view.GENERATORS for p in pieces),kind)
                self.assertTrue(all(p[4] in room_view.FINISH for p in pieces),kind)


class RugGeometry(unittest.TestCase):
    def setUp(self):
        self.room = data.default_room(False)
        self.obj = data.model('rug',3.,2.5)
        self.room['objects'] = [self.obj]
        room_rugs.set_outline(self.obj,[(1,1),(5,1),(5,4),(4,4),(4,2),(2,2),(2,4),(1,4)])

    def test_closed_mesh(self):
        points = self.obj['rug_outline']
        vertices,faces = room_rugs.mesh(points,(4.,3.,.018))
        self.assertEqual(len(faces),4*len(points)-4)
        directed = Counter((i,j) for face in faces for i,j in zip(face,face[1:]+face[:1]))
        self.assertTrue(all(n==1 and directed[b,a]==1 for (a,b),n in directed.items()))
        top = [[vertices[i][:2] for i in f] for f in faces if all(vertices[i][2]>0 for i in f)]
        self.assertAlmostEqual(sum(map(data.area,top)),8.)

    def test_pick_through_notch(self):
        view = room_view.Projection(self.room,'plan',640,480)
        cache = room_view.ViewCache()
        for pattern in ('Kilim','scene_noel','Cypress'):
            room_rugs.dress(self.obj,'Cochineal' if pattern=='Kilim' else pattern)
            _,ids = room_view.draw(self.room,view,'plan',cache=cache)
            for x,y,hit in [(3.,1.5,True),(3.,3.,False),(1.5,3.,True),(4.5,3.,True)]:
                u,v = view.screen(x,y)
                self.assertEqual(ids[round(v),round(u)]==0,hit,pattern)
        self.obj.pop('rug_outline')
        _,ids = room_view.draw(self.room,view,'plan',cache=cache)
        x,y = view.screen(3.,3.)
        self.assertEqual(ids[round(y),round(x)],0)
