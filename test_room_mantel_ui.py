"""Exercise the fireplace editor as one undoable Room Builder action."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QColorDialog, QPushButton

import room_data as data
import room_models
import room_rugs
import room_surfaces
import room_swap
from room_mantel_ui import MantelDialog


class MantelUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import embercut
        cls.app = embercut.app_init()

    def test_design_and_undo(self):
        from room_ui import RoomBuilder
        room = data.default_room(False)
        fire = data.model('fireplace',3,4.8,name='Library',fire={'wood':'cedar'},power=.81)
        vase = data.model('vase',0,0)
        room.update(objects=[fire,vase])
        room_surfaces.attach(room,vase,0,0,3.31,4.75,True)
        editor = RoomBuilder(clip=dict(room3d=room,duration=3))
        self.addCleanup(editor.deleteLater)
        editor.select(0)
        editor.icons.stop()
        before = deepcopy(editor.room)
        action = next(b for b in editor.scroll.widget().findChildren(QPushButton)
                      if b.text()=='Design fireplace…')
        failures = []

        def trial(commit):
            d = QApplication.activeModalWidget()
            try:
                self.assertIsInstance(d,MantelDialog)
                self.assertFalse(d.apply.isEnabled())
                d.choices['hearth_shelf'].setCurrentText('Dark walnut')
                d.choices['hearth_style'].setCurrentText('Ranch house')
                self.assertEqual(d.item['hearth_shelf'],'Dark walnut')
                self.assertIn('36.5 cm',d.size_label.text())
                d.restore()
                self.assertNotIn('hearth_shelf',d.item)
                self.assertEqual(d.item['hearth_style'],'Ranch house')
                d.choices['hearth_style'].setCurrentText('Painted craftsman')
                self.assertEqual(d.item['color'],room_models.HEARTH_COLORS['Painted craftsman'])
                d.choices['hearth_shelf'].setCurrentText('Reclaimed oak')
                d.choices['hearth_base'].setCurrentText('Stone slab')
                d.choices['hearth_lining'].setCurrentText('Blackened steel')
                d.choices['hearth_grate'].setCurrentText('Low basket')
                with patch.object(QColorDialog,'getColor',return_value=QColor('#715743')):
                    d.swatches['hearth_shelf_color'].click()
                    d.match['hearth_shelf_color'].click()
                    self.assertNotIn('hearth_shelf_color',d.item)
                    d.swatches['hearth_shelf_color'].click()
                d.in_room.click()
                d.compare.click()
                self.assertEqual(d.view.scene['objects'][0],before['objects'][0])
                self.assertFalse(d.apply.isEnabled())
                d.compare.click()
                self.assertEqual(d.view.scene['objects'][0],d.item)
                self.assertTrue(d.apply.isEnabled())
                self.assertEqual(editor.room,before)
                if commit:
                    d.apply.click()
                else:
                    d.reject()
            except BaseException as error:
                failures.append(error)
                d.reject()
        for commit in (False,True):
            self.assertEqual(editor.room,before)
            self.assertFalse(editor.back)
            QTimer.singleShot(0,lambda:trial(commit))
            action.click()
            if failures:
                raise failures[0]
        result = data.editable(json.loads(json.dumps(editor.room)))
        self.assertEqual(result['objects'][1:],before['objects'][1:])
        self.assertEqual(result['objects'][0],dict(before['objects'][0],
                         hearth_style='Painted craftsman',color='#ebe7dc',hearth_shelf='Reclaimed oak',
                         hearth_lining='Blackened steel',hearth_shelf_color='#715743',
                         hearth_base='Stone slab',hearth_grate='Low basket'))
        self.assertEqual(editor.back,[before])
        editor.undo()
        self.assertEqual(editor.room,before)
        editor.redo()
        self.assertEqual(editor.room,result)

    def test_existing_rug_warning_on_swap(self):
        room = data.default_room(False)
        fire = data.model('fireplace',3,4.8)
        rug = data.model('rug',3,3.5,w=2,d=1.3)
        room.update(objects=[fire,rug])
        self.assertFalse(room_rugs.hearth_warning(room,fire))
        choice = next(c for c in room_swap.choices(fire) if c[0]=='Fieldstone hearth')
        new = room_swap.preview(room,0,choice)
        fire = new['objects'][0]
        self.assertIn('25 cm',room_rugs.hearth_warning(new,fire))
        self.assertEqual(new['objects'][1],rug)
        self.assertFalse(room_rugs.hearth_warning(new,dict(fire,hearth_base='Flush')))
