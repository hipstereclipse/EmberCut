"""Pointer, keyboard and history coverage for custom cuts in the room builder."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
import numpy as np

import room_data as data
import room_rugs as rugs
import room_ui


class OutlineEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.room = data.default_room(False)
        self.room['objects'] = [data.model('rug',3.5,2.8,angle=15)]
        self.room['cameras'][0].update(x=3.5,y=.15,z=2.8,tx=3.5,ty=2.8,tz=0,lens=18)
        with patch.object(room_ui,'Job'):
            self.e = room_ui.RoomBuilder(clip={'room3d':deepcopy(self.room),'duration':2})
        self.c = self.e.canvas
        self.c.ready = True
        self.e.resize(1280,800)
        self.e.show()
        self.e.snap.setChecked(False)
        self.e.mode('plan')
        self.e.select(0)
        self.app.processEvents()

    def tearDown(self):
        self.e.hide()
        self.e.deleteLater()
        QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()

    def click(self,text):
        next(b for b in self.e.scroll.widget().findChildren(QPushButton) if b.text()==text).click()
        self.app.processEvents()

    def handle(self,action,index):
        return (self.c.rug_handles(self.e.room)[action,index]+self.c.offset).toPoint()

    def point(self,x,y):
        obj = self.e.room['objects'][self.e.selected]
        return (self.c.point(x,y,obj['z']+obj['h'])+self.c.offset).toPoint()

    def drag(self,start,end):
        QTest.mousePress(self.c,Qt.LeftButton,pos=start)
        QTest.mouseMove(self.c,end)
        QTest.mouseRelease(self.c,Qt.LeftButton,pos=end)
        self.app.processEvents()

    def vertices(self):
        return rugs.outline(self.e.room['objects'][self.e.selected])

    def test_edit_in_all_views_preserving_framing(self):
        self.click('Add outline')
        for mode in ('plan','orbit','camera'):
            with self.subTest(mode=mode):
                self.e.mode(mode)
                self.app.processEvents()
                before = deepcopy(self.e.room)
                original = self.vertices()
                self.drag(self.handle('add',0),self.point(3.6,2.45))
                changed = deepcopy(self.e.room)
                points = self.vertices()
                self.assertEqual(len(points),5)
                np.testing.assert_allclose(points[1],(3.6,2.45),atol=.05)
                np.testing.assert_allclose(points[:1]+points[2:],original,atol=1.e-7)
                self.assertEqual(changed['cameras'],before['cameras'])
                self.assertEqual(len(self.e.back),1)
                self.e.undo()
                self.assertEqual(self.e.room,before)
                self.assertTrue(self.c.outline_mode)
                self.e.redo()
                self.assertEqual(self.e.room,changed)
                self.e.undo()
                self.app.processEvents()

    def test_midpoint_delete_reset_and_shortcuts(self):
        self.click('Add outline')
        QTest.mouseClick(self.c,Qt.LeftButton,pos=self.handle('add',3))
        self.app.processEvents()
        self.assertEqual(len(self.vertices()),5)
        x,y = self.vertices()[4]
        QTest.keyClick(self.c,Qt.Key_Right)
        np.testing.assert_allclose(self.vertices()[4],(x+.01,y),atol=1.e-7)
        QTest.keyClick(self.c,Qt.Key_Delete)
        self.assertEqual(len(self.vertices()),4)
        QTest.mouseClick(self.c,Qt.RightButton,pos=self.handle('point',1))
        self.assertEqual(len(self.vertices()),3)
        QTest.mouseClick(self.c,Qt.RightButton,pos=self.handle('point',1))
        self.assertEqual(len(self.vertices()),3)
        self.assertIn('three',self.e.message.text())
        self.click('Done')
        self.assertFalse(self.c.outline_mode)
        self.assertIn('rotate',self.c.rug_handles(self.e.room))
        self.click('Edit outline')
        self.click('Reset outline')
        self.assertNotIn('rug_outline',self.e.room['objects'][0])
        self.e.undo()
        self.assertEqual(len(self.vertices()),3)
        QTest.keyClick(self.c,Qt.Key_Escape)
        self.assertFalse(self.c.outline_mode)
        self.assertTrue(self.e.isVisible())

    def test_invalid_drag_and_motion_through_furniture(self):
        self.e.change(lambda r:r['objects'].append(data.model('table',3.5,2.8,z=.018)))
        self.click('Add outline')
        before = deepcopy(self.e.room)
        for action,reason in (('point','inside'),('add','crossing')):
            self.drag(self.handle(action,0),self.point(-.1,1))
            self.assertEqual(before,self.e.room)
            self.assertIn(reason,self.e.message.text())
        self.drag(self.handle('point',0),self.point(2.9,2.5))
        old = np.asarray(self.vertices())
        self.drag(self.point(3.5,2.8),self.point(3.75,2.9))
        np.testing.assert_allclose(self.vertices(),old+[.25,.1],atol=.04)
        self.assertEqual(self.e.selected,0)
        self.assertEqual(self.e.room['objects'][1]['x'],3.5)
        self.e.choose_panel('Camera')
        self.assertFalse(self.c.outline_mode)

    def test_new_rug_and_reset_without_losing_design(self):
        self.e.record_open(data.default_room(False))
        self.e.prepare(data.model('rug',0,0,rug_pattern='Kilim'))
        self.e.place_object(self.c.pending,3.5,2.8)
        self.click('Add outline')
        self.drag(self.handle('point',2),self.point(4.3,3.1))
        self.click('Done')
        obj = self.e.room['objects'][0]
        self.assertIn('rug_outline',obj)
        self.click('Reset outline')
        self.assertEqual(self.e.room['objects'][0]['rug_pattern'],'Kilim')
        self.assertNotIn('rug_outline',self.e.room['objects'][0])
