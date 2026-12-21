"""Exercise changing the perimeter, the fitted furniture and its individual contents."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import math
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QComboBox, QPushButton
from PySide6.QtGui import QImage

import embercut
import room_arrange as runs
import room_curves as curves
import room_data as data
import room_look
import room_models as models
import room_render
import room_surfaces as surfaces
import room_ui
import room_view
from style import Job


class Furnishing(unittest.TestCase):
    def test_move_wall_with_furnished_shelves(self):
        room=data.default_room(False)
        room['curves']={'0':1.6}
        data.book_wall(room,0)
        self.assertGreater(len(room['objects']),3)
        bay=room['objects'][0]
        self.assertNotEqual(bay['angle'],room['objects'][-1]['angle'])
        item=data.model('globe',0,0,spin=105)
        surfaces.attach(room,item,0,1,*surfaces.world(bay,.32,0),True)
        room['objects'].append(item)
        old=deepcopy(room)
        room.update(height=8.,curves={'0':-1.})
        runs.fit_runs(room,old)
        surfaces.follow(room,old)
        self.assertGreater(bay['h'],7.9)
        self.assertLess(bay['h'],8.)
        self.assertNotEqual(item['x'],old['objects'][-1]['x'])
        self.assertAlmostEqual(item['z'],surfaces.heights(bay)[1])
        self.assertEqual(bay['empty'],[1])
        self.assertEqual(data.validate(json.loads(json.dumps(room))),room)
        with self.assertRaisesRegex(ValueError,'detach'):
            runs.arrange_row(room,0,1,'tomes')
        old=deepcopy(room)
        bay['angle']-=20
        runs.fit_runs(room,old)
        self.assertNotIn('bay',bay)
        self.assertIn('bay',room['objects'][1])

    def test_curve_lengths_reindex_and_collections(self):
        room=data.default_room(False)
        room['curves']={'2':3.5}
        self.assertAlmostEqual(curves.length(room,2),3.5*math.pi)
        data.book_wall(room,2)
        bay=room['objects'][0]
        bay.update(kind='gothic',finish='walnut')
        runs.set_collection(bay,'Rare books')
        runs.apply_run(room,0)
        self.assertTrue(all(o['kind']=='gothic' and o['finish']=='walnut' for o in room['objects']))
        self.assertNotEqual(bay['rows'],room['objects'][1]['rows'])
        before=deepcopy(room)
        poly=deepcopy(room['outline'])
        poly.insert(1,[3.,0])
        data.edit_corner(room,poly,1,True)
        runs.fit_runs(room,before)
        self.assertEqual(bay['bay'][0],3)
        runs.set_levels(bay,3)
        runs.arrange_row(room,0,2,'instruments')
        self.assertEqual(len(bay['rows']),3)
        runs.extend(room,0,-1)
        self.assertNotIn('bay',room['objects'][-1])
        data.validate(room)
        for option in (dict(rows=['invalid']),dict(rows=[[]]),dict(bay=[0,-1,3]),
                       dict(bay=[0,0,0]),dict(seed=True),dict(finish='unknown'),dict(textile='unknown')):
            bad=deepcopy(room)
            bad['objects'][0].update(option)
            with self.subTest(option=option),self.assertRaises(ValueError):
                data.validate(bad)

    def test_camera_target_and_table_height(self):
        room=data.default_room(False)
        table=data.model('librarytable',3,3,22)
        atlas=data.model('atlas',3,3)
        room['objects']=[table,atlas]
        surfaces.attach(room,atlas,0,0,3,3)
        old=deepcopy(room)
        table.update(h=1.2,x=4,y=2,angle=38)
        surfaces.follow(room,old)
        self.assertAlmostEqual(atlas['z'],1.2)
        self.assertAlmostEqual(atlas['x'],4)
        self.assertAlmostEqual(atlas['y'],2)
        surfaces.camera(room,table,16/9,0)
        self.assertAlmostEqual(room['cameras'][0]['tz'],1.32)
        data.validate(room)

    def test_shot_reuses_scene_and_grade(self):
        room=data.default_room()
        hash_a=room_render.fingerprint(room,320,180,12)
        room.update(look='Blue hour')
        room['cameras'][1]['lens']=52
        self.assertEqual(hash_a,room_render.fingerprint(room,320,180,12))
        room['cameras'][0]['aperture']=2.8
        self.assertNotEqual(hash_a,room_render.fingerprint(room,320,180,12))
        with tempfile.TemporaryDirectory() as tmp:
            def trace(r,path,w,h,samples,job,extra):
                self.assertEqual(r['active'],0)
                self.assertEqual(len(extra),1)
                image=QImage(w,h,QImage.Format_RGB32)
                image.fill(0xff927042)
                self.assertTrue(image.save(str(path)))
                image.fill(0xff214579)
                self.assertTrue(image.save(str(extra[0][1])))
            with patch.object(room_render,'trace',side_effect=trace) as render:
                p=room_render.shots(room,[0,1],(320,180),12,1,Job(None),tmp)
                room['look']='Neutral'
                q=room_render.shots(room,[0,1],(320,180),12,1,Job(None),tmp)
                render.assert_called_once()
                self.assertNotEqual(p['media'],q['media'])
                self.assertEqual(len(p['media']),2)
                for i in range(2):
                    raw=QImage(q['media'][i])
                    self.assertEqual(room_look.grade(raw,dict(room,look='Blue hour')).pixel(10,10),
                                     QImage(p['media'][i]).pixel(10,10))
                    self.assertEqual(p['clips'][i]['room3d']['active'],i)

    def test_upholstery_materials(self):
        for fabric in data.FABRICS:
            for kind in data.UPHOLSTERED:
                decor=models.decor_options(data.model(kind,0,0,textile=fabric))
                parts=models.parts(kind,detail=True,decor=decor)
                self.assertTrue(any(p[4]==fabric for p in parts),(kind,fabric))

    def test_seat_replacement_does_not_orphan_contents(self):
        room=data.default_room()
        sofa=next(i for i,obj in enumerate(room['objects']) if obj['kind']=='sofa')
        children=[o for o in room['objects'] if o.get('support')==[sofa,0]]
        self.assertGreater(len(children),0)
        old=deepcopy(room)
        imported=room['objects'][sofa]
        imported.update(kind='glb',path=os.path.abspath('sample.glb'),is_sofa=True,h=.8,seat_height=.55)
        surfaces.follow(room,old)
        data.validate(room)
        self.assertTrue(all(abs(c['z']-.44)<.0001 for c in children))
        old=deepcopy(room)
        imported['is_sofa']=False
        surfaces.follow(room,old)
        data.validate(room)
        self.assertTrue(all('support' not in c for c in children))

    def test_museum_and_library(self):
        for room in [data.library_room(),data.archive_room()]:
            self.assertTrue(any('bay' in obj for obj in room['objects']))
            self.assertEqual(room,data.validate(json.loads(json.dumps(room))))
            for mode in ('plan','orbit','camera'):
                image,_=room_view.draw(room,room_view.Projection(room,mode,320,180),mode)
                self.assertFalse(image.isNull())


class Controls(unittest.TestCase):
    def test_edit_row_and_refit(self):
        app=embercut.app_init()
        room_view._renderer()
        d=room_ui.RoomBuilder()
        d.show()
        app.processEvents()
        def pick(title,choice):
            w=next(w for w in d.scroll.widget().findChildren(QComboBox) if w.accessibleName()==title)
            i=w.findText(choice)
            self.assertGreaterEqual(i,0)
            w.activated.emit(i)
        try:
            d.clear_objects()
            d.line_wall(1)
            self.assertGreaterEqual(d.selected,0)
            pick('Frame','Gothic library')
            pick('Wood','Rosewood')
            pick('Shelf collection','Rare books')
            d.focus_surface()
            d.choose_level(2)
            pick('Shelf 3','Studio pottery')
            ref=d.room['objects'][d.selected]
            self.assertEqual(ref['rows'][2],'ceramics')
            self.assertEqual(ref['finish'],'rosewood')
            self.assertEqual(ref['kind'],'gothic')
            apply=next(b for b in d.scroll.widget().findChildren(QPushButton) if b.text()=='Apply to wall 1')
            apply.click()
            self.assertEqual(d.room['objects'][0]['rows'][2],'ceramics')
            self.assertTrue(d.change(lambda r:r.update(curves={'0':1.})))
            self.assertNotEqual(ref['angle'],d.room['objects'][d.selected]['angle'])
            d.unfocus()
            d.choose_panel('Room')
            d.shape(2)
            self.assertEqual(d.room['outline'],list(data.SHAPES.values())[1])
        finally:
            d.original=d.room
            d.close()
            d.deleteLater()
            QThreadPool.globalInstance().waitForDone(10000)
            app.processEvents()
