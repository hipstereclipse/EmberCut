"""Draft shading, visibility and high-resolution surface contracts."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from copy import deepcopy
import unittest

import numpy as np

from room_data import default_room, model
import room_detail
from room_mesh import GENERATORS
from room_models import parts
import room_view as view


class DetailTests(unittest.TestCase):
    def test_detailed_surfaces(self):
        checked = set()
        for kind in ('curtains','stove','fireplace','plant','gallery','stool','diningchair',
                     'tree','tulips'):
            for draft in (True, False):
                for shape, _, dims, *_ in parts(kind,detail=not draft):
                    if shape not in room_detail.SHAPES or (shape,draft) in checked:
                        continue
                    checked.add((shape,draft))
                    with self.subTest(shape=shape,draft=draft):
                        points, faces, *flags = GENERATORS[shape](shape,dims,draft=draft)
                        a,b,c,d = np.asarray(points)[faces].transpose(1,0,2)
                        first, second = np.cross(b-a,c-a), np.cross(c-a,d-a)
                        self.assertTrue((np.sum(first*second,axis=1)>0).all())
                        if flags:
                            self.assertEqual(len(flags[0]),len(faces))
                        if shape not in ('bough','petal','blade','curtain'):
                            self.assertGreater(np.sum(a*(first+second)),0)
                            edges = Counter((i,j) for face in faces for i,j in zip(face,face[1:]+face[:1]))
                            self.assertTrue(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()))
        self.assertEqual({s for s,draft in checked},set(room_detail.SHAPES))

    def test_no_degenerate_poles(self):
        for shape in ('sphere','cylinder'):
            a,b,c = view.solid(shape).transpose(1,0,2)
            self.assertTrue((np.linalg.norm(np.cross(b-a,c-a),axis=1)>1.e-6).all())

    def test_cold_hearth(self):
        for kind in ('fireplace','stove','candle'):
            mesh = view.furniture(model(kind,0,0,power=0),0)
            self.assertFalse(np.any(mesh[:,14]==view.FINISH['flame']))

    def shot(self,room):
        if not view._renderer().scene:
            self.skipTest('Requires the current placement renderer')
        proj = view.Projection(room,'camera',480,300)
        image, ids = view.draw(room,proj,'camera')
        rgb = np.frombuffer(image.constBits(),np.uint8).reshape(*ids.shape,4)[:,:,:3]
        return rgb.astype(float),ids

    def test_lamp_light_and_contact_follow_desk(self):
        room = default_room(False)
        room.update(sun=0,objects=[model('desk',3.5,3),model('tablelamp',3.5,3,z=.75,support=[0,0])])
        room['cameras'][0].update(x=3.5,y=1.5,z=1.7,tx=3.5,ty=3,tz=.85,lens=38)
        lit,ids = self.shot(room)
        room['objects'][1]['power']=0
        dark,off = self.shot(room)
        np.testing.assert_array_equal(ids,off)
        self.assertGreater((lit-dark)[ids==0].mean(),2)
        room['objects'][1].pop('support')
        loose,_ = self.shot(room)
        self.assertGreater(np.sum((loose-dark)[ids==0]>2),30)

    def test_mirror_reflects_hidden_object_and_preserves_pick(self):
        room = default_room(False)
        room.update(sun=0,objects=[model('mirror',3.5,5.56,z=1.1)])
        room['cameras'][0].update(x=3.5,y=3,z=1.53,tx=3.5,ty=5.5,tz=1.53,lens=55)
        plain,ids = self.shot(room)
        extra = deepcopy(room)
        # This panel is behind the viewer, only visible in the reflection.
        extra['objects'].append(model('screen',3.5,1.9,z=.5,color='#aa1425'))
        reflected,picks = self.shot(extra)
        np.testing.assert_array_equal(ids,picks)
        self.assertGreater(np.abs(plain-reflected)[ids==0].mean(),8)
