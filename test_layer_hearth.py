"""Exercise the Layers canvas with the hearth chooser boundary isolated."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QPointF, QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from layers import LayerEditor
import props


class LayerHearthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.calls = []
        self.enterContext(patch.object(LayerEditor, 'load_frame'))
        self.enterContext(patch('hearth_ui.HearthDialog', side_effect=self.dialog))
        self.apply = False
        self.edit = None

    def dialog(self, parent, project, index, seconds, mode):
        self.calls.append((index, seconds, mode))
        if self.edit:
            self.edit(project['clips'], index)
        return SimpleNamespace(index=index, project=project, exec=lambda: self.apply, deleteLater=lambda: None)

    def editor(self, project=None):
        self.project = project or props.winter_scene()
        self.before = deepcopy(self.project)
        d = LayerEditor(None, self.project, 0, 'edit', 2)
        self.addCleanup(d.deleteLater)
        self.addCleanup(lambda: d.reject() if not d.closed else None)
        d.resize(1080, 640)
        d.show()
        self.app.processEvents()
        self.canvas = d.canvas
        return d

    def tearDown(self):
        self.doCleanups()
        QThreadPool.globalInstance().waitForDone(4000)
        self.app.processEvents()

    def point(self, x, y):
        frame = self.canvas.stage()
        return QPointF(frame.left()+x*frame.width(), frame.top()+y*frame.height()).toPoint()

    def click(self, x, y):
        QTest.mouseClick(self.canvas, Qt.LeftButton, pos=self.point(x, y))

    def drag(self, start, end):
        QTest.mousePress(self.canvas, Qt.LeftButton, pos=start)
        QTest.mouseMove(self.canvas, end)
        QTest.mouseRelease(self.canvas, Qt.LeftButton, pos=end)

    def test_click_edits_only_after_both_apply_steps(self):
        d = self.editor()
        d.select(2)
        d.change(x=.73)
        original = d.snapshot()
        def change(clips, index):
            clips[index]['wood'] = 'oak'
        self.edit = change
        self.click(.245, .25)
        self.assertEqual(self.calls, [(2, 0., 'mantel')])
        self.assertEqual(d.snapshot(), original)
        self.assertEqual(len(d.history), 1)
        self.apply = True
        self.click(.245, .65)
        self.assertEqual(self.calls[-1], (2, 0., 'logs'))
        self.assertEqual(d.current()['wood'], 'oak')
        self.assertEqual(len(d.history), 2)
        d.undo()
        self.assertEqual(d.snapshot(), original)
        d.redo()
        self.assertEqual(d.layers[2]['x'], .73)
        self.assertEqual(self.project, self.before)
        d.accept()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(d.project['clips'][2]['wood'], 'oak')
        self.assertEqual(self.project, self.before)

    def test_transform_handles_drag_and_keyboard_never_open_chooser(self):
        d = self.editor()
        d.select(2)
        start = self.point(.245, .65)
        self.drag(start, start+QPoint(32, 10))
        self.assertEqual(d.current()['prop'], 'stone')
        self.assertGreater(d.current()['x'], .245)
        old = d.current()['w']
        transform, area = self.canvas.geometry_for(d.current())
        corner = transform.map(area.bottomRight()).toPoint()
        self.drag(corner, corner+QPoint(10, 10))
        self.assertGreater(d.current()['w'], old)
        transform, area = self.canvas.geometry_for(d.current())
        knob = transform.map(self.canvas.handles(area)[-1]).toPoint()
        self.drag(knob, transform.map(QPointF(40, 0)).toPoint())
        self.assertAlmostEqual(d.current()['rotation'], 90, delta=2)
        x = d.current()['x']
        QTest.keyClick(self.canvas, Qt.Key_Right)
        self.assertGreater(d.current()['x'], x)
        self.assertFalse(self.calls)

    def test_playback_click_opens_fire_at_visible_time(self):
        d = self.editor()
        with patch('player.Stream.start'):
            d.play.click()
            d.canvas.draw(QImage(64, 36, QImage.Format_RGB32))
            d.preview_time(2.5)
            self.click(.245, .65)
        self.assertEqual(self.calls, [(2, 2.5, 'logs')])
        self.assertFalse(d.history)
        self.assertIsNone(d.player.stream)
        self.assertEqual(self.project, self.before)

    def test_baked_shelf_and_garland_round_trip(self):
        import scenery
        d = self.editor(scenery.fireplace_project(scenery.BY_KEY['noel'].clip()))
        d.add_text()
        d.change(text='Pending title', x=.8, y=.85)
        original = d.snapshot()
        self.edit = lambda clips, i: scenery.set_decor(clips[0], clips, 'yule')
        self.apply = True
        self.click(317/640, 89/360)
        self.assertEqual(self.calls, [(2, 0., 'mantel')])
        self.assertEqual(d.current()['prop'], 'inset')
        self.assertEqual(d.layers[-1]['decoration'], 'yule')
        self.assertEqual(d.layers[1]['text'], 'Pending title')
        self.assertNotIn('path', d.layers[1])
        d.undo()
        self.assertEqual(original, d.snapshot())
        d.redo()
        self.edit = lambda clips, i: scenery.set_decor(clips[0], clips, '')
        self.click(317/640, 89/360)
        self.assertFalse(any(c.get('decoration') for c in d.layers))
        d.reject()
        self.assertEqual(self.project, self.before)
