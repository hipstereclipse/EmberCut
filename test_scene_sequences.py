"""Exercise real modal scene editors. Only video decoding and encoding are stubbed."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from actions import Actions
import behavior
from burn_ui import BurnDialog
from layers import LayerEditor
import props
import util
import weather


class SceneSequenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.folder))
        self.enterContext(patch.object(LayerEditor, 'load_frame', autospec=True))
        self.warnings = self.enterContext(patch.object(QMessageBox, 'warning'))
        self.editors = []

    def tearDown(self):
        for d in self.editors:
            if not d.closed:
                d.reject()
            d.deleteLater()
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()
        self.warnings.assert_not_called()

    def editor(self, project, idx=2):
        d = LayerEditor(None, project, 0, 'edit', idx)
        self.editors.append(d)
        d.resize(1180, 644)
        d.show()
        self.app.processEvents()
        return d

    def interact(self, launch, kind, edit):
        """Drive the nested QDialog.exec event loop and surface callback failures."""
        calls, errors = [], []

        def run():
            dialog = self.app.activeModalWidget()
            calls.append(dialog)
            try:
                self.assertIsInstance(dialog, kind)
                edit(dialog)
            except Exception as exc:
                errors.append(exc)
                if isinstance(dialog, QDialog):
                    dialog.reject()

        def timeout():
            errors.append(AssertionError(f'{kind.__name__} did not close'))
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, QDialog):
                dialog.reject()

        watchdog = QTimer(singleShot=True)
        watchdog.timeout.connect(timeout)
        watchdog.start(5000)
        driver = QTimer(singleShot=True)
        driver.timeout.connect(run)
        driver.start(0)
        try:
            launch()
        finally:
            driver.stop()
            watchdog.stop()
        if errors:
            raise errors[0]
        self.assertEqual(len(calls), 1)

    def reopen(self, editor):
        editor.accept()
        self.assertEqual(editor.result(), QDialog.Accepted)
        file = self.folder / 'winter.ember'
        util.savejson(file, editor.project)
        restored = util.loadproject(file)
        self.assertEqual(restored, editor.project)
        return self.editor(restored, editor.idx)

    @staticmethod
    def choose(editor, prop):
        editor.select(next(i for i, c in enumerate(editor.layers) if c.get('prop') == prop))

    def test_twelve_hour_burn_extends_room_bed_and_props_as_one_edit(self):
        p = props.winter_scene()
        original = deepcopy(p)
        d = self.editor(p)
        d.add_text()
        d.change(text='Nightfall', duration=6.)
        self.choose(d, 'stone')
        before = d.snapshot()

        def twelve_hours(dialog):
            dialog.wood_buttons['oak'].click()
            dialog.presets[43200].click()
            dialog.smoke.setCurrentIndex(dialog.smoke.findData('updraft'))
            dialog.intensity.setValue(118)
            dialog.density.setValue(32)
            dialog.end.setCurrentIndex(dialog.end.findData('cold'))
            self.assertTrue(dialog.extend.isChecked())
            dialog.apply.click()

        self.interact(d.set_burn, BurnDialog, twelve_hours)
        self.assertEqual(d.extent(), 43200)
        self.assertEqual(d.slider.maximum(), 43200 * p['fps'] - 1)
        self.assertEqual(d.current()['prop'], 'stone')
        self.assertTrue(d.cues.isHidden())
        burn = deepcopy(d.current()['burn'])
        self.assertEqual(behavior.burn_times(burn)[-1], 43200)
        self.assertEqual((burn['wood'], burn['end'], burn['smoke']), ('oak', 'cold', 'updraft'))
        self.assertEqual((burn['intensity'], burn['density']), (1.18, .32))
        for clip in d.base + d.layers:
            self.assertEqual(clip['duration'], 6 if clip.get('layer') == 'text' else 43200)
        after = d.snapshot()
        d.undo_button.click()
        self.assertEqual(d.snapshot(), before)
        self.assertEqual(d.extent(), 480)
        self.assertFalse(d.cues.isHidden())
        d.redo_button.click()
        self.assertEqual(d.snapshot(), after)
        d2 = self.reopen(d)
        self.assertEqual(p, original)
        self.assertEqual(d2.extent(), 43200)
        self.assertEqual(d2.current()['burn'], burn)
        d2.seek(43199)
        self.assertEqual(behavior.burn_stage(d2.current(), d2.seconds), 4)

        def turn_off(dialog):
            self.assertEqual(dialog.settings(), burn)
            dialog.enabled.setChecked(False)
            dialog.apply.click()

        self.interact(d2.set_burn, BurnDialog, turn_off)
        self.assertFalse(d2.current()['burn'])
        self.assertFalse(d2.cues.isHidden())
        d2.undo()
        self.assertEqual(d2.current()['burn'], burn)

    def test_short_clip_can_keep_its_length_and_cancel_discards_changes(self):
        p = props.winter_scene(cabin=True)
        original = deepcopy(p)
        d = self.editor(p)

        def limit(dialog):
            dialog.presets[3600].click()
            dialog.extend.setChecked(False)
            dialog.apply.click()

        self.interact(d.set_burn, BurnDialog, limit)
        self.assertEqual(d.extent(), 288)
        self.assertEqual(d.current()['duration'], 288)
        self.assertFalse(d.current()['burn']['extend'])
        self.assertEqual(behavior.burn_times(d.current()['burn'])[-1], 3600)
        d.reject()
        self.assertEqual(p, original)

    def test_cat_and_plant_keep_independent_sequences(self):
        d = self.editor(props.winter_scene())
        self.choose(d, 'cat')

        def cat_steps(a):
            a.reset()
            a.cycles.setValue(2)
            a.rate.setValue(1.5)
            a.add()
            a.state.setCurrentText(behavior.CAT['tail-flick'])
            a.cycles.setValue(1)
            a.add()
            a.state.setCurrentText(behavior.CAT['ear-flick'])
            a.move(-1)
            a.accept()

        self.interact(d.set_program, Actions, cat_steps)
        cat = deepcopy(d.current())
        self.assertEqual([s['state'] for s in cat['program']], ['breathing', 'ear-flick', 'tail-flick'])
        self.assertEqual(cat['speed'], 1.5)
        self.assertEqual([behavior.action_at(cat, t)['state'] for t in (0, 8, 12, 16)],
                         ['breathing', 'ear-flick', 'tail-flick', 'breathing'])
        d.add_prop(next(i for i, item in enumerate(d.catalog) if item['id'] == 'evergreen'))
        before = d.snapshot()

        def plant_steps(a):
            a.reset()
            a.rate.setValue(.75)
            a.add()
            a.state.setCurrentText(behavior.WIND['gust'])
            a.motion.setCurrentText(behavior.MOTION['sway'])
            a.amount.setValue(67)
            a.add()
            a.remove()
            a.accept()

        self.interact(d.cues.click, Actions, plant_steps)
        plant = deepcopy(d.current())
        self.assertEqual(plant['speed'], .75)
        self.assertEqual(behavior.action_at(plant, 8), dict(state='gust', cycles=1, amount=67, effect='sway'))
        self.assertEqual(behavior.action_at(plant, 16)['state'], 'calm')
        d.undo()
        self.assertEqual(d.snapshot(), before)
        d.redo()
        self.assertEqual(d.current(), plant)
        d2 = self.reopen(d)
        self.assertEqual(d2.current(), plant)
        self.choose(d2, 'cat')
        self.assertEqual(d2.current(), cat)

        def cancel(a):
            a.natural()
            a.rate.setValue(2)
            a.reject()

        self.interact(d2.set_program, Actions, cancel)
        self.assertEqual(d2.current(), cat)
        self.assertFalse(d2.history)

    def test_window_change_tracks_base_clip_through_undo_and_reopen(self):
        p = props.winter_scene()
        original_path = p['clips'][0]['path']
        d = self.editor(p)
        output = self.folder / 'Window test.mp4'

        def encode(room, *, still=False, **settings):
            if still:
                return QImage(48, 27, QImage.Format_RGB32)
            output.write_bytes(b'test movie')
            return str(output)

        def edit(dialog):
            dialog.tiles['aurora'].click()
            dialog.conditions['fog'].click()
            dialog.slider.setValue(22)
            dialog.apply.click()

        self.assertTrue(d.outside.isEnabled())
        before = d.snapshot()
        with patch.object(weather, 'compose', side_effect=encode):
            self.interact(d.outside.click, weather.WeatherDialog, edit)
        self.assertEqual(d.current_room()['path'], str(output))
        self.assertEqual(d.current_room()['window'], dict(view='aurora', weather='fog', intensity=22, custom=''))
        self.assertEqual(d.layers, before[0])
        d.undo()
        self.assertEqual(d.snapshot(), before)
        self.assertEqual(d.current_room()['path'], original_path)
        d.redo()
        d2 = self.reopen(d)
        self.assertEqual(d2.current_room()['path'], str(output))
        self.assertEqual(d2.current_room()['window']['weather'], 'fog')
        self.assertIn(str(output), d2.project['media'])
        self.assertEqual(p['clips'][0]['path'], original_path)


if __name__ == '__main__':
    unittest.main()
