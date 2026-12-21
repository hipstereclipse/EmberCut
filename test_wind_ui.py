"""Exercise scene wind editing without a display server."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTime, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from wind_ui import WindEditor, strength_at


class WindTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def editor(self, keys=None, duration=20, t=0):
        self.data = dict(strength=.3, gust=.1, period=5, keys=keys or [])
        w = WindEditor(self.data, duration, t)
        self.addCleanup(w.deleteLater)
        self.edits, self.positions = [], []
        w.changed.connect(lambda: self.edits.append(w.settings()))
        w.seek.connect(self.positions.append)
        return w

    def test_manual_presets_and_playback_signals(self):
        w = self.editor()
        original = deepcopy(self.data)
        w.set_time(12)
        self.assertFalse(self.positions or self.edits)
        w.presets['Still'].click()
        self.assertFalse(w.period.isEnabled())
        w.direction.setValue(-25)
        w.gust.setValue(12)
        w.period.setValue(5)
        self.assertTrue(w.presets['← Breeze'].isChecked())
        self.assertEqual(w.settings(), dict(strength=-.25, gust=.12, period=5, keys=[]))
        self.assertEqual(len(self.edits), 4)
        self.assertEqual(self.data, original)

    def test_smooth_curve_and_holds_with_auto_keying(self):
        w = self.editor([[5, -1], [15, 1]], t=7.5)
        self.assertEqual(strength_at(self.data, 0), -1)
        self.assertEqual(strength_at(self.data, 20), 1)
        self.assertAlmostEqual(w.strength, -.6875)
        w.direction.setValue(42)
        w.direction.setValue(43)
        w.add.click()
        self.assertEqual(w.settings()['keys'], [[5, -1], [7.5, .43], [15, 1]])
        self.assertEqual(len(self.edits), 2)
        w.remove.click()
        self.assertEqual(w.settings(), self.data)
        self.assertEqual(w.direction.value(), -69)

    def test_precise_key_timing_and_neighbors(self):
        w = self.editor(duration=43200)
        w.time.setTime(QTime(11, 59, 59, 978))
        self.assertAlmostEqual(self.positions[-1], 43199.978)
        w.add.click()
        w.time.setTime(QTime(11, 59, 59, 984))
        w.set_time(43199.986)
        w.add.click()
        w.previous.click()
        self.assertAlmostEqual(self.positions[-1], 43199.984)
        w.time.setTime(QTime(12, 0))
        self.assertAlmostEqual(self.positions[-1], 43199.985)
        w.next.click()
        self.assertAlmostEqual(self.positions[-1], 43199.986)
        w.remove.click()
        self.assertEqual(w.settings()['keys'], [[43199.985, .3]])

    def test_chart_seek_drag_and_copy_isolation(self):
        w = self.editor([[5, 0], [10, 1]])
        w.show()
        self.app.processEvents()
        c = w.curve
        QTest.mouseClick(c, Qt.LeftButton, Qt.NoModifier, c.point(12, .25).toPoint())
        self.assertAlmostEqual(self.positions[-1], 12, delta=.1)
        self.assertFalse(self.edits)
        start, end = c.point(5, 0).toPoint(), c.point(7, -.5).toPoint()
        QTest.mousePress(c, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(c, end)
        QTest.mouseRelease(c, Qt.LeftButton, Qt.NoModifier, end)
        t, strength = w.settings()['keys'][0]
        self.assertAlmostEqual(t, 7, delta=.1)
        self.assertAlmostEqual(strength, -.5, delta=.02)
        self.assertEqual(self.data['keys'], [[5, 0], [10, 1]])
        w.settings()['keys'].clear()
        self.assertEqual(len(w.settings()['keys']), 2)

    def test_limit_still_allows_edit_and_delete(self):
        w = self.editor([[i, .5] for i in range(32)], duration=40, t=33)
        self.assertFalse(w.add.isEnabled())
        self.assertFalse(w.direction.isEnabled())
        w.previous.click()
        w.direction.setValue(-100)
        self.assertEqual(w.settings()['keys'][-1], [31, -1])
        w.remove.click()
        self.assertTrue(w.add.isEnabled())
        self.assertEqual(len(w.settings()['keys']), 31)


if __name__ == '__main__':
    unittest.main()
