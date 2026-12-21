"""Check independent flame, log and audio settings through the real dialogs."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import behavior
import fire_editor
import hearth_ui
import layers
import props
import util


class FireEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.source = props.winter_scene()
        self.fire = self.source['clips'][2]
        self.enterContext(patch.object(hearth_ui.HearthDialog, 'load_background'))
        self.enterContext(patch.object(layers.LayerEditor, 'load_frame'))

    def flush(self):
        for _ in range(3):
            self.assertTrue(QThreadPool.globalInstance().waitForDone(20000))
            self.app.processEvents()

    def tearDown(self):
        self.doCleanups()
        self.flush()

    def track(self, dialog):
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(lambda: dialog.reject() if not dialog.closed else None)
        return dialog

    def dialog(self, index=2):
        self.original = deepcopy(self.source)
        return self.track(hearth_ui.HearthDialog(None, self.source, index, 2., 'fire'))

    def test_flame_controls_leave_schedule_and_log_choice_independent(self):
        schedule = dict(wood='oak', ignite=2., blaze=15., collapse=4., coals=2., cool=3.)
        self.fire.update(burn=deepcopy(schedule), x=.65, rotation=10, speed=1.4)
        d = self.dialog()
        panel = d.controls
        panel.sliders['power'].setValue(141)
        panel.sliders['flicker'].setValue(10)
        panel.sliders['sparks'].setValue(82)
        panel.sliders['density'].setValue(34)
        light = deepcopy(d.fire['firelight'])
        self.assertTrue(light['enabled'])
        self.assertEqual([light[k] for k in ('power','flicker','sparks','density')], [1.41,.10,.82,.34])
        self.assertEqual(d.fire['burn'], schedule)
        if d.color:
            d.color.setCurrentIndex(list(behavior.FLAMES).index('blue'))
            schedule['flame_color'] = 'blue'
        panel.match.click()
        self.assertFalse(d.fire['burn']['sound'])
        panel.match.click()
        schedule['sound'] = True
        if panel.breaks:
            panel.breaks.setValue(74)
            schedule['break_volume'] = .74
        d.fuels.setCurrentRow(next(i for i in range(d.fuels.count())
                                   if d.fuels.item(i).data(Qt.UserRole)=='pine'))
        self.assertEqual(d.fire['burn'], dict(schedule, wood='pine'))
        self.assertEqual(d.fire['firelight'], light)
        for key in ('x', 'rotation', 'speed', 'start', 'duration', 'prop'):
            self.assertEqual(d.fire[key], self.fire[key])
        d.reset()
        self.assertEqual(d.project, self.original)
        self.assertEqual(self.source, self.original)
        self.assertFalse(panel.enabled.isChecked())

    def test_audition_and_preview_isolate_the_selected_recording(self):
        bed = self.source['clips'][1]
        bed.update(volume=.45, fade=.3, offset=2, eq={'bands': []})
        other = dict(bed, track='A3', bed=False)
        self.source['clips'].append(other)
        self.source['mix']['A1'] = dict(level=.5)
        d = self.dialog()
        panel = d.controls
        self.assertGreaterEqual(panel.recording.count(), 2)
        panel.recording.setCurrentIndex(1)
        panel.volume.setValue(72)
        self.assertEqual(panel.bed['volume'], .72)
        for key in ('offset', 'fade', 'eq', 'start', 'duration', 'track'):
            self.assertEqual(panel.bed[key], bed[key])
        with patch.object(d.transport, 'listen') as listen:
            panel.listen.click()
            listen.assert_called_once_with(panel.bed['path'], trim=.72)
        with patch.object(d.transport, 'play') as play:
            d.toggle()
            view = play.call_args.args[0]
            self.assertEqual([c for c in view['clips'] if c['track'].startswith('A')],
                             [dict(panel.bed, hidden=False, volume=.36)])
            panel.mute.click()
            d.toggle()
            self.assertTrue(play.call_args.args[0]['clips'][1]['muted'])
        self.assertFalse(panel.listen.isEnabled())
        d.accept()
        self.assertEqual(d.project['clips'][-1], other)
        self.assertIn(panel.bed['path'], d.project['media'])
        self.assertEqual(panel.bed['fire_id'], d.fire['fire_id'])
        self.assertEqual(self.source, self.original)

    def test_playing_preview_groups_changes_and_never_resumes_after_close(self):
        d = self.dialog()
        with patch('player.Stream.start') as start:
            d.toggle()
            for flicker in (12, 33, 46, 97):
                d.controls.sliders['flicker'].setValue(flicker)
            d.controls.volume.setValue(56)
            self.assertTrue(d.resume.isActive())
            self.assertEqual(start.call_count, 1)
            for _ in range(150):
                if start.call_count > 1:
                    break
                QTest.qWait(20)
            self.assertEqual(start.call_count, 2)
            view = d.transport.stream.project['clips']
            self.assertEqual(view[1]['volume'], .56)
            self.assertEqual(view[2]['firelight']['flicker'], .97)
            d.controls.mute.click()
            d.reject()
            self.assertFalse(d.resume.isActive())
            self.assertIsNone(d.transport.stream)

    def test_missing_bed_adds_only_on_request_and_respects_simultaneous_fires(self):
        second = dict(self.fire, prop='gothic', duration=18.)
        self.source['clips'].append(second)
        self.source['mix']['A2'] = dict(off=True)
        d = self.dialog(len(self.source['clips']) - 1)
        panel = d.controls
        self.assertIsNone(panel.bed)
        panel.sliders['power'].setValue(119)
        self.assertEqual(len(d.project['clips']), len(self.source['clips']))
        panel.recording.setCurrentIndex(1)
        self.assertEqual(panel.bed['track'], 'A4')
        self.assertEqual(panel.bed['duration'], 18.)
        self.assertEqual(d.project['clips'][1], self.source['clips'][1])
        self.assertIs(fire_editor.matching_bed(d.project['clips'], d.fire), panel.bed)
        self.assertIs(fire_editor.matching_bed(d.project['clips'], d.project['clips'][2]),
                      d.project['clips'][1])
        d.reset()
        self.assertIsNone(panel.bed)
        self.assertEqual(d.project, self.original)

    def test_layers_can_cancel_undo_and_save_new_bed_with_fire(self):
        self.source['clips'].pop(1)
        before = deepcopy(self.source)
        d = self.track(layers.LayerEditor(None, self.source, 0, 'edit', 1))
        draft = d.snapshot()
        def choose(dialog):
            dialog.controls.recording.setCurrentIndex(2)
            dialog.controls.volume.setValue(62)
            dialog.controls.sliders['flicker'].setValue(18)
            (dialog.accept if apply else dialog.reject)()
            return dialog.result()
        with patch.object(hearth_ui.HearthDialog, 'exec', choose):
            apply = False
            d.compare_hearth()
            self.assertEqual(d.snapshot(), draft)
            apply = True
            d.compare_hearth()
        self.assertEqual(len(d.history), 1)
        self.assertEqual(d.base[-1]['volume'], .62)
        d.undo()
        self.assertEqual(d.snapshot(), draft)
        d.redo()
        d.accept()
        self.assertEqual(self.source, before)
        bed = d.project['clips'][1]
        self.assertIn(bed['path'], d.project['media'])
        self.assertEqual(bed['fire_id'], d.project['clips'][d.idx]['fire_id'])
        self.assertEqual(d.project['clips'][d.idx]['firelight']['flicker'], .18)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'fire.ember'
            util.savejson(path, d.project)
            self.assertEqual(util.loadproject(path), d.project)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('c++'), 'Requires FFmpeg and C++')
    def test_fire_power_changes_rendered_pixels_for_fixed_and_adjustable_logs(self):
        self.source['clips'] = self.source['clips'][:3]
        d = self.dialog()
        frame = QImage(384, 216, QImage.Format_RGB32)
        frame.fill(Qt.darkGray)
        d.ready(frame)
        for wood in ('default', 'oak'):
            d.fuels.setCurrentRow(next(i for i in range(d.fuels.count())
                                       if d.fuels.item(i).data(Qt.UserRole)==wood))
            pixels = []
            for power in (35, 150):
                d.controls.sliders['power'].setValue(power)
                self.flush()
                d.refine_timer.stop()
                if not d.refining:
                    d.refine()
                self.flush()
                self.assertFalse(d.status.toolTip())
                self.assertEqual(d.fire['wood'], wood)
                self.assertFalse(d.viewer.frame.isNull())
                pixels.append(d.viewer.frame.copy())
            self.assertNotEqual(*pixels)
