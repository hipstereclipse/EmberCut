"""Native fire schedule editor, exercised without a display server."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QTime, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import behavior
import burn_ui
import timeline
import util


class ScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clip = dict(start=0, duration=480, prop='stone', layer='prop', track='T1')

    def dialog(self, **changes):
        d = burn_ui.BurnDialog(None, dict(self.clip, **changes))
        self.addCleanup(d.deleteLater)
        return d

    def test_allocations(self):
        for profile, _ in burn_ui.WOODS.values():
            for target in [1, 5, 5.065, 6, 11, 56.999, 288, 480, 1230, 43200]:
                times = burn_ui.distribute(target, profile)
                self.assertTrue(all(v >= 1 for v in times.values()))
                self.assertAlmostEqual(sum(times.values()), max(target, 5))

    def test_default_fit_presets_and_manual(self):
        d = self.dialog(duration=288.125)
        self.assertAlmostEqual(sum(d.values().values()), 288.125)
        for _, seconds in burn_ui.PRESETS:
            d.presets[seconds].click()
            self.assertEqual(sum(d.values().values()), seconds)
            self.assertTrue(d.apply.isEnabled())
        d.total.setTime(QTime(1, 23, 45))
        self.assertEqual(sum(d.values().values()), 5025)
        old = d.values()
        d.times['collapse'].setTime(QTime(0, 1, 10))
        self.assertEqual(d.values()['collapse'], 70)
        self.assertEqual(d.values()['blaze'], old['blaze'])
        self.assertEqual(d.stage, 'collapse')
        d.fit.click()
        self.assertAlmostEqual(sum(d.values().values()), 288.125)

    def test_mantel_wood_presets_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'mantels.ember'
            for prop, wood in behavior.MANTELS.items():
                with self.subTest(prop=prop):
                    d = self.dialog(prop=prop, wood='default')
                    self.assertTrue(d.wood_buttons[wood].isChecked())
                    d.wood_buttons['oak'].click()
                    d.wood_buttons[wood].click()
                    self.assertEqual(sum(d.values().values()), self.clip['duration'])
                    clip = dict(self.clip, prop=prop, path=str(behavior.surround(prop)), burn=d.settings())
                    util.savejson(path, dict(clips=[clip]))
                    restored = util.loadproject(path)['clips'][0]
                    self.assertEqual(restored['burn']['wood'], wood)
                    self.assertEqual(self.dialog(**restored).settings(), d.settings())

    def test_settings_and_roundtrip(self):
        initial = deepcopy(self.clip)
        d = self.dialog()
        d.presets[14400].click()
        d.wood_buttons['pine'].click()
        d.intensity.setValue(147)
        d.density.setValue(18)
        d.smoke.setCurrentIndex(d.smoke.findData('billow'))
        d.end.setCurrentIndex(d.end.findData('cold'))
        d.extend.setChecked(False)
        d.accept()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(self.clip, initial)
        expected = dict(enabled=True, wood='pine', smoke='billow', end='cold', extend=False,
                        density=.18, intensity=1.47)
        for field, value in expected.items():
            self.assertEqual(d.burn[field], value)
        restored = self.dialog(burn=deepcopy(d.burn))
        self.assertEqual(restored.settings(), d.burn)
        self.assertEqual(sum(restored.values().values()), 14400)

    def test_full_blaze_preserves_timing_and_restores_ignition_after_reload(self):
        old = dict(wood='birch', ignite=40, blaze=200, collapse=75, coals=120, cool=45,
                   smoke='draft', density=.7)
        d = self.dialog(burn=deepcopy(old))
        self.assertFalse(d.skip_ignite.isChecked())
        d.stage_buttons['ignite'].click()
        d.skip_ignite.click()
        self.assertEqual(d.stage, 'blaze')
        self.assertEqual(d.chart.values, dict(blaze=240, collapse=75, coals=120, cool=45))
        self.assertTrue(d.times['ignite'].isHidden())
        self.assertEqual(d.times['blaze'].time(), QTime(0, 4))
        self.assertEqual(d.starts['blaze'].text(), '00:00:00')
        d.apply.click()
        self.assertTrue(d.burn['skip_ignite'])
        clip = dict(self.clip, path=str(behavior.ART/'stone.mov'), burn=d.burn)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'already-lit.ember'
            util.savejson(path, dict(clips=[clip]))
            fire = util.loadproject(path)['clips'][0]
        self.assertEqual(behavior.burn_times(fire['burn']), [0, 0, 240, 315, 435, 480])
        self.assertEqual(behavior.burn_stage(fire, 0), 1)
        self.assertEqual(behavior.burn_stage(fire, 240), 2)
        self.assertEqual(list(timeline.fire_sections(fire))[0][:3], (0, 240, 'Full blaze'))
        trimmed = dict(fire, start=5, speed=2, offset=60, duration=100)
        self.assertEqual(list(timeline.fire_sections(trimmed))[0][:3], (5, 95, 'Full blaze'))
        restored = self.dialog(burn=fire['burn'])
        self.assertEqual(restored.settings(), d.burn)
        restored.skip_ignite.click()
        self.assertEqual({k: restored.settings()[k] for k in old}, old)
        self.assertEqual(behavior.burn_times(restored.settings()), behavior.burn_times(old))

    def test_full_blaze_manual_edit_presets_and_preview(self):
        d = self.dialog(duration=288.125)
        d.skip_ignite.click()
        d.times['blaze'].setTime(QTime(0, 0, 3))
        self.assertEqual(behavior.burn_times(d.settings())[:3], [0, 0, 3])
        self.assertGreaterEqual(d.settings()['blaze'], 1)
        d.presets[43200].click()
        d.wood_buttons['pine'].click()
        self.assertEqual(sum(d.chart.values.values()), 43200)
        self.assertNotIn('ignite', d.chart.values)
        d.fit.click()
        self.assertAlmostEqual(sum(d.chart.values.values()), 288.125)
        with patch('player.Stream.start'):
            d.play.click()
            brief = d.player.stream.project['clips'][0]
            self.assertAlmostEqual(behavior.burn_times(brief['burn'])[-1], 30)
            self.assertEqual(behavior.burn_stage(brief, 0), 1)
            d.preview_time(0)
            self.assertEqual(d.chart.selected, 'blaze')
            d.skip_ignite.click()
            self.assertIsNone(d.player.stream)
            self.assertEqual(d.stage, 'ignite')

    def test_overrun_and_disable(self):
        d = self.dialog(start=10)
        d.presets[43200].click()
        self.assertFalse(d.apply.isEnabled())
        d.accept()
        self.assertNotEqual(d.result(), QDialog.Accepted)
        d.extend.setChecked(False)
        self.assertTrue(d.apply.isEnabled())
        self.assertIn('clip ends', d.status.text())
        d.times['ignite'].setTime(QTime(12, 0))
        self.assertFalse(d.apply.isEnabled())
        d.enabled.setChecked(False)
        self.assertTrue(d.apply.isEnabled())
        d.accept()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(d.burn, {})

    def test_chart_and_smoke(self):
        d = self.dialog()
        d.show()
        self.app.processEvents()
        QTest.mouseClick(d.chart, Qt.LeftButton, Qt.NoModifier, QPoint(4, 10))
        self.assertEqual(d.stage, 'smolder')
        self.assertEqual(d.preview.stage, 'smolder')
        rise = next(rect for key, rect, _ in d.chart.bars() if key == 'ignite')
        QTest.mouseClick(d.chart, Qt.LeftButton, Qt.NoModifier, rise.center().toPoint())
        self.assertEqual(d.stage, 'ignite')
        self.assertEqual(d.preview.stage, 'ignite')
        d.smoke.setCurrentIndex(d.smoke.findData('none'))
        self.assertFalse(d.density.isEnabled())
        for name in burn_ui.SMOKE:
            d.smoke.setCurrentIndex(d.smoke.findData(name))
            self.assertEqual(d.settings()['smoke'], name)
        d.reject()
        self.assertEqual(d.burn, {})

    def test_smolder_rise_and_color_round_trip_in_full_blaze_mode(self):
        d = self.dialog()
        d.times['smolder'].setTime(QTime(0, 0, 2, 250))
        d.times['ignite'].setTime(QTime(0, 0, 4))
        d.stage_buttons['coals'].click()
        d.flame_color.setCurrentIndex(d.flame_color.findData('violet'))
        d.color_strength.setValue(92)
        self.assertEqual(d.preview.stage, 'coals')
        self.assertEqual(d.preview.schedule['flame_color'], 'violet')
        d.break_volume.setValue(123)
        burn = d.settings()
        self.assertEqual(burn['ignite'], 6.25)
        self.assertEqual(behavior.smolder_time(burn), 2.25)
        self.assertEqual(burn['flame_color'], 'violet')
        self.assertEqual(burn['color_strength'], .92)
        self.assertEqual(burn['break_volume'], 1.23)
        clip = dict(self.clip, burn=burn, start=2, offset=1, speed=1.25)
        sections = list(timeline.fire_sections(clip))
        self.assertEqual(sections[0][:3], (2, 3, 'Smolder'))
        self.assertEqual(sections[1][:3], (3, 6.2, 'Flame rise'))
        d.skip_ignite.click()
        self.assertTrue(d.times['smolder'].isHidden())
        self.assertEqual(behavior.smolder_time(d.settings()), 0)
        self.assertEqual(behavior.burn_times(d.settings())[2:], behavior.burn_times(burn)[2:])
        restored = self.dialog(burn=d.settings())
        restored.skip_ignite.click()
        self.assertEqual(restored.settings(), burn)
        restored.sound.click()
        self.assertFalse(restored.break_volume.isEnabled())
        self.assertIsNone(restored.new_bed(30))

    def test_compressed_preview_scales_both_opening_rows_and_uses_one_bed(self):
        d = self.dialog()
        old = d.settings()
        with patch('player.Stream.start'):
            d.play.click()
            fire, audio = d.player.stream.project['clips']
            self.assertTrue(audio['bed'])
            self.assertEqual(audio['start'], fire['start'])
            self.assertEqual(audio['duration'], 30)
            smoke = old['smolder'] * 30 / self.clip['duration']
            self.assertEqual(behavior.smolder_time(fire['burn']), smoke)
            d.preview_time(smoke/2)
            self.assertEqual(d.chart.selected, 'smolder')
            d.preview_time(smoke)
            self.assertEqual(d.chart.selected, 'ignite')
            d.break_volume.setValue(60)
            self.assertIsNone(d.player.stream)
        d.fit.click()
        self.assertAlmostEqual(sum(d.chart.values.values()), self.clip['duration'])


if __name__ == '__main__':
    unittest.main()
