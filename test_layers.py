"""Offscreen layer editing, raster assets and stack order."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QPointF, QThreadPool, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import layers
import props
import util


class LayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        path = tempfile.TemporaryDirectory()
        self.addCleanup(path.cleanup)
        self.root = Path(path.name)
        self.enterContext(patch.object(util, 'DATA', self.root / 'titles'))
        self.editors = []
        self.project = util.baseproject()

    def tearDown(self):
        for dlg in self.editors:
            if not dlg.closed:
                dlg.reject()
            dlg.deleteLater()
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()

    def editor(self, mode='edit', idx=-1, time=0):
        dlg = layers.LayerEditor(None, self.project, time, mode, idx)
        self.editors.append(dlg)
        dlg.resize(1100, 610)
        dlg.show()
        self.app.processEvents()
        return dlg

    def make_image(self, name='logo', width=100):
        image = QImage(width, 80, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.fillRect(20, 10, 60, 60, QColor('#a844ee'))
        p.end()
        file = str(self.root / (name + '.png'))
        self.assertTrue(image.save(file))
        return file

    def test_title_edit_reopen_and_cancel(self):
        d = self.editor('text')
        d.text.setPlainText("Étoile d'hiver\n100%")
        d.change(color='#ff3300', outline=True, shadow=True, align='Right', rotation=20)
        d.change(x=.22, w=.31, opacity=.6)
        d.accept()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertFalse(self.project['clips'])
        self.assertEqual(d.idx, 0)
        file = self.root / 'title.json'
        util.savejson(file, d.project)
        self.project = util.loadproject(file)
        layer = self.project['clips'][0]
        self.assertTrue(layer['outline'])
        self.assertAlmostEqual(layer['w'], .31)
        self.assertEqual(layer['text'], "Étoile d'hiver\n100%")
        raster = QImage(layer['path'])
        self.assertTrue(raster.hasAlphaChannel())
        self.assertGreaterEqual(raster.width(), 1800)
        self.assertEqual(raster.pixelColor(0, 0).alpha(), 0)
        original = deepcopy(self.project)
        d2 = self.editor()
        d2.text.setPlainText('Unused')
        d2.reject()
        self.assertEqual(original, self.project)
        self.assertEqual(len(list(util.DATA.glob('*.png'))), 1)
        d3 = self.editor()
        d3.text.setPlainText('A new title')
        d3.accept()
        self.assertNotEqual(d3.project['clips'][0]['path'], layer['path'])
        self.assertTrue(Path(layer['path']).is_file())

    def test_legacy_title_and_untouched_non_layers(self):
        self.project['clips'] = [
            dict(track='T1', name='Title', text='Opening', position='Top', color='#113366',
                 size=5, start=2, duration=4),
            dict(track='A1', path='/test/silent.mp3', volume=.2, start=0, duration=15)]
        d = self.editor(idx=0)
        self.assertGreater(d.seconds, 2)
        self.assertEqual(d.current()['color'], '#113366')
        self.assertLess(d.current()['y'], .2)
        d.accept()
        self.assertEqual(d.idx, 1)
        self.assertEqual(d.project['clips'][0], self.project['clips'][1])
        self.assertEqual(d.project['clips'][1]['layer'], 'text')

    def test_stack_visibility_and_undo(self):
        d = self.editor()
        self.assertIsNone(d.current())
        d.add_text()
        d.add_image(self.make_image())
        d.duplicate()
        self.assertEqual(len(d.layers), 3)
        self.assertNotEqual(d.current()['x'], d.layers[1]['x'])
        d.visibility()
        self.assertTrue(d.current()['hidden'])
        d.move_layer(-1)
        self.assertTrue(d.layers[1]['hidden'])
        d.delete()
        self.assertEqual(len(d.layers), 2)
        d.undo()
        self.assertTrue(d.current()['hidden'])
        d.redo()
        self.assertEqual(len(d.layers), 2)
        d.move_layer(-1)
        d.accept()
        self.assertEqual(d.idx, 0)
        self.assertEqual([c['layer'] for c in d.project['clips']], ['image', 'text'])

    def test_scheduled_fire_adds_missing_bed_once_and_undo_restores_loop(self):
        from burn_ui import BurnDialog
        fire = props.winter_scene(duration=40)['clips'][2]
        self.project['clips'] = [fire]
        d = self.editor(idx=0)
        d.flame_color.activated.emit(d.flame_color.findData('blue'))
        self.assertEqual(d.current()['flame_color'], 'blue')
        def apply(dialog):
            dialog.accept()
            return dialog.result()
        with patch.object(BurnDialog, 'exec', apply):
            d.set_burn()
            self.assertEqual(d.current()['burn']['flame_color'], 'blue')
            self.assertEqual(len(d.base), 1)
            self.assertTrue(d.base[0]['bed'])
            self.assertEqual(d.base[0]['duration'], 40)
            d.undo()
            self.assertFalse(d.base)
            self.assertFalse(d.current().get('burn'))
            d.redo()
            d.set_burn()
        d.accept()
        bed, fire = d.project['clips']
        self.assertIn(bed['path'], d.project['media'])
        self.assertEqual(bed['start'], fire['start'])

    def test_mouse_drag_resize_rotate_and_nudge(self):
        d = self.editor('text')
        canvas = d.canvas

        def drag(p1, p2):
            QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, p1)
            QTest.mouseMove(canvas, p2)
            QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, p2)

        center = canvas.stage().center().toPoint()
        drag(center, center + QPoint(30, 10))
        self.assertAlmostEqual(d.current()['x'], .5 + 30 / canvas.stage().width(), places=3)
        old = d.current()['w']
        tx, rect = canvas.geometry_for(d.current())
        corner = tx.map(rect.bottomRight()).toPoint()
        drag(corner, corner + QPoint(12, 6))
        self.assertGreater(d.current()['w'], old)
        tx, rect = canvas.geometry_for(d.current())
        knob = tx.map(canvas.handles(rect)[-1]).toPoint()
        drag(knob, tx.map(QPointF(40, 0)).toPoint())
        self.assertAlmostEqual(d.current()['rotation'], 90, delta=2)
        x = d.current()['x']
        QTest.keyClick(canvas, Qt.Key_Right, Qt.ShiftModifier)
        self.assertAlmostEqual(d.current()['x'], x + 10 / self.project['width'])

    def test_alpha_hit_test_and_image_replacement(self):
        path = self.make_image('a')
        with patch('layers.QFileDialog.getOpenFileName', return_value=(path, 'PNG')):
            d = self.editor('image')
        self.assertEqual(d.current()['path'], path)
        tx, rect = d.canvas.geometry_for(d.current())
        self.assertEqual(d.canvas.hit(tx.map(QPointF()))[0], 0)
        self.assertEqual(d.canvas.hit(tx.map(QPointF(rect.left() + 6, 0)))[0], -1)
        replacement = self.make_image('b', 160)
        d.add_image(replacement, replace=True)
        d.accept()
        self.assertEqual(d.project['media'], [replacement])
        self.assertEqual(d.project['clips'][0]['path'], replacement)

    def test_prop_swap_and_timing(self):
        items = props.catalog()
        for p in items:
            p['preview'] = self.make_image(p['id'])
            p['path'] = str(self.root / (p['id'] + '.mov'))
            Path(p['path']).touch()
        self.project['clips'].append(dict(track='A1', start=0, duration=65, path='/test/bed.wav'))
        with patch.object(props, 'catalog', return_value=items):
            d = self.editor('prop', time=4)
        self.assertEqual(d.current()['duration'], 61)
        d.change(x=.6, y=.4)
        d.swap_prop(1)
        self.assertEqual(d.current()['x'], .6)
        d.swap_prop(2)
        self.assertEqual(d.current()['x'], items[2]['x'])
        d.field_changed('duration', 3)
        d.field_changed('fade', 1)
        c = d.current()
        self.assertAlmostEqual(layers.alpha(c, 4.5), .5)
        self.assertAlmostEqual(layers.alpha(c, 6.75), .25)
        self.assertFalse(layers.active(c, 7))
        d.fill(True)
        d.accept()
        clip = d.project['clips'][d.idx]
        self.assertEqual(clip['path'], items[2]['path'])
        self.assertEqual(clip['start'], 0)
        self.assertEqual(clip['duration'], 65)

    def test_preview_excludes_overlay_files(self):
        self.project['clips'] = [
            dict(track='V1', name='Base', path=self.make_image(), start=0, duration=10),
            dict(track='T1', text='Old', start=2, duration=4, position='Center')]
        with patch('engine.still') as render:
            d = self.editor('edit', idx=1)
            QThreadPool.globalInstance().waitForDone(3000)
            self.app.processEvents()
        self.assertEqual([c['track'] for c in render.call_args.args[0]['clips']], ['V1'])
        self.assertEqual(d.current()['text'], 'Old')


if __name__ == '__main__':
    unittest.main()
