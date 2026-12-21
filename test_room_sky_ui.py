"""Exercise the controls on a private preview before publishing a room edit."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QPushButton

import room_data as data
import room_sky as sky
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
        d.scroll.widget().findChild(QCheckBox).click()
        self.assertTrue(d.play.isEnabled())
        self.control(QDoubleSpinBox,'Intensity').setValue(0)
        self.assertFalse(d.play.isEnabled())
        data.validate(d.room)
        self.assertEqual(self.room,self.saved)
