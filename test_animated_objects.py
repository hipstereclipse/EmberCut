"""The objects must work as real layers, with motion and stable catalog IDs."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import ctypes
from hashlib import blake2b
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPointF, QThreadPool, Qt
from PySide6.QtGui import QImage, QImageReader, QDropEvent
from PySide6.QtWidgets import QApplication

import atelier
import behavior
import props
import util


def sample(key, **changes):
    c = dict(prop=key, layer='prop', track='T1', start=0, duration=15, path=str(atelier.asset(key)),
             program=props.default_actions(key))
    c.update(changes)
    return c


class ObjectTests(unittest.TestCase):
    def test_steam_defaults_and_bounds(self):
        for n in range(20):
            prop = f'atelier-kitchen-{n:03d}'
            old = sample(prop)
            self.assertTrue(atelier.has_steam(old))
            self.assertEqual(atelier.steam_settings(old), (1.,0.))
            self.assertEqual(atelier.steam_settings(dict(old, **atelier.new_drink(prop))), (.35,0.))
        self.assertFalse(atelier.has_steam(sample('atelier-light-002')))
        for bad in ([], True, '3', -4, 43201, float('nan'), float('inf'), 10**500):
            self.assertEqual(atelier.steam_settings(dict(steam_strength=bad, steam_seconds=bad)), (1.,0.))

    @unittest.skipUnless(shutil.which('c++'), 'Native animation needs a C++17 compiler')
    def test_mug_plume_crosses_the_loop_seam_smoothly(self):
        import numpy as np
        mug = sample('atelier-kitchen-010', steam_strength=.35)
        def alpha(t):
            image = atelier.poster(mug, t)
            return np.frombuffer(image.constBits(), np.uint8)[3::4].astype(np.int16)
        before, seam, after = (alpha(6+frame/24) for frame in (-1, 0, 1))
        self.assertLess(np.abs(seam-before).sum(), 2*np.abs(after-seam).sum())

    @unittest.skipUnless(shutil.which('c++'), 'Native animation needs a C++17 compiler')
    def test_steam_fades_once_even_inside_a_cue(self):
        mug = sample('atelier-kitchen-010', steam_seconds=8, steam_strength=.35,
                     cues=[dict(start=6.25, duration=4., state='whistle')])
        continuous = dict(mug, steam_seconds=0)
        cold = dict(mug, steam_strength=0)
        self.assertEqual(atelier.poster(mug, 6), atelier.poster(continuous, 6))
        boosted = atelier.poster(dict(continuous, steam_strength=1.5), 6)
        self.assertNotEqual(boosted, atelier.poster(dict(continuous, steam_strength=1.), 6))
        self.assertNotEqual(boosted, atelier.poster(cold, 6))
        self.assertNotEqual(atelier.poster(mug, 7), atelier.poster(cold, 7))
        self.assertEqual(atelier.poster(mug, 7),
                         atelier.poster(dict(continuous, steam_strength=.175), 7))
        for time in (8, 9, 12, 14):
            self.assertEqual(atelier.poster(mug, time), atelier.poster(cold, time))
        self.assertNotEqual(atelier.poster(continuous, 12), atelier.poster(cold, 12))
        self.assertEqual(atelier.poster(continuous, 12), atelier.poster(continuous, 0))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('c++'), 'Needs FFmpeg and C++17')
    def test_mug_cooling_survives_save_seek_and_split(self):
        import numpy as np
        from test_firelight_engine import frames
        cup = sample('atelier-kitchen-004', name='Tea', x=.5, y=.6, w=.4, duration=4,
                     steam_strength=.35, steam_seconds=8, offset=5., speed=1.5)
        project = dict(util.baseproject(), width=320, height=180, fps=12, clips=[cup])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'tea.ember'
            util.savejson(path, project)
            saved = util.loadproject(path)
        self.assertEqual(saved, project)
        split = dict(project, clips=[dict(cup, duration=1.5),
                                     dict(cup, start=1.5, duration=2.5, offset=7.25)])
        for preview in (True, False):
            movie = frames(saved, 0, 36, preview)
            self.assertGreater(movie[2].sum(), movie[24].sum())
            np.testing.assert_array_equal(movie[24], movie[35])
            np.testing.assert_array_equal(frames(split, 0, 36, preview), movie)
            np.testing.assert_array_equal(frames(split, 1.5, 12, preview), movie[18:30])

    def test_complete_collection(self):
        catalog = props.catalog()
        items = [p for p in catalog if p['id'] in atelier.ITEMS]
        self.assertGreaterEqual(len(items), 500)
        self.assertEqual(len(catalog), len({p['id'] for p in catalog}))
        self.assertEqual(len(items), len({p['name'] for p in items}))
        fingerprints = set()
        for p in items:
            with self.subTest(key=p['id']):
                self.assertEqual(str(props.asset(p['id'])), p['path'])
                img = QImageReader(p['path'])
                self.assertTrue(img.canRead())
                self.assertTrue(QImageReader(p['thumbnail']).canRead())
                self.assertAlmostEqual(img.size().height()/img.size().width(), p['aspect'], places=4)
                fingerprints.add(blake2b(Path(p['path']).read_bytes(), digest_size=16).digest())
                self.assertGreaterEqual(len(p['animations']), 3)
                c = sample(p['id'])
                self.assertEqual(list(behavior.states(c).values())[:-1], p['animations'])
                self.assertGreater(p['w'], .01)
                self.assertTrue(all(p[k] for k in ('name','room','group','color','material')))
                self.assertTrue(all(0 <= v <= 1 for v in p.get('anchor', ())))
                self.assertEqual(behavior.program(c), c['program'])
                self.assertEqual(behavior.initial(c), c['program'][0]['state'])
        self.assertEqual(len(fingerprints), len(items))

    @unittest.skipUnless(shutil.which('c++'), 'Native animation needs a C++17 compiler')
    def test_each_animation_moves_and_choices_differ(self):
        draw = atelier.renderer()
        # Compare a handful of samples across the cycle on reduced RGBA plates.
        # Include the trigger frame to catch the camera's short flash.
        for key, item in atelier.ITEMS.items():
            c = sample(key)
            image = QImage(str(atelier.asset(key))).scaled(152, 152, Qt.KeepAspectRatio,
                        Qt.SmoothTransformation).convertToFormat(QImage.Format_RGBA8888)
            self.assertFalse(image.isNull(), key)
            results = {}
            for state in atelier.states(key):
                if state == 'still':
                    continue
                c['program'][0]['state'] = state
                signatures = []
                for clock in (0., .283, 1.37, 3.91, 4.83):
                    art = image.copy()
                    ptr = ctypes.addressof(ctypes.c_char.from_buffer(art.bits()))
                    score = atelier._score(c, clock, 1).encode('ascii')
                    self.assertTrue(draw(score, ptr, art.width(), art.height()), key)
                    signatures.append(hash(bytes(art.constBits())))
                with self.subTest(key=key, state=state):
                    self.assertGreater(len(set(signatures)), 1, 'No motion in this action')
                    self.assertNotIn(signatures, results.values(), 'Two choices have identical animation')
                results[state] = signatures


class PlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_drink_controls_in_layers_and_inspector(self):
        from controls import Inspector
        from layers import LayerEditor
        from PySide6.QtWidgets import QDoubleSpinBox
        with patch.object(LayerEditor, 'load_frame'):
            editor = LayerEditor(None, util.baseproject(), 0, 'browse')
        self.addCleanup(editor.deleteLater)
        self.addCleanup(editor.reject)
        with patch.object(editor.shelf, 'record_add'):
            editor.add_prop(editor.prop_choice.findData('atelier-kitchen-011'))
        self.assertFalse(editor.steam_box.isHidden())
        self.assertEqual(editor.steam_strength.value(), 35)
        self.assertEqual(editor.steam_strength.maximum(), 150)
        self.assertEqual(editor.steam_seconds.text(), 'Continuous')
        editor.steam_seconds.setValue(14.5)
        editor.steam_strength.setValue(22)
        self.assertEqual(atelier.steam_settings(editor.current()), (.22,14.5))
        editor.undo()
        self.assertEqual(atelier.steam_settings(editor.current()), (.35,14.5))
        editor.swap_prop(editor.prop_choice.findData('atelier-kitchen-005'))
        self.assertEqual(editor.steam_seconds.value(), 14.5)
        inspector = Inspector()
        self.addCleanup(inspector.deleteLater)
        inspector.load(dict(util.baseproject(), clips=editor.layers), 0)
        edits = []
        inspector.edit.connect(lambda *args: edits.append(args))
        fields = {f.accessibleName():f for f in inspector.scroll.widget().findChildren(QDoubleSpinBox)}
        self.assertEqual(fields['Steam duration'].value(), 14.5)
        fields['Steam duration'].setValue(4.5)
        fields['Steam in percent'].setValue(150)
        self.assertEqual(edits, [('steam_seconds',4.5), ('steam_strength',1.5)])
        editor.swap_prop(editor.prop_choice.findData('atelier-light-002'))
        self.assertTrue(editor.steam_box.isHidden())

    def test_add_filtered_object_at_pointer_and_undo(self):
        from layers import LayerEditor
        p = util.baseproject()
        with patch.object(LayerEditor, 'load_frame'):
            d = LayerEditor(None, p, 0, 'browse')
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        d.resize(1024,600)
        d.show()
        self.app.processEvents()
        d.shelf.function.setCurrentText('Clocks')
        d.shelf.sort.setCurrentText('Name Z–A')
        chosen = d.catalog[d.shelf.selected_index()]
        self.assertEqual(chosen['kind'], 'clock')
        mime = d.shelf.grid.mimeData([d.prop_list.currentItem()])
        frame = d.canvas.stage()
        pt = frame.topLeft()+QPointF(.25*frame.width(),.72*frame.height())
        event = QDropEvent(pt, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        with patch.object(d.shelf, 'record_add'):
            d.canvas.dropEvent(event)
        self.assertTrue(event.isAccepted())
        c = d.current()
        self.assertEqual(c['prop'], chosen['id'])
        self.assertAlmostEqual(c['x'], .25)
        self.assertAlmostEqual(c['y'], .72)
        self.assertTrue(d.schedule_cues.isVisible())
        self.assertTrue(d.lighting_box.isVisible())
        d.undo()
        self.assertEqual(d.layers, [])
        d.redo()
        before = deepcopy(d.current())
        row = dict(state='fast', start=2., duration=1.2)
        with patch('prop_cues.edit', return_value=[row]):
            d.set_cues()
        self.assertEqual(d.current()['cues'], [row])
        d.undo()
        self.assertEqual(d.current(), before)
        self.assertEqual(p['clips'], [])
        QThreadPool.globalInstance().waitForDone(5000)

    def test_preview_state_is_used_when_placing_and_can_be_changed(self):
        from actions import Actions
        from layers import LayerEditor
        from prop_preview import PropChooser
        with patch.object(LayerEditor, 'load_frame'):
            d = LayerEditor(None, util.baseproject(), 0, 'browse')
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        index = d.prop_choice.findData('atelier-light-002')

        def choose(view):
            view.motion.setCurrentIndex(view.motion.findData('draft'))
            self.assertEqual(view.preview.project['clips'][0]['program'][0]['state'], 'draft')
            view.accept()
            return view.result()

        with patch.object(PropChooser, 'exec', choose), patch.object(d.shelf, 'record_add'):
            d.browse_prop(index)
        self.assertEqual(d.current()['program'][0]['state'], 'draft')
        dialog = Actions(d, d.current())
        dialog.natural()
        self.assertGreater(len(dialog.program), 1)
        self.assertTrue(all(r['state'] in behavior.states(d.current()) for r in dialog.program))
        dialog.reject()
        d.change(cues=[dict(start=1., duration=3., state='snuff')])
        d.swap_prop(d.prop_choice.findData('atelier-light-018'))
        self.assertEqual(d.current()['cues'][0]['state'], 'snuff')
        d.swap_prop(d.prop_choice.findData('atelier-light-038'))
        self.assertFalse(d.current().get('cues'))
        self.assertEqual(d.current()['program'][0]['state'], 'glow')
