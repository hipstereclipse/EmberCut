"""Round wall geometry and topology checks without Qt or Blender."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import math
import unittest

import room_curves as curves


def rectangle(bends=None, width=4, depth=4):
    return dict(outline=[[0,0],[width,0],[width,depth],[0,depth]], curves=bends or {})


class RoundWallTests(unittest.TestCase):
    def test_straight_edges_and_loop(self):
        room = rectangle()
        del room['curves']
        self.assertEqual(curves.boundary(room),room['outline'])
        self.assertEqual(curves.curve_point(room,3,.25),[0,3])
        self.assertEqual(curves.limit(room,0),2)
        self.assertEqual(curves.bulge(room,0,20,-.75),.75)
        self.assertEqual(curves.bulge(room,3,1,1),-1)
        self.assertEqual(curves.bulge(room,2,0,5),1)
        curves.validate_curves(room)

    def test_circle_geometry_and_winding(self):
        for s in (.0000001,.5,2,-.5,-2):
            room = rectangle({'0':s})
            before = deepcopy(room)
            curves.validate_curves(room)
            self.assertEqual(curves.curve_point(room,0),[2,-s])
            points = curves.boundary(room)
            pieces = curves.segments(room)
            self.assertEqual(points,[p for _,p,_ in pieces])
            self.assertEqual(points[1:]+points[:1],[p for _,_,p in pieces])
            self.assertEqual([i for i,_,_ in pieces[-3:]],[1,2,3])
            self.assertIn([2,-s],points)
            lengths = [math.dist(p,q) for i,p,q in pieces if i == 0]
            self.assertAlmostEqual(min(lengths),max(lengths),places=9)
            radius = (4+s*s)/(2*s)
            for i,p,_ in pieces:
                if i == 0:
                    self.assertAlmostEqual(math.dist((2,radius-s),p),abs(radius),places=7)
            self.assertEqual(room,before)

    def test_diagonal_drag_round_trip(self):
        room = dict(outline=[[0,0],[3,4],[-1,7],[-4,3]],curves={'0':1.25})
        middle = curves.curve_point(room,0)
        self.assertAlmostEqual(curves.bulge(room,0,*middle),1.25)
        self.assertAlmostEqual(curves.bulge(room,0,middle[0]+3,middle[1]+4),1.25)
        self.assertEqual(curves.curve_point(room,0,0),[0,0])
        self.assertEqual(curves.curve_point(room,0,1),[3,4])
        curves.validate_curves(room)

    def test_four_consecutive_quarters_of_one_circle(self):
        room = rectangle({str(i):2*(math.sqrt(2)-1) for i in range(4)})
        curves.validate_curves(room)
        for point in curves.boundary(room):
            self.assertAlmostEqual(math.dist((2,2),point),math.sqrt(8))

    def test_curves_must_not_touch_or_cross(self):
        for bends,depth in (({'0':-2,'2':-2},4), ({'0':-1.8,'1':-1.8},4),
                            ({'0':-1.2,'2':-1.1},2.1)):
            with self.subTest(bends=bends), self.assertRaisesRegex(ValueError,'crossing'):
                curves.validate_curves(rectangle(bends,depth=depth))

    def test_analytic_tangency_between_samples(self):
        # The top wall y = .75 x + 1 touches the radius-2 arc at (.8,1.6).
        # A plain chord intersection check would miss it.
        room = rectangle({'0':-2})
        room['outline'][3] = [0,1]
        self.assertNotIn([.8,1.6],curves.boundary(room))
        with self.assertRaisesRegex(ValueError,'touching'):
            curves.validate_curves(room)
        room['outline'][3][1] += .0001
        curves.validate_curves(room)

    def test_area_and_complexity(self):
        with self.assertRaisesRegex(ValueError,'floor'):
            curves.validate_curves(rectangle({'0':-.5},width=1,depth=1))
        # A control polygon with 40 deep bends needs too many subdivisions.
        poly = [[80*math.cos(i*math.tau/40),80*math.sin(i*math.tau/40)] for i in range(40)]
        with self.assertRaisesRegex(ValueError,'depth'):
            curves.validate_curves(dict(outline=poly,curves={str(i):6 for i in range(40)}))

    def test_invalid_curve_records(self):
        for bends in (None, [], 1, True, {'0':False}, {0:1}, {'01':1}, {'4':1},
                      {'-1':1}, {'1':'1'}, {'0':math.nan}, {'0':math.inf}, {'0':-2.001},
                      {'0':2.01}, {'0':10**400}):
            room = rectangle()
            room['curves'] = bends
            with self.subTest(bends=bends), self.assertRaises(ValueError):
                curves.validate_curves(room)


if __name__ == '__main__':
    unittest.main()
