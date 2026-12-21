"""A fireplace insert keeps the room's masonry while its fuel remains editable."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QLineF
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import behavior
from burn_ui import BurnDialog, Hearth
import engine
import firelight
from layers import LayerEditor
import props
import scenery
import util


class FireboxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_fuel_smoke_and_schedule_have_no_surround(self):
        entry = next(p for p in props.catalog() if p['id'] == 'inset')
        self.assertEqual(entry['group'], 'Fireplace')
        self.assertTrue(Path(entry['preview']).is_file())
        c = dict(prop='inset', layer='prop', path=entry['path'])
        for wood in behavior.WOOD:
            with self.subTest(wood=wood):
                names = [Path(path).name for path, _ in behavior.files(dict(c, wood=wood))]
                expected = {'default': 'tavern', 'hickory': 'oak', 'cherry': 'birch',
                            'cedar': 'pine'}.get(wood, wood)
                self.assertEqual(names, [] if wood == 'empty' else [expected+'.mov'])
        c.update(burn=dict(wood='oak', smoke='draft', ignite=1, blaze=4, collapse=1, coals=2, cool=1))
        paths = [Path(path) for path, _ in behavior.files(c)]
        self.assertIn(behavior.ART / 'oak-burn.mov', paths)
        self.assertIn(behavior.LIB / 'smoke' / 'draft.mov', paths)
        self.assertTrue(all(p.is_file() and p.suffix == '.mov' for p in paths))
        self.assertEqual(behavior.fire_state(c, 'default'), 'default')

    def test_mantel_defaults_and_alternate_burn_footage(self):
        for prop, wood in behavior.MANTELS.items():
            with self.subTest(prop=prop):
                clip = dict(layer='prop', prop=prop, wood='default')
                self.assertEqual(firelight.fuels(clip), {wood})
                self.assertEqual(list(behavior.files(clip, native=True)), [(str(behavior.surround(prop)), {})])
                self.assertEqual(firelight.fuels(dict(clip, wood='empty')), set())
                shape = behavior.log_shape(wood)
                burn = dict(wood=wood, ignite=1, blaze=3, collapse=2, coals=1, cool=1)
                clip.update(burn=burn)
                self.assertEqual(firelight.fuels(clip), {wood, 'embers'})
                files = [Path(name) for name, _ in behavior.files(clip)]
                self.assertEqual(files[0], behavior.surround(prop))
                self.assertIn(behavior.ART / (shape+'-burn.mov'), files)
                self.assertIn(behavior.ART / (shape+'-light.mov'), files)
                self.assertTrue(all(path.is_file() for path in files))

    def test_unlit_loop_in_the_schedule_editor_before_first_build(self):
        with patch.object(firelight, 'poster_ready', return_value=False):
            for prop in behavior.HEARTHS:
                with self.subTest(prop=prop):
                    preview = Hearth(prop, dict(wood='empty'))
                    self.addCleanup(preview.deleteLater)
                    empty = preview.normal
                    alpha = empty.pixelColor(480, 690).alpha()
                    self.assertAlmostEqual(alpha, 0 if prop == 'inset' else 255, delta=8)
                    preview.clip['wood'] = 'default'
                    self.assertNotEqual(preview.normal, empty)

    def test_add_reset_and_preview_in_the_active_room(self):
        project = util.baseproject()
        room = scenery.BY_KEY['chalet'].clip()
        other = dict(scenery.BY_KEY['study'].clip(), start=room['duration'])
        project['clips'] = [room, other]
        with patch.object(LayerEditor, 'load_frame'):
            editor = LayerEditor(None, project, other['start'], 'edit')
            self.addCleanup(editor.reject)
            editor.add_prop(editor.prop_choice.findData('inset'), simulated=True)
            c = editor.current()
            self.assertTrue(firelight.enabled(c))
            for key, value in scenery.placement(other).items():
                self.assertEqual(c[key], value)
            self.assertFalse(editor.art(c).isNull())
            editor.change(x=.01, rotation=30, skew=.06)
            transform, rect = editor.canvas.geometry_for(c)
            near = QLineF(transform.map(rect.topLeft()), transform.map(rect.bottomLeft()))
            far = QLineF(transform.map(rect.topRight()), transform.map(rect.bottomRight()))
            self.assertAlmostEqual(near.length() / far.length(), (.44+.06)/(.44-.06))
            editor.reset_prop()
            for key, value in scenery.placement(other).items():
                self.assertEqual(c[key], value)
            dialog = BurnDialog(editor, c)
            self.addCleanup(dialog.reject)
            self.assertEqual(dialog.preview.prop, 'inset')
            self.assertFalse(dialog.preview.normal.isNull())
            with patch('player.Stream.start'):
                dialog.play.click()
                sample = dialog.player.stream.project['clips'][0]
                self.assertEqual(sample['prop'], 'inset')
                self.assertTrue(Path(sample['path']).is_file())
                self.assertTrue(sample['burn'])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
    def test_keystone_keeps_decorations_centred_and_unclipped(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'panel.png')
            panel = QImage(300, 300, QImage.Format_RGB32)
            panel.fill(0xffffffff)
            self.assertTrue(panel.save(path))
            c = dict(track='T1', layer='image', path=path, start=0., duration=1.,
                     x=.5, y=.5, w=.5, skew=.06)
            project = dict(width=600, height=450, fps=24, clips=[c])
            args = engine.command(project, folder, duration=1/24, audio=False)
            raw = subprocess.check_output([*args, '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1'],
                                          cwd=folder, timeout=12)
            pixels = np.frombuffer(raw, np.uint8).reshape(450, 600) > 127
            for x, expected in [(175, 315), (300, 300), (425, 285)]:
                self.assertAlmostEqual(int(pixels[:, x].sum()), expected, delta=2)
            self.assertTrue(pixels[:, :150].any())
            self.assertFalse(pixels[:55].any())
        self.assertEqual(engine.layer_skew(dict(c, skew='bad')), 0)
        self.assertEqual(engine.layer_skew(dict(c, skew=-100)), -.12)
        self.assertAlmostEqual(engine.layer_skew(dict(prop='inset', skew=.06)) * .44, .06)
