"""3D room timing from the editor through saved projects and FFmpeg output."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from contextlib import ExitStack
from copy import deepcopy
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QFileDialog, QMessageBox

import behavior
import embercut
import engine
import room_cues
import room_data
import room_fire
import room_render
import room_surfaces
import timeline
from style import Job
from test_firelight_engine import frames
import util


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe')
                     and (os.name == 'nt' or shutil.which('c++')), 'Requires FFmpeg and Draft')
class RoomTiming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.folder = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        for name in ('util.DATA', 'embercut.DATA', 'room_render.DATA'):
            self.stack.enter_context(patch(name, self.folder))

    def studio(self, project):
        self.stack.enter_context(patch('player.Transport.seek'))
        self.stack.enter_context(patch('timeline.preview_data', return_value=None))
        self.warning = self.stack.enter_context(patch.object(QMessageBox, 'warning'))
        window = embercut.Studio()

        def close():
            window.dirty = False
            window.close()
            window.deleteLater()
            QThreadPool.globalInstance().waitForDone(15000)
            self.app.processEvents()

        self.addCleanup(close)
        window.autosave.blockSignals(True)
        window.switch(project)
        return window

    @unittest.skipUnless((util.LIB / 'props/source/birch.png').is_file(), 'Requires studio fire media')
    def test_inspector_fire_edit_refreshes_thumbnail_and_undo_without_rerender(self):
        room = room_data.default_room(False)
        hearth = room_data.model('fireplace', 3.72, 5.21)
        room.update(objects=[hearth], fire_loop=True)
        scene = room_render.shots(room, [1], (320, 180), 0, 12., Job(None))
        original, = scene['clips']
        original['name'] = 'Custom shot'
        thumbnail = timeline.preview_data
        window = self.studio(deepcopy(scene))
        fire = dict(wood='birch', flame_color='blue', color_strength=1.)
        with patch('room_render.shots', side_effect=AssertionError('Unnecessary render')), \
                patch('room_fire_ui.edit', return_value=fire):
            window.insp.roomFire.emit(0, False)
        self.warning.assert_not_called()
        edited, = window.p['clips']
        self.assertEqual(edited['name'], 'Custom shot')
        self.assertEqual(edited['path'], original['path'])
        self.assertEqual(edited['room3d']['objects'][0]['fire'], fire)
        self.assertNotEqual(timeline.preview_key(edited), timeline.preview_key(original))
        self.assertNotEqual(thumbnail(edited), thumbnail(original))
        window.undo()
        self.assertEqual(window.p, scene)

    def test_overnight_trigger_edit_split_extend_save_and_seek(self):
        room = room_data.default_room(False)
        model = room_data.model('wildlife-monarch', 3, 3, action='still', pace=3, phase=1.5)
        room['objects'] = [model]
        room_surfaces.camera(room, model, 16/9)
        original = room_render.shots(room, [0], (192, 108), 0, 4000, Job(None))
        window = self.studio(deepcopy(original))
        window.timeline.roomTrigger.emit(0, 'flutter', 3601.5)
        self.warning.assert_not_called()
        triggered = deepcopy(window.p)
        self.assertEqual(next(room_cues.sections(triggered['clips'][0]))[:2], (3601.5, 3603.5))
        window.undo()
        self.assertEqual(window.p, original)
        window.redo()
        self.assertEqual(window.p, triggered)

        def shorten(dialog):
            dialog.duration.setValue(.5)
            dialog.apply.click()
            return dialog.result()

        with patch.object(room_cues.ModelCueDialog, 'exec', shorten):
            window.timeline.roomCue.emit(0, 3601.5)
        clip, = window.p['clips']
        self.assertEqual([s['start'] for s in clip['room_segments']], [0., 3601.5, 3602.])
        self.assertTrue(all(s['path'] in window.p['media'] for s in clip['room_segments']))
        self.assertEqual(clip['room_segments'][0]['path'], clip['room_segments'][2]['path'])
        # A single half-second cue should never require an overnight movie.
        for segment in clip['room_segments']:
            self.assertLessEqual(engine.probe(segment['path'])['duration'], 6.05)
        continuous = frames(window.p, 3601., 36)
        movement = np.abs(continuous - continuous[0]).mean(axis=(1, 2, 3))
        self.assertLess(movement[:12].max(), .1)
        self.assertGreater(movement[12:24].mean(), 1.)
        self.assertLess(movement[24:].max(), .1)

        window.seek(3601.75)
        window.command('split')
        left, right = window.p['clips']
        self.assertEqual(next(room_cues.sections(left))[:2], (3601.5, 3601.75))
        self.assertEqual(next(room_cues.sections(right))[:2], (3601.75, 3602.))
        self.assertEqual(right['offset'], 3601.75)
        window.edit('duration', 43200 - right['start'])
        self.warning.assert_not_called()
        self.assertEqual(window.p['clips'][1]['room_span'], 43200)
        filename = self.folder / 'overnight.ember'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(filename), '')):
            self.assertTrue(window.save())
        restored = util.loadproject(filename)
        self.assertEqual(restored, window.p)
        np.testing.assert_array_equal(frames(restored, 3601., 36), continuous)
        still = frames(restored, 0)
        for t in (3602., 3607.75, 7201.75, 43199.5):
            np.testing.assert_array_equal(frames(restored, t), still)

        # A source trim must include both the entry and return to the still.
        excerpt = dict(restored, clips=[dict(clip, offset=3601., duration=1.5)])
        np.testing.assert_array_equal(frames(excerpt, 0., 36), continuous)
        movie = self.folder / 'excerpt.mp4'
        engine.render(excerpt, str(movie))
        self.assertAlmostEqual(engine.probe(movie)['duration'], 1.5, delta=.05)

    @unittest.skipUnless((util.LIB / 'props/source/birch.png').is_file(), 'Requires studio fire media')
    def test_burn_carries_across_cameras_and_source_trim(self):
        room = room_data.default_room(False)
        burn = dict(wood='birch', flame_color='blue', ignite=1., blaze=4., collapse=1.,
                    coals=1., cool=1., end='cold')
        fireplace = room_data.model('fireplace', 3.72, 5.21, fire=dict(burn=burn))
        room.update(objects=[fireplace], fire_loop=True)
        scene = room_render.shots(room, [0, 1], (320, 180), 0, 4., Job(None))
        first, second = scene['clips']
        self.assertEqual(next(room_fire.layers(first))['offset'], 0.)
        fire, = room_fire.layers(second)
        self.assertEqual((fire['wood'], fire['flame_color'], fire['offset']), ('birch', 'blue', 4.))
        self.assertEqual([behavior.burn_stage(fire, s) for s in (4., 5., 6., 7.)], [1, 2, 3, 4])
        bed, linked = room_fire.sound(second)
        self.assertEqual((bed['offset'], linked['offset']), (4., 4.))
        # Compare against the same camera angle held for the full burn.
        held = dict(second, start=0., duration=8., room3d=dict(second['room3d'], fire_offset=0.))
        reference = dict(scene, clips=[held])
        after_cut = frames(scene, 3.75, 18)[6:]
        np.testing.assert_array_equal(after_cut, frames(reference, 4., 12))
        # Trim in place to keep project-wide wind on the same clock as well.
        trimmed = dict(second, start=5.5, duration=.5, offset=1.5)
        self.assertEqual(next(room_fire.layers(trimmed))['offset'], 5.5)
        np.testing.assert_array_equal(frames(dict(scene, clips=[trimmed]), 5.5, 12),
                                      frames(reference, 5.5, 12))
