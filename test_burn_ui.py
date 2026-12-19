"""Native fire schedule editor, exercised without a display server."""
from copy import deepcopy
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QTime, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import burn_ui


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
        self.assertEqual(d.stage, 'ignite')
        self.assertEqual(d.preview.stage, 'ignite')
        d.smoke.setCurrentIndex(d.smoke.findData('none'))
        self.assertFalse(d.density.isEnabled())
        for name in burn_ui.SMOKE:
            d.smoke.setCurrentIndex(d.smoke.findData(name))
            self.assertEqual(d.settings()['smoke'], name)
        d.reject()
        self.assertEqual(d.burn, {})


if __name__ == '__main__':
    unittest.main()
