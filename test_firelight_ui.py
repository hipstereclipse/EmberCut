"""Exercise audition, scene editing, live updates and cancellation in Qt."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from burn_ui import BurnDialog
import firelight
from firelight_ui import FirelightDialog
from layers import LayerEditor
from prop_preview import MenuPreview
import props
import util


class FirelightUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.project = props.winter_scene(duration=12)
        self.original = deepcopy(self.project)

    def display(self, widget):
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)
        widget.show()
        self.app.processEvents()
        return widget

    def wait_for(self, check, timeout=12):
        end = time.monotonic()+timeout
        while time.monotonic() < end:
            if check():
                return
            self.app.processEvents()
            time.sleep(.008)
        self.fail('Preview timed out')

    def test_preset_hover_cancel_and_comparison(self):
        d = self.display(FirelightDialog(None, self.project, 3, 1.5))
        base = d.settings()
        button = next(b for b in d.presets if b.text() == 'Smoky')
        d.eventFilter(button, QEvent(QEvent.Enter))
        self.assertGreater(d.settings(True)['density'], base['density'])
        self.assertEqual(d.settings(), base)
        d.eventFilter(button, QEvent(QEvent.Leave))
        self.assertEqual(d.settings(True), base)
        button.click()
        self.assertGreater(d.settings()['density'], base['density'])
        d.original_button.click()
        d.snuff_here()
        self.assertEqual(d.settings()['snuff'], 1.5)
        d.reject()
        self.assertEqual(self.project, self.original)
        self.assertFalse(d.delay.isActive())

    def test_layer_undo_redo_and_save(self):
        with patch.object(LayerEditor, 'load_frame'):
            editor = self.display(LayerEditor(None, self.project, 0, 'edit', 3))
            def change():
                dialog = self.app.activeModalWidget()
                dialog.wind.direction.setValue(-52)
                dialog.wind.add.click()
                dialog.wind.jump(12.)
                dialog.wind.direction.setValue(61)
                dialog.also.click()
                dialog.controls['linger'][0].setValue(81)
                dialog.apply.click()
            QTimer.singleShot(0, change)
            editor.firelight.click()
            self.assertTrue(firelight.enabled(editor.current()))
            self.assertTrue(firelight.enabled(editor.layers[0]))
            self.assertEqual(editor.current()['firelight']['linger'], 8.1)
            self.assertEqual(editor.project['wind']['keys'], [[0, -.52], [12, .61]])
            editor.undo()
            self.assertFalse(firelight.enabled(editor.current()))
            self.assertNotIn('wind', editor.project)
            editor.redo()
            editor.accept()
            self.assertEqual(editor.result(), QDialog.Accepted)
            self.assertEqual(self.project, self.original)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder)/'firelight.ember'
                util.savejson(path, editor.project)
                result = util.loadproject(path)
            self.assertTrue(firelight.enabled(result['clips'][2]))
            self.assertEqual(result['clips'][3]['firelight']['linger'], 8.1)
            self.assertEqual(result['wind']['keys'], [[0, -.52], [12, .61]])

    def test_menu_highlight_auditions_only(self):
        with patch.object(LayerEditor, 'load_frame'):
            editor = self.display(LayerEditor(None, self.project, 0, 'edit', 2))
            original = deepcopy(editor.current())
            for combo, field, expected in ((editor.prop_choice, 'prop', 'gothic'),
                                           (editor.wood, 'wood', 'birch'),
                                           (editor.smoke, 'smoke', 'draft')):
                combo.showPopup()
                self.app.processEvents()
                menu = combo.findChild(MenuPreview)
                index = 2 if field == 'smoke' else 1
                combo.highlighted.emit(index)
                self.assertEqual(menu.preview.project['clips'][0][field], expected)
                QTest.keyClick(combo.view(), Qt.Key_Escape)
                self.app.processEvents()
                self.assertIsNone(menu.preview)
                self.assertEqual(editor.current(), original)
            self.assertFalse(editor.history)

    def test_live_controls_change_the_existing_stream(self):
        # Pause at a keyframe without overwriting its exact timeline time.
        p = self.project
        p.update(width=384, height=216)
        p['clips'] = [dict(p['clips'][3], x=.5, y=.69, w=.27, duration=30.)]
        d = self.display(FirelightDialog(None, p, 0, 0.))
        self.wait_for(lambda: d.frame is not None)
        stream = d.stream
        def bright():
            return max(d.frame.pixelColor(x,y).red() for x in range(170,210) for y in range(113,141))
        self.assertGreater(bright(), 150)
        d.controls['density'][0].setValue(0)
        d.cut.setValue(0.)
        d.snuff.setChecked(True)
        self.wait_for(lambda: bright()<100)
        self.assertIs(d.stream, stream)
        d.wind.jump(30)
        d.wind.add.click()
        self.wait_for(lambda: not d.stream and not d.delay.isActive())
        self.assertEqual(d.wind.seconds, 30)
        self.assertIsNotNone(d.wind.selected)
        self.assertTrue(stream.cancel.is_set())
        d.reject()
        stream.join(2)
        self.assertFalse(stream.is_alive())
        self.assertNotIn('firelight', p['clips'][0])

    def test_schedule_keeps_particle_settings(self):
        c = dict(self.project['clips'][2], firelight={'enabled': True, 'density': .66})
        dlg = self.display(BurnDialog(None, c))
        self.assertFalse(dlg.smoke.isVisible())
        with patch('player.Stream.start'):
            dlg.play.click()
            clip = dlg.player.stream.project['clips'][0]
            self.assertTrue(firelight.enabled(clip))
            self.assertEqual(clip['firelight']['density'], .66)
            dlg.reject()

    def test_ember_control_is_specific_to_rendered_wood_and_survives_presets(self):
        with patch('player.Stream.start'):
            candle = FirelightDialog(None, self.project, 3, 0)
            self.assertNotIn('ember_glow', candle.controls)
            candle.reject()
            self.project['clips'][2]['wood'] = 'embers'
            d = FirelightDialog(None, self.project, 2, 0)
            self.assertEqual(d.settings()['ember_glow'], 1)
            d.controls['ember_glow'][0].setValue(145)
            next(b for b in d.presets if b.text() == 'Quiet').click()
            d.edit(self.project)
            self.assertEqual(firelight.settings(self.project['clips'][2])['ember_glow'], 1.45)
            d.reject()


if __name__ == '__main__':
    unittest.main()
