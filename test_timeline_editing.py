"""Timeline interaction, repaint, and waveform sampling regressions."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import unittest
from unittest.mock import patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from timeline import Timeline, flight_bars, waveform_columns
from util import baseproject


class TimelineDrawingTests(unittest.TestCase):
    def test_visible_visits_merge_and_skip_offscreen_ranges(self):
        visits = np.array([[0, 1], [2.5, 3.2], [3.21, 3.3], [4, 4.1], [30, 40]])
        self.assertEqual(list(flight_bars(visits, 10, 28, 52)), [(25, 33), (40, 41)])
        self.assertFalse(list(flight_bars(visits, 10, 55, 64)))

    def test_peak_preservation_across_loops_trims_and_zoom(self):
        wave = [.1, .2, .3, .9, .5, .6, .4, .7]
        for step in (1, 1.5, 2, 2.375, 4, 7.25, 8, 123):
            with self.subTest(step=step):
                result = waveform_columns(wave, 8, 6.5, step, 12)
                edges = [int(6.5 + step*i) for i in range(13)]
                expected = [max(wave[j % 8] for j in range(a, b))
                            for a, b in zip(edges, edges[1:])]
                np.testing.assert_allclose(result, expected)
        np.testing.assert_allclose(waveform_columns(wave, 8, 7, .5, 4), [.7, .4, .1, .15])


class TimelineEditingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.p = baseproject()
        self.p['clips'] = [
            dict(track='V1', name='Opening', path='shot', start=10, duration=10),
            dict(track='A1', name='Rain', path='rain', start=0, duration=100)]
        self.p['markers'] = [36.35]
        w = self.w = Timeline()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.resize(1137, 300)  # ten pixels per second
        w.cache = {('shot', 'V'): None, ('rain', 'A'): (np.array([.2, .7, .4]), 3.)}
        w.load(self.p, 0)
        w.show()
        self.app.processEvents()

    def test_track_toggle_is_a_single_mixer_request(self):
        w = self.w
        toggles, edits = [], []
        w.trackToggled.connect(lambda *args: toggles.append(args))
        w.changed.connect(edits.append)
        def click(track):
            top, height = w.rows[track]
            QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(w.left-22, top+height//2))
        click('A1')
        self.assertEqual(self.p['mix'], {})
        w.load(dict(self.p, mix={'A1': {'off': True}}), 0)
        click('A1')
        click('V1')
        self.assertEqual(toggles, [('A1', True), ('A1', False), ('V1', True)])
        self.assertEqual(edits, [])

    def test_frame_selection_without_seeking(self):
        w = self.w
        w.playhead(80)
        w.zoom_to_selection()
        self.assertEqual(w.t, 80)
        self.assertAlmostEqual(w.xpos(15), (w.left+w.width())/2, delta=1.5)
        self.assertGreater(w.xpos(10), w.left)
        self.assertLess(w.xpos(20), w.width())
        self.assertGreater(w.xpos(20)-w.xpos(10), .8*(w.width()-w.left))

    def test_ruler_and_playhead_reuse_content_until_selection_changes(self):
        w = self.w
        seeks = []
        w.seek.connect(seeks.append)
        with patch.object(w, 'paint_content', wraps=w.paint_content) as paint:
            w.playhead(72)
            QTest.mouseMove(w, QPoint(w.xpos(36.35), 18))
            w.grab()
            self.assertEqual(w.ruler_time, 36.35)
            self.assertFalse(seeks)
            paint.assert_not_called()
            w.select_clip(1)
            w.grab()
            paint.assert_called_once()
            w.set_zoom(40)
            w.grab()
            self.assertEqual(paint.call_count, 2)

    def test_move_snaps_end_to_marker_and_alt_temporarily_bypasses(self):
        w = self.w
        edits = []
        w.changed.connect(edits.append)
        origin = w.rect_for(self.p['clips'][0]).center()
        target = origin + QPoint(160, 0)
        QTest.mousePress(w, Qt.LeftButton, pos=origin)
        QTest.mouseMove(w, target)
        self.assertAlmostEqual(w.p['clips'][0]['start'], 26.35)
        self.assertAlmostEqual(w.snapped, 36.35)
        self.assertFalse(w.grab().isNull())
        event = QMouseEvent(QEvent.MouseMove, target.toPointF(), w.mapToGlobal(target).toPointF(),
                            Qt.NoButton, Qt.LeftButton, Qt.AltModifier)
        QApplication.sendEvent(w, event)
        self.assertIsNone(w.snapped)
        QTest.mouseRelease(w, Qt.LeftButton, pos=target)
        self.assertTrue(w.snap)
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]['clips'][0]['start'], 26.)
        self.assertEqual(self.p['clips'][0]['start'], 10)

    def test_vertical_move_preserves_fractional_timing(self):
        w = self.w
        self.p['clips'][0]['start'] = 10.123
        w.load(self.p, 0)
        origin = w.rect_for(self.p['clips'][0]).center()
        target = QPoint(origin.x(), w.rows['V2'][0]+6)
        QTest.mousePress(w, Qt.LeftButton, pos=origin)
        QTest.mouseMove(w, target)
        QTest.mouseRelease(w, Qt.LeftButton, pos=target)
        self.assertEqual(w.p['clips'][0], dict(self.p['clips'][0], track='V2'))
