"""Photographic catalog, editor round trips and native scene motion."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QImage, QImageReader

import creator
import embercut
import engine
import scenery
import scenery_native
import scene_ui
import util


class CatalogTests(unittest.TestCase):
    def test_every_preset_has_an_original_and_poster(self):
        self.assertEqual(len(scenery.BY_KEY), len(scenery.SCENES))
        self.assertEqual(len(scenery.BY_NAME), len(scenery.SCENES))
        self.assertEqual({s.index for s in scenery.SCENES}, set(range(1, 67)))
        self.assertEqual(scenery.HEARTHS.keys(), scenery.MANTELS.keys())
        for scene in scenery.SCENES:
            with self.subTest(scene=scene.key):
                self.assertEqual(scene.fireplace, 15 <= scene.index <= 48 or 55 <= scene.index <= 66)
                photo = QImageReader(str(scene.path)).size()
                self.assertGreaterEqual(photo.width(), 1600)
                self.assertAlmostEqual(photo.width()/photo.height(), 16/9, places=2)
                self.assertTrue(QImageReader(str(scenery.ART/'posters'/(scene.key+'.jpg'))).canRead())
                clip = scene.clip()
                self.assertEqual(scenery.settings(clip), clip['animation'])
                if not scene.fireplace:
                    continue
                room = scenery.fireplace_project(clip)
                base, sound, fire = room['clips']
                self.assertEqual([c['track'] for c in room['clips']], ['V1', 'A1', 'T1'])
                self.assertTrue(all(Path(c['path']).is_file() for c in room['clips']))
                self.assertEqual(sound['duration'] % 48, 0)
                mirrored = scenery.placement(dict(clip, mirror=True))
                self.assertAlmostEqual(fire['x']+mirrored['x'], 1)
                self.assertEqual(fire['skew'], -mirrored['skew'])
                for key in scenery.DECOR:
                    scenery.set_decor(base, room['clips'], key)
                    if key:
                        self.assertEqual(len(room['clips']), 4)
                        layer = room['clips'][-1]
                        self.assertEqual(layer['decoration'], key)
                        self.assertTrue(Path(layer['path']).is_file())
                        self.assertTrue(0 < layer['x'] < 1 and 0 < layer['y'] < 1)
                scenery.set_decor(base, room['clips'], '')
                self.assertEqual(room['clips'], [base, sound, fire])

    def test_bounded_parameters(self):
        raw = dict(strength=float('nan'), atmosphere=7, weather=-1, view='/tmp/unused.png',
                   seed=0, intensity='bad', mode=9)
        a = scenery.settings(dict(scene='arches', animation=raw))
        self.assertEqual(a, dict(strength=.72, atmosphere=1, weather=0, view='original',
                                 intensity=.55, mode=0, seed=1))
        self.assertEqual(scenery.settings(dict(scene='noel', animation=raw))['mode'], 2)
        self.assertIsNone(scenery.spec_for(dict(scene=[])))
        unlit = scenery.fireplace_project(scenery.BY_KEY['inn'].clip(), 'empty')
        self.assertTrue(unlit['clips'][1]['muted'])

    def test_motion_and_weather_wrap_on_every_preset(self):
        for scene in scenery.SCENES:
            with self.subTest(scene=scene.key):
                image = QImage(scene_ui.poster(scene)).convertToFormat(QImage.Format_RGBA8888)
                preview = scenery_native.Preview(image, scene.index, 73)
                self.assertEqual(image, preview.frame(.25, 0, 0, 0))
                params = scene.strength, scene.atmosphere, 0, 5, .85
                a = preview.frame(.25, *params)
                self.assertNotEqual(a, image)
                self.assertEqual(a, preview.frame(16.25, *params))
                if scene.primary:
                    first = preview.frame(.25, scene.strength, scene.atmosphere, 0)
                    self.assertNotEqual(first, preview.frame(2.5, scene.strength, scene.atmosphere, 0))
                if scene.windows:
                    view = scenery_native.Preview(image, scene.index, 73, 'bellagio')
                    self.assertNotEqual(image, view.frame(0, 0, 0, 0))
                    self.assertNotEqual(view.frame(0, 0, 0, 0), view.frame(2.5, 0, 0, 0))

    def test_skyline_and_split_time_on_export(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'still.png'
            clip = dict(scenery.BY_KEY['tower'].clip(), speed=1.5, offset=2, mirror=True)
            clip['animation'].update(view='midtown', weather=1, intensity=.6)
            p = dict(width=480, height=270, fps=24, clips=[clip])
            engine.still(p, 4.5, path)
            before = QImage(str(path))
            self.assertFalse(before.isNull())
            clip.update(start=3.5, duration=12.5, offset=2+3.5*1.5, phase=3.5, phase_length=16)
            engine.still(p, 4.5, path)
            self.assertEqual(before, QImage(str(path)))
            engine.still(p, 5.5, path)
            self.assertNotEqual(before, QImage(str(path)))


class SceneEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.folder))
        self.enterContext(patch('player.Transport.seek'))
        self.studio = embercut.Studio()
        self.studio.switch(util.baseproject())

    def tearDown(self):
        self.studio.dirty = False
        self.studio.close()
        QThreadPool.globalInstance().waitForDone()
        self.app.processEvents()

    def choose(self, key, replace, **edits):
        scene = scenery.BY_KEY[key]
        def select(d):
            d.group.setCurrentText(scene.group)
            d.listing.setCurrentRow(scenery.SCENES.index(scene))
            self.assertEqual(d.spec, scene)
            self.assertFalse(d.listing.currentItem().isHidden())
            d.replace.setChecked(replace)
            for k, v in edits.items():
                field = getattr(d, k)
                field.setCurrentText(v)
            d.accept()
            return d.result()
        def generate(d):
            d.gallery()
            return d.result()
        with patch.object(creator.Creator, 'exec', generate), patch.object(scene_ui.SceneDialog, 'exec', select):
            self.studio.generate()

    def test_generate_append_edit_save_and_undo(self):
        w = self.studio
        self.choose('keep', True, decor='Christmas', view='Paris rooftops')
        base, sound, fire, garland = deepcopy(w.p['clips'])
        self.assertEqual(base['animation']['view'], 'montmartre')
        self.choose('keep', False, decor='Easter')
        self.assertEqual(w.p['clips'][4]['start'], sound['duration'])
        self.assertNotEqual(base['scene_id'], w.p['clips'][4]['scene_id'])
        w.select(2)  # edit first room via its fire while parked at the second
        previous = deepcopy(w.p)
        def change(d):
            d.mirror.setChecked(True)
            d.decor.setCurrentText('Halloween')
            d.weather.setCurrentText('Blizzard')
            d.view.setCurrentText('Bavarian citadel')
            d.accept()
            return d.result()
        with patch.object(scene_ui.SceneDialog, 'exec', change):
            w.command('weather')
        a, _, b, c = w.p['clips'][:4]
        self.assertEqual(w.p['clips'][4:], previous['clips'][4:])
        self.assertEqual(a['animation']['view'], 'citadel')
        self.assertEqual(a['animation']['weather'], 4)
        self.assertEqual(c['decoration'], 'halloween')
        self.assertAlmostEqual(b['x'], 1-fire['x'])
        self.assertAlmostEqual(c['x'], 1-garland['x'])
        self.assertEqual(b['firelight'], fire['firelight'])
        path = self.folder/'demo.ember'
        util.savejson(path, w.p)
        w.undo()
        self.assertEqual(w.p, previous)
        w.redo()
        self.assertEqual(w.p, util.loadproject(path))
        w.select(0)
        w.command('copy')
        self.assertFalse(scenery.room_layers(w.p['clips'][w.idx], w.p['clips']))

    def test_nature_and_cancel(self):
        self.choose('keep', True)
        self.choose('bulbs', True, pattern='Chase', weather='Snow')
        w = self.studio
        self.assertEqual(len(w.p['clips']), 1)
        clip = w.p['clips'][0]
        self.assertEqual(clip['animation']['mode'], 2)
        before = deepcopy(w.p)
        def cancel(d):
            d.primary.setValue(0)
            d.reject()
            return d.result()
        with patch.object(scene_ui.SceneDialog, 'exec', cancel):
            w.command('scene')
        self.assertEqual(w.p, before)

    def test_fireplace_positions(self):
        d = scene_ui.SceneDialog(None, scenery.BY_KEY['midtown'])
        self.addCleanup(d.reject)
        found = []
        for name in scene_ui.LAYOUTS:
            d.group.setCurrentText(name)
            self.assertTrue(d.spec.fireplace)
            self.assertFalse(d.listing.currentItem().isHidden())
            visible = [s.key for i,s in enumerate(scenery.SCENES) if not d.listing.item(i).isHidden()]
            if name == 'Angled fireplaces':
                self.assertIn('keep', visible)
                self.assertIn('penthouse', visible)
            else:
                found.extend(visible)
        self.assertCountEqual(found, scenery.HEARTHS)

    def test_sampler_can_reopen_a_short_shot(self):
        self.studio.scene_example()
        p = self.studio.p
        self.assertEqual(engine.length(p), 48)
        self.assertEqual(sum(c['track']=='V1' for c in p['clips']), 12)
        self.assertTrue(all(Path(c['path']).is_file() for c in p['clips']))
        base = p['clips'][0]
        dialog = scene_ui.SceneDialog(None, scenery.spec_for(base), clip=base, layers=p['clips'])
        self.addCleanup(dialog.reject)
        self.assertEqual(engine.length(dialog.preview.project), 4)
