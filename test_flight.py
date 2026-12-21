"""Visit schedules and pixel checks in the actual native playback path."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import flight
from flight_ui import FlightDialog
import layers
from prop_preview import PropChooser
import props
from test_firelight_engine import frames
import util


def sky(key='ufo', **controls):
    return dict(track='T1', layer='prop', prop=key, name=key, path=str(props.asset(key)),
                start=0., duration=6., x=.5, y=.3, w=.16, flight=controls)


def project(*clips):
    return dict(util.baseproject(), width=320, height=180, fps=12, clips=list(clips))


class VisitTests(unittest.TestCase):
    def test_one_delayed_appearance_and_short_layer(self):
        clip = dict(sky(mode='once', delay=1.25, duration=.625), start=11.)
        self.assertEqual(flight.visits(clip), [(12.25, 12.875)])
        self.assertTrue(layers.active(clip, 12.25))
        self.assertFalse(layers.active(clip, 12.875))
        self.assertFalse(flight.visits(dict(clip, duration=.5)))
        self.assertEqual(flight.visits(dict(clip, duration=1.5)), [(12.25, 12.5)])
        self.assertEqual(flight.visits(dict(clip, flight=dict(mode='whole'))), [(11, 17)])

    def test_random_schedule_persists_with_variable_gaps(self):
        clip = dict(sky(mode='random', gap_min=4.5, gap_max=9, seed=813,
                        duration=2.71, delay=7.9), start=10, duration=43200)
        visits = flight.visits(clip)
        self.assertGreater(len(visits), 1000)
        self.assertTrue(17.9 <= visits[0][0] <= 26.9)
        self.assertLessEqual(visits[-1][1], 43210)
        for i, (a, b) in enumerate(visits):
            self.assertAlmostEqual(b-a, 2.71)
            if i:
                self.assertTrue(4.5 <= a-visits[i-1][1] <= 9.)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'times.ember'
            util.savejson(path, project(clip))
            loaded = util.loadproject(path)['clips'][0]
        self.assertEqual(visits, flight.visits(loaded))
        loaded['flight']['seed'] += 1
        self.assertNotEqual(visits, flight.visits(loaded))
        self.assertEqual(len(flight.visits(dict(clip, duration=8))), 1)

    def test_untrusted_values_never_become_expressions(self):
        clip = sky(mode='random', duration=-100, gap_max=-3, gap_min=0, seed=1e9,
                   delay=float('nan'), detail=float('inf'), motion=['bad'], travel='bad',
                   waterline=4, reflect='true', direction=';filter')
        data = flight.settings(clip)
        self.assertEqual((data['duration'], data['gap_min'], data['gap_max']), (.1, .25, .25))
        self.assertEqual((data['delay'], data['motion'], data['direction']), (0, 'hover', 'right'))
        self.assertFalse(data['reflect'])
        self.assertEqual(data['seed'], 65535)
        with tempfile.TemporaryDirectory() as d:
            expression = flight.configure(Path(d), clip, 1, 0.)
            self.assertNotIn(';', expression)
            self.assertTrue(all(np.isfinite(float(f)) for f in (Path(d)/'sky-1.scene').read_text().split()))


@unittest.skipUnless(shutil.which('ffmpeg') and (os.name == 'nt' or shutil.which('c++')), 'Requires FFmpeg and C++17')
class FlightRenderTests(unittest.TestCase):
    def test_per_object_timing_and_animation(self):
        for key in flight.MOTIONS:
            with self.subTest(prop=key):
                clip = sky(key, mode='once', duration=1., delay=.25, fade=0, travel=.34)
                p = project(clip)
                video = frames(p, 0., 18)
                self.assertFalse(video[:3].any())
                self.assertFalse(video[15:].any())
                self.assertTrue(all(f.max() > 60 for f in video[3:15]))
                self.assertFalse(np.array_equal(video[5], video[10]))
                self.assertFalse(frames(project(dict(clip, opacity=0)), .75).any())
                self.assertFalse(frames(project(dict(clip, hidden=True)), .75).any())
                # Qt composes the same geometry as the production renderer.
                image = QImage(p['width'], p['height'], QImage.Format_RGBA8888)
                image.fill(0xff000000)
                self.assertIsNotNone(flight.paint(image, clip, .75))
                rgb = np.frombuffer(image.constBits(),np.uint8).reshape(180,320,4)[:,:,:3]
                np.testing.assert_allclose(video[9], rgb, atol=1)

    def test_random_visibility_matches_direct_seeks_and_splits(self):
        clip = dict(sky(mode='random', gap_min=.31, gap_max=.66, duration=.82, motion='cruise',
                        direction='either', travel=.41, fade=.15, seed=291, reflect=True),
                    start=.25, duration=4., fade=.41, speed=1.5, offset=.51)
        p = project(clip)
        original = deepcopy(p)
        video = frames(p, 0., 51)
        self.assertEqual(p, original)
        for i, f in enumerate(video):
            self.assertEqual(bool(f.any()), flight.visible(clip, i/12))
        a, b = flight.visits(clip)[1]
        cut = (a+b)*.5-clip['start']
        left = dict(clip, duration=cut, phase_length=4.)
        right = dict(clip, start=clip['start']+cut, duration=4.-cut, phase=cut,
                     phase_length=4., offset=clip['offset']+cut*clip['speed'])
        edited = frames(project(left, right), 0., 51)
        np.testing.assert_allclose(edited, video, atol=1)
        pos = round((a+b)*6)
        np.testing.assert_allclose(frames(p, pos/12, 2, preview=True), video[pos:pos+2], atol=1)

    def test_waterline_and_direction_are_controllable(self):
        c = sky('sky-lantern', motion='drift', travel=.63, waterline=.68, reflect=True)
        water = frames(project(c), 1.5)[0]
        dry = frames(project(dict(c, flight=dict(c['flight'], reflect=False))), 1.5)[0]
        np.testing.assert_array_equal(water[:122], dry[:122])
        self.assertGreater(water[123:].sum(), dry[123:].sum())
        self.assertGreater(water[:,:160].sum(), water[:,160:].sum())
        other = frames(project(dict(c, flight=dict(c['flight'], direction='left'))), 1.5)[0]
        self.assertGreater(other[:,160:].sum(), other[:,:160].sum())


class FlightEditingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_gallery_and_layer_commit(self):
        catalog = props.catalog()
        picker = PropChooser(None, catalog)
        self.addCleanup(picker.deleteLater)
        index = next(i for i,p in enumerate(catalog) if p['id']=='ufo')
        picker.jump_to_sky(index)
        self.assertEqual(picker.list.currentRow(), index)
        for key, *_ in flight.STYLES:
            i = next(i for i,p in enumerate(catalog) if p['id']==key)
            picker.list.setCurrentRow(i)
            sample = picker.preview.project['clips'][0]
            self.assertEqual(sample['prop'], key)
            self.assertGreater(sample['duration'], 1.)
            self.assertFalse(QImage(catalog[i]['preview']).isNull())
        picker.reject()
        base = project(sky('meteor'))
        with patch.object(layers.LayerEditor, 'browse_prop'), patch.object(layers.LayerEditor, 'load_frame'):
            editor = layers.LayerEditor(None, base, 4., 'browse')
            self.addCleanup(editor.deleteLater)
            self.app.processEvents()
            self.assertEqual(editor.seconds, 4.)
            editor.add_prop(index)
            self.assertEqual(editor.current()['start'], 4.)
            self.assertFalse(editor.flight.isHidden())
            self.assertTrue(editor.cues.isHidden())

            def choose_once():
                d = self.app.activeModalWidget()
                if isinstance(d, FlightDialog):
                    d.modes['once'].click()
                    d.delay.setValue(1.)
                    d.duration.setValue(.5)
                    d.apply.click()
            QTimer.singleShot(0, choose_once)
            editor.set_flight()
            self.assertEqual(flight.visits(editor.current()), [(5., 5.5)])
            editor.undo()
            self.assertEqual(flight.visits(editor.current()), [(4., 6.)])
            editor.redo()
            editor.accept()
        self.assertEqual(len(base['clips']), 1)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'scene.ember'
            util.savejson(path, editor.project)
            self.assertEqual(flight.visits(util.loadproject(path)['clips'][-1]), [(5., 5.5)])

    def test_fade_after_cut_does_not_repeat_visit(self):
        right = dict(sky('meteor'), start=3., duration=3., phase=3., phase_length=6., offset=3.)
        editor = layers.LayerEditor(None, project(right), 4., 'edit', 0)
        self.addCleanup(editor.deleteLater)
        editor.change(fade=.4)
        self.assertFalse(flight.visits(editor.current()))
        editor.swap_prop(editor.prop_choice.findData('ufo'))
        self.assertEqual(flight.visits(editor.current()), [(3., 6.)])
        editor.reject()


if __name__ == '__main__':
    unittest.main()
