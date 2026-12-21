"""Suspension, material groups and the moving light source in the room editor."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
import unittest

import numpy as np

import room_chandelier
import room_data
from room_mesh import GENERATORS
from room_models import LIGHTS, decor_options, parts
import room_view


class ChandelierTests(unittest.TestCase):
    def test_drop_only_changes_suspension(self):
        bulbs = [p for p in parts('chandelier') if p[4]=='shade']
        self.assertEqual(len(bulbs),12)
        self.assertEqual(len({p[1][2] for p in bulbs}),2)
        room = room_data.default_room(False)
        for drop in (room_chandelier.MIN_DROP,2.2,4.6,12.):
            item = room_data.model('chandelier',2.,3.,z=1.8,h=drop)
            room.update(objects=[item],height=drop+1.8)
            room_data.validate(room)
            fitted = parts('chandelier',decor=decor_options(item))
            self.assertEqual([p for p in fitted if p[4]=='shade'],bulbs)
            mesh = room_view.furniture(item,3)
            z = mesh[:,2:9:3]
            self.assertAlmostEqual(z.min(),item['z'],places=5)
            self.assertAlmostEqual(z.max(),room['height'],places=5)
            self.assertTrue((mesh[:,12]==3).all())
            self.assertTrue((mesh[:,13]>0).any())
            light, = room_view._lights(room,1.)
            self.assertAlmostEqual(light[2],item['z']+LIGHTS['chandelier'][0][2])
            item['power'] = 0.
            self.assertFalse(list(room_view._lights(room,1.)))
            self.assertFalse(room_view.furniture(item,3)[:,13].any())

    def test_closed_lamp_parts(self):
        for draft in (True,False):
            checked = set()
            for shape,_,size,*_ in parts('chandelier',detail=not draft):
                if shape not in room_chandelier.SHAPES or shape in checked:
                    continue
                checked.add(shape)
                with self.subTest(shape=shape,draft=draft):
                    points,faces,*flags = GENERATORS[shape](shape,size,draft=draft)
                    if flags:
                        self.assertEqual(len(flags[0]),len(faces))
                    a,b,c,d = np.asarray(points)[faces].transpose(1,0,2)
                    first,second = np.cross(b-a,c-a),np.cross(c-a,d-a)
                    self.assertTrue((np.sum(first*second,axis=1)>0).all())
                    self.assertGreater(np.sum(a*(first+second)),0)
                    edges = Counter((i,j) for f in faces for i,j in zip(f,f[1:]+f[:1]))
                    self.assertTrue(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()))
            self.assertEqual(checked,set(room_chandelier.SHAPES))
