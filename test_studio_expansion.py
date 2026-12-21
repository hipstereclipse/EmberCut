"""Real Qt, project roundtrips and media regression checks for studio tools."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QImage
import animal_routes,engine,media_tools,nature,occlusion,player,revisions,scenery,style,util
from outside_editor import OutsideEditor
from route_ui import RouteDialog
from depth_editor import DepthDialog
import studio_example


class StudioFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_recovery_project_and_process_isolation(self):
        j=revisions.Journal(self.folder)
        p=util.baseproject('one')
        a=j.write(p,self.folder/'A.ember',True)
        self.assertFalse(list(j.interrupted()))
        item=json.loads(j.pending.read_text())
        other=self.folder/'other.json'
        util.savejson(other,dict(item,pid=2147483646))
        j.finish()
        self.assertEqual(list(j.interrupted()),[(a,other)])
        b=j.write(p,self.folder/'B.ember',False)
        self.assertNotEqual(a.parent,b.parent)
        self.assertEqual(len(j.entries()),2)
        for i in range(25):j.write(dict(p,title=str(i)),self.folder/'B.ember',bool(i%2))
        self.assertEqual(len(list(b.parent.glob('*.ember'))),24)
        self.assertTrue(a.exists())
        self.assertEqual(util.loadproject(a),p)

    def test_collect_and_move_relink_only_media(self):
        p=util.baseproject()
        for folder in ('a','b'):
            path=self.folder/folder/'frame.png'
            path.parent.mkdir()
            path.write_bytes(folder.encode())
            p['media'].append(str(path))
        p['clips']=[dict(track='V1',path=p['media'][0],start=0,duration=2,animation=dict(view=p['media'][1]))]
        p['description']=p['media'][0]
        target=self.folder/'Capture'
        dest=media_tools.collect(p,target,style.Job(None))
        target.rename(self.folder/'Move')
        dest=self.folder/'Move'/dest.name
        reread=util.loadproject(dest)
        fixed,missing=media_tools.resolve(reread,dest.parent)
        self.assertEqual((len(fixed),missing),(2,[]))
        self.assertEqual([Path(s).read_bytes() for s in reread['media']],[b'a',b'b'])
        self.assertEqual(reread['description'],p['description'])
        self.assertEqual(reread['clips'][0]['animation']['view'],reread['media'][1])
        with self.assertRaises(FileExistsError):media_tools.collect(p,dest.parent,style.Job(None))

    def test_relink_ambiguity(self):
        p=util.baseproject()
        p['media']=[str(self.folder/'lost'/'file.mov')]
        for sub in ('A','B'):
            (self.folder/sub).mkdir()
            (self.folder/sub/'file.mov').touch()
        fixed,missing=media_tools.resolve(p,self.folder,True)
        self.assertEqual(fixed,{})
        self.assertEqual(missing,p['media'])

    def test_proxy_is_private_and_invalidated(self):
        src=str(self.folder/'Test.mp4')
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=1920x1080:r=24',
                        '-f','lavfi','-i','sine=frequency=360','-t','0.5','-c:v','libx264',
                        '-threads','2','-preset','ultrafast','-c:a','aac',src],check=True)
        with patch.object(media_tools.QStandardPaths,'writableLocation',return_value=str(self.folder)):
            media_tools.make_proxy(src,style.Job(None))
            thumb=media_tools.preview_for(src)
            self.assertIsNotNone(thumb)
            self.assertTrue(engine.probe(thumb)['audio'])
            p=dict(clips=[dict(track='V1',path=src,duration=.5,start=0)])
            self.assertEqual(player.preview(p)['clips'][0]['path'],thumb)
            self.assertEqual(p['clips'][0]['path'],src)
            Path(src).touch()
            self.assertIsNone(media_tools.preview_for(src))

    def test_outside_stack_cancel_and_timed_ownership(self):
        p=studio_example.project()
        before=deepcopy(p)
        dlg=OutsideEditor(None,p,12,5,6)
        self.assertEqual(len(dlg.layers),1)
        self.assertEqual(dlg.current()['prop'],'ufo')
        dlg.add_sky('meteor')
        self.assertAlmostEqual(dlg.current()['start'],12)
        self.assertEqual(dlg.current()['outside_scene'],p['clips'][5]['scene_id'])
        dlg.change(start=1,duration=97)
        self.assertEqual((dlg.current()['start'],dlg.current()['duration']),(8,8))
        dlg.undo()
        dlg.accept()
        self.assertEqual(p,before)
        self.assertEqual(len(dlg.project['clips']),len(p['clips'])+1)
        self.assertIn(before['clips'][3],dlg.project['clips'])
        path=self.folder/'timeline.ember'
        util.savejson(path,dlg.project)
        self.assertEqual(util.loadproject(path)['clips'][5]['foreground_masks'],p['clips'][5]['foreground_masks'])
        dlg.deleteLater()

    def test_foreground_region_assignments_and_undo(self):
        p=studio_example.project()
        plate=p['clips'][5]
        d=DepthDialog(None,source=(QImage(plate['path']),plate,[p['clips'][6]],p,192,383,11))
        d.create()
        d.add_polygon([[.15,.14],[.33,.23],[.28,.76],[.15,.72]])
        d.auto.click()
        self.assertEqual(d.current['ground'],.75)
        from PySide6.QtCore import Qt
        d.actors.item(0).setCheckState(Qt.Unchecked)
        self.assertFalse(occlusion.applies(d.current,d.layers[0]))
        d.undo_edit()
        self.assertTrue(occlusion.applies(d.current,d.layers[0]))
        d.accept()
        self.assertEqual(len(d.regions),2)
        self.assertEqual(len(plate['foreground_masks']),1)
        d.deleteLater()

    def test_route_preset_and_animation_phase(self):
        p=studio_example.project()
        d=RouteDialog(None,p,9,19)
        for i,kind in enumerate(animal_routes.PRESETS,1):
            d.choose(i)
            animal_routes.validate(d.c)
            self.assertTrue(d.points)
        d.choose(animal_routes.PRESETS.index('To the horizon')+1)
        d.midpoint()
        self.assertEqual(len(d.points),4)
        c=deepcopy(p['clips'][9])
        d.apply(c)
        d.reject()
        QThreadPool.globalInstance().waitForDone(30000)
        d.deleteLater()
        before=animal_routes.pose(c,c['start'],16/9)
        after=animal_routes.pose(c,c['start']+c['duration'],16/9)
        self.assertLess(after[2],before[2]/10)
        cut=dict(c,start=c['start']+1,phase=1,duration=c['duration']-1)
        self.assertEqual(animal_routes.pose(c,19,16/9),animal_routes.pose(cut,19,16/9))

    def test_glass_isolation_and_horizon_frames(self):
        p=studio_example.project()
        p.update(width=384,height=216)
        def frames(project,t,n):
            with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
                cmd=engine.command(project,tmp,start=t,duration=n/24,audio=False)
                data=subprocess.check_output(cmd+['-pix_fmt','rgb24','-f','rawvideo','pipe:1'],cwd=tmp,timeout=45)
                return np.frombuffer(data,dtype=np.uint8).reshape(n,216,384,3).astype(float)
        room,fly=p['clips'][0],p['clips'][3]
        empty=frames(dict(p,clips=[room]),3,1)
        visible=frames(dict(p,clips=[room,fly]),3,1)
        self.assertGreater(abs(visible-empty).max(),50)
        self.assertLess(abs(visible-empty)[:,:,:175].mean(),3.)
        wrong=frames(dict(p,clips=[room,dict(fly,outside_scene='other')]),3,1)
        self.assertTrue(np.array_equal(wrong,empty))
        clip=dict(p,clips=p['clips'][8:10])
        walk=frames(clip,18,25)
        seek=frames(clip,19,1)
        self.assertLess(abs(walk[-1]-seek[0]).mean(),2.)
        self.assertGreater(abs(walk[-1]-walk[0]).max(),25.)
