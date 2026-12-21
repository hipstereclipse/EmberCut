"""Rug gestures, scene ownership, visibility and transaction boundaries."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QRectF, QSettings, Qt, QThreadPool, QTimer
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

import embercut
import behavior
import layers
import rug
import rug_ui
import scenery
import scene_ui
import timeline
import util
import weather


def visible_point(place):
    for y in range(90, 59, -2):
        for x in range(20, 90, 2):
            pos = place.project((x/100, y/100)).toPoint()
            if place.hit(pos) == 'move':
                return pos
    raise AssertionError('No visible area for dragging the rug')


def drag(widget, start, delta):
    QTest.mousePress(widget, Qt.LeftButton, pos=start)
    QTest.mouseMove(widget, start + delta / 2)
    QTest.mouseMove(widget, start + delta)
    QTest.mouseRelease(widget, Qt.LeftButton, pos=start + delta)


class RugEdits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.root))
        self.project = scenery.fireplace_project(scenery.BY_KEY['observatory'].clip(), wood='empty')
        self.project.update(width=960, height=540)
        self.clip = self.project['clips'][0]
        self.clip['rug'] = rug.reset(self.clip)
        self.original = deepcopy(self.project)

    def tearDown(self):
        self.flush()
        timeline._envelopes.waitForDone(4000)

    def flush(self):
        for _ in range(2):
            self.assertTrue(QThreadPool.globalInstance().waitForDone(12000))
            self.app.processEvents()

    def show(self, dialog):
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        dialog.resize(1040, 680)
        dialog.show()
        self.app.processEvents()
        return dialog

    def toggle_from(self, button, action):
        """Exercise the real nested rug dialog including Apply changes."""
        actions = []

        def toggle():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, rug_ui.RugDialog):
                actions.append(dialog.toggle.text())
                QTest.mouseClick(dialog.toggle, Qt.LeftButton)
                QTest.mouseClick(dialog.submit, Qt.LeftButton)

        self.assertTrue(button.isVisible() and button.isEnabled())
        QTimer.singleShot(0, button, toggle)
        QTest.mouseClick(button, Qt.LeftButton)
        self.assertEqual(actions, [action])

    def test_remove_save_and_add_back_in_all_rooms(self):
        # Rendering is covered separately. Exercise the controls in every
        # calibrated room, including cropped and initially bare floors.
        self.enterContext(patch.object(rug_ui.RugDialog, 'preview'))
        for key in rug.FLOORS:
            with self.subTest(room=key):
                if key in ('room', 'cabin'):
                    base = dict(track='V1', start=0, duration=4, room=key, path=str(behavior.ART/(key+'.mp4')))
                else:
                    base = scenery.BY_KEY[key].clip()
                base['mirror'] = True
                base['rug'] = dict(rug.reset(base), design='indigo', material='wool',
                                   color='#425b77', width=.35, depth=.35, angle=14)
                saved = rug.drag(base, 'move', (.5, .9), (0., .95))
                base['rug'] = saved
                room = dict(self.project, clips=[base])
                dialog = rug_ui.RugDialog(None, room, 0, 1)
                dialog.toggle.click()
                self.assertEqual(dialog.clip['rug'], dict(saved, enabled=False))
                path = self.root/'removed.ember'
                util.savejson(path, dict(room, clips=[dialog.clip]))
                dialog.reject()
                dialog.deleteLater()
                restored = util.loadproject(path)
                dialog = rug_ui.RugDialog(None, restored, 0, 1)
                self.assertEqual(dialog.toggle.text(), 'Add rug back')
                dialog.toggle.click()
                self.assertEqual(dialog.clip['rug'], saved)
                self.assertEqual(dialog.toggle.text(), 'Remove rug')
                dialog.reject()
                dialog.deleteLater()
                self.app.processEvents()

    def test_add_back_restores_rendered_frame_and_undo(self):
        self.clip['rug'].update(design='indigo', material='linen', color='#595158',
                                width=.88, depth=1.12, angle=12, x=24, y=9)
        editor = self.show(rug_ui.RugDialog(None, self.project, 0, 1))
        self.flush()
        before = QImage(editor.canvas.frame)
        self.assertFalse(before.isNull())
        QTest.keyClick(editor.canvas, Qt.Key_Delete)
        self.flush()
        self.assertNotEqual(editor.canvas.frame, before)
        self.assertIn('Bare floor', editor.status.text())
        self.assertEqual(editor.toggle.text(), 'Add rug back')
        QTest.mouseClick(editor.toggle, Qt.LeftButton)
        self.flush()
        self.assertEqual(editor.canvas.frame, before)
        self.assertEqual(editor.clip, self.clip)
        editor.undo_button.click()
        self.assertFalse(editor.clip['rug']['enabled'])
        editor.redo_button.click()
        self.assertEqual(editor.clip, self.clip)

    def test_search_and_switch_uses_one_undo_and_the_original_footprint(self):
        self.clip['rug'].update(x=21,y=-8,width=.87,depth=1.16,angle=12)
        before = deepcopy(self.clip)
        editor = self.show(rug_ui.RugDialog(None,self.project,0,1))
        self.flush()
        choices = editor.designs
        self.assertEqual(choices.count(),len(rug.DESIGNS))
        self.assertEqual(choices.currentItem().text(),'Scene original')
        for i in range(choices.count()):
            self.assertFalse(choices.item(i).icon().isNull(),choices.item(i).text())
        editor.search.setText('Kyoto')
        matches = [choices.item(i) for i in range(choices.count()) if not choices.item(i).isHidden()]
        self.assertEqual([item.data(Qt.UserRole) for item in matches],['scene_ryokan'])
        self.assertEqual(before,editor.clip)
        self.app.processEvents()
        QTest.mouseClick(choices.viewport(),Qt.LeftButton,pos=choices.visualItemRect(matches[0]).center())
        self.assertEqual(len(editor.history),1)
        self.assertEqual(editor.clip['rug']['design'],'scene_ryokan')
        self.assertEqual(rug.corners(editor.clip),rug.corners(dict(scene=self.clip['scene'])))
        editor.search.clear()
        editor.undo()
        self.assertEqual(before,editor.clip)
        editor.redo()
        editor.fields['width'].setValue(88)
        posed = rug.corners(editor.clip)
        editor.choose(choices.currentItem())
        editor.colors['#425b77'].click()
        editor.edit(material='linen')
        self.assertEqual(posed,rug.corners(editor.clip))
        choices.setCurrentRow(0)
        self.assertEqual(editor.clip['rug'],rug.state(dict(scene=self.clip['scene'])))
        self.assertEqual(before,self.clip)

    def test_preview_drag_resize_turn_and_reset(self):
        editor = self.show(rug_ui.RugDialog(None, self.project, 0, 1))
        self.flush()
        canvas = editor.canvas
        self.assertFalse(canvas.frame.isNull(), editor.status.text())
        before = rug.state(editor.clip)
        drag(canvas, visible_point(canvas.placement()), QPoint(36, 0))
        self.assertNotEqual(rug.state(editor.clip)['x'], before['x'])
        self.assertEqual(len(editor.history), 1)
        editor.undo()
        self.assertEqual(rug.state(editor.clip), before)
        editor.redo()
        self.assertNotEqual(rug.state(editor.clip), before)
        editor.reset.click()
        self.assertEqual(rug.state(editor.clip), before)
        handles = canvas.placement().handles
        self.assertIn('rotate', handles)
        self.assertGreaterEqual(len(handles), 3)
        corner = next(k for k in handles if isinstance(k, int))
        drag(canvas, handles[corner].toPoint(), QPoint(42, 8))
        self.assertNotEqual(rug.state(editor.clip)['width'], before['width'])
        editor.undo()
        drag(canvas, handles['rotate'].toPoint(), QPoint(62, 0))
        self.assertNotEqual(rug.state(editor.clip)['angle'], before['angle'])
        editor.colors['#425b77'].click()
        editor.reset.click()
        self.assertEqual(rug.state(editor.clip), dict(before, color='#425b77'))
        editor.toggle.click()
        self.assertFalse(rug.state(editor.clip)['enabled'])
        self.assertFalse(canvas.placement().handles)
        editor.designs.setCurrentRow((editor.designs.currentRow()+1) % editor.designs.count())
        self.assertTrue(rug.state(editor.clip)['enabled'])
        self.assertNotEqual(rug.state(editor.clip)['design'], before['design'])
        editor.reject()
        self.assertEqual(self.project, self.original)

    def test_mirror_crop_visibility_and_mantel_roundtrip(self):
        base, _, fire = self.project['clips']
        base.update(mirror=True, motion='Drift', zoom=1.05)
        base['rug'].update(color='#425b77', angle=8)
        fire.update(scenery.placement(base, 'inset'))
        saved = deepcopy(base['rug'])
        scenery.fit_mantel(base, fire, 'stone')
        self.assertEqual(base['rug'], saved)
        place = rug_ui.Placement(base, QRectF(12, 44, 960, 540), self.project, 2)
        for pos in rug.corners(base):
            u, v = place.uv(place.project(pos))
            self.assertAlmostEqual(u, pos[0])
            self.assertAlmostEqual(v, pos[1])
        file = self.root/'draft.ember'
        util.savejson(file, self.project)
        restored = util.loadproject(file)
        self.assertEqual(restored['clips'][0]['rug'], saved)
        self.assertEqual(rug_ui.room_at(restored, 1), 0)
        restored['clips'].append(dict(track='V2', start=0, duration=3, path=base['path']))
        self.assertEqual(rug_ui.room_at(restored, 1), -1)
        restored['mix']['V2'] = dict(off=True)
        self.assertEqual(rug_ui.room_at(restored, 1), 0)
        restored['clips'][0]['hidden'] = True
        self.assertEqual(rug_ui.room_at(restored, 1), -1)

    def test_strip_cache_separates_placements_and_removal(self):
        base = self.clip
        removed = dict(base, rug=dict(base['rug'], enabled=False))
        moved = dict(base, rug=dict(base['rug'], angle=20))
        keys = {timeline.preview_key(c) for c in (base, removed, moved, dict(base, mirror=True))}
        self.assertEqual(len(keys), 4)
        with patch('subprocess.run', side_effect=AssertionError('external decoder')):
            shown, bare = map(timeline.preview_data, (base, removed))
        self.assertEqual(shown.width(), 160)
        self.assertNotEqual(shown, bare)

    def test_layers_undo_and_apply(self):
        self.enterContext(patch.object(layers.LayerEditor, 'load_frame'))
        ed = self.show(layers.LayerEditor(None, self.project, 1, 'edit'))
        self.assertTrue(ed.rugs.isVisible())
        ed.select(-1)
        place = rug_ui.Placement(ed.base[0], ed.canvas.stage(), self.project, 1)
        pos = visible_point(place)
        drag(ed.canvas, pos, QPoint(21, 0))
        edited = deepcopy(ed.base[0])
        self.assertNotEqual(edited['rug'], self.clip['rug'])
        self.assertEqual(len(ed.history), 1)
        ed.undo()
        self.assertEqual(ed.base[0], self.clip)
        ed.redo()
        self.assertEqual(ed.base[0], edited)
        self.toggle_from(ed.rugs, 'Remove rug')
        self.assertFalse(ed.base[0]['rug']['enabled'])
        self.toggle_from(ed.rugs, 'Add rug back')
        self.assertEqual(ed.base[0], edited)
        ed.accept()
        self.assertEqual(ed.project['clips'][0], edited)
        self.assertEqual(self.project, self.original)

    def test_classic_weather_composites_rug_once(self):
        for key in ('room', 'cabin'):
            base = dict(track='V1', room=key, start=0, duration=4, mirror=True)
            base['rug'] = dict(rug.reset(base), angle=12)
            original = deepcopy(base)
            dialog = weather.WeatherDialog(None, base, seconds=1)
            self.addCleanup(dialog.deleteLater)
            dialog.timer.stop()
            raw = QImage(480, 270, QImage.Format_ARGB32)
            raw.fill(Qt.black)
            with patch('weather.compose', return_value=raw), patch.object(rug, 'paint', wraps=rug.paint) as draw:
                dialog.render_preview()
                self.flush()
                draw.assert_called_once()
                self.assertEqual(draw.call_args.args[1]['rug'], base['rug'])
                self.assertNotEqual(dialog.preview.frame, raw)
            dialog.reject()
            self.assertEqual(base, original)

    def test_scene_studio_and_layout(self):
        studio = self.show(scene_ui.SceneDialog(None, scenery.spec_for(self.clip)))
        self.assertFalse(studio.rug_button.isHidden())
        removed = dict(self.clip['rug'], enabled=False)
        self.toggle_from(studio.rug_button, 'Remove rug')
        studio.mirror.click()
        self.assertEqual(studio.room['clips'][0]['rug'], removed)
        self.assertTrue(studio.room['clips'][0]['mirror'])
        self.toggle_from(studio.rug_button, 'Add rug back')
        self.assertEqual(studio.room['clips'][0]['rug'], self.clip['rug'])
        studio.select(scenery.BY_KEY['palazzo'])
        self.toggle_from(studio.rug_button, 'Add rug')
        self.assertTrue(studio.room['clips'][0]['rug']['enabled'])
        studio.select(scenery.BY_KEY['tarn'])
        self.assertTrue(studio.rug_button.isHidden())
        self.assertNotIn('rug', studio.clip)

    def test_main_viewer_drag_and_topmost_layer(self):
        self.enterContext(patch('scene_start.QSettings', return_value=QSettings(str(self.root/'app.ini'), QSettings.IniFormat)))
        self.enterContext(patch('timeline.preview_data',return_value=None))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        studio = embercut.Studio()
        self.addCleanup(studio.deleteLater)
        self.addCleanup(studio.close)
        self.addCleanup(setattr, studio, 'dirty', False)
        studio.autosave.blockSignals(True)
        studio.switch(self.project)
        studio.resize(1280,820)
        studio.show()
        self.app.processEvents()
        viewer = studio.monitor
        viewer.draw(QImage(self.clip['path']))
        pos = visible_point(viewer.rug_placement(0))
        self.assertEqual(viewer.hit(pos), (0, 'rug'))
        drag(viewer, pos, QPoint(30, 0))
        self.assertEqual(len(studio.back), 1)
        after = deepcopy(studio.p)
        self.assertNotEqual(after['clips'][0], self.clip)
        self.assertEqual(after['clips'][1:], self.project['clips'][1:])
        studio.undo()
        self.assertEqual(studio.p, self.original)
        studio.redo()
        self.assertEqual(studio.p, after)
        self.toggle_from(studio.rug_button, 'Remove rug')
        self.assertFalse(studio.p['clips'][0]['rug']['enabled'])
        self.app.processEvents()
        inspector = next(b for b in studio.insp.findChildren(QPushButton)
                         if b.isVisible() and b.text().startswith('Rugs'))
        self.toggle_from(inspector, 'Add rug back')
        self.assertEqual(studio.p, after)
        studio.undo()
        self.assertFalse(studio.p['clips'][0]['rug']['enabled'])
        studio.undo()
        self.assertEqual(studio.p, after)
        studio.undo()
        x, y = viewer.rug_placement(0).uv(pos)
        cover = dict(track='T1', layer='image', path=self.clip['path'], x=x, y=y, w=.1,
                     start=0, duration=2)
        studio.p['clips'].append(cover)
        self.assertEqual(viewer.hit(pos), (3, 'object'))
