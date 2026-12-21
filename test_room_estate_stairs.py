"""Estate stair geometry, route symmetry and gallery alignment."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
import unittest

import numpy as np

import room_balconies as balconies
import room_data as data
import room_models as models
import room_stairs as stairs
import room_surfaces as surfaces
from room_view import furniture


class EstateStairs(unittest.TestCase):
    def test_horseshoe_has_two_complete_mirrored_flights_and_an_open_portal(self):
        for count in (8,19,28):
            stair = data.model('horseshoe',0,0,steps=count,runner='None')
            parts = models.parts('horseshoe',decor=models.decor_options(stair))
            caps = [(x,y,z+h/2) for shape,(x,y,z),(w,d,h),*_ in parts
                    if shape.startswith('winder_') or (shape=='box' and w==1.9 and .3<d<.4)]
            self.assertEqual(len(caps),2*count)
            left = sorted((y,-x,z) for x,y,z in caps if x<0)
            right = sorted((y,x,z) for x,y,z in caps if x>0)
            np.testing.assert_allclose(left,right)
            rise = stair['h']-stairs.GUARD
            np.testing.assert_allclose([z for _,_,z in right],np.linspace(rise/count,rise,count))
            points = furniture(stair,0)[:,:9].reshape(-1,3)
            self.assertGreater(points[np.abs(points[:,0])<.55,2].min(),2.35)

    def test_palace_lands_in_both_wide_openings(self):
        for move in (True,False):
            stair = data.model('palace',0,0,w=6.93,steps=17)
            deck = data.model('balcony_twin',0,0,w=9.68)
            surfaces.join_landing(stair,deck,move_stair=move)
            self.assertEqual(deck['access'],'Wide opening')
            scale = 1.1 if move else .9
            self.assertAlmostEqual(deck['w'],8.8*scale)
            self.assertAlmostEqual(stair['w'],7.7*scale)
            seam = deck['y']-deck['d']/2
            points = furniture(stair,0)[:,:9].reshape(-1,3)
            self.assertAlmostEqual(points[:,1].max(),seam,places=5)
            level = surfaces.heights(deck)[0]
            xs = points[np.isclose(points[:,1],seam) & (abs(points[:,2]-level)<.009),0]
            gap = balconies.gap(deck['kind'],deck['access'])
            for side in (-1,1):
                end = side*xs[side*xs>0]
                target = (balconies.TWIN_OFFSET + np.array([-.5,.5])*gap)*scale
                np.testing.assert_allclose([end.min(),end.max()],target,atol=.009)
        with self.assertRaises(ValueError):
            surfaces.join_landing(stair,data.model('balcony_bay',0,0),move_stair=False)

    def test_barrel_vaults_and_arch_mouldings_are_closed(self):
        for draft in (False,True):
            for shape in ('landing_arch','arch_moulding'):
                points,faces,flags = stairs.mesh(shape,(1.52,.086,.82),draft)
                self.assertEqual(len(faces),len(flags))
                a,b,c,d = np.asarray(points)[faces].transpose(1,0,2)
                one,two = np.cross(b-a,c-a),np.cross(c-a,d-a)
                self.assertTrue((np.sum(one*two,axis=1)>0).all())
                self.assertGreater(np.sum(a*(one+two)),0)
                edges = Counter((i,j) for f in faces for i,j in zip(f,f[1:]+f[:1]))
                self.assertTrue(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()))
