"""Placement prints must keep their crop, orientation and color at both speeds."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

import room_data as data
import room_view as view


def reference(name, start, extent, width, height):
    source = view.exterior(name)
    image = source.copy(round(start*source.width()), 0, round(extent*source.width()), source.height())
    image = image.scaled(width,height,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
    image = image.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(image.constBits(),np.uint8).reshape(height,width,4)[:,:,:3].astype(float)


class PrintTests(unittest.TestCase):
    def setUp(self):
        if not view._renderer().interactive:
            self.skipTest('Requires the current placement renderer')
        self.room = data.default_room(False)
        self.room.update(sun=0)
        self.camera = self.room['cameras'][0]

    def shot(self, motion):
        p = view.Projection(self.room,'camera',720,480)
        image,ids = view.draw(self.room,p,'camera',motion=motion)
        rgb = np.frombuffer(image.constBits(),np.uint8).reshape(*ids.shape,4)[:,:,2::-1]
        return rgb.astype(float),ids,p

    def test_framed_landscape_uses_fine_detail(self):
        self.room['objects'] = [data.model('art',3.5,3,z=.8)]
        self.camera.update(x=3.5,y=1.5,z=1.19,tx=3.5,ty=3,tz=1.19,lens=42)
        for motion in (False, True):
            image,_,p = self.shot(motion)
            left,top = map(round,p.screen(3.5-.468,3-.0155,1.19+.2925))
            crop = image[top:-top,left:-left]
            target = reference('highlands',.05,.90,crop.shape[1],crop.shape[0])
            # Compare fine detail independently of changes in light levels.
            gradients = [np.diff(a.mean(axis=2),axis=1).ravel() for a in (crop,target)]
            self.assertGreater(np.corrcoef(*gradients)[0,1],.55)

    def test_atlas_hemispheres(self):
        self.room['objects'] = [data.model('atlas',3.5,3,z=.8)]
        self.camera.update(x=3.5,y=2.99,z=1.48,tx=3.5,ty=3,tz=.84,lens=42)
        for motion in (False, True):
            image,_,p = self.shot(motion)
            for side in (-1,1):
                centre = 3.5+side*.104
                left,top = map(round,p.screen(centre-.09,3+.0995,.845))
                right,bottom = map(round,p.screen(centre+.09,3-.0995,.845))
                crop = image[top:bottom,left:right]
                target = reference('globe',0 if side<0 else .5,.5,right-left,bottom-top)
                # Red minus green separates the continents from the oceans.
                masks = [(a[:,:,0]-a[:,:,1]).ravel() for a in (crop,target)]
                self.assertGreater(np.corrcoef(*masks)[0,1],.75)

    def test_globe_dye_does_not_change_picking(self):
        item = data.model('globe',3.5,3,z=.8,color='#1843f6')
        self.room['objects'] = [item]
        self.camera.update(x=3.5,y=2.3,z=1.144,tx=3.5,ty=3,tz=1.144,lens=37)
        blue,ids,_ = self.shot(False)
        item['color'] = '#fc1722'
        red,picks,_ = self.shot(False)
        np.testing.assert_array_equal(ids,picks)
        dyed = (red[:,:,0]-blue[:,:,0]>25) & (blue[:,:,2]-red[:,:,2]>25)
        self.assertGreater(dyed.sum(),10000)
        self.assertFalse(dyed[ids!=0].any())
