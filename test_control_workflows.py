"""Focused, offline inspector, mixer and format regression tests."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QSlider, QToolButton

import controls
import util


class ControlWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def panel(self, clips, selected=0):
        inspector = controls.Inspector()
        self.addCleanup(inspector.deleteLater)
        self.addCleanup(inspector.close)
        inspector.resize(243, 440)
        inspector.media_info = {}
        inspector.load(dict(util.baseproject(), clips=clips), selected)
        inspector.show()
        self.app.processEvents()
        return inspector

    def test_preserve_custom_project_dimensions_and_rate(self):
        source = dict(util.baseproject(), width=720, height=1280, fps=48)
        for export in (True, False):
            dialog = controls.FormatDialog(None, source, export)
            self.addCleanup(dialog.deleteLater)
            dialog.name.setText('New name')
            with patch.object(controls.QFileDialog, 'getSaveFileName', return_value=('', '')):
                dialog.submit()
            self.assertEqual(dialog.project, dict(source, title='New name'))
        self.assertNotIn((720, 1280), controls.FORMATS.values())

    def test_repeat_explains_trimming_and_fire_restart(self):
        p = dict(util.baseproject(), clips=[dict(duration=90, burn={'wood':'oak'})])
        dialog = controls.FormatDialog(None, p, True)
        self.addCleanup(dialog.deleteLater)
        self.assertTrue(dialog.impact.isHidden())
        dialog.repeat.setCurrentText('2 hours')
        self.assertEqual(dialog.target(), 7200)
        self.assertIn('fire restarts', dialog.impact.text())
        dialog.repeat.setCurrentText('Custom length')
        dialog.custom.setValue(55)
        self.assertIn('Trim to  00:00:55', dialog.summary.text())
        self.assertNotIn('restarts', dialog.impact.text())
        dialog.repeat.setCurrentText('Timeline only')
        self.assertEqual(dialog.target(), 0)

    def test_precision_and_scrolling_keep_the_selected_clip(self):
        p = self.panel([dict(track='V1', name='Lake', start=0, duration=45, path='lake.mp4')])
        edits = []
        p.edit.connect(lambda *args: edits.append(args))
        def named(kind, name):
            return next(w for w in p.scroll.widget().findChildren(kind) if w.accessibleName()==name)
        duration = named(QDoubleSpinBox, 'Duration')
        p.tab.setFocus()
        QTest.wheelEvent(p.windowHandle(), duration.mapTo(p, duration.rect().center()), QPoint(0,-120))
        self.app.processEvents()
        self.assertFalse(edits)
        self.assertGreater(p.scroll.verticalScrollBar().value(), 0)
        named(QToolButton, 'Timing').click()
        self.assertFalse(duration.isVisible())
        self.app.processEvents()
        p.scroll.verticalScrollBar().setValue(40)
        p.load(p.p, p.idx)
        self.app.processEvents()
        self.assertEqual(p.name.text(), 'Lake')
        self.assertFalse(named(QDoubleSpinBox, 'Duration').isVisible())
        self.assertEqual(p.scroll.verticalScrollBar().value(), 40)
        named(QDoubleSpinBox, 'Exposure in percent').setValue(-17)
        self.assertEqual(named(QSlider, 'Exposure').value(), -17)
        self.assertEqual(edits, [('brightness', -.17)])

    def test_mixer_bounds_widgets_and_targets_original_clip(self):
        clips = [dict(track='A2', name=f'Wind {i:03}', start=i, duration=1, path='wind.wav')
                 for i in range(100)]
        p = self.panel(clips, 99)
        p.mix.click()
        self.app.processEvents()
        self.assertIn('100', p.page_label.text())
        self.assertFalse(p.next_page.isEnabled())
        p.prev_page.click()
        self.assertEqual(len(p.scroll.widget().findChildren(QSlider)), p.PAGE_SIZE)
        edits = []
        p.clipAudio.connect(lambda *args: edits.append(args))
        p.search.setText('a2 078')
        # Wait for the 100 ms search debounce itself; a fixed delay is flaky under load.
        deadline = time.monotonic()+5
        while len(p.scroll.widget().findChildren(QSlider)) != 1 and time.monotonic() < deadline:
            QTest.qWait(20)
        matches = p.scroll.widget().findChildren(QSlider)
        self.assertEqual(len(matches), 1)
        matches[0].setValue(87)
        self.assertEqual(edits, [('volume', .87, 78)])
        p.lanes.click()
        p.mixer.connect(lambda *args: edits.append(args))
        gain = next(w for w in p.scroll.widget().findChildren(QDoubleSpinBox)
                    if w.accessibleName().startswith('A2 '))
        gain.setValue(112)
        self.assertEqual(edits[-1], ('A2', 'level', 1.12))


if __name__ == '__main__':
    unittest.main()
