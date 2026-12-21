"""The navigation path must share geometry, lighting and picking with the final draft."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from concurrent.futures import ThreadPoolExecutor
import unittest

import numpy as np
from PySide6.QtGui import QImage

import room_data as data
import room_look
import room_view as view


def colors(image):
    rgba=image.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(rgba.constBits(),np.uint8).reshape(
        image.height(),image.width(),4)[:,:,:3].astype(float)


class Navigation(unittest.TestCase):
    def setUp(self):
        if not view._renderer().interactive:
            self.skipTest('Requires the current placement renderer')
        self.room=data.default_room(False)
        self.room['objects']=[data.model('desk',3.5,3),
                              data.model('hourglass',3.4,3,z=.75,support=[0,0]),
                              data.model('tablelamp',3.85,3,z=.75,support=[0,0])]
        self.room['cameras'][0].update(x=3.5,y=1.9,z=1.1,tx=3.5,ty=3,tz=.92,lens=42)
        self.cache=view.ViewCache()

    def shot(self, mode='camera', yaw=-65, motion=True, cache=None):
        projection=view.Projection(self.room,mode,399,251,yaw=yaw)
        return view.draw(self.room,projection,mode,cache=self.cache if cache is None else cache,
                         motion=motion)

    def test_world_cache_and_cutaway(self):
        self.shot()
        world=self.cache.scene
        self.room['cameras'][0]['tx']+=.2
        self.room['exposure']+=.1
        self.shot(motion=False)
        self.assertIs(self.cache.scene,world)
        for yaw in (-65,45,122):
            image,ids=self.shot('orbit',yaw)
            self.assertIs(self.cache.scene,world)
            fresh,picks=self.shot('orbit',yaw,cache=view.ViewCache())
            self.assertEqual(image,fresh)
            np.testing.assert_array_equal(ids,picks)
        self.room['azimuth']+=10
        self.shot()
        self.assertIsNot(self.cache.scene,world)
        world=self.cache.scene
        self.room['objects'][2]['x']+=.1
        self.shot()
        self.assertIsNot(self.cache.scene,world)

    def test_idle_worker_and_navigation_share_only_immutable_inputs(self):
        fast,ids=self.shot()
        settled,picks=self.shot(motion=False)
        np.testing.assert_array_equal(ids,picks)
        self.assertGreater((ids==1).sum(),500)
        self.assertLess(np.mean(np.abs(colors(fast)-colors(settled))),12)
        copies=[self.cache.fork() for _ in range(2)]
        with ThreadPoolExecutor(2) as pool:
            frames=[pool.submit(self.shot, motion=i==0,cache=c) for i,c in enumerate(copies)]
            self.assertEqual(frames[0].result()[0],fast)
            self.assertEqual(frames[1].result()[0],settled)
        self.cache.clear()
        self.assertIsNone(self.cache.scene)
        self.assertIsNotNone(copies[1].scene)

    def test_motion_grade_tracks_stock(self):
        image,_=self.shot()
        for stock in room_look.STOCKS:
            room=dict(self.room,look=stock,grade=.87)
            fast=colors(view.grade_motion(image.copy(),room))
            full=colors(room_look.grade(image,room))
            # Only fixed film grain and rounding differ.
            self.assertLess(np.abs(fast-full).mean(),2.)

    def test_foil_detail_and_triangle_budget(self):
        shelf=data.model('gothic',3.5,4,rows=['tomes']*6)
        mesh=view.furniture(shelf,0)
        spines=mesh[mesh[:,14]==36]
        self.assertGreater(len(spines),100)
        tags=spines[:,15:].copy().view(np.int8).reshape(-1,3,4)
        self.assertTrue({4,5,6}.issubset(set(tags[:,0,3])))
        self.assertEqual(set(tags[:,2,3]),{-3,-2,-1,1,2,3})
        self.assertLess(len(mesh),15000)
