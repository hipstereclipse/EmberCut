"""A fireplace insert keeps the room's masonry while its fuel remains editable."""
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
from burn_ui import BurnDialog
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
                expected = 'tavern' if wood == 'default' else wood
                self.assertEqual(names, [] if wood == 'empty' else [expected+'.mov'])
        c.update(burn=dict(wood='oak', smoke='draft', ignite=1, blaze=4, collapse=1, coals=2, cool=1))
        paths = [Path(path) for path, _ in behavior.files(c)]
        self.assertIn(behavior.ART / 'oak-burn.mov', paths)
        self.assertIn(behavior.LIB / 'smoke' / 'draft.mov', paths)
        self.assertTrue(all(p.is_file() and p.suffix == '.mov' for p in paths))
        self.assertEqual(behavior.fire_state(c, 'default'), 'default')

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
