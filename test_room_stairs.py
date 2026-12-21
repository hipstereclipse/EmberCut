"""Landing, trim and material contracts in the editor and both renderers."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QPushButton

import embercut
import room_balconies as balconies
import room_data as data
import room_models as models
import room_stairs as stairs
import room_surfaces as surfaces
import room_ui
import room_view as view


def pieces(obj, detail=False):
    return models.parts(obj['kind'],obj['color'],detail,decor=models.decor_options(obj))


class StairTests(unittest.TestCase):
    def test_open_and_carpeted_flights(self):
        for kind in stairs.MODELS:
            with self.subTest(kind=kind):
                obj=data.model(kind,0,0,runner='Medallion',runner_color='#329888',
                               runner_trim='#cc8822',treads='Carrara marble',steps=19)
                for detail in (False,True):
                    parts=pieces(obj,detail)
                    self.assertIn('marble',{p[4] for p in parts})
                    self.assertIn('#329888',{p[3] for p in parts})
                    self.assertIn('#cc8822',{p[3] for p in parts})
                    self.assertGreaterEqual(sum(p[0]=='runner_flower' for p in parts),19)
                    bare=pieces(dict(obj,runner='None',risers='Open'),detail)
                    self.assertFalse({'weave','velvet'} & {p[4] for p in bare})
                    self.assertLess(len(bare),len(parts))

    def test_winders_are_closed_and_supports_stay_below_the_treads(self):
        for kind in (*stairs.SPIRALS,'sweep','imperial'):
            for steps in (8,28):
                for turn in ('Left','Right'):
                    obj=data.model(kind,0,0,turn=turn,steps=steps,runner='None')
                    for detail in (False,True):
                        checked=set()
                        for shape,(_,_,z),size,*_ in pieces(obj,detail):
                            if shape not in stairs.SHAPES or (shape,size) in checked:
                                continue
                            checked.add((shape,size))
                            points,faces,flags=stairs.mesh(shape,size,draft=not detail)
                            self.assertEqual(len(flags),len(faces))
                            a,b,c,d=np.asarray(points)[faces].transpose(1,0,2)
                            n,m=np.cross(b-a,c-a),np.cross(c-a,d-a)
                            self.assertTrue((np.sum(n*m,axis=1)>0).all())
                            self.assertGreater(np.sum(a*(n+m)),0)
                            edges=Counter((i,j) for face in faces for i,j in zip(face,face[1:]+face[:1]))
                            self.assertTrue(all(count==1 and edges[j,i]==1 for (i,j),count in edges.items()))
                            if shape.startswith('skirt_'):
                                pitch=(obj['h']-stairs.GUARD)/steps
                                top=z+max(v[2] for v in points)
                                self.assertAlmostEqual(top+min(.055,pitch*.34),round(top/pitch)*pitch)

    def test_turn_alignment_and_resize(self):
        for kind in stairs.MODELS:
            if kind in stairs.TWIN:
                continue  # Twin landings have a separate test.
            for turn in (('Left','Right') if kind in stairs.TURNS else ('Left',)):
                with self.subTest(kind=kind,turn=turn):
                    item=data.model(kind,3,2,32,z=.25,h=4.18,turn=turn)
                    item['w']*=1.08
                    item['d']*=.84
                    deck=data.model('balcony_bay',0,0,access='Continuous')
                    surfaces.join_landing(item,deck,move_stair=False)
                    for fitted in (False,True):
                        if fitted:
                            deck.update(angle=-78,x=4,y=6,z=1.86,w=3.2)
                            surfaces.join_landing(item,deck,move_stair=True)
                        offset,width=stairs.exit_edge(item)
                        self.assertLessEqual(width,balconies.gap(deck['kind'],deck['access'])*deck['w']/4.6+1e-6)
                        np.testing.assert_allclose(surfaces.world(item,offset,item['d']/2),
                                                   surfaces.world(deck,0,-deck['d']/2))
                        height=surfaces.heights(deck)[0]
                        mesh=view.furniture(item,7)
                        self.assertTrue((mesh[:,12]==7).all())
                        p=mesh[:,:9].reshape(-1,3)
                        self.assertTrue(np.isfinite(p).all())
                        self.assertAlmostEqual(p[:,2].min(),item['z'],places=5)
                        self.assertAlmostEqual(p[:,2].max(),height+stairs.GUARD,places=5)
                        uv=(p[:,:2]-[item['x'],item['y']])@view.rotation(z=item['angle'])[:2,:2]
                        # At the actual seam the rounded tread is up to 8 mm
                        # below the flat walking surface.
                        top=uv[(abs(p[:,2]-height)<.009) & np.isclose(uv[:,1],item['d']/2),0]
                        self.assertGreater(len(top),0)
                        self.assertAlmostEqual((top.min()+top.max())/2,offset,delta=.015)

    def test_validate_and_round_trip(self):
        room=data.default_room(False)
        obj=data.model('spiral',2,2,steps=17,turn='Right',runner='Plain velvet',
                       railing='Turned wood',finish='walnut',runner_color='#266851')
        room.update(objects=[obj])
        self.assertEqual(data.editable(json.loads(json.dumps(room))),room)
        for key,value in (('steps',7),('steps',29),('steps',10.5),('turn','Backward'),('runner','Silk'),
                          ('runner_color','#aabb'),('runner_trim',12),('risers','Ash'),('treads',[]),
                          ('railing','Wire'),('h',.2),('runner_width',0)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                data.validate(dict(room,objects=[dict(obj,**{key:value})]))


class StairEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=embercut.app_init()
        view._renderer()

    def setUp(self):
        self.enterContext(patch.object(room_ui.RoomBuilder,'load_icons'))
        self.editor=room_ui.RoomBuilder(clip={'room3d':data.default_room(False),'duration':2})
        self.editor.resize(1240,810)
        self.editor.show()
        self.app.processEvents()

    def tearDown(self):
        self.editor.hide()
        self.editor.deleteLater()
        self.app.processEvents()

    def control(self,kind,name):
        return next(w for w in self.editor.scroll.widget().findChildren(kind) if w.accessibleName()==name)

    def choose(self,name,label):
        widget=self.control(QComboBox,name)
        i=widget.findText(label)
        self.assertGreaterEqual(i,0)
        widget.activated.emit(i)

    def place(self,kind):
        e=self.editor
        e.show_group(models.MODELS[kind][1])
        item=next(e.items.item(i) for i in range(e.items.count()) if e.items.item(i).data(Qt.UserRole)==kind)
        self.assertFalse(item.isHidden())
        e.prepare_model(item)
        self.assertIsNotNone(e.canvas.pending)
        QTest.mouseClick(e.canvas,Qt.LeftButton,pos=e.canvas.point(3.5,2.4).toPoint())
        self.app.processEvents()
        self.assertEqual(e.room['objects'][-1]['kind'],kind)

    def test_customize_join_and_reopen(self):
        e=self.editor
        self.place('spiral')
        self.assertLess(e.room['objects'][0]['h'],e.room['height'])
        self.choose('Steps','18')
        self.choose('Turn','Right')
        self.choose('Carpet runner','Double border')
        self.choose('Wood grain','Cherry')
        with patch('room_ui.QColorDialog.getColor',return_value=QColor('#147453')):
            self.control(QPushButton,'Carpet color').click()
        self.control(QDoubleSpinBox,'Rise').setValue(1.85)
        stair=e.room['objects'][0]
        self.assertEqual((stair['steps'],stair['runner'],stair['finish'],stair['runner_color']),
                         (18,'Double border','cherry','#147453'))
        self.choose('Add matching balcony','Bow balcony')
        self.assertEqual(e.selected,1)
        self.assertAlmostEqual(surfaces.heights(e.room['objects'][1])[0],1.85)
        e.focus_surface()
        e.prepare(data.model('chair',0,0))
        self.assertEqual(e.canvas.focus,1)
        e.place_object(e.canvas.pending,3.5,3.6)
        self.assertEqual(e.room['objects'][2]['support'],[1,0])
        e.unfocus()
        e.select(0)
        self.choose('Steps','Automatic · 10')
        self.assertNotIn('steps',e.room['objects'][0])
        self.choose('Fit to balcony','02   Bow balcony')
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'Foyer.emberroom')
            saved=deepcopy(e.room)
            with patch('room_ui.QFileDialog.getSaveFileName',return_value=(path,'')):
                e.save_room()
            e.clear_objects()
            with patch('room_ui.QFileDialog.getOpenFileName',return_value=(path,'')):
                e.open_room()
            self.assertEqual(e.room,saved)

    def test_grand_foyer_history(self):
        e=self.editor
        self.place('balcony_twin')
        self.choose('Front rail','Continuous')
        self.choose('Add staircase','Grand foyer')
        self.assertEqual(e.room['objects'][0]['access'],'Stair opening')
        self.assertEqual(e.room['objects'][1]['kind'],'imperial')
        snapshot=deepcopy(e.room)
        e.undo()
        self.assertEqual(len(e.room['objects']),1)
        self.assertEqual(e.room['objects'][0]['access'],'Continuous')
        e.redo()
        self.assertEqual(e.room,snapshot)
