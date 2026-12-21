"""User-cut rugs keep their outline across poses, saves and floor edits."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import unittest

import room_data as data
import room_rugs as rugs
import room_surfaces as surfaces


class RugOutlineTests(unittest.TestCase):
    def setUp(self):
        self.room = data.default_room(False)
        self.rug = data.model('rug',3.,2.5,w=4.,d=3.)
        self.room['objects'] = [self.rug]

    def assertPointsClose(self, actual, expected):
        self.assertEqual(len(actual),len(expected))
        for (x,y),(u,v) in zip(actual,expected):
            self.assertAlmostEqual(x,u)
            self.assertAlmostEqual(y,v)

    def test_world_edit_at_angle_is_local_and_serializable(self):
        rug = self.rug
        rug['angle'] = 39
        local = [(-1,-1),(1,-1),(1.2,0),(.8,.75),(-1,.75)]
        points = [surfaces.world(rug,*p) for p in local]
        rugs.set_outline(rug,points[::-1])
        self.assertEqual(rug['angle'],39)
        self.assertAlmostEqual(rug['w'],2.2)
        self.assertAlmostEqual(rug['d'],1.75)
        self.assertPointsClose(rugs.outline(rug),points)
        self.assertEqual(data.editable(json.loads(json.dumps(self.room))),self.room)
        stored = deepcopy(rug['rug_outline'])
        rugs.dress(rug,'Cypress')
        rug.update(x=3.4,y=2.,angle=-54)
        rugs.transform(rug,(1,1),surfaces.world(rug,1,.5),surfaces.world(rug,1.5,.7))
        self.assertEqual(stored,rug['rug_outline'])
        expected = [surfaces.world(rug,u*rug['w'],v*rug['d']) for u,v in stored]
        self.assertPointsClose(rugs.outline(rug),expected)
        rug.pop('rug_outline')
        self.assertEqual(len(rugs.outline(rug)),4)
        self.assertAlmostEqual(data.area(rugs.outline(rug)),rug['w']*rug['d'])

    def test_ears_preserve_concave_shape_and_midpoints(self):
        # The inner returns are collinear with other corners, and every edge
        # includes five extra points editable without changing its shape.
        ring = [(1,1),(5,1),(5,4),(4,4),(4,2),(2,2),(2,4),(1,4)]
        points = [(x+(u-x)*k/6,y+(v-y)*k/6)
                  for (x,y),(u,v) in zip(ring,ring[1:]+ring[:1]) for k in range(6)]
        rugs.set_outline(self.rug,points)
        actual = rugs.outline(self.rug)
        self.assertPointsClose(actual,points)
        faces = rugs.triangles(tuple(map(tuple,self.rug['rug_outline'])))
        self.assertEqual(len(faces),len(points)-2)
        self.assertEqual({i for tri in faces for i in tri},set(range(len(points))))
        areas = [data.area([actual[i] for i in tri]) for tri in faces]
        self.assertGreater(min(areas),0)
        self.assertAlmostEqual(sum(areas),data.area(ring))

    def test_malformed_data_and_invalid_edits(self):
        before = deepcopy(self.rug)
        for bad in ([(1,1),(2,2)],[(1,1),(1,1),(2,4),(2,2)],[(1,1),(5,1),(3,1),(1,4)],
                    [(1,1),(5,1),(2,4),(2,0),(5,4),(1,4)],
                    [(1,1),(4,1),(4,3),(2,1),(1,3)],[(0,0),(1,1),(2,2)],
                    [(1,1),(float('nan'),2),(2,4)],[(0,0)]*49):
            with self.subTest(points=bad),self.assertRaises(ValueError):
                rugs.set_outline(self.rug,bad)
            self.assertEqual(self.rug,before)
        valid = [[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]]
        for bad in (None,{},[],valid[::-1],valid+[[0,.7]],[[0,0],[.3,0],[.2,.3]],
                    [*valid[:3],[True,.5]],[*valid[:3],[-.5,float('inf')]],
                    [valid[0],valid[2],valid[1],valid[3]],valid*13):
            with self.subTest(saved=bad),self.assertRaises(ValueError):
                data.validate(dict(self.room,objects=[dict(self.rug,rug_outline=bad)]))
        with self.assertRaises(ValueError):
            data.validate(dict(self.room,objects=[data.model('lamp',2,2,rug_outline=valid)]))

    def test_notch_fits_room_without_covering_outside_floor(self):
        self.room['outline'] = [[0,0],[6,0],[6,2],[2,2],[2,5],[0,5]]
        points = [(.2,.2),(5.8,.2),(5.8,1.9),(1.9,1.9),(1.9,4.8),(.2,4.8)]
        rugs.set_outline(self.rug,points)
        self.assertFalse(data.contains(self.room['outline'],self.rug['x'],self.rug['y']))
        rugs.check_position(self.room,self.rug)
        # Every control point is still inside but this diagonal cuts the wall.
        vertices = points[:3]+points[4:]
        rugs.set_outline(self.rug,vertices)
        with self.assertRaisesRegex(ValueError,'inside'):
            rugs.check_position(self.room,self.rug)

    def test_clearance_uses_both_actual_footprints(self):
        rugs.set_outline(self.rug,[(1,1),(5,1),(5,2),(2,2),(2,4),(1,4)])
        for kind,gap in (('sofa',.12),('fireplace',.25),('rug',.03)):
            other = data.model(kind,3.5,2.4+gap,w=1.,d=.8)
            self.room['objects'] = [self.rug,other]
            with self.subTest(kind=kind):
                rugs.check_position(self.room,self.rug)
                if kind=='rug':
                    rugs.check_position(self.room,other)
                other['y'] -= .005
                with self.assertRaises(ValueError):
                    rugs.check_position(self.room,self.rug)
                other.update(x=1.5,y=2.5,w=.1,d=.1)
                with self.assertRaises(ValueError):
                    rugs.check_position(self.room,self.rug)

    def test_corner_overshoot_stops_at_wall_without_moving_other_points(self):
        before = deepcopy(self.rug)
        points = rugs.outline(self.rug)
        points[2] = (9.,4.)
        rugs.set_outline(self.rug,points)
        self.assertIn('inside',rugs.constrain_drag(self.room,self.rug,before))
        clipped = rugs.outline(self.rug)
        self.assertAlmostEqual(clipped[2][0],7.-.035,delta=.002)
        self.assertPointsClose(clipped[:2]+clipped[3:],points[:2]+points[3:])
        rugs.check_position(self.room,self.rug)

    def test_cutting_out_and_restoring_floor_support(self):
        table = data.model('table',3.5,3.,z=.018)
        candle = data.model('candle',3.5,3.,z=.408,support=[1,0])
        inside = data.model('chair',1.5,2.5,z=.018)
        self.room['objects'].extend([table,candle,inside])
        before = deepcopy(self.room)
        rugs.set_outline(self.rug,[(1,1),(5,1),(5,2),(2,2),(2,4),(1,4)])
        rugs.settle(self.room,before)
        self.assertAlmostEqual(table['z'],0.)
        self.assertAlmostEqual(candle['z'],.39)
        self.assertAlmostEqual(inside['z'],.018)
        before = deepcopy(self.room)
        self.rug.pop('rug_outline')
        rugs.settle(self.room,before)
        self.assertAlmostEqual(table['z'],.018)
        self.assertAlmostEqual(candle['z'],.408)
        self.assertAlmostEqual(inside['z'],.018)
