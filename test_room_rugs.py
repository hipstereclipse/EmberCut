"""Floor transforms, rug materials, saved rooms and the live object inspector."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from collections import Counter
import json
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QPoint, QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton
import numpy as np

import room_data as data
import room_models
import room_render
import room_rugs as rugs
import room_starters
import room_surfaces as surfaces
import room_ui
import room_view
import rug_catalog
from style import Job


class RugTests(unittest.TestCase):
    def test_binding_and_tassels_are_closed_and_fit_the_rug(self):
        for draft in (True,False):
            for shape,loc,size,*_ in room_models.parts('rug',detail=True):
                points,faces=rugs.woven_mesh(shape,size,draft)
                vertices=np.asarray(points)
                self.assertTrue(np.all(np.abs(vertices)<=np.asarray(size)/2+1.e-8))
                edges=Counter((i,j) for face in faces for i,j in zip(face,face[1:]+face[:1]))
                self.assertTrue(all(i!=j and count==edges[j,i]==1 for (i,j),count in edges.items()))
                if shape=='rug_pile':
                    self.assertGreater(len(set(vertices[:,2])),6)
                    self.assertAlmostEqual(vertices[:,2].max()+loc[2],room_models.MODELS['rug'][4])
            bound=room_models.parts('rug',detail=True,decor=(('rug_edge','Bound'),))
            self.assertEqual([p[0] for p in bound],['rug_pile'])

    def test_starter_clearance_and_reset(self):
        for key in room_starters.STARTERS:
            room = room_starters.make(key)
            for obj in room['objects']:
                if obj['kind']=='rug':
                    with self.subTest(key=key):
                        rugs.check_position(room,obj)
                        copy = deepcopy(room)
                        piece = copy['objects'][room['objects'].index(obj)]
                        rugs.dress(piece,'Cochineal')
                        piece.update(angle=53,x=-40,z=4.)
                        rugs.reset(copy,piece)
                        self.assertEqual(piece['rug_pattern'],'Kilim')
                        self.assertEqual(piece['z'],0)
                        rugs.check_position(copy,piece)
                        data.validate(copy)

    def test_rotated_corner_keeps_opposite_anchor(self):
        obj = data.model('rug',2,3,31)
        anchor = surfaces.world(obj,-obj['w']/2,obj['d']/2)
        start = surfaces.world(obj,obj['w']/2,-obj['d']/2)
        end = surfaces.world(obj,obj['w']/2+.5,-obj['d']/2+.25)
        rugs.transform(obj,(1,-1),start,end)
        np.testing.assert_allclose(surfaces.world(obj,-obj['w']/2,obj['d']/2),anchor)
        np.testing.assert_allclose(surfaces.world(obj,obj['w']/2,-obj['d']/2),end)

    def test_large_drag_stops_before_hearth(self):
        room = data.default_room(False)
        obj = data.model('rug',3.5,2.)
        fire = data.model('fireplace',3.5,5.)
        room['objects']=[obj,fire]
        start = obj.copy()
        obj.update(y=4.5)
        self.assertIn('hearth',rugs.constrain_drag(room,obj,start))
        rugs.check_position(room,obj)
        space = fire['y']-obj['y']-(obj['d']+fire['d'])/2
        self.assertAlmostEqual(space,.25,delta=.002)

    def test_overhang_and_rotated_fire_clearance(self):
        room = data.default_room(False)
        room['outline'] = data.SHAPES['L-shaped']
        obj = data.model('rug',4.7,1.2)
        room['objects'] = [obj]
        with self.assertRaisesRegex(ValueError,'inside'):
            rugs.check_position(room,obj)
        obj.update(x=3.5,y=3.,angle=20)
        fire = data.model('fireplace',*surfaces.world(obj,0,1.48),angle=20)
        room['objects'].append(fire)
        with self.assertRaisesRegex(ValueError,'hearth'):
            rugs.check_position(room,obj)
        fire['x'],fire['y'] = surfaces.world(obj,0,1.7)
        rugs.check_position(room,obj)

    def test_preserve_legacy_room_and_validate_new_fields(self):
        room = data.default_room(False)
        obj = data.model('rug',3.5,2.8)
        room['objects']=[obj]
        legacy=deepcopy(room)
        self.assertEqual(data.editable(room),legacy)
        self.assertEqual(dict(room_models.decor_options(obj))['rug_pattern'],'Berber')
        for key,value in [('rug_pattern','bad'),('rug_fibre',[]),('rug_edge',3),('rug_trim','#12')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                data.validate(dict(room,objects=[dict(obj,**{key:value})]))
        for design in rugs.DESIGNS:
            rugs.dress(obj,design)
            self.assertEqual(room,data.editable(json.loads(json.dumps(room))))
            parts=room_models.parts('rug',detail=True,decor=room_models.decor_options(obj))
            self.assertEqual(len(parts)>1,obj['rug_edge']=='Fringe')
            self.assertEqual(parts[0][4],'rug')

    def test_material_and_pattern_invalidate_both_render_paths(self):
        room=data.default_room(False)
        obj=data.model('rug',3.5,2.8,color='#2b4e68',rug_trim='#e8c989')
        room['objects']=[obj]
        view=room_view.Projection(room,'plan',540,360,zoom=1.8)
        for key,values in [('rug_pattern',rugs.PATTERNS),('rug_fibre',rugs.FIBRES),
                           ('rug_trim',('#eeaaaa','#2d5590'))]:
            cache=room_view.ViewCache()
            seen=set()
            raw=set()
            for value in values:
                obj[key]=value
                seen.update(room_render.fingerprint(room,540,360,samples) for samples in (0,12))
                image,_=room_view.draw(room,view,'plan',cache=cache)
                raw.add(bytes(image.constBits()))
            self.assertEqual(len(seen),2*len(values))
            if room_view._renderer().interactive:
                self.assertEqual(len(raw),len(values))

    def test_photo_catalog_keeps_shape_and_rejects_paths(self):
        room=data.default_room(False)
        obj=data.model('rug',3.1,2.8,29,w=3.2,d=1.35,rug_edge='Bound',rug_fibre='Silk')
        room['objects']=[obj]
        original=obj.copy()
        for design in rug_catalog.DESIGNS:
            with self.subTest(design=design):
                rugs.dress(obj,design)
                self.assertEqual(obj,dict(original,rug_pattern=design,color='#ffffff'))
                self.assertEqual(data.editable(json.loads(json.dumps(room))),room)
        obj['rug_pattern']='scene_../../outside'
        with self.assertRaisesRegex(ValueError,'pattern'):
            data.validate(room)

    def test_independent_photos_follow_the_same_mesh(self):
        room=data.default_room(False)
        left=data.model('rug',1.8,2.8,12,w=2.2,d=2.)
        right=data.model('rug',5.2,2.8,-12,w=2.2,d=2.)
        room['objects']=[left,right]
        rugs.dress(right,'tabriz')
        view=room_view.Projection(room,'plan',540,360)
        cache=room_view.ViewCache()
        def draw(design):
            rugs.dress(left,design)
            image,ids=room_view.draw(room,view,'plan',cache=cache)
            return np.frombuffer(image.constBits(),np.uint32).copy().reshape(ids.shape),ids
        first,ids=draw('scene_ryokan')
        second,updated=draw('tartan')
        np.testing.assert_array_equal(ids,updated)
        np.testing.assert_array_equal(first[ids!=0],second[ids!=0])
        if room_view._renderer().interactive:
            self.assertGreater(np.count_nonzero(first!=second),.6*np.count_nonzero(ids==0))

    def test_depth_order_and_floor_restoration(self):
        room=data.default_room(False)
        obj=data.model('rug',3.5,2.8)
        table=data.model('table',3.5,2.8,z=.018)
        book=data.model('books',3.5,2.8,z=.408,support=[1,0])
        room['objects']=[obj,table,book]
        camera=room_view.Projection(room,'plan',400,300)
        _,ids=room_view.draw(room,camera,'plan')
        self.assertEqual(ids[150,200],2)
        self.assertEqual(ids[150,223],1)
        self.assertEqual(ids[150,237],0)
        before=deepcopy(room)
        surfaces.remove(room,0)
        rugs.settle(room,before)
        self.assertAlmostEqual(table['z'],0)
        self.assertAlmostEqual(book['z'],table['h'])
        self.assertEqual(book['support'],[0,0])
        _,ids=room_view.draw(room,camera,'plan')
        self.assertLess(ids[150,237],0)
        self.assertEqual(ids[150,200],1)
        data.validate(room)

    @unittest.skipUnless(os.environ.get('EMBERCUT_TEST_CYCLES') and room_render.blender(),
                         'Set EMBERCUT_TEST_CYCLES=1 for the Blender integration test')
    def test_cycles_and_draft_pattern_render(self):
        room=data.default_room(False)
        room.update(look='Neutral',ambient=1.3,daylight=1.3)
        room['cameras'][0].update(x=3.5,y=.3,z=3.,tx=3.5,ty=3.,tz=0,lens=20.)
        room['objects']=[data.model('window',0,2.7,90,wall=3,w=4,h=2.5,z=.3)]
        for i,design in enumerate(rugs.DESIGNS):
            obj=data.model('rug',1.32+(i%3)*2.18,2.46+(i//3)*1.72,w=2.08,d=1.52)
            rugs.dress(obj,design)
            room['objects'].append(obj)
        with tempfile.TemporaryDirectory() as directory:
            for samples in (0,3,6):
                path=room_render.frame(room,640,360,samples,Job(None),directory)
                image=QImage(path)
                self.assertEqual(image.width(),640)
                red=image.pixelColor(320,236)
                self.assertGreater(red.red(),red.blue()+25)


class RugEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        room=data.default_room(False)
        room['objects']=[data.model('rug',3.5,2.8)]
        room['cameras'][0].update(x=3.5,y=.15,z=2.8,tx=3.5,ty=2.8,tz=0,lens=18)
        with patch.object(room_ui,'Job'):
            self.editor=room_ui.RoomBuilder(clip={'room3d':room,'duration':2})
        self.canvas=self.editor.canvas
        self.canvas.ready=True
        self.editor.resize(1200,750)
        self.editor.show()
        self.editor.snap.setChecked(False)
        self.app.processEvents()

    def tearDown(self):
        self.editor.hide()
        self.editor.deleteLater()
        QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()

    def drag(self,a,b):
        c=self.canvas
        start,end=(a+c.offset).toPoint(),(b+c.offset).toPoint()
        QTest.mousePress(c,Qt.LeftButton,pos=start)
        QTest.mouseMove(c,end)
        QTest.mouseRelease(c,Qt.LeftButton,pos=end)
        self.app.processEvents()

    def test_handles_and_history_in_all_views(self):
        c,e=self.canvas,self.editor
        for mode in ('plan','orbit','camera'):
            with self.subTest(mode=mode):
                e.mode(mode)
                self.app.processEvents()
                before=deepcopy(e.room)
                obj=before['objects'][0]
                self.drag(c.point(3.1,2.8,.018),c.point(3.3,2.55,.018))
                moved=deepcopy(e.room)
                self.assertAlmostEqual(moved['objects'][0]['x'],3.7,delta=.04)
                self.assertAlmostEqual(moved['objects'][0]['y'],2.55,delta=.04)
                self.assertEqual(moved['cameras'],before['cameras'])
                e.undo()
                self.assertEqual(before,e.room)
                e.select(0)
                self.app.processEvents()
                handle=c.rug_handles(e.room)[1,1]
                self.drag(handle,c.point(5.15,3.94,.018))
                self.assertGreater(e.room['objects'][0]['w'],obj['w']+.15)
                self.assertGreater(e.room['objects'][0]['d'],obj['d']+.1)
                e.undo()
                e.select(0)
                self.app.processEvents()
                handle=c.rug_handles(e.room)['rotate']
                self.drag(handle,handle+QPoint(42,0))
                self.assertGreater(abs(e.room['objects'][0]['angle']),4.)
                e.undo()
                self.assertEqual(e.room,before)

    def test_rug_changes_keep_camera_framing_and_window_double_click(self):
        e,c = self.editor,self.canvas
        room = data.default_room()
        room['cameras'][0].update(x=3.5,y=.23,z=2.27,tx=3.51,ty=3.78,tz=.43,lens=19,
                                   sky_zoom=1.2,sky_x=.15,sky_y=-.09)
        e.record_open(room)
        e.mode('camera')
        idx = next(i for i,o in enumerate(room['objects']) if o['kind']=='rug')
        e.select(idx)
        self.app.processEvents()
        def pixel(value):
            rows,cols=np.where(c.ids==value)
            at=len(rows)//2
            return c.offset.toPoint()+QPoint(int(cols[at]),int(rows[at]))
        with patch.object(e,'sky_dialog') as choose:
            QTest.mouseDClick(c,Qt.LeftButton,pos=pixel(idx))
            choose.assert_not_called()
            QTest.mouseDClick(c,Qt.LeftButton,pos=pixel(-1))
            choose.assert_called_once_with()
        cameras=deepcopy(e.room['cameras'])
        e.change(lambda r:rugs.dress(r['objects'][idx],'Cypress'))
        e.change(lambda r:rugs.reset(r,r['objects'][idx]))
        self.assertEqual(e.room['cameras'],cameras)

    def test_place_another_rug_in_tight_space(self):
        e=self.editor
        e.prepare(data.model('rug',0,0))
        e.place_object(e.canvas.pending,1,2.8)
        items=e.room['objects']
        self.assertEqual(len(items),2)
        self.assertEqual(items[1]['x'],1)
        self.assertLess(items[1]['w'],items[0]['w'])
        rugs.check_position(e.room,items[1])
        e.undo()
        self.assertEqual(len(e.room['objects']),1)

    def test_preset_reset_remove_and_redo(self):
        e=self.editor
        e.select(0)
        def control(label,kind=QComboBox):
            return next(w for w in e.scroll.widget().findChildren(kind)
                        if (w.text() if kind==QPushButton else w.accessibleName())==label)
        designs=control('Rug design')
        self.assertFalse(designs.itemIcon(2).isNull())
        designs.activated.emit(2)
        self.assertEqual(e.room['objects'][0]['rug_pattern'],'Kilim')
        control('Material').activated.emit(2)
        self.assertEqual(e.room['objects'][0]['rug_fibre'],'Silk')
        e.change(lambda r:r['objects'][0].update(angle=33,w=1.4,y=2.1))
        control('Reset rug placement',QPushButton).click()
        self.assertEqual(e.room['objects'][0]['angle'],0)
        self.assertEqual(e.room['objects'][0]['rug_fibre'],'Silk')
        before=deepcopy(e.room)
        control('Remove',QPushButton).click()
        self.assertEqual(e.room['objects'],[])
        e.undo()
        self.assertEqual(e.room,before)
        e.redo()
        self.assertEqual(e.room['objects'],[])

    def test_photo_picker_and_undo(self):
        e=self.editor
        e.select(0)
        def designs():
            return next(w for w in e.scroll.widget().findChildren(QComboBox)
                        if w.accessibleName()=='Rug design')
        picker=designs()
        names=[picker.itemText(i) for i in range(1,picker.count())]
        self.assertCountEqual(names,[*rug_catalog.WEAVES.values(),*rug_catalog.DESIGNS.values()])
        for design,name in rug_catalog.DESIGNS.items():
            i=picker.findData(design)
            self.assertEqual(picker.itemText(i),name)
            self.assertFalse(picker.itemIcon(i).isNull())
        before=deepcopy(e.room)
        picker.activated.emit(picker.findData('scene_ryokan'))
        self.assertEqual(designs().currentData(),'scene_ryokan')
        self.assertEqual(e.room['objects'][0]['rug_pattern'],'scene_ryokan')
        e.undo()
        self.assertEqual(e.room,before)
