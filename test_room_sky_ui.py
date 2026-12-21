"""Exercise the controls on a private preview before publishing a room edit."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QPushButton, QSlider

import room_data as data
import room_outside
import room_sky as sky
import room_view
from room_sky_ui import SkyDialog


class SkyControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        # Rendering and projection are covered by test_room_sky.
        self.enterContext(patch.object(SkyDialog,'pump',lambda self:None))
        self.room=data.default_room(False)
        self.saved=deepcopy(self.room)
        self.dialog=SkyDialog(None,self.room,(1920,1080),12)
        self.addCleanup(self.dialog.deleteLater)
        self.addCleanup(self.dialog.reject)

    def control(self,kind,title):
        return next(w for w in self.dialog.scroll.widget().findChildren(kind)
                    if w.accessibleName()==title)

    def choose(self,widget,name):
        widget.setCurrentText(name)
        self.assertEqual(widget.currentText(),name)
        widget.activated.emit(widget.currentIndex())

    def test_drag_zoom_place_and_reset_only_the_current_shot(self):
        d=self.dialog
        d.show()
        self.app.processEvents()
        w=d.photo
        d.image=QImage(*d.dims,QImage.Format_RGB32)
        d.show_image()
        width,height=w.pixmap().size().toTuple()
        center=QPoint(w.width()//2,w.height()//2)
        def drag():
            end=center+QPoint(65,-24)
            QTest.mousePress(w,Qt.LeftButton,pos=center)
            QTest.mouseMove(w,end)
            QTest.mouseRelease(w,Qt.LeftButton,pos=end)
        drag()
        self.assertAlmostEqual(d.camera['sky_x'],65/width,places=3)
        self.assertAlmostEqual(d.camera['sky_y'],-24/height,places=3)
        old=d.pending[0]['cameras'][0]
        self.choose(d.preset,'Twin suns')
        initial=d.room['sky_azimuth']
        drag()
        self.assertEqual(d.room['sky_azimuth'],initial)
        self.assertNotEqual(old,d.camera)
        point=center+QPoint(-38,12)
        x,y=(point.x()-w.width()/2)/width,(point.y()-w.height()/2)/height
        view=room_view.Projection(d.room,'camera',*d.dims)
        ray=room_outside.sky_ray(d.room,view,x,y)
        wheel=QWheelEvent(point,point,QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
        self.app.sendEvent(w,wheel)
        self.assertEqual(d.camera['sky_zoom'],1.1)
        np.testing.assert_allclose(room_outside.sky_ray(d.room,view,x,y),ray,atol=.001)
        QTest.mouseClick(w,Qt.LeftButton,pos=point)
        np.testing.assert_allclose(sky.settings(d.room,0)[21:24],ray/np.linalg.norm(ray),atol=.001)
        d.framing.reset.click()
        self.assertEqual(d.room['cameras'],self.saved['cameras'])
        self.assertEqual(d.room['sky'],'Twin suns')
        self.assertEqual(self.room,self.saved)
        data.validate(d.room)

    def test_weather_slider_motion_shortcuts_and_foreground(self):
        d=self.dialog
        self.choose(d.preset,'Earth day')
        self.choose(self.control(QComboBox,'Weather'),'Blizzard')
        self.control(QSlider,'Weather intensity').setValue(80)
        self.assertEqual(d.room['intensity'],.8)
        self.assertEqual(self.control(QDoubleSpinBox,'Intensity').value(),.8)
        for text,rate in [('Still',0),('Real time',1),('3600×',3600)]:
            next(b for b in d.scroll.widget().findChildren(QPushButton) if b.text()==text).click()
            self.assertEqual(d.room['sky_speed'],rate)
        d.through.setChecked(True)
        d.interior={'ids':np.zeros((2,2),np.int32)}
        saved=deepcopy(d.room)
        d.place(.25,-.2)
        self.assertEqual(d.room,saved)
        d.through.setChecked(False)
        d.place(.25,-.2)
        self.assertNotEqual(d.room['sky_azimuth'],saved['sky_azimuth'])
        self.assertEqual(self.room,self.saved)

    def test_place_tint_and_scrub(self):
        d=self.dialog
        self.choose(d.preset,'Twin suns')
        self.choose(self.control(QComboBox,'Count'),'3')
        self.control(QDoubleSpinBox,'Sun 3 distance').setValue(.125)
        with patch('room_sky_ui.QColorDialog.getColor',return_value=QColor('#ff1122')):
            self.control(QPushButton,'Sun 3 color').click()
        self.assertEqual(list(sky.bodies(d.room))[2],('#ff1122',.125))
        d.play.click()
        self.assertTrue(d.timer.isActive())
        d.seek.setValue(3000)
        self.assertEqual(d.pending[-1],3.)
        az=d.room['sky_azimuth']
        d.photo.placed.emit(.3,-.1)
        self.assertFalse(d.timer.isActive())
        self.assertEqual(d.seek.value(),0)
        self.assertNotEqual(d.room['sky_azimuth'],az)
        self.control(QDoubleSpinBox,'Sky speed').setValue(0)
        self.assertFalse(d.play.isEnabled())
        data.validate(d.room)
        self.assertEqual(self.room,self.saved)

    def test_star_finder_and_independent_weather(self):
        d=self.dialog
        self.choose(d.preset,'Earth night')
        self.control(QComboBox,'Find constellation').textActivated.emit('Southern Cross')
        self.assertEqual(d.room['sidereal_time'],sky.STAR_VIEWS['Southern Cross'][0])
        self.choose(d.preset,'Original')
        self.assertFalse(d.play.isEnabled())
        self.choose(self.control(QComboBox,'Weather'),'Cherry blossoms')
        # Particle weather starts animated. The checkbox can still hold it.
        motion=d.scroll.widget().findChild(QCheckBox)
        self.assertTrue(motion.isChecked())
        self.assertTrue(d.play.isEnabled())
        motion.click()
        self.assertFalse(d.play.isEnabled())
        motion.click()
        self.assertTrue(d.play.isEnabled())
        self.control(QDoubleSpinBox,'Intensity').setValue(0)
        self.assertFalse(d.play.isEnabled())
        data.validate(d.room)
        self.assertEqual(self.room,self.saved)
