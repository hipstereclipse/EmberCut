"""Built-in sofa construction, seat contacts and blanket fits."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
import unittest

import numpy as np

import room_data as data
import room_mesh
import room_models as models
import room_pillows as pillows
import room_sofas as sofas
import room_throws as throws
import room_view


class SofaTests(unittest.TestCase):
    def test_editable_pillows_follow_the_deck(self):
        for kind in sofas.MODELS:
            with self.subTest(kind=kind):
                room = data.default_room(False)
                item = data.model(kind, 3, 2, 19, z=.13)
                room['objects'] = [item]
                data.editable(room)
                self.assertEqual(item['textile'], sofas.TEXTILES[kind])
                self.assertIn(kind, throws.SOFAS)
                self.assertIn(kind, models.UPHOLSTERED)
                np.testing.assert_allclose(pillows.seat(item)[1:], sofas.DECK[kind])
                self.assertTrue(pillows.children(room, 0))
                for index in pillows.children(room, 0):
                    self.assertAlmostEqual(room['objects'][index]['z'], .13+sofas.DECK[kind][2])
                self.assertEqual(data.editable(json.loads(json.dumps(room))), room)

    def test_sculpted_parts_are_closed(self):
        found = set()
        for kind in sofas.MODELS:
            for shape, _, size, *_ in models.parts(kind):
                if shape not in sofas.SHAPES or shape in found:
                    continue
                found.add(shape)
                with self.subTest(shape=shape):
                    generate = room_mesh.GENERATORS[shape]
                    points, faces = generate(shape, size, draft=True)
                    self.assertTrue(np.isfinite(points).all())
                    edges = {(a,b) for face in faces for a,b in zip(face, face[1:]+face[:1])}
                    self.assertEqual(len(edges), 4*len(faces))
                    self.assertTrue(all((b,a) in edges for a,b in edges))
                    self.assertGreater(len(generate(shape, size, draft=False)[1]),len(faces))
        self.assertEqual(found,set(sofas.SHAPES))

    def test_throws_span_each_seat_and_arm(self):
        for kind in throws.SOFAS:
            _,_,width,depth,height,_ = models.MODELS[kind]
            _,_,_,seat = pillows.seat(data.model(kind,0,0))
            for drape in throws.OPTIONS['drape'][1]:
                with self.subTest(kind=kind, drape=drape):
                    points,faces,_ = throws.mesh('Plain knit', drape, kind=kind)
                    points = np.asarray(points)
                    x,y,z = points.T
                    self.assertGreater(z.min(), 0)
                    self.assertLessEqual(abs(x).max(), width/2+.139)
                    self.assertLessEqual(abs(y).max(), depth/2+.131)
                    # Neither triangle of a quad should turn inside out at a bend.
                    a,b,c,d = points[np.asarray(faces)].transpose(1,0,2)
                    n,m = np.cross(b-a,c-a),np.cross(c-a,d-a)
                    self.assertTrue((np.sum(n*m,axis=1)>0).all())
                    if drape not in ('Folded on seat','Back runner'):
                        self.assertLess(z.min(), .166)
                    if drape in ('Over back','Back runner'):
                        self.assertGreater(z.max(), height)
                        self.assertLess(z.max(), height+.07)
                        if drape=='Back runner':
                            self.assertGreater(z.min(), seat)
                            self.assertGreater(np.ptp(x),.48*width)
                    elif drape in throws.CASCADES:
                        side = -1 if drape=='Left cascade' else 1
                        self.assertGreater(z.max(), height-.03)  # Sloping camelback
                        self.assertGreater(side*x[z>height-.1].mean(), .15)
                        self.assertLess(y.min(), 0.)
                    elif drape=='Folded on seat':
                        self.assertAlmostEqual(z.min(),seat,delta=.018)
                        self.assertGreater(np.ptp(z), .04)
                        self.assertLess(z.max(),seat+.1)
                        self.assertGreater(y.min(),-depth/2)
                    elif drape=='Across seat':
                        self.assertAlmostEqual(z.max(),seat,delta=.07)
                    elif drape=='Loose on seat':
                        self.assertGreater(z.max(),seat+.03)
                        self.assertLess(z.max(),seat+.13)
                        self.assertGreater(np.ptp(throws._cloth(kind,drape,False)[0][-1,:,2]),.1)
                    else:
                        side = -1 if drape=='Left arm' else 1
                        self.assertGreater((x*side).min(),0.)
                        self.assertGreater((x*side).max(), width/2)
                        self.assertGreater(z.max(),seat+.09)

    def test_cascades_follow_different_front_edges(self):
        for kind, long, short in [('sectional','Right cascade','Left cascade'),
                                  ('recliner','Left cascade','Right cascade')]:
            with self.subTest(kind=kind):
                def front(drape):
                    return np.asarray(throws.mesh('Stripes',drape,kind=kind)[0])[:,1].min()
                self.assertLess(front(long),front(short)-.4)

    def test_chaise_and_footrest_have_real_depth(self):
        for kind, side in [('sectional',1), ('recliner',-1)]:
            item = data.model(kind,0,0,throw='None')
            pts = room_view.furniture(item,0)[:,:9].reshape(-1,3)
            along = pts[:,0]*side
            self.assertLess(pts[along>0,1].min(), -item['d']*.47)
            self.assertGreater(pts[along<0,1].min(), -item['d']*.24)
