"""Window dressing, projection, masks, private edits and serialization."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox

import nature
import room_data as data
import room_garden as garden
import room_outside
import room_render
import room_starters
import room_view
from room_sky_ui import SkyDialog, preview


class OutdoorLayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.room = data.default_room(False)
        self.view = room_view.Projection(self.room,'camera',480,270)

    def test_catalog_and_roundtrip(self):
        self.assertFalse(data.outdoor_plate(self.room))
        for key, item in nature.ITEMS.items():
            with self.subTest(key=key):
                obj = garden.create(key,self.view)
                garden.place(obj,self.view,.23,.12)
                room = dict(self.room,garden=[obj])
                self.assertEqual(data.editable(json.loads(json.dumps(room)))['garden'],room['garden'])
                self.assertTrue(data.outdoor_plate(room))
                self.assertTrue(data.outdoor_motion(room))
                rect, = garden.rectangles(obj,self.view,480,270)
                self.assertAlmostEqual(rect.center().x(),.73*480,delta=.02)
                self.assertAlmostEqual(rect.top()+rect.height()*item.get('ground',.965),.62*270,delta=.02)
                obj.update(state='still')
                self.assertFalse(data.outdoor_motion(room))
                self.assertTrue(data.outdoor_plate(room))
                self.assertTrue(nature.asset(key).is_file())

    def test_untrusted_settings_rejected(self):
        obj = garden.create('wildlife-fox',self.view)
        for field,bad in dict(key='../file',state='fly',season='fall',delay=7,angle=-1,
                              bearing=float('nan'),elevation=91,mirror=1,light='1').items():
            with self.subTest(field=field),self.assertRaises(ValueError):
                data.validate(dict(self.room,garden=[dict(obj,**{field:bad})]))
        for bad in (None,{},[{}],[obj]*(garden.LIMIT+1)):
            with self.assertRaises(ValueError):
                data.validate(dict(self.room,garden=bad))

    def test_window_mask_and_motion(self):
        ids = np.full((270,480),-1,np.int32)
        ids[:,240:] = 10
        animal = garden.create('wildlife-mallard',self.view)
        room = dict(self.room,garden=[animal])
        def render(seconds):
            image = QImage(480,270,QImage.Format_RGB32)
            image.fill(0xff776655)
            room_outside.fill(image,room,self.view,ids,room_view._renderer(),elapsed=seconds)
            return np.frombuffer(image.constBits(),np.uint32).reshape(270,480).copy()
        first = render(0)
        self.assertTrue(np.array_equal(first,render(6)))
        self.assertGreater(np.count_nonzero(first!=render(1.5)),20)
        self.assertTrue((first[:,240:]==0xff776655).all())
        animal.update(state='still')
        self.assertTrue(np.array_equal(render(0),render(3)))
        garden.place(animal,self.view,.28,.18)
        animal.update(state='drink')
        self.assertFalse(garden.visible(room['garden'],self.view,ids))
        with patch('nature.frame',side_effect=AssertionError('Rendered behind wall')):
            render(3)

    def test_season_and_exposure_affect_motion_and_cache(self):
        obj = garden.create('botany-maple', self.view)
        room = dict(self.room,garden=[obj])
        keys,images=set(),[]
        for season in ('winter','autumn'):
            obj['season'] = season
            images.append(preview(room,320,180,0))
            keys.add(room_render.fingerprint(room,320,180,0))
        self.assertNotEqual(*images)
        obj.update(light=.3)
        self.assertNotEqual(images[1],preview(room,320,180,0))
        keys.add(room_render.fingerprint(room,320,180,0))
        self.assertEqual(len(keys),3)

    def test_panorama_wrap_and_camera_direction(self):
        obj = garden.create('botany-birch',self.view)
        obj.update(bearing=270.,elevation=-5.,angle=15.)
        self.assertFalse(list(garden.rectangles(obj,self.view,480,270)))
        wrapped = list(garden.rectangles(obj,None,1024,512))
        self.assertEqual(len(wrapped),2)
        self.assertEqual({r.center().x() for r in wrapped},{0.,1024.})

    def test_window_placement_and_framed_starters(self):
        ids = np.zeros((270,480),np.int32)
        ids[42:182,331:430] = -1
        obj = garden.create('wildlife-fox',self.view,ids)
        self.assertTrue(garden.visible([obj],self.view,ids))
        for key,index in [('haiku',0),('haiku',1),('haiku',2),('gambit',3),('stillness',0)]:
            with self.subTest(key=key,index=index):
                room = room_starters.make(key)
                room.update(active=index,look='Neutral')
                cache={}
                framed=preview(room,320,180,0,cache)
                bare=preview(dict(room,garden=[]),320,180,0,cache)
                pixels=lambda im:np.frombuffer(im.constBits(),np.uint32).reshape(180,320)
                changed=pixels(framed)!=pixels(bare)
                self.assertGreater(changed.sum(),25)
                self.assertTrue((cache['ids'][changed]==-1).all())

    def test_layer_controls_are_private_and_reversible(self):
        original = deepcopy(self.room)
        with patch.object(SkyDialog,'pump',lambda self:None):
            d = SkyDialog(None,self.room,(1920,1080),12,garden=True)
            self.addCleanup(d.deleteLater)
            self.addCleanup(d.reject)
            def control(kind,title):
                return next(w for w in d.scroll.widget().findChildren(kind)
                            if w.accessibleName()==title)
            def choose(name,value):
                widget = control(QComboBox,name)
                widget.setCurrentText(value)
                self.assertEqual(widget.currentText(),value)
                widget.activated.emit(widget.currentIndex())
            choose('Outside library','Sugar maple')
            d.garden.add()
            choose('Season','Autumn')
            choose('Animation','Passing gust')
            tree, = d.room['garden']
            self.assertEqual((tree['key'],tree['season'],tree['state']),('botany-maple','autumn','gust'))
            old = d.pending[0]['garden'][0]
            d.photo.placed.emit(.24,.38)
            d.photo.scaled.emit(1)
            self.assertNotEqual(old['bearing'],tree['bearing'])
            self.assertGreater(tree['angle'],old['angle'])
            control(QDoubleSpinBox,'Brightness').setValue(.75)
            self.assertEqual(tree['light'],.75)
            choose('Outside library','Red fox')
            d.garden.add()
            d.garden.move(-1)
            self.assertEqual(d.room['garden'][0]['key'],'wildlife-fox')
            d.garden.move(0)
            choose('Animation','Hold still')
            self.assertFalse(d.play.isEnabled())
            data.validate(d.room)
            d.garden.move(0)
            self.assertEqual(d.room,original)
            self.assertEqual(self.room,original)


if __name__ == '__main__':
    unittest.main()
