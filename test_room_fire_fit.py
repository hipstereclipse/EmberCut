"""The fire adjustment follows its own grate through camera and timeline edits."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

import behavior
import fire_fit_ui
import room_data
import room_fire
import room_fire_ui
import room_timeline
import room_ui
import util


class RoomFireFit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.room = room_data.default_room(False)
        self.obj = room_data.model('fireplace', 3.72, 5.21)
        self.room.update(objects=[self.obj], fire_loop=True)
        self.fit = dict(dx=.03, dy=-.01, scale=1.1, feather=2,
                        cutoff=[[-.24,-.1],[.24,-.1],[.24,.31],[-.24,.31]])
        self.shot = dict(room3d=self.room, start=4., duration=12., offset=3., speed=1.5, track='V1')

    def test_roundtrip_with_burn_and_two_cameras(self):
        self.obj['fire'] = dict(fire_fit=self.fit, burn=dict(wood='birch', ignite=1, blaze=2,
                                  collapse=3, coals=4, cool=5, flame_color='green'))
        restored = room_data.editable(json.loads(json.dumps(self.room)))
        centers = []
        for camera in (0, 1):
            restored['active'] = camera
            poses = room_fire.visible(restored, 480, 270)
            layer, = room_fire.layers(dict(self.shot, room3d=restored, room_fires=poses))
            self.assertEqual(layer['fire_fit'], self.fit)
            self.assertEqual(layer['wood'], 'birch')
            self.assertEqual(layer['flame_color'], 'green')
            self.assertNotIn('fire_fit', layer['burn'])
            centers.append(layer['x'])
            layer['fire_fit']['cutoff'][0][0] = 0
        self.assertNotEqual(*centers)
        self.assertEqual(restored['objects'][0]['fire']['fire_fit'], self.fit)
        for bad in (None, dict(x=.2), dict(dx=True), dict(scale=float('nan')), dict(cutoff=[[0,0]])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.obj['fire']['fire_fit'] = bad
                room_data.validate(self.room)

    def place(self, dialog, result):
        with patch('fire_fit_ui.edit', return_value=result) as editor:
            dialog.position.click()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(60000))
            self.app.processEvents()
            self.assertTrue(dialog.apply.isEnabled(), dialog.status.text())
            self.assertEqual(editor.call_count, 1, dialog.status.text())
            _, layer, image, seconds, wind = editor.call_args.args
            self.assertFalse(image.isNull())
            return layer, image, seconds, wind

    def test_builder_uses_current_camera_and_preserves_undo(self):
        self.shot['room_fires'] = [dict(object=0, x=.99)]
        with patch.object(room_ui, 'Job'):
            builder = room_ui.RoomBuilder(clip=self.shot, dimensions=(480,270))
        self.addCleanup(builder.deleteLater)
        before = deepcopy(builder.room)
        placements = []

        def move_and_shape(editor):
            editor.show()
            self.app.processEvents()
            editor.move_fire.click()
            editor.size_slider.setValue(110)
            QTest.keyClick(editor.canvas, Qt.Key_Right, Qt.ShiftModifier)
            editor.edit_edges.click()
            editor.feather.setValue(2)
            point = editor.canvas.outline()[1].toPoint()
            QTest.mouseClick(editor.canvas, Qt.LeftButton, pos=point)
            QTest.keyClick(editor.canvas, Qt.Key_Up)
            placements.append((editor.clip, editor.background, editor.fit))
            editor.submit.click()
            return editor.result()

        def configure(dialog):
            self.assertFalse(dialog.position.isHidden())
            dialog.wood.setCurrentIndex(dialog.wood.findData('cedar'))
            dialog.position.click()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(60000))
            self.app.processEvents()
            self.assertEqual(len(placements), 1, dialog.status.text())
            layer, image, fit = placements[0]
            self.assertEqual(layer['wood'], 'cedar')
            self.assertLess(layer['x'], .7)
            self.assertEqual((image.width(),image.height()), (480,270))
            self.assertGreater(fit['dx'], 0)
            self.assertEqual(fit['scale'], 1.1)
            self.assertEqual(fit['feather'], 2)
            self.assertGreaterEqual(len(fit['cutoff']), 3)
            self.assertEqual(before, builder.room)
            dialog.apply.click()
            return dialog.result()

        with patch.object(room_fire_ui.RoomFireDialog, 'exec', configure), \
                patch.object(fire_fit_ui.FireFitDialog, 'exec', move_and_shape):
            builder.edit_fire(0)
        fit = placements[0][2]
        saved = room_data.editable(json.loads(json.dumps(builder.room)))
        self.assertEqual(saved['objects'][0]['fire']['fire_fit'], fit)
        self.assertEqual(len(builder.back), 1)
        builder.undo()
        self.assertEqual(builder.room, before)
        builder.redo()
        self.assertEqual(builder.room['objects'][0]['fire']['fire_fit'], fit)

    def test_timeline_saved_plate_scrub_reset_and_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = str(Path(tmp) / 'plate.png')
            plate = QImage(320, 240, QImage.Format_RGB32)
            plate.fill(0xff778899)
            self.assertTrue(plate.save(source))
            self.obj['fire'] = dict(wood='pine', fire_fit=self.fit)
            self.room['fire_offset'] = 5.
            self.shot.update(path=source, room_fires=[dict(object=0, x=.6, y=.52, w=.28, skew=0, rotation=0)])
            owner = QWidget()
            self.addCleanup(owner.deleteLater)
            owner.idx, owner.t = 0, 6.
            owner.stop, owner.note, owner.commit = Mock(), Mock(), Mock()
            owner.p = dict(util.baseproject(), clips=[self.shot], media=[source], wind=dict(strength=.25))
            util.validate_project(owner.p)
            original = deepcopy(owner.p)

            def configure(dialog):
                layer, image, seconds, wind = self.place(dialog, None)
                self.assertEqual(dialog.fire['fire_fit'], self.fit)
                self.assertEqual(layer['fire_fit'], self.fit)
                self.assertEqual((image.width(), image.height()), (320, 240))
                self.assertEqual(layer['x'], .6)
                self.assertEqual(behavior.time_in(layer, seconds), 11.)
                self.assertEqual(wind['strength'], .25)
                self.place(dialog, {})
                self.assertNotIn('fire_fit', dialog.fire)
                self.assertEqual(dialog.fire['wood'], 'pine')
                dialog.apply.click()
                return dialog.result()

            with patch.object(room_fire_ui.RoomFireDialog, 'exec', configure), \
                    patch.object(room_timeline, 'render', side_effect=AssertionError('Rebuilt the shot')):
                room_timeline.edit(owner, 0, fire=True)
            owner.commit.assert_called_once()
            updated = owner.commit.call_args.args[0]['clips'][0]
            self.assertEqual(updated['path'], source)
            self.assertNotIn('fire_fit', updated['room3d']['objects'][0]['fire'])
            self.assertEqual(owner.p, original)

    def test_obscured_fire_keeps_original(self):
        self.room['objects'].append(room_data.model('screen', 3.4, 4.4))
        before = deepcopy(self.shot)

        def configure(dialog):
            dialog.position.click()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(60000))
            self.app.processEvents()
            self.assertIn('camera', dialog.status.text())
            self.assertTrue(dialog.apply.isEnabled())
            dialog.reject()
            return dialog.result()

        with patch.object(room_fire_ui.RoomFireDialog, 'exec', configure):
            result = room_fire_ui.edit(None, self.obj, room_fire.clock(self.shot), 4,
                                       camera=(self.shot, 0, (480,270)))
        self.assertIsNone(result)
        self.assertEqual(self.shot, before)
