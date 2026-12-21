"""Object picking on both the rendered frame and the editable canvas."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPointF, QThreadPool, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import engine
from layers import LayerEditor
from object_pick import layer_outline, pick_layer
import props
import util


class ObjectPickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = util.baseproject()
        self.project.update(width=640, height=360)

    def image(self, name, split=False, **settings):
        path = str(self.folder / (name + '.png'))
        art = QImage(200, 100, QImage.Format_ARGB32)
        art.fill(Qt.transparent)
        with QPainter(art) as brush:
            brush.fillRect(0, 0, 100 if split else 200, 100, QColor('#eeeeee'))
        self.assertTrue(art.save(path))
        c = dict(name=name, layer='image', track='T1', start=0, duration=10, path=path,
                 x=.5, y=.5, w=.4, opacity=1, rotation=0)
        c.update(settings)
        self.project['clips'].append(c)
        return c

    def editor(self):
        self.enterContext(patch.object(LayerEditor, 'load_frame'))
        d = LayerEditor(None, self.project, 0, 'edit')
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        d.show()
        self.app.processEvents()
        return d

    def tearDown(self):
        QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()

    def test_front_to_back_rotated_masks_and_visibility(self):
        p = self.project
        self.image('back')
        front = self.image('front', split=True, rotation=90)
        self.assertEqual(pick_layer(p, 1, .5, .4), 1)
        self.assertEqual(pick_layer(p, 1, .5, .6), 0)
        self.assertEqual(pick_layer(p, 1, .68, .4), 0)
        self.assertEqual(pick_layer(p, 1, .5, .2), 1)
        self.assertEqual(pick_layer(p, 1, .5, .8), -1)
        for options in [dict(hidden=True), dict(opacity=0), dict(start=2), dict(duration=.5)]:
            old = front.copy()
            front.update(options)
            self.assertEqual(pick_layer(p, 1, .5, .4), 0)
            self.assertFalse(layer_outline(p, 1, 1))
            front.update(old)
            front.pop('hidden', None)
        front['fade'] = 1.
        self.assertEqual(pick_layer(p, 0, .5, .4), 0)
        p['mix'] = dict(T1=dict(off=True))
        self.assertEqual(pick_layer(p, 1, .5, .4), -1)
        self.assertFalse(layer_outline(p, 1, 0))

    def test_motion_matches_ffmpeg_and_layers(self):
        c = self.image('lift', speed=2, offset=1, program=[
            dict(effect='lift', state='default', amount=100, cycles=1)])
        p = self.project
        self.assertEqual(pick_layer(p, 0, .5, .27), -1)
        self.assertEqual(pick_layer(p, 1, .5, .27), 0)
        self.assertEqual(pick_layer(p, 1, .5, .65), -1)
        corners = layer_outline(p, 1, 0)
        self.assertAlmostEqual(corners[0][1], .5 - (.5+.26)*.4*.5*640/360)
        out = str(self.folder/'frame.png')
        engine.still(p, 1, out)
        frame = QImage(out)
        for y, hit in [(.27, True), (.65, False)]:
            self.assertEqual(frame.pixelColor(320, round(360*y)).red() > 120, hit)
        d = self.editor()
        d.seek(1)
        stage = d.canvas.stage()
        pt = QPointF(stage.center().x(), stage.top()+.27*stage.height())
        self.assertEqual(d.canvas.hit(pt), (0, 'move'))
        self.assertEqual(c['offset'], 1)

    def test_winter_scene_no_video_probes_or_mutation(self):
        p = props.winter_scene()
        original = deepcopy(p)
        with patch('engine.probe', side_effect=AssertionError('unexpected probe')):
            for i, c in enumerate(p['clips'][2:], 2):
                self.assertEqual(pick_layer(p, .1, c['x'], c['y']), i)
                self.assertEqual(len(layer_outline(p, .1, i)), 4)
        self.assertEqual(pick_layer(p, 0, .55, .2), -1)
        self.assertEqual(pick_layer(p, 0, -.1, .2), -1)
        self.assertFalse(layer_outline(p, 0, -1))
        self.assertEqual(p, original)

    def test_click_during_preview_uses_visible_time(self):
        self.image('early', duration=1.)
        self.image('later', start=1.)
        d = self.editor()
        d.select(0)
        with patch('player.Stream.start'):
            d.play.click()
            d.canvas.draw(QImage(64, 36, QImage.Format_RGB32))
            d.preview_time(2.)
            QTest.mouseClick(d.canvas, Qt.LeftButton, pos=d.canvas.stage().center().toPoint())
        self.assertEqual(d.seconds, 2)
        self.assertEqual(d.selected, 1)
        self.assertIsNone(d.player.stream)

    def test_window_falls_through_only_on_clear_pixels(self):
        p = self.project
        p['clips'] = props.winter_scene()['clips'][:2]
        self.image('sticker', split=True, x=.68, y=.35, w=.2)
        d = self.editor()
        d.select(-1)
        stage = d.canvas.stage()
        with patch.object(d, 'change_weather') as weather:
            for x in (.62, .72):
                point = QPointF(stage.left()+x*stage.width(), stage.top()+.35*stage.height()).toPoint()
                QTest.mouseClick(d.canvas, Qt.LeftButton, pos=point)
                if x < .68:
                    self.assertEqual(d.selected, 0)
                    weather.assert_not_called()
            weather.assert_called_once_with(d.base[0])

    def test_active_sky_object_follows_its_native_pose(self):
        import firelight
        import flight
        c = dict(track='T1', layer='prop', prop='ufo', path=str(props.asset('ufo')),
                 start=0., duration=9., x=.45, y=.3, w=.15, rotation=0.,
                 flight=dict(mode='once', delay=1., duration=4., motion='cruise'))
        p = dict(self.project, clips=[c])
        self.assertFalse(layer_outline(p, .9, 0))
        self.assertFalse(layer_outline(p, 1., 0))
        self.assertFalse(layer_outline(p, 5., 0))
        if firelight.poster_ready():
            image = QImage(640, 360, QImage.Format_RGBA8888)
            image.fill(Qt.black)
            x, y, *_ = flight.paint(image, c, 2.)
            self.assertEqual(pick_layer(p, 2., x, y), 0)
            self.assertEqual(pick_layer(p, 2., c['x'], c['y']), -1)
