"""Exercise throw pillows through the actual room view, inspector and shortcuts."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QPushButton

import embercut
import room_data as data
import room_pillows as pillows
import room_surfaces as surfaces
import room_ui
import room_view


class PillowEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()
        room_view._renderer()

    def setUp(self):
        clip = {'room3d': data.default_room(False), 'duration': 3}
        self.editor = room_ui.RoomBuilder(clip=clip, dimensions=(320, 180))
        self.canvas = self.editor.canvas
        self.editor.resize(1220, 780)
        self.editor.show()
        self.editor.activateWindow()
        self.app.processEvents()
        self.assertIsNotNone(self.canvas.ids)

    def tearDown(self):
        self.editor.hide()
        self.editor.deleteLater()
        self.app.processEvents()

    @property
    def objects(self):
        return self.editor.room['objects']

    def click(self, widget, pos=None):
        QTest.mouseClick(widget, Qt.LeftButton, pos=pos or widget.rect().center())
        self.app.processEvents()

    def key(self, key, modifiers=Qt.ControlModifier):
        self.canvas.setFocus()
        QTest.keyClick(self.canvas, key, modifiers)
        self.app.processEvents()

    def control(self, kind, name):
        body = self.editor.scroll.widget()
        widget = next(w for w in body.findChildren(kind) if w.accessibleName() == name
                      or (isinstance(w, QPushButton) and w.text() == name))
        self.editor.scroll.ensureWidgetVisible(widget)
        return widget

    def choose(self, combo, text):
        row = combo.findText(text)
        self.assertGreaterEqual(row, 0)
        combo.showPopup()
        self.app.processEvents()
        view = combo.view()
        index = combo.model().index(row, 0)
        view.scrollTo(index)
        self.click(view.viewport(), view.visualRect(index).center())

    def furnish(self, kind):
        listing = self.editor.items
        item = next(listing.item(i) for i in range(listing.count())
                    if listing.item(i).data(Qt.UserRole) == kind)
        listing.scrollToItem(item)
        self.app.processEvents()
        self.click(listing.viewport(), listing.visualItemRect(item).center())
        self.assertEqual(self.canvas.pending['kind'], kind)

    def seat(self, kind, layout):
        self.furnish(kind)
        menu = self.editor.start_layout
        self.assertTrue(menu.isVisible())
        self.assertEqual(menu.currentText(), pillows.DEFAULT[kind])
        self.choose(menu, layout)
        self.assertEqual(menu.currentText(), layout)
        self.assertTrue(all(not menu.itemIcon(i).isNull() for i in range(menu.count())))
        self.click(self.canvas, self.canvas.point(3.4, 2.8).toPoint())
        self.assertFalse(menu.isVisible())
        self.assertEqual(self.objects[0]['kind'], kind)
        self.assertEqual(self.editor.selected, 0)
        self.click(self.control(QPushButton, 'Arrange pillows'))
        self.assertEqual(self.canvas.focus, 0)
        self.assertTrue(self.editor.add_pillow.isVisible())

    def pixel(self, index):
        # Pick a visible fragment close to the centre, including for rounded
        # pillows and when another object partly obscures the selection.
        points = np.argwhere(self.canvas.ids == index)
        self.assertGreater(len(points), 0)
        y, x = points[np.argmin(((points-points.mean(axis=0))**2).sum(axis=1))]
        return QPoint(int(x), int(y))

    def test_starting_layouts_and_replacement(self):
        layouts = {'sofa': 'Autumn weave', 'loveseat': 'Linen pair',
                   'loft': 'Coastal', 'chair': 'Velvet & brass'}
        for kind, layout in layouts.items():
            with self.subTest(kind=kind):
                self.editor.record_open(data.default_room(False))
                self.app.processEvents()
                self.seat(kind, layout)
                count = 3 if kind == 'sofa' else 2
                self.assertEqual(len(self.objects), count+1)
                for index in range(1, count+1):
                    self.assertEqual(self.objects[index]['support'], [0, 0])
                    self.click(self.canvas, self.pixel(index))
                    self.assertEqual(self.editor.selected, index)
                    self.assertTrue(self.control(QComboBox, 'Shape').isVisible())
                self.click(self.editor.seat_button)
                if kind == 'sofa':
                    self.choose(self.control(QComboBox, 'Throw'), 'Plain knit')
                    self.assertEqual(self.objects[0]['throw'], 'Plain knit')
                    self.assertEqual(len(self.objects), count+1)
                self.choose(self.control(QComboBox, 'Pillow layout'), 'Bare')
                self.assertEqual(len(self.objects), 1)
                self.assertEqual(self.objects[0].get('throw', 'None'), 'None')
                self.assertTrue(np.any(self.canvas.ids == 0))
                self.choose(self.control(QComboBox, 'Pillow layout'), 'Coastal')
                self.assertEqual(self.objects[1]['pattern'], 'Stripes')

    def test_drag_customize_duplicate_history_and_save(self):
        self.seat('sofa', 'Coastal')
        original = deepcopy(self.objects)
        p = self.pixel(1)
        q = p + QPoint(80, 7)
        QTest.mousePress(self.canvas, Qt.LeftButton, pos=p)
        QTest.mouseMove(self.canvas, q)
        QTest.mouseRelease(self.canvas, Qt.LeftButton, pos=q)
        self.app.processEvents()
        self.assertEqual(self.editor.selected, 1)
        self.assertGreater(self.objects[1]['x'], original[1]['x']+.1)
        self.assertLess(self.objects[1]['y'], original[1]['y'])
        self.assertEqual(self.objects[1]['z'], surfaces.heights(self.objects[0])[0])
        for name, choice in [('Shape', 'Lumbar'), ('Pattern', 'Chevron'), ('Upholstery', 'Velvet')]:
            self.choose(self.control(QComboBox, name), choice)
        with patch('room_ui.QColorDialog.getColor', return_value=QColor('#35678c')):
            self.click(self.control(QPushButton, 'Color'))
        for name in ('Incline', 'Side tilt'):
            QTest.keyClick(self.control(QDoubleSpinBox, name), Qt.Key_Up)
            self.app.processEvents()
        item = self.objects[1]
        self.assertEqual((item['pillow_style'], item['pattern'], item['textile'], item['color']),
                         ('Lumbar', 'Chevron', 'velvet', '#35678c'))
        self.assertEqual(item['incline'], original[1]['incline']+5)
        self.assertEqual(item['tilt'], original[1]['tilt']+5)
        self.assertEqual(self.objects[0], original[0])
        self.assertEqual(self.objects[2], original[2])

        saved = deepcopy(self.editor.room)
        self.key(Qt.Key_D)
        self.click(self.canvas, self.canvas.point(3.75, 2.57, self.canvas.plane()).toPoint())
        self.assertEqual(self.editor.selected, 3)
        duplicate = deepcopy(self.editor.room)
        self.assertNotEqual(item['x'], self.objects[3]['x'])
        self.assertEqual(dict(self.objects[3], x=item['x'], y=item['y']), item)
        self.key(Qt.Key_Delete, Qt.NoModifier)
        self.assertEqual(self.editor.room, saved)
        self.key(Qt.Key_Z)
        self.assertEqual(self.editor.room, duplicate)
        self.key(Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
        self.assertEqual(self.editor.room, saved)

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'pillow.emberroom'
            with patch('room_ui.QFileDialog.getSaveFileName', return_value=(str(path), '')):
                self.key(Qt.Key_S)
            self.assertEqual(json.loads(path.read_text('utf-8')), saved)
            self.key(Qt.Key_Z)
            self.assertNotEqual(self.editor.room, saved)
            with patch('room_ui.QFileDialog.getOpenFileName', return_value=(str(path), '')):
                self.key(Qt.Key_O)
            self.assertEqual(self.editor.room, saved)
            self.click(self.canvas, self.pixel(1))
            self.assertEqual(self.control(QComboBox, 'Pattern').currentText(), 'Chevron')

    def test_add_to_bare_seat_and_copy_seat(self):
        self.seat('loveseat', 'Bare')
        self.assertEqual(len(self.objects), 1)
        self.click(self.editor.add_pillow)
        self.click(self.canvas, self.canvas.point(3.1, 2.62, self.canvas.plane()).toPoint())
        self.assertEqual(self.objects[1]['support'], [0, 0])
        self.choose(self.control(QComboBox, 'Shape'), 'Bolster')
        self.assertEqual(self.objects[1]['incline'], 0)
        self.click(next(b for b in self.editor.workbar.findChildren(QPushButton)
                        if b.text() == 'Full room'))
        self.assertIsNone(self.canvas.focus)
        self.furnish('pillow')
        self.click(self.canvas, self.pixel(0))
        self.assertEqual(self.objects[2]['support'], [0, 0])
        self.click(self.canvas, self.pixel(0))
        self.key(Qt.Key_D)
        self.click(self.canvas, self.canvas.point(5.5, 2.6).toPoint())
        self.assertEqual(self.objects[3]['kind'], 'loveseat')
        self.assertEqual(self.objects[4]['pillow_style'], 'Bolster')
        self.assertEqual(pillows.children(self.editor.room, 3), [4, 5])
        self.key(Qt.Key_Delete, Qt.NoModifier)
        self.assertEqual(len(self.objects), 3)
        self.assertEqual(pillows.children(self.editor.room, 0), [1, 2])

    def test_pillows_on_a_gallery(self):
        room = data.default_room(False)
        room['objects'].append(data.model('gallery', 3.4, 2.8, z=1.5))
        self.editor.record_open(room)
        self.editor.select(0)
        self.editor.focus_surface()
        self.app.processEvents()
        self.furnish('loveseat')
        self.assertEqual(self.canvas.focus, 0)
        self.click(self.canvas, self.canvas.point(3.4, 2.8, self.canvas.plane()).toPoint())
        self.assertEqual(self.objects[1]['support'], [0, 0])
        self.assertEqual(self.objects[1]['z'], 1.5)
        self.assertEqual(pillows.children(self.editor.room, 1), [2, 3])
        self.click(self.control(QPushButton, 'Arrange pillows'))
        self.assertEqual(self.canvas.focus, 1)
        self.assertAlmostEqual(self.canvas.plane(), 1.5+pillows.seat(self.objects[1])[3])
        self.click(self.canvas, self.pixel(2))
        self.assertEqual(self.editor.selected, 2)

    def test_move_to_newer_seat_and_undo(self):
        self.seat('sofa', 'Coastal')
        self.furnish('chair')
        self.choose(self.editor.start_layout, 'Bare')
        self.click(self.canvas, self.canvas.point(5.5, 2.6).toPoint())
        before = deepcopy(self.editor.room)
        self.editor.work_on_seat(0)
        self.app.processEvents()
        self.click(self.canvas, self.pixel(1))
        move = self.control(QComboBox, 'Move to seat')
        self.assertIn('Club chair', move.itemText(1))
        self.choose(move, move.itemText(1))
        self.assertEqual(self.canvas.focus, 2)
        self.assertEqual(self.editor.selected, 3)
        self.assertEqual(self.objects[3]['support'], [2, 0])
        self.assertEqual(self.objects[3]['pattern'], 'Stripes')
        self.key(Qt.Key_Z)
        self.assertEqual(self.editor.room, before)

    def test_imported_sofa_seat_controls(self):
        # A local GLB fixture exercises the library path without a download.
        from test_room_glb import sample, write
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'seat.glb'
            write(path, *sample())
            self.editor.imported(path, 'Seat', size=(2., .9, 1.), is_sofa=True)
            self.app.processEvents()
            self.choose(self.editor.start_layout, 'Linen pair')
            self.click(self.canvas, self.canvas.point(3.4, 2.8).toPoint())
            self.assertEqual(pillows.children(self.editor.room, 0), [1, 2])
            old_height = self.objects[1]['z']
            QTest.keyClick(self.control(QDoubleSpinBox, 'Seat height'), Qt.Key_Up)
            self.app.processEvents()
            self.assertAlmostEqual(self.objects[1]['z'], old_height+.01)
            x = self.objects[1]['x']
            self.choose(self.control(QComboBox, 'Seat faces'), 'Back')
            self.assertAlmostEqual(self.objects[1]['x'], 2*self.objects[0]['x']-x)
            self.assertEqual(self.objects[1]['support'], [0, 0])
