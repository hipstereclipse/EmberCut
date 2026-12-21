"""The objects must work as real layers, with motion and stable catalog IDs."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import ctypes
from hashlib import blake2b
import os
from pathlib import Path
import shutil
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
