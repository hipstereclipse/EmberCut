"""Living models share a mesh contract, world space and clock in Draft and Cycles."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest

import numpy as np
import room_data as data
import room_life as life
import room_render
import room_starters
import room_surfaces as surfaces
import room_view
from style import Job


class LivingModels(unittest.TestCase):
    def test_poses_and_contacts(self):
        self.assertEqual(set(life.FAMILY),{k for k in life.MODELS if life.animal(k)})
        for key in life.MODELS:
            obj=data.model(key,0,0)
            with self.subTest(model=key):
                v,f,s,palette=life.mesh(obj)
                self.assertGreater(len(v),250)
                self.assertEqual(f.shape,(len(s),3))
                self.assertTrue(np.isfinite(v).all())
                self.assertTrue(f.min()>=0 and f.max()<len(v))
                self.assertTrue(0<=s.min()<=s.max()<len(palette))
                self.assertLess(abs(v[:,2].min()),.012)
                self.assertGreaterEqual(len(life.ACTIONS[key]),4)
                for state in life.ACTIONS[key]:
                    pose=dict(obj,action=state)
                    start=life.mesh(pose)[0]
                    self.assertTrue(np.allclose(start,life.mesh(pose,6)[0]),state)
                    changed=False
                    for time in (.65,1.7,3.38,4.63):
                        points,faces,slots,materials=life.mesh(pose,time)
                        self.assertTrue(np.array_equal(faces,f),state)
                        self.assertTrue(np.array_equal(slots,s),state)
                        self.assertEqual(materials,palette)
                        self.assertTrue(np.isfinite(points).all())
                        changed|=bool(np.max(np.abs(points-start))>1.e-6)
                    self.assertEqual(changed,state!='still',state)

    def test_seasons(self):
        for key in life.MODELS:
            if life.animal(key):
                continue
            with self.subTest(model=key):
                layouts=set()
                for season in life.SEASONS:
                    obj=data.model(key,0,0,season=season)
                    v,f,slots,p=life.mesh(obj,1.12)
                    self.assertTrue(np.isfinite(v).all())
                    layouts.add((len(v),tuple(p)))
                self.assertEqual(len(layouts),4)

    def test_switch_breed(self):
        obj=data.model('wildlife-cat',1.3,2.8,60,name='Milo',action='nestle',phase=.28)
        life.resize(obj,1.28)
        life.switch(obj,'wildlife-siamese')
        self.assertAlmostEqual(obj['h'],life.MODELS['wildlife-siamese'][4]*1.28)
        self.assertEqual(obj['name'],'Milo')
        self.assertEqual(obj['phase'],.28)
        self.assertIn(obj['action'],life.ACTIONS[obj['kind']])
        self.assertEqual(obj['color'],life.MODELS[obj['kind']][-1])
        with self.assertRaises(ValueError):
            life.switch(obj,'wildlife-dog')

    def test_surface_move_size_and_roundtrip(self):
        r=data.default_room(False)
        r['objects']=[data.model('console',2,2),data.model('wildlife-robin',2,2,phase=1.1,pace=.5)]
        bird=r['objects'][1]
        surfaces.attach(r,bird,0,0,2,2)
        before=deepcopy(r)
        r['objects'][0].update(x=4.,y=6.4,angle=54.)
        surfaces.follow(r,before)
        self.assertTrue(life.outside(r,bird))
        self.assertIsNotNone(life.ground(r))
        self.assertIsNone(life.ground(dict(r,yard='off')))
        self.assertEqual(life.period(r),12.)
        life.resize(bird,1.55)
        self.assertTrue(np.allclose([bird[k] for k in 'wdh'],np.array(life.MODELS[bird['kind']][2:5])*1.55))
        self.assertEqual(data.editable(json.loads(json.dumps(r))),r)
        for field,value in [('pace',True),('pace',.1),('phase',np.nan),('action','sleep'),('season','red')]:
            with self.assertRaises(ValueError):
                data.validate(dict(r,objects=[r['objects'][0],dict(bird,**{field:value})]))

    def test_editor_projection_and_occlusion(self):
        from PySide6.QtWidgets import QApplication
        app=QApplication.instance() or QApplication([])
        r=data.default_room(False)
        r['objects']=[data.model('wildlife-fox',3.4,6.54,34,action='listen')]
        r['cameras'][0].update(x=3.5,y=4.7,z=.42,tx=3.4,ty=6.4,tz=.25,lens=47.)
        view=room_view.Projection(r,'camera',256,144)
        cache=room_view.ViewCache()
        _,hidden=room_view.draw(r,view,'camera',cache=cache)
        self.assertFalse(np.any(hidden==0))
        door=data.model('opening',3.5,5.6,w=3.)
        data.place(r,door,3.5,5.6)
        r['objects'].append(door)
        first,ids=room_view.draw(r,view,'camera',cache=cache)
        self.assertGreater(np.sum(ids==0),450)
        second,ids=room_view.draw(r,view,'camera',cache=cache,elapsed=1.51)
        self.assertNotEqual(first,second)
        self.assertEqual(first,room_view.draw(r,view,'camera',cache=cache,elapsed=6.)[0])
        for yaw in (25,100,237,310):
            close=room_view.Projection(r,'orbit',256,144,yaw,20,focus=0)
            _,ids=room_view.draw(r,close,'orbit',focus=0,cache=cache)
            self.assertGreater(np.sum(ids==0),500)
        self.assertIsNotNone(app)

    def test_camera_loop_and_still(self):
        from PySide6.QtWidgets import QApplication
        app=QApplication.instance() or QApplication([])
        r=data.default_room(False)
        r['objects']=[data.model('wildlife-cat',3.3,2.4,action='tail-flick')]
        surfaces.camera(r,r['objects'][0],16/9)
        with tempfile.TemporaryDirectory() as tmp:
            def render(room):
                return room_render.shots(room,[0],(160,90),0,.25,Job(None),tmp)['clips'][0]
            motion=render(r)
            self.assertEqual(Path(motion['path']).suffix,'.mp4')
            self.assertEqual(motion['room3d'],r)
            self.assertEqual(motion,render(r))
            still=render(dict(r,model_motion=False))
            self.assertEqual(Path(still['path']).suffix,'.png')
            self.assertTrue(life.animated(still['room3d']))
        self.assertIsNotNone(app)

    def test_starters(self):
        for key in ('orchard','foxhide','tabby','sunny'):
            r=room_starters.make(key)
            self.assertTrue(life.animated(r))
            self.assertTrue(any(o['kind'].startswith('botany-') for o in r['objects']))
            self.assertEqual(len(r['cameras']),3)
        self.assertFalse(room_starters.make('empty')['objects'])


class LivingEditor(unittest.TestCase):
    def test_search_resize_play_and_duplicate(self):
        from PySide6.QtCore import Qt,QEventLoop,QTimer
        from PySide6.QtWidgets import QApplication,QDoubleSpinBox
        from time import monotonic
        import room_ui
        app=QApplication.instance() or QApplication([])
        room_view._renderer()
        ui=room_ui.RoomBuilder(dimensions=(320,180))
        ui.record_open(data.default_room(False))
        ui.show()
        app.processEvents()
        self.addCleanup(ui.hide)
        ui.icons.stop()
        ui.show_group('Animals & plants')
        for word in ('dog','cat'):
            ui.search.setText(word)
            choices=[ui.items.item(i) for i in range(ui.items.count()) if not ui.items.item(i).isHidden()]
            self.assertEqual(len(choices),5)
            self.assertTrue(all(life.FAMILY[i.data(Qt.UserRole)]==word.title()+'s' for i in choices))
        ui.prepare_model(choices[0])
        ui.place_object(ui.canvas.pending,3.,3.)
        ui.focus_surface()
        app.processEvents()
        self.assertTrue(ui.canvas.inspecting())
        size=next(c for c in ui.scroll.widget().findChildren(QDoubleSpinBox) if c.accessibleName()=='Scale')
        size.setValue(140.)
        self.assertAlmostEqual(ui.room['objects'][0]['h'],1.4*life.MODELS['wildlife-cat'][4])
        ui.motion.click()
        until=monotonic()+8
        while ui.canvas._shown.elapsed==0 and monotonic()<until:
            loop=QEventLoop()
            QTimer.singleShot(20,loop.quit)
            loop.exec()
        self.assertGreater(ui.canvas._shown.elapsed,0)
        ui.motion.click()
        self.assertFalse(ui.canvas.clock.isActive())
        ui.duplicate()
        ui.place_object(ui.canvas.pending,3.,7.)
        self.assertTrue(life.outside(ui.room,ui.room['objects'][1]))
        ui.undo()
        self.assertEqual(len(ui.room['objects']),1)
        ui.redo()
        self.assertEqual(len(ui.room['objects']),2)
