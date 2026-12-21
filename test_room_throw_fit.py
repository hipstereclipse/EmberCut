"""Draping in normalized GLB coordinates, independent of face density."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import numpy as np

from room_throws import mesh
from room_throw_fit import fit


def _sofa(seat):
    # Wide, flat surfaces with no interior vertices and asymmetric arms.
    def panel(left, right, front, back, height):
        p = np.array([[left,front,height], [right,front,height],
                      [right,back,height], [left,back,height]])
        return p[[[0,1,2], [2,3,0]]]
    return np.vstack([panel(-.5,.5,-.5,.5,seat), panel(-.5,.5,.11,.5,1.),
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

    def test_all_seat_orientations(self):
        sofa = _sofa(.46)
        v, _, _ = mesh('Stripes', 'Across seat')
        front = fit(v, sofa, 'Across seat', 'Front')
        self.assertAlmostEqual(front[:,2].max(), .48, delta=.025)
        for turns, side in enumerate(('Front', 'Right', 'Back', 'Left')):
            rotation = np.linalg.matrix_power([[0,1,0],[-1,0,0],[0,0,1]], turns)
            with self.subTest(side=side):
                fitted = fit(v, sofa@rotation, 'Across seat', side)
                np.testing.assert_allclose(fitted, front@rotation, atol=1e-8)
                proxy = fit(v, None, 'Across seat', side)
                np.testing.assert_allclose(proxy, (np.array(v)/[2.36,.96,.89])@rotation)
