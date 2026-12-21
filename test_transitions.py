"""Real FFmpeg and editor checks for transitions attached to video modules."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

import engine
import transitions
import util


def shot(start, track='V1', duration=1., **values):
    return dict(start=start, duration=duration, track=track, name='Shot', **values)


class CutTests(unittest.TestCase):
    def test_lane_and_duration_are_resolved_from_the_live_edit(self):
        p = util.baseproject()
        p['clips'] = [shot(1), shot(0, 'V2'), shot(0), shot(1, 'V2'), shot(2, duration=.25)]
        new = transitions.apply(p, 2, dict(kind='push', duration=1.5), all_on_lane=True)
        self.assertFalse(any(c.get('transition') for c in p['clips']))
        edits = transitions.joins(new)
        self.assertEqual(edits[2].right, 0)
        self.assertEqual(edits[2].settings['duration'], 1)
        self.assertEqual(edits[0].settings['duration'], .25)
        self.assertIsNone(edits[1].settings)
        self.assertEqual(transitions.apply(new, 0, None, all_on_lane=True), p)
        for t in (.8, 1.2):
            new['clips'][0]['start'] = t
            self.assertFalse(transitions.Plan(new).edits)
        new['clips'][0]['start'] = 1.
        new['clips'][2]['hidden'] = True
        self.assertNotIn(2, transitions.Plan(new).edits)

    def test_corrupt_project_values_cannot_add_filters(self):
        for bad in (None, 'bad', {'kind': []}, {'kind': 'dip,scale=2:2'},
                    {'kind': 'burn', 'duration': 'nan'}):
            p = dict(clips=[shot(0, transition=bad), shot(1)])
            self.assertFalse(transitions.Plan(p).edits)


@unittest.skipUnless(shutil.which('ffmpeg') and (os.name == 'nt' or shutil.which('c++')), 'Needs local renderer')
class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        for color, tone in [('red', 400), ('blue', 800)]:
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            f'color=c={color}:s=96x64:r=24:d=2', '-f', 'lavfi', '-i',
                            f'sine=frequency={tone}:sample_rate=48000:duration=2',
                            '-c:v', 'ffv1', '-c:a', 'pcm_s16le', str(cls.folder/(color+'.mkv'))],
                           check=True, timeout=15)
        cls.project = dict(width=96, height=64, fps=24, clips=[
            shot(0, path=str(cls.folder/'red.mkv')), shot(1, path=str(cls.folder/'blue.mkv'))])

    def render(self, p, start=0, duration=None, audio=False):
        with tempfile.TemporaryDirectory(dir=self.folder) as d:
            args = engine.command(p, d, start=start, duration=duration, audio=audio)
            if audio:
                args = [*args[:-2], '-f', 'null', '-', *args[-2:], '-f', 'f32le', '-ac', '1']
            else:
                args += ['-f', 'rawvideo', '-pix_fmt', 'rgb24']
            raw = subprocess.check_output([*args, 'pipe:1'], cwd=d, timeout=15)
        if audio:
            return np.frombuffer(raw, '<f4')
        return np.frombuffer(raw, np.uint8).reshape(-1, 64, 96, 3)

    def test_color_mix_seeks_and_a_real_export(self):
        p = transitions.apply(self.project, 0, dict(kind='dissolve', duration=.5))
        p['clips'][0]['fade'] = .45
        original = deepcopy(p)
        frames = self.render(p)
        self.assertEqual(len(frames), 48)
        self.assertGreater(frames[17, 20, 30, 0], 240)
        self.assertGreater(frames[30, 20, 30, 2], 240)
        self.assertTrue(np.all(frames[24, 20, 30, [0, 2]] > 175))
        for i in (19, 24, 28):
            np.testing.assert_array_equal(self.render(p, i/24, 1/24)[0], frames[i])
        movie = self.folder / 'mix.mp4'
        engine.render(p, movie)
        self.assertAlmostEqual(engine.probe(movie)['duration'], 2, places=4)
        self.assertEqual(p, original)

    def test_matching_layer_joins_picture_and_unrelated_titles_stay_above(self):
        p = deepcopy(self.project)
        p['clips'][0]['scene_id'] = 'one'
        p['clips'].append(shot(0, 'T1', layer='image', decoration='test', scene_id='one',
                               path=p['clips'][1]['path'], x=.5, y=.5, w=.5))
        p['clips'].append(shot(0, 'T1', duration=2., layer='image',
                               path=p['clips'][0]['path'], x=.5, y=.5, w=.12))
        result = self.render(transitions.apply(p, 0, dict(kind='dissolve')), 1., 1/24)[0]
        self.assertGreater(result[32, 48, 0], 235)
        self.assertGreater(result[32, 35, 2], 235)
        self.assertGreater(result[32, 5, 0], 170)

    def test_audio_overlap_and_disable(self):
        p = deepcopy(self.project)
        p['clips'][1]['offset'] = .5
        for active in (True, False):
            q = transitions.apply(p, 0, dict(kind='wipe', duration=1., audio=active))
            sound = self.render(q, audio=True)
            self.assertEqual(len(sound), 96000)
            spectrum = np.abs(np.fft.rfft(sound[43200:48000]))
            self.assertGreater(spectrum[40], 130)
            if active:
                self.assertGreater(spectrum[80], 130)
            else:
                self.assertLess(spectrum[80], 3)
            np.testing.assert_allclose(self.render(q, .75, .5, True)[2000:-2000],
                                       sound[38000:58000], atol=1e-4)

    def test_seek_at_a_five_hour_join_on_v2(self):
        p = deepcopy(self.project)
        for c in p['clips']:
            c['track'] = 'V2'
        p['clips'][0]['duration'] = p['clips'][1]['start'] = 18000.
        p = transitions.apply(p, 0, dict(kind='push', direction='right'))
        frame = self.render(p, 18000., 1/24)[0]
        self.assertGreater(frame[12, 10, 2], 235)
        self.assertGreater(frame[12, -10, 0], 235)


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import embercut
        cls.app = embercut.app_init()

    def setUp(self):
        import embercut
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('timeline.preview_data', return_value=None))
        self.enterContext(patch('controls.has_audio', return_value=False))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', folder))
        self.w = embercut.Studio()
        self.p = util.baseproject()
        self.p['clips'] = [shot(i, path=str(folder/f'{i}.mp4')) for i in range(3)]
        self.w.switch(self.p)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        QThreadPool.globalInstance().waitForDone()
        self.app.processEvents()

    def test_menu_extension_cancel_apply_and_undo(self):
        from extend_ui import ExtendDialog
        w = self.w
        menu = QMenu()
        w.timeline.video_menu(menu, 0)
        action = menu.actions()[0]
        self.assertIn('hours', action.text())
        with patch.object(ExtendDialog, 'exec', return_value=0):
            action.trigger()
        self.assertFalse(w.back)

        def choose(d):
            self.assertFalse(d.presets[12].isEnabled())
            d.hours.setValue(12)
            self.assertFalse(d.apply.isEnabled())
            d.hours.setValue(1.5)
            d.apply.click()
            return d.result()

        with patch.object(ExtendDialog, 'exec', choose):
            action.trigger()
        self.assertEqual(w.p['clips'][0]['duration'], 5400.)
        self.assertEqual(w.p['clips'][1]['start'], 5400.)
        self.assertEqual(len(w.back), 1)
        w.undo()
        self.assertEqual(w.p, self.p)

    def test_double_click_previous_reopen_and_split(self):
        from transition_ui import TransitionDialog
        w = self.w

        def apply(d):
            d.buttons['whip'].click()
            d.frames.setValue(9)
            d.direction.setCurrentText('Up')
            d.all_on_lane.setChecked(True)
            d.apply.click()
            return d.result()

        with patch.object(TransitionDialog, 'exec', apply):
            point = w.timeline.rect_for(self.p['clips'][1]).topLeft()
            QTest.mouseDClick(w.timeline, Qt.LeftButton, Qt.NoModifier, point)
        data = dict(kind='whip', duration=.375, curve='smooth', direction='up', audio=True)
        self.assertEqual(w.p['clips'][0]['transition'], data)
        self.assertEqual(w.p['clips'][1]['transition'], data)
        path = util.DATA / 'test.ember'
        util.savejson(path, w.p)
        self.assertEqual(util.loadproject(path), w.p)
        w.timeline.select_clip(1)
        def remove(d):
            self.assertEqual(d.settings(), data)
            d.remove.click()
            return d.result()
        with patch.object(TransitionDialog, 'exec', remove):
            w.command('previous_transition')
        self.assertNotIn('transition', w.p['clips'][0])
        self.assertIn('transition', w.p['clips'][1])
        w.t = 1.5
        w.command('split')
        self.assertNotIn('transition', w.p['clips'][1])
        self.assertEqual(w.p['clips'][2]['transition'], data)
        w.undo()
        w.undo()
        w.undo()
        self.assertEqual(w.p, self.p)
