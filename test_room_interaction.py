"""Exercise the live viewport independently of native renderer speed."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import threading
from time import monotonic
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtCore import QEventLoop, QPoint, QThreadPool, QTimer, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import room_canvas
import room_data


class LiveDraft(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch('room_canvas.draw',self.render))
        self.owner = threading.get_ident()
        self.started, self.release = threading.Event(), threading.Event()
        self.calls = []
        self.block_motion = True
        room = room_data.default_room(False)
        room['look'] = 'Neutral'
        self.editor = SimpleNamespace(room=room, selected=-1, dimensions=(16,9))
        self.canvas = room_canvas.Canvas(self.editor)
        self.canvas.resize(960,640)
        self.canvas.ready = True

    def tearDown(self):
        self.canvas.hide()
        self.canvas.deleteLater()
        self.release.set()
        self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
        self.app.processEvents()

    def render(self,room,view,mode,selected,focus,cache,motion):
        worker = threading.get_ident()!=self.owner
        self.calls.append((mode,motion,view.w,room,cache))
        if worker and motion==self.block_motion:
            self.started.set()
            self.release.wait(4)
        img = QImage(view.w,view.h,QImage.Format_RGB32)
        img.fill(0xff887766 if mode=='orbit' else 0xff336644)
        ids = np.zeros((view.h,view.w),np.int32)
        ids[:,view.w//2:] = 1
        return img,ids

    def wait(self,condition):
        end = monotonic()+4
        while not condition() and monotonic()<end:
            loop = QEventLoop()
            QTimer.singleShot(5,loop.quit)
            loop.exec()
        self.assertTrue(condition())

    def pan(self):
        c = self.canvas
        QTest.mousePress(c,Qt.RightButton,pos=QPoint(100,100))
        for i in range(1,12):
            QTest.mouseMove(c,QPoint(100+i*4,100+i*2))
            self.app.processEvents()
        QTest.mouseRelease(c,Qt.RightButton,pos=QPoint(144,122))

    def test_motion_coalesces_and_settles_at_same_projection(self):
        c = self.canvas
        c.show()
        self.app.processEvents()
        start = c.point(3,2)
        self.pan()
        self.wait(self.started.is_set)
        self.assertEqual(len(self.calls),2)  # Initial frame and one in flight
        self.assertEqual(c.pan,(44.,22.))
        self.release.set()
        self.wait(lambda:c._sharp)
        self.assertEqual([motion for _,motion,*_ in self.calls],[True,True,True,False])
        self.assertLess(self.calls[1][2],c.width())
        self.assertGreater(self.calls[-1][2],c.width())
        self.assertEqual(c.hit(QPoint(10,10)),0)
        self.assertEqual(c.hit(QPoint(c.width()-1,c.height()-1)),1)
        self.assertEqual(c.ids.shape,(c.height(),c.width()))
        self.assertEqual(c.ids[-1,-1],1)
        self.assertAlmostEqual(c.point(3,2).x()-start.x(),44)
        self.assertAlmostEqual(c.point(3,2).y()-start.y(),22)
        c.repaint()
        self.assertEqual(len(self.calls),4)

    def test_old_refinement_never_replaces_new_camera(self):
        c = self.canvas
        self.block_motion = False
        c.show()
        self.wait(self.started.is_set)
        self.pan()
        self.wait(lambda:c._shown.camera[-1]==(44.,22.))
        self.assertIsNot(self.calls[1][4],self.calls[2][4])
        self.editor.room['name']='New room'
        self.assertNotEqual(self.calls[1][3]['name'],'New room')
        c.mode = 'camera'
        c.fit()
        self.app.processEvents()
        self.assertEqual(c.ids.shape,(540,960))
        self.assertEqual(c.offset.y(),50)
        self.release.set()
        self.wait(lambda:c._sharp)
        self.assertEqual(c._shown.mode,'camera')
        self.assertEqual(c._image.pixel(0,0),0xff336644)
        self.assertEqual(c.ids.shape,(540,960))
        self.assertEqual(c.hit(QPoint(900,520)),1)

    def test_view_switch_during_motion_discards_old_pick_map(self):
        c = self.canvas
        c.show()
        self.app.processEvents()
        self.pan()
        self.wait(self.started.is_set)
        c.mode='camera'
        c.fit()
        self.app.processEvents()
        self.assertEqual(c.ids.shape,(540,960))
        self.release.set()
        self.wait(lambda:c._preview is None)
        self.assertEqual(c._shown.mode,'camera')
        self.assertEqual(c.ids.shape,(540,960))

    def test_double_click_only_opens_the_sky_through_glass(self):
        c = self.canvas
        entered = []
        self.editor.sky_dialog = lambda:entered.append(c.mode)
        c.mode = 'camera'
        c.show()
        self.app.processEvents()
        w = c._ids.shape[1]
        c._ids[:,:w//2] = -1
        c._ids[:,w//2:3*w//4] = -2
        for x,y in [(100,20),(600,320),(800,320)]:
            QTest.mouseDClick(c,Qt.LeftButton,pos=QPoint(x,y))
        self.assertFalse(entered)
        QTest.mouseDClick(c,Qt.LeftButton,pos=QPoint(100,320))
        self.assertEqual(entered,['camera'])

    def test_lens_wheel_updates_controls_and_history_without_rebuilding(self):
        import room_ui
        with patch.object(room_ui,'Job'):  # skip renderer warmup
            editor=room_ui.RoomBuilder(clip={'room3d':self.editor.room,'duration':2})
        self.addCleanup(editor.deleteLater)
        editor.mode('camera')
        panel=editor.scroll.widget()
        before=editor.lens_field.value()
        editor.canvas.wheelEvent(SimpleNamespace(angleDelta=lambda:QPoint(0,120)))
        after=round(before*1.085,1)
        self.assertIs(editor.scroll.widget(),panel)
        self.assertEqual(editor.lens_field.value(),after)
        self.assertIn(f'{after:g} mm',editor.cameras.currentText())
        self.assertTrue(editor.undo_btn.isEnabled())
        editor.undo()
        self.assertEqual(editor.lens_field.value(),before)
        editor.redo()
        self.assertEqual(editor.lens_field.value(),after)
