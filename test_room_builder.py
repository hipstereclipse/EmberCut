"""Offline regression checks for the editor, camera views and normal video path."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton
import numpy as np

import embercut
import engine
import room_data as data
import room_render
import room_ui
import room_view
from style import Job
import util


class Plans(unittest.TestCase):
    def test_preview_cost_and_reuse(self):
        room=data.default_room()
        size=(1280,720)
        job=Job(None)
        self.assertEqual(room_render.preview_settings((1080,1920),12),(360,640,3))
        self.assertEqual(room_render.preview_settings(size,48),(800,450,8))
        self.assertEqual(room_render.preview_settings((320,180),128),(320,180,8))
        def render(scene,path,w,h,samples,job):
            image=QImage(w,h,QImage.Format_RGB32)
            image.fill(0xff503020 if samples==3 else 0xff904010)
            self.assertTrue(image.save(str(path)))
        with tempfile.TemporaryDirectory() as tmp, patch('room_render.DATA',Path(tmp)), \
                patch('room_render._previews',{}), patch('room_render.trace',side_effect=render) as trace:
            proof=room_render.preview(room,size,4,job)
            self.assertEqual((proof.width(),proof.height()),(640,360))
            self.assertEqual(proof.pixel(0,0),0xff503020)
            self.assertEqual(proof,room_render.preview(dict(room,look='Blue hour'),size,4,job))
            trace.assert_called_once()
            # A proof must never be promoted to a timeline plate. Once there's
            # a full-resolution still it takes precedence over the proof.
            project=room_render.shots(room,[0],size,4,1,job)
            self.assertEqual(project['clips'][0]['room_samples'],4)
            self.assertEqual(room_render.preview(room,size,4,job).pixel(0,0),0xff904010)
            self.assertEqual(trace.call_count,2)
            room['cameras'][0]['lens']+=1
            room_render.preview(room,size,4,job)
            self.assertEqual(trace.call_count,3)

    def test_repeat_poses_keep_the_whole_weather_loop(self):
        room=data.default_room(False)
        cat=data.model('wildlife-cat',3,2,action='tail-flick',pace=2)
        room['objects']=[cat]
        self.assertEqual(room_render.motion_frames(room,12),(144,72))
        self.assertEqual(room_render.motion_frames(room,.25),(6,6))
        cat['pace']=3
        self.assertEqual(room_render.motion_frames(room,12),(144,48))
        room['objects'].append(dict(cat,pace=2,x=4))
        self.assertEqual(room_render.motion_frames(room,12),(144,144))
        cat['pace']=.5
        self.assertEqual(room_render.motion_frames(room,12),(288,288))

    def test_polygons_and_anchoring(self):
        for name,outline in data.SHAPES.items():
            with self.subTest(name=name):
                r=data.default_room()
                data.change_outline(r,deepcopy(outline))
                data.validate(r)
                faces=room_view.floor_mesh(r['outline'])
                self.assertAlmostEqual(data.area(outline),sum(abs(data.area(f[:,:2].tolist())) for f in faces))
        for bad in ([[0,0],[4,0],[0,4],[4,4]], [[0,0],[5,0],[5,5],[3,-1],[0,5]],
                    [[0,0],[4,0],[3,0],[3,4],[0,4]],[[0,0],[1,0],[1,.1],[0,1]]):
            with self.assertRaises(ValueError):
                data.validate_outline(bad)

    def test_openings(self):
        r=data.default_room()
        a,b=r['objects'][:2]
        data.place(r,a,3.4,0)
        self.assertEqual(a['wall'],0)
        self.assertEqual(abs(a['angle']),180)
        data.validate(r)
        data.place(r,b,3.4,.05)
        with self.assertRaisesRegex(ValueError,'between'):
            data.validate(r)
        b['z']=5
        with self.assertRaisesRegex(ValueError,'ceiling'):
            data.validate(r)

    def test_bad_documents(self):
        for kw in [dict(height=math.nan),dict(wall='black'),dict(outside='../private'),dict(active=2),
                   dict(cameras=[]),dict(objects=[{}]),dict(version=4),dict(altitude=math.inf)]:
            with self.assertRaises(ValueError):
                data.validate(dict(data.default_room(),**kw))

    def test_project_and_pick(self):
        r=data.default_room()
        for mode in ('plan','orbit','camera'):
            v=room_view.Projection(r,mode,600,360)
            self.assertTrue(np.allclose(v.floor(*v.screen(2.,3.)),(2.,3.)))
            image,ids=room_view.draw(r,v,mode)
            self.assertFalse(image.isNull())
            visible={r['objects'][i]['kind'] for i in np.unique(ids) if i>=0}
            self.assertTrue({'chair','sofa','table','fireplace'}.issubset(visible))
        r['active']=1
        _,second=room_view.draw(r,room_view.Projection(r,'camera',600,360),'camera')
        self.assertFalse(np.array_equal(ids,second))

    def test_cancel_or_invalid_source_cannot_leave_timeline_media(self):
        r=data.default_room()
        job=Job(None)
        job.cancel=True
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError,'canceled'):
                room_render.shots(r,[0],(160,90),12,1,job,tmp)
            self.assertFalse(list(Path(tmp).iterdir()))
            job.cancel=False
            with patch('room_render.blender',return_value=None),self.assertRaisesRegex(RuntimeError,'Blender'):
                room_render.shots(r,[0],(160,90),12,1,job,tmp)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_two_shot_timeline_save_reload_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            room=data.default_room()
            p=room_render.shots(room,[0,1],(320,180),0,.5,Job(None),tmp)
            self.assertEqual(len(set(p['media'])),2)
            with patch('room_view.draw',side_effect=AssertionError('Redrew cached shot')):
                self.assertEqual(p['media'][0],room_render.frame(room,320,180,0,Job(None),tmp))
            self.assertEqual(room['active'],0)
            p['clips'][0]['motion']='Push in'
            path=Path(tmp)/'room.ember'
            util.savejson(path,p)
            saved=util.loadproject(path)
            self.assertEqual(p,saved)
            video=Path(tmp)/'room.mp4'
            engine.render(saved,str(video))
            self.assertAlmostEqual(engine.probe(str(video))['duration'],1.,delta=.05)
            saved['clips'][0]['room3d']['active']=100
            util.savejson(path,saved)
            with self.assertRaises(ValueError):
                util.loadproject(path)


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=embercut.app_init()
        room_view._renderer()

    def test_quality_defaults_and_saved_choice(self):
        with patch('room_render.blender',return_value='blender'):
            dialog=room_ui.RoomBuilder()
            self.addCleanup(dialog.deleteLater)
            self.assertEqual(dialog.quality.currentText(),'Cycles · quick')
            room=data.default_room(False)
            room['objects']=[data.model('wildlife-cat',3,2,action='tail-flick')]
            dialog.record_open(room)
            self.assertEqual(dialog.quality.currentText(),'Draft · placement')
            dialog.quality.setCurrentText('Cycles · fast')
            dialog.duration.setValue(.5)
            self.assertIn('12 Cycles frames',dialog.info.text())
            dialog.refresh()
            self.assertEqual(dialog.quality.currentText(),'Cycles · fast')
            clip=dict(room3d=room,room_samples=48,duration=2.)
            saved=room_ui.RoomBuilder(clip=clip)
            self.addCleanup(saved.deleteLater)
            self.assertEqual(saved.quality.currentText(),'Cycles · fine')
            QThreadPool.globalInstance().waitForDone(10000)
            self.app.processEvents()

    def test_draft_preview_without_blender(self):
        with patch('room_render.blender',return_value=None), patch('room_render.trace') as trace:
            dialog=room_ui.RoomBuilder(dimensions=(320,180))
            self.addCleanup(dialog.deleteLater)
            dialog.proof.click()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(15000))
            self.app.processEvents()
            trace.assert_not_called()
            self.assertIsNotNone(dialog.canvas.photo)
            self.assertIn('Draft preview',dialog.message.text())
            self.assertFalse(dialog.render_timer.isActive())
            self.assertIsNone(dialog.result_scene)
            dialog.quality.setCurrentText('Cycles · fine')
            self.assertIsNone(dialog.canvas.photo)

    def test_interaction_and_history(self):
        dialog=room_ui.RoomBuilder(dimensions=(320,180))
        dialog.resize(1050,690)
        dialog.show()
        self.app.processEvents()
        c=dialog.canvas
        self.assertEqual(c.mode,'orbit')
        original=deepcopy(dialog.room)
        dialog.prepare(data.model('lamp',0,0))
        QTest.mouseClick(c,Qt.LeftButton,pos=c.point(3,1).toPoint())
        self.assertEqual(dialog.room['objects'][-1]['kind'],'lamp')
        self.assertEqual(dialog.room['objects'][-1]['y'],1.)
        dialog.undo()
        self.assertEqual(dialog.room,original)
        dialog.redo()
        dialog.select(len(original['objects']))
        dialog.remove()
        self.assertEqual(dialog.room,original)
        dialog.mode('plan')
        self.app.processEvents()
        a,b=c.point(0,0).toPoint(),c.point(-.4,.2).toPoint()
        QTest.mousePress(c,Qt.LeftButton,pos=a)
        QTest.mouseMove(c,b)
        QTest.mouseRelease(c,Qt.LeftButton,pos=b)
        self.assertNotEqual(dialog.room['outline'],original['outline'])
        data.validate(dialog.room)
        dialog.undo()
        dialog.add_camera()
        self.assertEqual(dialog.room['active'],2)
        dialog.remove_camera()
        dialog.choose_camera(0)
        dialog.light_preset(4)
        self.assertEqual(dialog.room['sun'],0)
        dialog.quality.setCurrentIndex(0)
        with tempfile.TemporaryDirectory() as tmp, patch('room_render.DATA',Path(tmp)):
            dialog.start_render()
            QThreadPool.globalInstance().waitForDone(15000)
            self.app.processEvents()
            self.assertEqual(dialog.result_scene['clips'][0]['room3d'],dialog.room)
        dialog.deleteLater()
        self.app.processEvents()

    def test_studio_insert_update_undo_and_redo(self):
        with tempfile.TemporaryDirectory() as tmp,patch('player.Transport.seek'),patch('timeline.preview_data',return_value=None):
            w=embercut.Studio()
            w.autosave.blockSignals(True)
            w.resize(1024,680)
            w.show()
            self.app.processEvents()
            self.assertTrue(w.start_page.builder.isVisible())
            p=room_render.shots(data.default_room(),[0,1],(320,180),0,1,Job(None),tmp)
            with patch('room_ui.RoomBuilder') as cls:
                cls.return_value.exec.return_value=1
                cls.return_value.result_scene=p
                w.start_page.builder.click()
                self.assertEqual(w.p,p)
                self.assertTrue(any(b.text()=='Edit 3D room' for b in w.insp.findChildren(QPushButton)))
                changed=deepcopy(p['clips'][0]['room3d'])
                changed['sun']=0
                cls.return_value.result_scene=room_render.shots(changed,[0],(320,180),0,4,Job(None),tmp)
                w.command('room3d')
                self.assertEqual(w.p['clips'][0]['room3d']['sun'],0)
                self.assertEqual(w.p['clips'][0]['duration'],1)
                self.assertEqual(w.p['clips'][1],p['clips'][1])
                w.undo()
                self.assertEqual(w.p,p)
                w.undo()
                self.assertFalse(w.p['clips'])
                w.redo()
                self.assertEqual(w.p,p)
            w.dirty=False
            w.close()
            w.deleteLater()
            QThreadPool.globalInstance().waitForDone(10000)
            self.app.processEvents()
