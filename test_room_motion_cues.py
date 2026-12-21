"""3D cue timing, camera cuts and the Draft/Cycles pose contract."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtWidgets import QApplication

import engine
import room_data as data
import room_life as life
import room_render
import room_surfaces
import room_view
from style import Job


class MotionCues(unittest.TestCase):
    def setUp(self):
        self.room=data.default_room(False)
        self.model=data.model('wildlife-monarch',3,3,action='still',pace=3,phase=1.5)
        self.room['objects']=[self.model]
        self.model['cues']=life.trigger(self.model,6,'flutter')

    def test_trigger_replacement_limits_and_private_edits(self):
        obj=self.model
        self.assertTrue(life.animated(self.room))
        self.assertEqual(obj['cues'],[dict(state='flutter',start=6,duration=2)])
        edit=life.trigger(obj,6,'bask')
        self.assertEqual(edit,[dict(state='bask',start=6,duration=2)])
        draft=life.cues(obj)
        draft[0]['duration']=.5
        self.assertEqual(life.active(obj,7),dict(state='flutter',start=6,duration=2))
        self.assertIsNone(life.active(obj,8))
        with self.assertRaises(ValueError):
            life.trigger(obj,4,'sniff')
        obj['cues']=[dict(state='bask',start=i,duration=1) for i in range(life.MAX_CUES)]
        with self.assertRaises(ValueError):
            life.trigger(obj,350,'flutter')
        self.assertEqual(len(life.trigger(obj,10,'flutter')),life.MAX_CUES)

    def test_pose_restart_interrupt_resume_and_materials(self):
        for kind,state in [('wildlife-monarch','flutter'),('botany-fern','gust')]:
            obj=data.model(kind,3,3,pace=2,phase=1.5)
            obj['cues']=[dict(start=7,duration=.5,state='still'),
                         dict(start=6,duration=2,state=state)]
            for draft in (True,False):
                # Both renderers use the same clock. Cycles also reuses bind
                # positions, surface slots and connectivity across actions.
                base=dict(obj,cues=[])
                _,faces,slots,palette=life.mesh(base,draft=draft)
                for t,action in [(5.9,None),(6,state),(6.5,state),(7,'still'),(7.75,state),(8,None)]:
                    with self.subTest(kind=kind,draft=draft,seconds=t):
                        v,f,s,p=life.mesh(obj,t,draft=draft)
                        if action:
                            ref=life.mesh(dict(base,action=action,phase=0),t-6,draft=draft)
                        else:
                            ref=life.mesh(base,t,draft=draft)
                        np.testing.assert_array_equal(v,ref[0])
                        np.testing.assert_array_equal(f,faces)
                        np.testing.assert_array_equal(s,slots)
                        self.assertEqual(p,palette)

    def test_roundtrip_validation_and_switch(self):
        self.room['cue_offset']=5.5
        self.assertEqual(data.editable(json.loads(json.dumps(self.room))),self.room)
        row=self.model['cues'][0]
        for bad in (1,None,[{}],[row]*(life.MAX_CUES+1),[dict(row,state='sing')],
                    [dict(row,start=False)],[dict(row,start=-1)],[dict(row,duration=0)],
                    [dict(row,duration=float('nan'))]):
            with self.assertRaises(ValueError):
                data.validate(dict(self.room,objects=[dict(self.model,cues=bad)]))
        with self.assertRaises(ValueError):
            data.validate(dict(self.room,cue_offset=-1))
        bird=data.model('wildlife-robin',2,2)
        bird['cues']=life.trigger(bird,6,'sing')
        life.switch(bird,'wildlife-cardinal')
        self.assertEqual(bird['cues'][0]['state'],'sing')
        life.switch(bird,'wildlife-owl')
        self.assertFalse(bird['cues'])

    def test_no_modulo_alias_and_camera_continuity(self):
        app=QApplication.instance() or QApplication([])
        room=self.room
        room_surfaces.camera(room,self.model,16/9)
        room['cameras'][1]=dict(room['cameras'][0],name='Second camera')
        room['cue_offset']=5.75
        before=deepcopy(room)
        cache=room_view.ViewCache()
        view=room_view.Projection(room,'camera',160,90)
        def frame(offset,time):
            return room_view.draw(dict(room,cue_offset=offset),view,'camera',cache=cache,elapsed=time)[0]
        self.assertNotEqual(frame(0,.25),frame(6,.25))
        self.assertEqual(frame(6,.25),frame(0,6.25))
        self.assertEqual(frame(0,.25),frame(0,8.25))
        self.assertEqual(room_render.motion_frames(room,12),(288,288))
        with tempfile.TemporaryDirectory() as folder:
            first,second=room_render.shots(room,[0,1],(160,90),0,.25,Job(None),folder)['clips']
            self.assertEqual(first['room3d']['cue_offset'],5.75)
            self.assertEqual(second['room3d']['cue_offset'],6)
            self.assertNotEqual(first['path'],second['path'])
            self.assertAlmostEqual(engine.probe(second['path'])['duration'],.25,delta=.01)
            frozen=dict(room,model_motion=False,cue_offset=6)
            still=room_render.shots(frozen,[0],(160,90),0,1,Job(None),folder)
            path=Path(still['clips'][0]['path'])
            self.assertEqual(path.suffix,'.png')
            # Disabling motion freezes the opening pose, even inside a cue.
            pose=dict(self.model,action='flutter',phase=0,cues=[])
            reference=room_render.frame(dict(frozen,objects=[pose],cue_offset=0),160,90,0,Job(None),folder)
            self.assertEqual(path.read_bytes(),Path(reference).read_bytes())
        self.assertEqual(room,before)
        self.assertIsNotNone(app)
