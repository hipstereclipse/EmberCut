"""Check the shared deck geometry and placing furniture inside the guards."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from copy import deepcopy
from itertools import product
import unittest

import numpy as np

import room_balconies as balconies
import room_data as data
from room_mesh import GENERATORS
from room_models import decor_options, parts
import room_stairs as stairs
import room_surfaces as surfaces
from room_view import furniture


class BalconyTests(unittest.TestCase):
    def test_joinery_is_closed_and_wound_outwards(self):
        for kind in balconies.MODELS:
            for draft in (True, False):
                for shape, _, size, *_ in parts(kind, detail=not draft):
                    if shape not in balconies.SHAPES:
                        continue
                    with self.subTest(shape=shape, draft=draft):
                        points, faces, flags = GENERATORS[shape](shape, size, draft=draft)
                        self.assertEqual(len(flags), len(faces))
                        a,b,c,d = np.asarray(points)[faces].transpose(1,0,2)
                        one,two = np.cross(b-a,c-a), np.cross(c-a,d-a)
                        self.assertTrue((np.sum(one*two, axis=1)>0).all())
                        self.assertGreater(np.sum(a*(one+two)), 0)
                        edges = Counter((i,j) for face in faces
                                        for i,j in zip(face, face[1:]+face[:1]))
                        self.assertTrue(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()))

    def test_landing_opening_and_continuous_guard(self):
        for kind, (_, _, w, d, h, _) in balconies.MODELS.items():
            for access in balconies.OPTIONS['access'][1]:
                with self.subTest(kind=kind, access=access):
                    base = data.model(kind, 0, 0, z=0, access=access)
                    points = furniture(base, 3)[:,:9].reshape(-1,3)
                    self.assertAlmostEqual(points[:,2].max(), h, places=4)
                    floor = points[np.isclose(points[:,2], balconies.DECK)]
                    self.assertAlmostEqual(floor[:,1].min(), -d/2, places=5)
                    front = points[(points[:,1]<-d/2+.18) &
                                   (points[:,2]>balconies.DECK+.001)]
                    clear = 2*np.min(abs(front[:,0]))
                    center = 0 if kind=='balcony_twin' else balconies.gap(kind,access)
                    self.assertAlmostEqual(clear, center, delta=.05)
                    self.assertAlmostEqual(surfaces.heights(base)[0], balconies.DECK)

    def test_twin_landings(self):
        kind = 'balcony_twin'
        self.assertEqual(balconies.MODELS[kind][2:4],(8.8,1.85))
        for access,width in (('Stair opening',1.4),('Wide opening',1.9),('Continuous',0)):
            for style in balconies.OPTIONS['railing'][1]:
                with self.subTest(access=access,style=style):
                    base = data.model(kind,0,0,z=0,access=access,railing=style)
                    spans = []
                    for shape,(x,y,z),(w,d,h),*_ in parts(kind,decor=decor_options(base)):
                        if shape.startswith(('rail_grip_', 'rail_tube_')) and y<-.8:
                            spans.append((x-w/2,x+w/2))
                    spans.sort()
                    holes = []
                    for (_,right),(left,_) in zip(spans,spans[1:]):
                        self.assertGreaterEqual(left-right,-1.e-7)
                        if left-right>1.e-7:
                            holes.append((right+left)/2)
                    np.testing.assert_allclose(holes,[-2.90,2.90] if width else [])
                    # Include the post feet and scrolls when checking clearance.
                    tris = furniture(base,3)[:,:9].reshape(-1,3,3)
                    front = tris[(tris[:,:,1].max(axis=1)<-.75) &
                                 (tris[:,:,2].max(axis=1)>balconies.DECK+.001),:,0]
                    for x in holes:
                        lo,hi = front.min(axis=1),front.max(axis=1)
                        self.assertTrue(((hi<=x-width/2)|(lo>=x+width/2)).all())
                        self.assertAlmostEqual(lo[lo>x].min()-hi[hi<x].max(),width,delta=.04)

    def test_scaled_foyer_exits_touch_both_landings(self):
        for move_stair in (True,False):
            stair = data.model('imperial',0,0,w=6.48)
            deck = data.model('balcony_twin',0,0,w=9.68)
            surfaces.join_landing(stair,deck,move_stair=move_stair)
            scale = deck['w']/8.8
            self.assertAlmostEqual(scale,1.1 if move_stair else .9)
            treads = furniture(stair,0)[:,:9].reshape(-1,3)
            floor = furniture(deck,1)[:,:9].reshape(-1,3)
            front = floor[:,1].min()
            self.assertAlmostEqual(treads[:,1].max(),front,places=5)
            exits = treads[np.isclose(treads[:,1],front) &
                           np.isclose(treads[:,2],surfaces.heights(deck)[0]),0]
            for side in (-1,1):
                edges = exits[side*exits>0]*side
                np.testing.assert_allclose([edges.min(),edges.max()],np.array([2.2,3.6])*scale)

    def test_rotated_twin_stairs_match_both_openings(self):
        for kind,move_stair in product(stairs.TWIN,(True,False)):
            with self.subTest(kind=kind,move_stair=move_stair):
                stair = data.model(kind,2,-4,67,h=4.)
                deck = data.model('balcony_twin',-8,5,-165,z=2.51,w=7.32,access='Continuous')
                surfaces.join_landing(stair,deck,move_stair=move_stair)
                offset,width = stairs.exit_edge(stair)
                scale = deck['w']/balconies.MODELS[deck['kind']][2]
                self.assertAlmostEqual(width,balconies.gap(deck['kind'],deck['access'])*scale)
                self.assertAlmostEqual(stair['z']+stair['h']-stairs.GUARD,surfaces.heights(deck)[0])
                for side in (-1,1):
                    exit_point = surfaces.world(stair,side*offset,stair['d']/2)
                    entrance = surfaces.world(deck,side*balconies.TWIN_OFFSET*scale,-deck['d']/2)
                    np.testing.assert_allclose(exit_point,entrance)

    def test_drag_around_front_corner_stays_near_cursor(self):
        for kind in ('balcony_bay','balcony_bow'):
            w,d = balconies.MODELS[kind][2:4]
            for side in (-1,1):
                u,v,scale = balconies.fit(kind,w,d,side*.4*w,-.33*d,.52,.52)
                self.assertEqual(scale,1.)
                self.assertGreater(u*side,1.)
                self.assertLess(v,0)
                np.testing.assert_allclose(balconies.fit(kind,w,d,u,v,.52,.52),(u,v,1.))

    def test_scaled_decks_keep_children_on_boards(self):
        for kind in balconies.MODELS:
            for u,v in product((-5,5),repeat=2):
                with self.subTest(kind=kind, corner=(u,v)):
                    base = data.model(kind, 5, 4, 30, z=1.2)
                    chair = data.model('chair', 0, 0, 75)
                    room = dict(objects=[base,chair])
                    surfaces.attach(room,chair,0,0,*surfaces.world(base,u,v),fit=True)
                    before = deepcopy(room)
                    base.update(w=1.7,d=.84,h=1.56,z=1.9,angle=104)
                    surfaces.follow(room,before)
                    self.assertAlmostEqual(chair['angle'],149)
                    self.assertAlmostEqual(chair['z'],1.9+balconies.DECK*1.56/1.70)
                    poly = balconies.outline(kind,base['w'],base['d'])
                    for a,b in product((-.5,.5),repeat=2):
                        corner = surfaces.world(chair,a*chair['w'],b*chair['d'])
                        self.assertTrue(data.contains(poly, *surfaces.local(base,*corner)))
