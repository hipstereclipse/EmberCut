"""The visible fire is editable independently from its original opening."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QPointF, Qt, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

import embercut
import fire_fit
from hearth_pick import hearth_target
from layers import LayerEditor
from object_pick import pick_layer
import props
from scene_overlay import paint_layers
import scenery
import timeline
import util


class FireCanvasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.bg = QImage(640, 360, QImage.Format_RGB32)
        self.bg.fill(Qt.black)
        self.fire = dict(track='T1', layer='prop', prop='inset', wood='tavern',
                         name='Fire', path=str(props.asset('inset')), start=0, duration=12,
                         x=.25, y=.35, w=.4, fire_fit=dict(dx=.625, cutoff=[
                             [.32,-.15], [.625,-.15], [.625,.34], [.32,.34]]))
        self.project = dict(util.baseproject(), width=640, height=360, clips=[self.fire])

    def test_moved_and_clipped_insert_with_and_without_a_surround(self):
        for prop in ('inset', 'stone'):
            self.fire.update(prop=prop, path=str(props.asset(prop)))
            before = deepcopy(self.project)
            image = paint_layers(self.bg, self.project['clips'], 0)
            self.assertNotEqual(image.pixelColor(307, 150), self.bg.pixelColor(307, 150))
            self.assertEqual(image.pixelColor(333, 150), self.bg.pixelColor(333, 150))
            for y, mode in ((.415, 'fire'), (.51, 'logs')):
                self.assertEqual(pick_layer(self.project, 0, .48, y), 0)
                self.assertEqual(hearth_target(self.project, 0, .48, y, 0), (0, mode))
                self.assertEqual(pick_layer(self.project, 0, .52, y), -1)
                self.assertEqual(hearth_target(self.project, 0, .52, y), (-1, ''))
            target = (0, 'mantel') if prop == 'stone' else (-1, '')
            self.assertEqual(hearth_target(self.project, 0, .25, .35), target)
            empty = paint_layers(self.bg, [dict(self.fire, wood='empty', fire_fit={})])
            self.assertEqual(image.copy(0, 0, 255, 360), empty.copy(0, 0, 255, 360))
            self.assertEqual(self.project, before)

    def test_layers_preview_picker_reset_and_undo(self):
        self.enterContext(patch.object(LayerEditor, 'load_frame'))
        editor = LayerEditor(None, self.project, 0, 'edit', 0)
        self.addCleanup(editor.deleteLater)
        self.addCleanup(editor.reject)
        canvas = editor.canvas
        canvas.resize(672, 392)
        stage = canvas.stage()
        image = canvas.composite(stage)
        self.assertNotEqual(image.pixelColor(307, 150), self.bg.pixelColor(307, 150))
        self.assertEqual(image.pixelColor(333, 150), self.bg.pixelColor(333, 150))
        self.assertEqual(canvas.hit(stage.topLeft()+QPointF(307, 150)), (0, 'move'))
        self.assertEqual(canvas.hit(stage.topLeft()+QPointF(333, 150)), (-1, ''))
        editor.reset_prop()
        self.assertNotIn('fire_fit', editor.current())
        editor.undo()
        self.assertEqual(editor.current()['fire_fit'], self.fire['fire_fit'])
        editor.swap_prop(editor.prop_choice.findData('cat'))
        self.assertNotIn('fire_fit', editor.current())

    def test_viewer_drag_through_camera_cancel_commit_and_undo(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(util, 'DATA', Path(folder)))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.enterContext(patch('timeline.preview_data', return_value=None))
        studio = embercut.Studio()
        self.addCleanup(studio.deleteLater)
        self.addCleanup(studio.close)
        self.addCleanup(setattr, studio, 'dirty', False)
        studio.autosave.blockSignals(True)
        project = scenery.fireplace_project(scenery.BY_KEY['chalet'].clip(), wood='tavern')
        base, _, fire = project['clips']
        base['framing'] = dict(angle=0., zoom=1.25)
        fire['fire_fit'] = dict(cutoff=[[-.3,-.2], [.3,-.2], [.3,.34], [-.3,.34]])
        before = deepcopy(project)
        studio.switch(project)
        studio.resize(1240, 820)
        studio.show()
        self.app.processEvents()
        viewer = studio.monitor
        viewer.draw(self.bg)
        frame = viewer.picture_rect()
        start = frame.topLeft()+QPoint(round((.5+1.25*(fire['x']-.5))*frame.width()),
                                       round((.5+1.25*(fire['y']-.5))*frame.height()))
        self.assertEqual(viewer.hit(start), (2, 'fire'))
        end = start+QPoint(30, 15)
        for cancel in (True, False):
            QTest.mousePress(viewer, Qt.LeftButton, pos=start)
            QTest.mouseMove(viewer, end)
            self.assertEqual(studio.p, before)
            if cancel:
                QTest.keyClick(viewer, Qt.Key_Escape)
            QTest.mouseRelease(viewer, Qt.LeftButton, pos=end)
            if cancel:
                self.assertEqual(studio.p, before)
                self.assertFalse(studio.back)
        self.assertEqual(len(studio.back), 1)
        changed = studio.p['clips'][2]
        self.assertEqual(changed['fire_fit']['cutoff'], fire['fire_fit']['cutoff'])
        self.assertEqual(dict(changed, fire_fit=fire['fire_fit']), fire)
        placed = fire_fit.placed(changed, 16/9)
        self.assertAlmostEqual(placed['x']-fire['x'], 30/(1.25*frame.width()))
        self.assertAlmostEqual(placed['y']-fire['y'], 15/(1.25*frame.height()))
        studio.undo()
        self.assertEqual(studio.p, before)
        self.assertTrue(QThreadPool.globalInstance().waitForDone(8000))
        timeline._envelopes.waitForDone(4000)
        self.app.processEvents()
