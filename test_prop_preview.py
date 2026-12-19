"""Preview candidate props and actions without modifying the layer being edited."""
from copy import deepcopy
import os
from pathlib import Path
import shutil
import time
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from actions import Actions
import behavior
import props
from prop_preview import ClipPreview, PropChooser


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def display(self, widget):
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)
        widget.show()
        self.app.processEvents()
        return widget

    def wait_for(self, condition, timeout=5):
        deadline = time.monotonic()+timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if condition():
                return
            time.sleep(.01)
        self.fail('Preview timed out')

    def test_gallery_browse_cancel_and_apply(self):
        catalog = props.catalog()
        original = deepcopy(catalog)
        d = self.display(PropChooser(None, catalog, 1))
        self.assertTrue(d.simulated)
        self.assertTrue(d.preview.project['clips'][0]['firelight']['enabled'])
        d.simulation.click()
        self.assertFalse(d.simulated)
        self.assertNotIn('firelight', d.preview.project['clips'][0])
        QTest.keyClick(d.list, Qt.Key_Down)
        self.assertEqual(d.preview.project['clips'][0]['prop'], catalog[2]['id'])
        d.reject()
        self.assertEqual(d.index, 1)
        self.assertEqual(d.result(), QDialog.Rejected)
        self.assertFalse(d.preview.delay.isActive())
        self.assertIsNone(d.preview.stream)
        d = self.display(PropChooser(None, catalog, 5))
        self.assertFalse(d.simulated)
        self.assertTrue(d.simulation.isHidden())
        pos = d.list.visualItemRect(d.list.item(3)).center()
        QTest.mouseMove(d.list.viewport(), pos)
        self.wait_for(lambda: d.list.currentRow() == 3)
        self.assertEqual(d.preview.project['clips'][0]['prop'], catalog[3]['id'])
        self.assertTrue(d.simulated)
        d.apply.click()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(d.index, 3)
        self.assertEqual(catalog, original)

    def test_highlight_without_selecting_and_escape(self):
        clip = props.winter_scene()['clips'][2]
        original = deepcopy(clip)
        d = self.display(Actions(None, clip))
        initial = deepcopy(d.program)
        for combo, key, option in [(d.state, 'state', 'birch'), (d.motion, 'effect', 'float')]:
            combo.showPopup()
            self.app.processEvents()
            view = combo.view()
            pos = view.visualRect(view.model().index(1, 0)).center()
            QTest.mouseMove(view.viewport(), pos)
            self.app.processEvents()
            cue = d.preview.project['clips'][0]['program'][0]
            self.assertEqual(cue[key], option)
            self.assertEqual(d.program, initial)
            QTest.keyClick(view, Qt.Key_Escape)
            self.app.processEvents()
            self.assertEqual(d.preview.project['clips'][0]['program'], initial)
        d.reject()
        self.assertEqual(clip, original)

    def test_selected_cycle_and_whole_sequence(self):
        clip = props.winter_scene(start=12)['clips'][4]
        d = self.display(Actions(None, clip))
        d.rate.setValue(1.5)
        d.list.setCurrentRow(1)
        sample = d.preview.project['clips'][0]
        self.assertEqual(sample['offset'], 24)
        self.assertEqual(sample['start'], 28)
        self.assertEqual(sample['duration'], 4)
        self.assertEqual(sample['program'], [d.program[1]])
        d.whole.click()
        sequence = d.preview.project['clips'][0]
        self.assertEqual(sequence['program'], d.program)
        self.assertEqual(sequence['duration'], 4*sum(row['cycles'] for row in d.program))
        self.assertEqual(sequence['start'], 12)

    def test_unsaved_title_is_temporary(self):
        clip = dict(layer='text', text='Moonrise')
        d = self.display(Actions(None, clip))
        title = Path(d.preview.project['clips'][0]['path'])
        self.assertTrue(title.is_file())
        d.motion.setCurrentText(behavior.MOTION['lift'])
        self.assertEqual(d.preview.project['clips'][0]['duration'], 6)
        d.reject()
        self.assertFalse(title.exists())
        self.assertNotIn('path', clip)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
    def test_real_playback_pause_loop_replacement_and_close(self):
        clip = props.winter_scene()['clips'][3]
        v = self.display(ClipPreview())
        v.play(clip, duration=.5)
        self.wait_for(lambda: v.cursor >= 1)
        first, worker = v.screen.frame, v.stream
        v.toggle.click()
        cursor = v.cursor
        QTest.qWait(120)
        self.assertEqual(v.cursor, cursor)
        v.toggle.click()
        self.wait_for(lambda: v.cursor > cursor)
        self.assertNotEqual(first, v.screen.frame)
        self.wait_for(lambda: v.stream is not worker and v.cursor >= 1)
        worker.join(2)
        self.assertFalse(worker.is_alive())
        worker = v.stream
        v.play(props.winter_scene()['clips'][4])
        self.assertTrue(worker.cancel.is_set())
        self.wait_for(lambda: v.cursor >= 1)
        worker.join(2)
        self.assertFalse(worker.is_alive())
        worker = v.stream
        v.close()
        self.assertTrue(worker.cancel.is_set())
        worker.join(2)
        self.assertFalse(worker.is_alive())


if __name__ == '__main__':
    unittest.main()
