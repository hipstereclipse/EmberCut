"""Draping in normalized GLB coordinates, independent of face density."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import numpy as np

from room_throws import IMPORTED, mesh
from room_throw_fit import fit


def _sofa(seat, back=.11):
    # Wide, flat surfaces with no interior vertices and asymmetric arms.
    def panel(left, right, front, back, height):
        p = np.array([[left,front,height], [right,front,height],
                      [right,back,height], [left,back,height]])
        return p[[[0,1,2], [2,3,0]]]
    return np.vstack([panel(-.5,.5,-.5,.5,seat), panel(-.5,.5,back,.5,1.),
                      panel(-.5,-.412,-.47,.5,.78), panel(.412,.5,-.47,.5,.68)])


class ImportedThrowTests(unittest.TestCase):
    def test_fit_maps_folded_cloth_onto_cushions(self):
        for detail in (False, True):
            v, _, _ = mesh('Tartan', 'Over back', detail)
            for height in (.34, .56):
                with self.subTest(height=height, detail=detail):
                    fitted = fit(v, _sofa(height), 'Over back', 'Front')
                    self.assertEqual(fitted.shape, (len(v), 3))
                    self.assertTrue(np.isfinite(fitted).all())
                    _, y, z = fitted.T
                    seat = z[(y > -.38) & (y < -.08)]
                    self.assertTrue(len(seat))
                    self.assertGreater(seat.min(), height)
                    self.assertLess(seat.max(), height+.05)
                    self.assertGreater(z.max(), 1.)
                    self.assertGreater(y.max(), .5)
                    self.assertLess(y.min(), -.5)
                    self.assertGreater(z.min(), 0.)
                    self.assertLess(z.min(), .12)

    def test_arm_height_and_back_cushion_clearance(self):
        for drape, sign, arm in [('Left arm',-1,.78), ('Right arm',1,.68)]:
            v, _, _ = mesh('Plain knit', drape)
            x,y,z = fit(v, _sofa(.43), drape, 'Front').T
            self.assertLess(y.max(), .11)
            self.assertGreater((x*sign).max(), .5)
            self.assertGreater(z.max(), arm)
            self.assertLess(z.max(), arm+.05)

    def test_cascades_span_back_seat_and_front(self):
        for drape, side in [('Left cascade', -1), ('Right cascade', 1)]:
            with self.subTest(drape=drape):
                v, _, _ = mesh('Chevron', drape)
                x,y,z = fit(v, _sofa(.39), drape, 'Front').T
                self.assertGreater(side*x.mean(), .05)
                self.assertGreater(y.max(), .5)
                self.assertGreater(z.max(), 1.)
                self.assertGreater(z[(y > -.38) & (y < -.08)].min(), .39)
                self.assertLess(y.min(), -.5)
                self.assertGreater(z.min(), 0.)
                self.assertLess(z.min(), .15)

    def test_loose_folds_turn_smoothly_over_a_sharp_edge(self):
        for detail in (False, True):
            v, faces, _ = mesh('Windowpane', 'Loose on seat', detail)
            points = fit(v, _sofa(.46), 'Loose on seat', 'Front')*[2.36,.96,.89]
            # Both triangles of every quad should face the same way even
            # where the angled hem and a pleat cross the cushion lip.
            a,b,c,d = points[np.asarray(faces)].transpose(1,0,2)
            n,m = np.cross(b-a,c-a), np.cross(c-a,d-a)
            self.assertTrue((np.sum(n*m,axis=1) > 0).all())

    def test_short_placements_stay_on_their_own_cushion(self):
        for detail in (False, True):
            with self.subTest(detail=detail):
                v, _, _ = mesh('Tartan', 'Back runner', detail)
                x,y,z = fit(v, _sofa(.51), 'Back runner', 'Front').T
                self.assertGreater(np.ptp(x), .5)
                self.assertGreater(y.max(), .5)
                self.assertLess(y.min(), .11)
                self.assertGreater(z.max(), 1.)
                self.assertGreater(z.min(), .51)

                v, _, _ = mesh('Stripes', 'Folded on seat', detail)
                # Even a shallow deck should hold all three layers.
                x,y,z = fit(v, _sofa(.37, back=-.18), 'Folded on seat', 'Front').T
                self.assertLess(y.max(), -.18)
                self.assertGreater(y.min(), -.5)
                self.assertGreater(z.min(), .37)
                self.assertLess(z.max(), .49)
                self.assertAlmostEqual(np.ptp(z), np.ptp(np.asarray(v)[:,2])/.89)

                v, _, _ = mesh('Plain knit', 'Loose on seat', detail)
                x,y,z = fit(v, _sofa(.53), 'Loose on seat', 'Front').T
                self.assertLess(y.min(), -.5)
                self.assertLess(y.max(), 0.)
                self.assertGreater(z.max(), .53)
                self.assertGreater(z.min(), 0.)
                self.assertLess(z.min(), .15)

    def test_all_seat_orientations(self):
        sofa = _sofa(.46)
        for drape in IMPORTED['drape'][1]:
            v, _, _ = mesh('Stripes', drape)
            front = fit(v, sofa, drape, 'Front')
            if drape == 'Across seat':
                self.assertAlmostEqual(front[:,2].max(), .48, delta=.025)
            for turns, side in enumerate(('Front', 'Right', 'Back', 'Left')):
                rotation = np.linalg.matrix_power([[0,1,0],[-1,0,0],[0,0,1]], turns)
                with self.subTest(drape=drape, side=side):
                    fitted = fit(v, sofa@rotation, drape, side)
                    np.testing.assert_allclose(fitted, front@rotation, atol=1e-8)
                    proxy = fit(v, None, drape, side)
                    np.testing.assert_allclose(proxy, (np.array(v)/[2.36,.96,.89])@rotation)
