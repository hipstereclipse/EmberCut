"""Round trips, renderer variants and live interactions in the room galleries."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtWidgets import QApplication, QComboBox, QDialog

import embercut
import room_data as data
from room_gallery import RoomGallery
import room_looks as looks
import room_models
import room_render
import room_starters as starters
import room_throws as throws
import room_ui
import room_view
from style import Job


class Textiles(unittest.TestCase):
    def test_all_patterns_and_fits(self):
        for kind in throws.SOFAS:
            for drape in throws.OPTIONS['drape'][1]:
                with self.subTest(kind=kind,drape=drape):
                    designs = set()
                    for pattern in throws.OPTIONS['throw'][1][1:]:
                        vertices, faces, slots = throws.mesh(pattern,drape,kind=kind)
                        self.assertGreater(min(z for x,y,z in vertices),0)
                        self.assertTrue(np.isfinite(vertices).all())
                        self.assertEqual(len(faces),len(slots))
                        self.assertLess(max(max(f) for f in faces),len(vertices))
                        self.assertTrue(set(slots) <= set(range(4)))
                        designs.add(tuple(slots))
                    self.assertEqual(len(designs),5)
                    polished = throws.mesh('Tartan',drape,True,kind)
                    self.assertGreater(len(polished[1]),len(faces))

    def test_attached_geometry_and_cache(self):
        for kind in throws.SOFAS:
            sofa = data.model(kind,0,0,throw='None')
            base = room_view.furniture(sofa,3)
            sofa.update(throw='Plain knit',throw_color='#e53abc')
            dressed = room_view.furniture(sofa,3)
            self.assertGreater(len(dressed),len(base))
            self.assertTrue((dressed[:,12]==3).all())
            self.assertTrue(np.any(np.all(dressed[:,9:12]==[229,58,188],axis=1)))
            sofa.update(x=2., y=3., angle=90, w=sofa['w']*1.3)
            transformed = room_view.furniture(sofa,4)
            xyz = dressed[:,:9].reshape(-1,3)
            want = (xyz*[1.3,1,1])@room_view.rotation(z=90).T+[2.,3.,0]
            np.testing.assert_allclose(transformed[:,:9].reshape(-1,3),want,atol=1.e-5)
            self.assertTrue((transformed[:,12]==4).all())
            sofa.update(throw='None')
            self.assertEqual(len(room_view.furniture(sofa,4)),len(base))

    def test_bad_throw_rejected_before_render(self):
        for key,value in [('throw','Unknown'),('throw_trim','red'),('throw_color','#abc'),('drape',[])]:
            room=data.default_room(False)
            room['objects']=[data.model('sofa',2,2,**{key:value})]
            with self.assertRaises(ValueError):
                data.validate(room)


class RoomStyles(unittest.TestCase):
    def test_recommendations_use_the_room(self):
        room=data.default_room(False)
        room.update(weather='Snow',outside='fjord')
        self.assertEqual(looks.ranked(room)[0][0],'frost')
        room.update(weather='Clear',outside='lagoon')
        self.assertEqual(looks.ranked(room)[0][0],'coastal')
        room['objects']=[data.model('menorah',2,1)]
        self.assertIn('dreidel',looks.suggestions(room))
        room['objects']=[data.model('tree',2,1),data.model('gifts',3,2)]
        self.assertIn('stocking',looks.suggestions(room))
        self.assertNotIn('partyhat',looks.suggestions(room))
        for key in starters.STARTERS:
            room=starters.make(key)
            ideas=looks.suggestions(room)
            self.assertTrue(ideas and set(ideas)<=room_models.MODELS.keys())
            self.assertFalse({o['kind'] for o in room['objects']}.intersection(ideas))

    def test_restyle_preserves_layout_and_respects_scope(self):
        original=starters.make('yuletide')
        for style in looks.STYLES:
            room=deepcopy(original)
            looks.apply(room,style,finishes=False,lighting=False)
            self.assertEqual({k:v for k,v in room.items() if k!='objects'},
                             {k:v for k,v in original.items() if k!='objects'})
            for old,new in zip(original['objects'],room['objects'],strict=True):
                for key in ('x','y','z','w','d','h','angle','support','kind','name','finish','textile'):
                    self.assertEqual(old.get(key),new.get(key))
                if old['kind']=='sofa':
                    self.assertEqual(old['color'],new['color'])
                    self.assertEqual(new['throw'],looks.STYLES[style].pattern)
                if old['kind']=='tree':
                    self.assertEqual(new['ornaments'],looks.STYLES[style].tree[0])
            looks.apply(room,style)
            self.assertEqual(data.editable(json.loads(json.dumps(room))),room)

    def test_draft_and_timeline_retain_settings(self):
        room=starters.make('yuletide')
        with tempfile.TemporaryDirectory() as tmp:
            first=room_render.shots(room,[0],(320,180),0,1,Job(None),tmp)
            self.assertEqual(first['clips'][0]['room3d'],room)
            next(o for o in room['objects'] if o['kind']=='tree')['lights']='Off'
            second=room_render.frame(room,320,180,0,Job(None),tmp)
            self.assertNotEqual(Path(first['media'][0]).read_bytes(),Path(second).read_bytes())


class Gallery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=embercut.app_init()
        room_view._renderer()

    def setUp(self):
        # Test the dialog wiring without starting dozens of worker jobs per test.
        self.enterContext(patch.object(RoomGallery,'load_next'))
        self.enterContext(patch.object(room_ui.RoomBuilder,'load_icons'))

    def tearDown(self):
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()

    def test_search_favorites_and_customization(self):
        settings=self.enterContext(patch('room_gallery.QSettings')).return_value
        settings.value.return_value=[]
        gallery=RoomGallery()
        self.addCleanup(gallery.deleteLater)
        gallery.search.setText("St. Patrick’s Day")
        self.assertEqual(gallery.key,'patrick')
        gallery.search.clear()
        gallery.group.setCurrentText('Christmas')
        gallery.search.setText('tartan stockings')
        self.assertEqual(gallery.key,'yuletide')
        self.assertEqual(gallery.style_choice.itemData(1),looks.ranked(gallery.room)[0][0])
        gallery.toggle_favorite()
        settings.setValue.assert_called_with('roomFavorites',['yuletide'])
        gallery.group.setCurrentText('Favorites')
        gallery.search.clear()
        gallery.camera.setCurrentIndex(1)
        gallery.weather.setCurrentText('Rain')
        gallery.style_choice.setCurrentText(looks.STYLES['frost'].name)
        gallery.configure()
        self.assertEqual(gallery.room['active'],1)
        self.assertEqual(gallery.room['weather'],'Rain')
        self.assertEqual(next(o for o in gallery.room['objects'] if o['kind']=='tree')['lights'],'Ice blue')
        self.assertNotEqual(gallery.room,starters.make('yuletide'))
        gallery.search.setText('no such room')
        self.assertIsNone(gallery.room)
        gallery.accept()
        self.assertEqual(gallery.result(),QDialog.Rejected)
        gallery.blank()
        self.assertEqual(gallery.room['objects'],[])

    def test_new_room_opens_picker_but_edit_skips_it(self):
        builder=room_ui.RoomBuilder()
        self.addCleanup(builder.deleteLater)
        opened=[]
        def choose():
            dialog=QApplication.activeModalWidget()
            opened.append(type(dialog))
            if isinstance(dialog,RoomGallery):
                dialog.cards.setCurrentItem(dialog.items['yuletide'])
                dialog.accept()
                QTimer.singleShot(0,choose)
            else:
                dialog.reject()
        QTimer.singleShot(0,choose)
        builder.exec()
        self.assertEqual(opened,[RoomGallery,room_ui.RoomBuilder])
        self.assertEqual(builder.room,starters.make('yuletide'))
        self.assertFalse(builder.back)
        opened.clear()
        editor=room_ui.RoomBuilder(clip=dict(room3d=builder.room,duration=2))
        self.addCleanup(editor.deleteLater)
        QTimer.singleShot(0,choose)
        editor.exec()
        self.assertEqual(opened,[room_ui.RoomBuilder])

    def test_throw_placements_keep_textiles_and_round_trip(self):
        room=data.default_room(False)
        sofa=data.model('sofa',2,2,throw='Tartan',throw_color='#455974',throw_trim='#ffeeab')
        imported=dict(sofa,kind='glb',path=str(Path(tempfile.gettempdir())/'couch.glb'),
                      x=5,is_sofa=True,sofa_front='Left')
        room['objects']=[sofa,imported]
        editor=room_ui.RoomBuilder(clip=dict(room3d=room,duration=2))
        self.addCleanup(editor.deleteLater)
        before=deepcopy(editor.room)
        for index in (0,1):
            for drape in ('Left cascade','Right cascade','Back runner','Folded on seat','Loose on seat'):
                with self.subTest(index=index,drape=drape):
                    editor.select(index)
                    menu=next(w for w in editor.scroll.widget().findChildren(QComboBox)
                              if w.accessibleName()=='Drape')
                    self.assertEqual(menu.currentText(),'Over back')
                    row=menu.findText(drape)
                    self.assertGreaterEqual(row,0)
                    menu.activated.emit(row)
                    saved=data.editable(json.loads(json.dumps(editor.room)))
                    self.assertEqual(saved['objects'][index],dict(before['objects'][index],drape=drape))
                    editor.undo()
                    self.assertEqual(editor.room,before)

    def test_decoration_controls_and_undo(self):
        d=room_ui.RoomBuilder()
        self.addCleanup(d.deleteLater)
        d.record_open(starters.make('yuletide'))
        d.show_group('All holidays')
        d.occasion.setCurrentText('Diwali')
        visible={d.items.item(i).data(Qt.UserRole) for i in range(d.items.count())
                 if not d.items.item(i).isHidden()}
        self.assertEqual(visible,{'diya','rangoli','marigold'})
        before=deepcopy(d.room)
        for kind,key,label,choice in (('tree','topper','Topper','Bow'),('sofa','drape','Drape','Right arm')):
            index=next(i for i,o in enumerate(d.room['objects']) if o['kind']==kind)
            d.select(index)
            menu=next(c for c in d.scroll.widget().findChildren(QComboBox) if c.accessibleName()==label)
            menu.activated.emit(menu.findText(choice))
            self.assertEqual(d.room['objects'][index][key],choice)
            d.undo()
            self.assertEqual(before,d.room)

        def choose(gallery):
            gallery.cards.setCurrentItem(gallery.items['frost'])
            gallery.lighting.setChecked(False)
            return QDialog.Accepted
        with patch.object(RoomGallery,'exec',choose):
            d.choose_style()
        self.assertEqual(d.room['floor'],'marble')
        self.assertEqual(d.room['warmth'],before['warmth'])
        d.undo()
        self.assertEqual(d.room,before)
