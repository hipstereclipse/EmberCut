"""Offline timeline navigation, stacking, culling and drag regressions."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QSlider
from timeline import Timeline
from util import baseproject


def clip(start, duration=10, track='V1', **kwargs):
    return dict(start=start, duration=duration, track=track, name='Clip', path='unused', **kwargs)


class TimelineNavigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        w = self.w = Timeline()
        w.resize(1137, 360)
        w.cache = {('unused', lane): None for lane in ('A', 'V')}
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        self.p = baseproject()
        self.p['clips'] = [clip(0, 100)]
        w.load(self.p, 0)
        w.show()
        self.app.processEvents()

    def wheel(self, delta, control=True, pixel_x=0):
        pos = QPointF(370, 45)
        event = QWheelEvent(pos, pos, QPoint(pixel_x, 0), QPoint(0, delta),
                            Qt.NoButton, Qt.ControlModifier if control else Qt.NoModifier,
                            Qt.NoScrollPhase, False)
        QApplication.sendEvent(self.w, event)
        self.assertTrue(event.isAccepted())

    def test_zoom_anchor_pan_resize_and_fit(self):
        w = self.w
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 260)
        slider.valueChanged.connect(w.set_zoom)
        w.zoomChanged.connect(slider.setValue)
        w.playhead(82)
        t = w.time_at(370)
        self.wheel(120)
        self.assertEqual(slider.value(), 10)
        self.assertAlmostEqual(w.time_at(370), t, delta=1/w.scale)
        self.assertEqual(w.t, 82)
        scroll = w.scroll.value()
        self.wheel(-120, False)
        self.assertGreater(w.scroll.value(), scroll)
        scroll = w.scroll.value()
        self.wheel(0, False, 18)
        self.assertEqual(w.scroll.value(), scroll-18)
        left = w.time_at(w.left)
        w.resize(1460, 360)
        self.assertAlmostEqual(w.time_at(w.left), left, delta=1/w.scale)
        slider.setValue(80)
        self.assertAlmostEqual(w.xpos(w.t), (w.left+w.width())/2, delta=1.5)
        slider.setValue(260)
        self.wheel(120)
        self.assertEqual(w.zoom_level, 260)
        self.wheel(-6000)
        self.assertEqual(slider.value(), 0)
        self.assertEqual(w.scroll.value(), 0)
        self.assertTrue(w.scroll.isHidden())

    def test_click_marker_exactly_then_seek_frame_at_high_zoom(self):
        w = self.w
        times = [82.1, 0., 36.027]
        self.p['markers'] = times.copy()
        w.load(self.p, 0)
        seeks = []
        w.seek.connect(seeks.append)
        for t in times:
            QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(w.xpos(t)+4, 18))
        self.assertEqual(seeks, times)
        self.assertEqual(self.p['markers'], times)
        for fps in (1, 24, 25, 30, 60):
            self.p['fps'] = fps
            w.load(self.p, 0)
            w.playhead(50)
            w.set_zoom(120)
            self.assertFalse(w.grab().isNull())
            QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(w.xpos(50+1/fps)+1, 10))
            self.assertAlmostEqual(seeks[-1], 50+1/fps)

    def test_overlaps_strips_and_minimum_width(self):
        w = self.w
        self.p['clips'] = [clip(10, 90), clip(18, 1), clip(15, 12), clip(22, .01),
                           clip(12, 50, 'T1'), clip(10, 5, 'T1'), clip(25, 10, 'A1')]
        w.load(self.p, 1)
        for zoom in (0, 30, 160):
            w.playhead(22)
            w.set_zoom(zoom)
            self.assertFalse(w.grab().isNull())
            for track in w.rows:
                y, h = w.rows[track]
                for x in range(w.left, w.width(), 11):
                    pt = QPoint(x, y+h//2)
                    expected = [i for i in reversed(range(len(self.p['clips'])))
                                if w.rect_for(self.p['clips'][i], i).contains(pt)]
                    self.assertEqual([i for i, _ in w.clips_at(pt)], expected)
            if zoom == 0:
                tiny = w.rect_for(self.p['clips'][3], 3)
                self.assertEqual(w.hit(tiny.bottomRight()), (3, 'right'))
                self.assertEqual(w.hit(tiny.center()), (3, 'move'))
                self.assertEqual(w.hit(tiny.topLeft()), (3, 'left'))
        self.assertEqual(w.hit(QPoint(w.left-1, w.rows['V1'][0]+5)), (-1, 'seek'))

    def test_layer_overflow_preserves_stacking_and_reuses_earlier_strips(self):
        w = self.w
        self.p['clips'] = [clip(0, i+1, 'T1') for i in range(75)] + [clip(1, 20, 'T1')]
        w.load(self.p, 0)
        self.assertEqual(w.depth, 4)
        self.assertEqual(w.strips[75], 0)
        top = w.rect_for(self.p['clips'][74], 74)
        at = QPoint(w.xpos(2), top.center().y())
        self.assertEqual([i for i, _ in w.clips_at(at)], list(range(74, 2, -1)))

    def test_paint_and_hit_only_visit_visible_clips_on_long_project(self):
        w = self.w
        self.p['clips'] = [clip(i*10) for i in range(3000)] + [clip(0, 30000, 'A1')]
        self.p['markers'] = list(range(0, 30000, 10))
        w.load(self.p, 0)
        w.playhead(15000)
        w.set_zoom(200)
        pt = QPoint(w.xpos(15000), w.rows['V1'][0]+6)
        with patch.object(w, 'rect_for', wraps=w.rect_for) as rect:
            self.assertFalse(w.grab().isNull())
            self.assertEqual(w.hit(pt)[0], 1500)
            self.assertEqual(w.join_at(pt).left, 1499)
            self.assertLess(rect.call_count, 20)

    def test_drag_cancel_return_and_commit(self):
        w = self.w
        self.p['clips'] = [clip(0, 12), clip(12, 10), clip(50, 50, room3d={'objects': []})]
        self.p['markers'] = [26.35]
        w.load(self.p, 1)
        edits = []
        w.changed.connect(edits.append)
        start = w.rect_for(self.p['clips'][1]).center()
        target = start+QPoint(145, 0)
        for abort in ('escape', 'return', None):
            QTest.mousePress(w, Qt.LeftButton, pos=start)
            QTest.mouseMove(w, target)
            self.assertEqual(w.p['clips'][1]['start'], 26.35)
            self.assertEqual(self.p['clips'][1]['start'], 12)
            self.assertIs(w.p['clips'][2], self.p['clips'][2])
            self.assertEqual(w.hit(target)[0], 1)
            if abort == 'escape':
                QTest.keyClick(w, Qt.Key_Escape)
            elif abort == 'return':
                QTest.mouseMove(w, start)
            QTest.mouseRelease(w, Qt.LeftButton, pos=target)
            if abort:
                self.assertIs(w.p, self.p)
                self.assertEqual(edits, [])
                self.assertIn(0, w.joins)
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]['clips'][1]['start'], 26.35)
        self.assertEqual(w.hit(target)[0], 1)
        self.assertNotIn(0, w.joins)

    def test_transition_handle_applies_across_visible_range(self):
        w = self.w
        self.p['clips'] = [clip(0, 50, transition={'kind':'dissolve', 'duration':8}), clip(50, 50)]
        w.load(self.p, 0)
        w.playhead(53)
        w.set_zoom(120)
        self.assertLess(w.xpos(50), w.left)
        self.assertFalse(w.grab().isNull())
        pt = QPoint(w.xpos(53), w.rows['V1'][0]+6)
        self.assertEqual(w.join_at(pt).left, 0)
