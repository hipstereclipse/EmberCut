"""End-to-end swaps, from the room inspector through saving and undo."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

import room_data as data
import room_pillows as pillows
import room_surfaces as surfaces
import room_swap as swap
import room_view


def trial(room, index, key, keep_size=False):
    choice = next(c for c in swap.choices(room['objects'][index]) if key in c[:2])
    return swap.preview(room, index, choice, keep_size)


class SwapTests(unittest.TestCase):
    def test_wall_fit_and_identity(self):
        room = data.default_room()
        room['objects'][0].update(name='North light', power=1.7, color='#123123')
        before = deepcopy(room)
        frame = trial(room, 0, 'Georgian')
        self.assertEqual(frame['objects'][0], dict(before['objects'][0], window_style='Georgian'))
        second = trial(room, 0, 'Fanlight')
        self.assertEqual(second['objects'][0]['window_style'], 'Fanlight')
        self.assertEqual(room, before)
        door = trial(room, 2, 'glassdoor')['objects'][2]
        for key in ('wall', 'angle', 'x', 'y', 'z', 'w', 'd', 'h', 'power'):
            self.assertEqual(door[key], room['objects'][2][key])

    def test_book_wall_with_manual_contents(self):
        room = data.default_room(False)
        data.book_wall(room, 2)
        base = room['objects'][1]
        base.update(rows=['books','tomes'], name='Signed editions', finish='ash')
        item = data.model('vase', 0, 0)
        surfaces.attach(room, item, 1, 2, base['x']+.24, base['y'], True)
        room['objects'].append(item)
        r = trial(room, 1, 'gothic')
        self.assertEqual(r['objects'][1], dict(base, kind='gothic', color=data.MODELS['gothic'][-1]))
        self.assertEqual(r['objects'][-1], item)
        self.assertEqual(r['objects'][2:],room['objects'][2:])
        self.assertEqual(data.editable(json.loads(json.dumps(r))), r)

    def test_seat_table_and_their_contents(self):
        room = data.default_room()
        idx, = pillows.children(room,9)
        for key in ('diningchair', 'loveseat', 'stool'):
            changed = trial(room,9,key)
            obj = changed['objects'][9]
            child = changed['objects'][idx]
            self.assertEqual(child['support'],[9,0])
            self.assertAlmostEqual(child['z'], surfaces.heights(obj)[0])
            self.assertEqual(len(changed['objects']), len(room['objects']))
            self.assertEqual(data.editable(json.loads(json.dumps(changed))), changed)
        table = trial(room,10,'lowtable')
        for idx in (11,12):
            self.assertAlmostEqual(table['objects'][idx]['z'], surfaces.heights(table['objects'][10])[0])
        fixed = trial(room,10,'lowtable',True)
        for key in 'wdh':
            self.assertEqual(fixed['objects'][10][key],room['objects'][10][key])

    def test_fire_and_unsupported_surface(self):
        room = data.default_room()
        old = room['objects'][4]
        old.update(power=.67, fire={'wood':'cedar', 'flame_color':'green'})
        hearth = trial(room,4,'Oak & tile hearth')
        self.assertEqual(hearth['objects'][4]['name'],'Oak & tile hearth')
        stove = trial(hearth,4,'stove')['objects'][4]
        self.assertEqual(stove['name'],data.MODELS['stove'][0])
        self.assertEqual(stove['power'],old['power'])
        self.assertEqual(stove['fire'],old['fire'])
        self.assertNotIn('hearth_style',stove)
        room['objects'].append(data.model('vase', old['x'], old['y'], z=old['h'], support=[4,0]))
        before = deepcopy(room)
        with self.assertRaisesRegex(ValueError, 'supporting surface'):
            trial(room,4,'stove')
        self.assertEqual(room,before)
        self.assertEqual(trial(room,4,'Slate hearth')['objects'][-1],before['objects'][-1])

    def test_rug_proportions_do_not_compound_and_custom_cut_survives_a_finish(self):
        import room_rug_styles
        room=data.default_room(False)
        room['objects']=[data.model('rug',3.5,2.8,name='Near the hearth')]
        for name in ('Garnet runner','Rose arch')*3:
            room=trial(room,0,name)
            rug=room['objects'][0]
            self.assertEqual(rug['name'],'Near the hearth')
            style=room_rug_styles.DESIGNS[name]
            self.assertEqual((rug['w'],rug['d'],rug['h']),(style.w,style.d,style.h))
            self.assertEqual(bool(rug.get('rug_outline')),bool(style.outline))
        recolored=trial(room,0,'Coastal linen')['objects'][0]
        self.assertEqual(recolored['rug_outline'],rug['rug_outline'])
        fitted=trial(room,0,'Garnet round',True)['objects'][0]
        self.assertEqual([fitted[k] for k in 'wdh'],[rug[k] for k in 'wdh'])
        # Centre stays fixed even when a new runner is too large near a wall.
        rug.update(x=.84)
        small=trial(room,0,'Garnet runner')['objects'][0]
        self.assertEqual(small['x'],.84)
        self.assertLessEqual(small['w'],1.68)

    def test_round_table_refits_corners_at_the_same_size(self):
        room=data.default_room(False)
        base=data.model('sledcoffee',3,2)
        room['objects']=[base,data.model('books',3,2,w=base['w'],d=base['d'],
                                         z=base['h'],support=[0,0])]
        changed=trial(room,0,'tambourcoffee',True)['objects']
        self.assertAlmostEqual(changed[1]['w'],base['w']/(2**.5))
        self.assertEqual(changed[1]['support'],[0,0])

    def test_imported_seat_frame_and_fabric_defaults(self):
        item=data.model('sofa',2,2,5,w=1,d=2)
        item.update(kind='glb',path='/tmp/sofa.glb',is_sofa=True,sofa_front='Right')
        seat=swap.replacement(item,('Chesterfield','chesterfield',{}),3,True)
        self.assertEqual((seat['angle'],seat['w'],seat['d']),(95,2,1))
        self.assertEqual(seat['textile'],'leather')
        soft=swap.replacement(seat,('Cloud sofa','cloud',{}),3)
        self.assertEqual(soft['textile'],'boucle')
        seat.update(textile='velvet',throw='None')
        custom=swap.replacement(seat,('Cloud sofa','cloud',{}),3)
        self.assertEqual((custom['textile'],custom['throw']),('velvet','None'))

    def test_compatible_motion_and_custom_name(self):
        room = data.default_room(False)
        bird_model = data.model('wildlife-cardinal',3,2,name='Pip',phase=.2,pace=.5,action='still',
                         cues=[dict(state='crest',start=3.,duration=2.)])
        room['objects'].append(bird_model)
        bird = trial(room,0,'wildlife-jay')['objects'][0]
        for key in ('name','phase','pace','action','cues'):
            self.assertEqual(bird[key],bird_model[key])

    def test_imported_file_and_credit(self):
        from test_room_glb import sample, write
        with TemporaryDirectory() as folder:
            path = Path(folder)/'New seat.glb'
            write(path, *sample())
            obj = swap.imported_model(path, 'Seat', 'Artist', (2., .9, 1.), is_sofa=True)
            room = data.default_room()
            room['objects'][8].update(throw='Tartan', throw_trim='#eecc88')
            new = swap.preview(room,8,('Seat','glb',obj))
            item = new['objects'][8]
            self.assertEqual(item['credit'], 'Artist')
            self.assertEqual(item['path'], str(path))
            self.assertEqual(item['angle'], room['objects'][8]['angle'])
            self.assertEqual(item['throw'],'Tartan')
            self.assertEqual(pillows.children(new,8),pillows.children(room,8))
            self.assertEqual(data.editable(json.loads(json.dumps(new)),files=True),new)
            back = trial(new,8,'loft')
            self.assertNotIn('path',back['objects'][8])
            self.assertNotIn('credit',back['objects'][8])
            self.assertEqual(back['objects'][8]['throw_trim'],'#eecc88')


class SwapDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import embercut
        cls.app = embercut.app_init()
        room_view._renderer()

    def setUp(self):
        from room_ui import RoomBuilder
        room = data.default_room(False)
        room['objects']=[data.model('chair',3,2,angle=45), data.model('rug',3,2)]
        self.editor = RoomBuilder(clip={'room3d':room,'duration':3})
        self.editor.select(0)
        self.editor.show()
        self.app.processEvents()
        self.editor.icons.stop()

    def tearDown(self):
        self.editor.hide()
        self.editor.deleteLater()
        self.app.processEvents()

    def wait(self, condition):
        deadline = time.monotonic()+20
        while not condition() and time.monotonic()<deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(condition())

    def run_dialog(self, action, shortcut=False):
        # Run the real modal loop. Propagate assertion failures out of Qt.
        from room_swap_ui import SwapDialog
        failures = []
        def interact():
            dialog = QApplication.activeModalWidget()
            try:
                self.assertIsInstance(dialog,SwapDialog)
                action(dialog)
            except BaseException as exc:
                failures.append(exc)
                if dialog:
                    dialog.reject()
        self.editor.activateWindow()
        self.app.processEvents()
        QTimer.singleShot(0,interact)
        if shortcut:
            self.editor.canvas.setFocus()
            QTest.keyClick(self.editor.canvas,Qt.Key_R,Qt.ControlModifier)
        else:
            button = next(b for b in self.editor.scroll.widget().findChildren(QPushButton)
                          if b.text()=='Swap object…')
            QTest.mouseClick(button,Qt.LeftButton)
        self.app.processEvents()
        if failures:
            raise failures[0]

    def test_compare_filter_cancel_then_commit_undo_redo(self):
        editor = self.editor
        before = deepcopy(editor.room)
        def cancel(d):
            d.search.setText('nothing matches')
            self.assertFalse(d.confirm.isEnabled())
            d.search.setText('spindle')
            self.wait(d.confirm.isEnabled)
            self.assertEqual(d.candidate['objects'][0]['kind'],'diningchair')
            after = d.view.pixmap().toImage()
            d.compare.click()
            self.wait(lambda: d.status.text()=='Original')
            self.assertFalse(d.confirm.isEnabled())
            self.assertNotEqual(d.view.pixmap().toImage(),after)
            self.assertEqual(editor.room,before)
            self.assertFalse(editor.back)
            QTest.keyClick(d,Qt.Key_Escape)
        self.run_dialog(cancel)
        self.assertEqual(editor.room,before)
        self.assertEqual(editor.selected,0)
        self.assertFalse(editor.back)

        def confirm(d):
            d.list.setCurrentRow(2)
            d.list.setCurrentRow(1)
            d.keep.click()
            d.isolated.click()
            self.assertFalse(d.confirm.isEnabled())
            self.wait(d.confirm.isEnabled)
            self.expected=deepcopy(d.candidate)
            d.confirm.click()
        self.run_dialog(confirm,shortcut=True)
        self.assertEqual(editor.room,self.expected)
        self.assertEqual(editor.selected,0)
        self.assertEqual(editor.room['objects'][0]['kind'],'stool')
        self.assertEqual(editor.room['objects'][0]['w'],before['objects'][0]['w'])
        self.assertEqual(editor.back,[before])
        editor.undo()
        self.assertEqual(editor.room,before)
        editor.redo()
        self.assertEqual(editor.room,self.expected)

    def test_starting_mantel_and_cut_then_swap_while_editing_outline(self):
        editor=self.editor
        for kind,style,key in [('fireplace','Regency limestone','hearth_style'),
                               ('window','Fanlight','window_style'),('rug','Garnet round','name')]:
            original=deepcopy(editor.room)
            row=next(editor.items.item(i) for i in range(editor.items.count())
                     if editor.items.item(i).data(Qt.UserRole)==kind)
            editor.prepare_model(row)
            menu=editor.start_style
            idx=menu.findText(style)
            self.assertGreater(idx,0)
            self.wait(lambda:not menu.itemIcon(idx).isNull())
            menu.setCurrentIndex(idx)
            menu.activated.emit(idx)
            self.assertEqual(editor.canvas.pending[key],style)
            self.assertEqual(editor.room,original)
            if kind!='rug':
                editor.cancel_place()
        editor.place_object(editor.canvas.pending,5.3,3.8)
        editor.toggle_outline()
        editor.canvas.outline_point=20
        def confirm(dialog):
            dialog.hd.click()
            dialog.search.setText('Garnet runner')
            self.wait(dialog.confirm.isEnabled)
            dialog.confirm.click()
        self.run_dialog(confirm)
        self.assertFalse(editor.canvas.outline_mode)
        self.assertIsNone(editor.canvas.outline_point)
        self.assertNotIn('rug_outline',editor.room['objects'][editor.selected])

    def test_late_frame_and_error_cannot_commit(self):
        from room_swap_ui import SwapDialog
        d = SwapDialog(self.editor)
        with patch('room_swap_ui._frame', side_effect=ValueError('Test error')):
            d.show()
            self.wait(lambda: d.view.text()=='Test error')
            self.assertFalse(d.confirm.isEnabled())
            d.accept()
            self.assertTrue(d.isVisible())
        d.list.setCurrentRow(1)
        self.wait(d.confirm.isEnabled)
        d.list.setCurrentRow(2)
        self.assertFalse(d.confirm.isEnabled())
        d.reject()
        d.deleteLater()
        self.assertFalse(self.editor.back)


if __name__=='__main__':
    unittest.main()
