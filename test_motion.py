"""Render and editor regressions for timeline automation and variants."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import flight
import motion
import scenery
import util
from test_firelight_engine import frames
from test_flight import sky, project


def keys(a, b):
    return [dict(time=0, value=a, ease='Bézier', p1=.13, p2=.88),
            dict(time=1, value=b)]


class AutomationTest(unittest.TestCase):
    def test_camera_hit_testing_tracks_rotated_room_and_outdoor_layer(self):
        from object_pick import layer_outline, pick_layer
        from window_pick import source_point
        base = dict(track='V1', start=0, duration=1, path='/original.png',
                    framing=dict(angle=4,zoom=1.25), keyframes=dict(
                    zoom=keys(1.,1.2), focus_x=keys(.4,.8), focus_y=keys(.5,.7)))
        art = dict(track='T1', start=0, duration=1, layer='image', outside=True,
                   x=.65, y=.35, w=.068, path=str(scenery.BY_KEY['dunes'].path))
        p = project(base, art)
        for t in (.2,.8):
            corners = layer_outline(p,t,1)
            x,y = np.mean(corners,axis=0)
            self.assertEqual(pick_layer(p,t,x,y), 1)
            np.testing.assert_allclose(source_point(p,base,t,x,y),(.65,.35))

    def test_room_variations_preserve_imports_and_burn_times(self):
        import room_data
        room = room_data.default_room()
        i = next(i for i, obj in enumerate(room['objects']) if obj['kind']=='fireplace')
        room['objects'][i]['fire'] = dict(wood='oak', burn=dict(wood='oak', ignite=5,
            blaze=10, collapse=2, coals=2, cool=8))
        custom = dict(track='V2', path='/original.png', start=1., duration=1., zoom=1.5)
        shot = dict(track='V1', path='/room.png', room3d=room, start=0., duration=2.,
                    room_fires=[dict(object=i)])
        p = project(shot, custom)
        v = motion.variation(p, 'blue', fire='violet', angle=2., zoom=1.2)
        self.assertEqual(v['clips'][1], custom)
        self.assertEqual(v['clips'][0]['framing'], dict(angle=2,zoom=1.2))
        burn = v['clips'][0]['room3d']['objects'][i]['fire']['burn']
        self.assertEqual((burn['flame_color'], burn['blaze']), ('violet', 10))
        self.assertNotIn('flame_color', room['objects'][i]['fire']['burn'])

    def test_variation_roundtrip_and_bounds(self):
        p = project(scenery.BY_KEY['chalet'].clip(), sky(mode='random'))
        p['clips'][1]['keyframes'] = dict(x=keys(.2,.8))
        copy = deepcopy(p)
        for key in motion.VARIATIONS:
            v = motion.variation(p, key, 44)
            self.assertEqual(v, motion.variation(p, key, 44))
            self.assertNotEqual(v, motion.variation(p, key, 45))
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/'v.ember'
                util.savejson(path, v)
                loaded = util.loadproject(path)
                self.assertEqual(v['atmosphere'], loaded['atmosphere'])
                self.assertEqual(v['clips'][1]['keyframes'], loaded['clips'][1]['keyframes'])
        self.assertEqual(p, copy)
        for value in (';movie=', float('nan'), 2):
            p['clips'][1]['keyframes']['x'][0]['value'] = value
            with self.assertRaises(ValueError):
                motion.validate(p)

    def test_editor_curves_and_layers(self):
        import motion_ui
        app = QApplication.instance() or QApplication([])
        p = project(scenery.BY_KEY['chalet'].clip(), sky())
        before = deepcopy(p)
        for mode in motion_ui.MODES:
            dialog = motion_ui.Editor(None, p, mode, 1, 0)
            if mode == 'keys':
                dialog.place(0, .2)
                dialog.place(1, .8)
                self.assertEqual(len(dialog.points()), 2)
                dialog.jump(0)
                dialog.ease.setCurrentText('Bézier')
                self.assertEqual(dialog.points()[0]['ease'], 'Bézier')
                dialog.remove_key()
                self.assertEqual(len(dialog.points()), 1)
                dialog.clear_keys()
                self.assertNotIn('keyframes', dialog.clip)
            elif mode == 'adjustments':
                dialog.new_layer()
                dialog.set_look(3)
                dialog.move_layer(-1)
                self.assertEqual(len(dialog.layers), 2)
                dialog.delete_layer()
                dialog.delete_layer()
                self.assertNotIn('adjustments', dialog.project)
            elif mode == 'variations':
                dialog.preset.setCurrentIndex(1)
                self.assertEqual(dialog.project, motion.variation(p, 'blue', 1))
            motion.validate(dialog.project)
            dialog.reject()
            dialog.deleteLater()
            app.processEvents()
        self.assertEqual(p, before)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('c++'), 'Requires FFmpeg and C++17')
class RenderTest(unittest.TestCase):
    def test_framed_room_and_keyframed_light(self):
        from test_firelight_engine import prop
        p = scenery.fireplace_project(scenery.BY_KEY['chalet'].clip(), wood='oak')
        p.update(width=320, height=180, fps=12)
        v = motion.variation(p, 'snow', 45)
        self.assertEqual(v['clips'][-1]['decoration'], 'yule')
        self.assertEqual(motion.camera_members(v['clips']), {0:[2,3]})
        video = frames(v, 0, 8)
        np.testing.assert_allclose(video[6:8], frames(v, .5, 2), atol=1)
        candle = prop('beeswax', light=0, flicker=.2)
        candle['keyframes'] = dict(x=keys(.2,.8), y=keys(.25,.65), scale=keys(.6,1.1),
                                   rotation=keys(-15,12))
        video = frames(project(candle), 0, 13)
        self.assertGreater(video[0,:,:100].max(), 180)
        self.assertLess(video[0,:,180:].max(), 15)
        self.assertGreater(video[-1,:,200:].max(), 180)
        self.assertLess(video[-1,:,:140].max(), 15)

    def test_flight_cubic_matches_canvas_and_direct_seek(self):
        c = sky(travel=0, detail=.25)
        c['keyframes'] = dict(x=keys(.24,.76), y=keys(.25,.49), rotation=keys(-5,8),
                              opacity=keys(.4,1), scale=keys(.6,1.4))
        p = project(c)
        video = frames(p, 0, 13)
        image = QImage(320, 180, QImage.Format_RGBA8888)
        image.fill(0xff000000)
        anchor = flight.paint(image, c, .5)
        self.assertAlmostEqual(anchor[0], motion.sample(c['keyframes']['x'], .5), places=4)
        rgb = np.frombuffer(image.constBits(),np.uint8).reshape(180,320,4)[:,:,:3]
        np.testing.assert_allclose(video[6], rgb, atol=1)
        np.testing.assert_allclose(video[6:8], frames(p, .5, 2), atol=1)
        self.assertGreater(video[-1].sum(), video[0].sum())

    def test_window_weather_transition_matches_direct_seek(self):
        c = scenery.BY_KEY['chalet'].clip()
        p = project(c)
        air = motion.atmosphere(1)
        air['first'].update(weather=0)
        air['last'].update(weather=4, intensity=1., light='Original')
        p['atmosphere'] = air
        video = frames(p, 0, 13)
        np.testing.assert_allclose(video[7], frames(p, 7/12)[0], atol=1)
        air['last'].update(intensity=0)
        clear = frames(p, 1)[0]
        delta = abs(video[-1]-clear)
        self.assertGreater(delta[:,210:].sum(), 5000)
        self.assertEqual(delta[:,:80].sum(), 0)

    def test_adjustment_range_clip_grade_and_camera(self):
        c = dict(start=0, duration=2, track='V1', path=str(scenery.BY_KEY['dunes'].path),
                 color_grade=dict(warmth=47), keyframes=dict(zoom=keys(1,1.3),
                 focus_y=keys(.1,.8), brightness=keys(-.08,.08)))
        p = project(c)
        p['adjustments'] = [dict(name='Silver', start=.25, duration=.5, opacity=1.,
                                 grade=dict(saturation=-100))]
        video = frames(p, 0, 12)
        self.assertLess(abs(video[6,:,:,0]-video[6,:,:,1]).mean(), 1)
        self.assertGreater(abs(video[9,:,:,0]-video[9,:,:,1]).mean(), 5)
        for frame in (1,6,9):
            np.testing.assert_allclose(video[frame], frames(p,frame/12)[0], atol=1)

    def test_layer_transform_with_opacity(self):
        layer = dict(start=0, duration=2, track='T1', layer='image', w=.3,
                     path=str(scenery.BY_KEY['chalet'].path), color_grade={'tint':20},
                     keyframes=dict(x=keys(.2,.8), scale=keys(.6,1.3),
                                    rotation=keys(-45,45), opacity=keys(0,1)))
        p = project(layer)
        video = frames(p, 0, 13)
        self.assertFalse(video[0].any())
        self.assertGreater(video[-1,:,160:].sum(), 5000)
        self.assertFalse(video[-1,:,:80].any())
        np.testing.assert_allclose(video[6], frames(p, .5)[0], atol=1)

    def test_spatial_mix_matches_live_stems(self):
        from test_live_audio import LiveAudioTests
        LiveAudioTests.setUpClass()
        try:
            live = LiveAudioTests()
            clip = dict(path=live.source, track='A1', start=0, duration=1.,
                        spatial=dict(room='Cabin', distance=2, pan=-1))
            audio = live.render([clip])
            self.assertFalse(audio[:,1].any())
            self.assertTrue(audio[:,0].any())
            clip.update(keyframes=dict(gain=keys(.8,1.1), pan=keys(-1,1)))
            live.parity([clip], [0])
            live.parity([clip], [0], start=.25)
        finally:
            LiveAudioTests.doClassCleanups()
