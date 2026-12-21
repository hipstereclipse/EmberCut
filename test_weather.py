"""Offline tests for view selection, worker cancellation and the local renderer contract."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QThreadPool, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import weather


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.root / 'data'
        self.enterContext(patch.object(weather.util, 'LIB', self.root))
        self.enterContext(patch.object(weather.util, 'ROOT', self.root))
        self.enterContext(patch.object(weather.util, 'DATA', self.data))
        for folder in ['window', 'props', 'views']:
            (self.root / folder).mkdir()
        renderer = self.root / 'window' / weather.RENDERER
        renderer.touch()
        renderer.chmod(0o700)
        self.frame = QImage(96, 54, QImage.Format_RGB32)
        self.frame.fill(QColor('blue'))
        for name in weather.ROOMS:
            self.frame.save(str(self.root / 'props' / (name + '.png')))
        for name in ('aurora', 'dawn', 'peaks', 'rose'):
            (self.root / 'views' / (name + '.mp4')).touch()
            self.frame.save(str(self.root / 'views' / (name + '.png')))
        self.clip = dict(path=str(self.root / 'props' / 'room.mp4'), name='Test',
                         track='V1', start=7, duration=900, effect='Grain', phase=2)
        self.dialogs = []

    def editor(self, clip=None):
        d = weather.WeatherDialog(None, self.clip if clip is None else clip)
        d.timer.stop()
        self.dialogs.append(d)
        return d

    def finish(self):
        self.assertTrue(QThreadPool.globalInstance().waitForDone(4000))
        self.app.processEvents()

    def tearDown(self):
        for d in self.dialogs:
            if not d.closed:
                d.reject()
            d.deleteLater()
        self.finish()

    def test_cli_preview_custom_and_final(self):
        path = self.root / 'my view & clouds.jpg'
        self.frame.save(str(path))
        calls = []

        def run(args, cancelled, progress):
            calls.append(args)
            if args[-1] == '--still':
                self.frame.save(args[5])
            else:
                Path(args[5]).write_bytes(b'movie')

        with patch('weather._run', run):
            self.assertEqual(weather.compose('room', still=True).size(), self.frame.size())
            self.assertEqual(calls[0][2:5], ['-', 'snow', '54'])
            self.assertEqual(calls[0][6:], ['--still'])
            self.assertFalse(Path(calls[0][5]).exists())
            dest = weather.compose('cabin', 'custom', 'rain', 70, str(path))
            self.assertEqual(calls[1][2:5], [str(path), 'rain', '70'])
            self.assertEqual(Path(dest).read_bytes(), b'movie')
            self.assertEqual(list(self.data.iterdir()), [Path(dest)])
            weather.compose('room', 'rose', 'storm', 100)
            self.assertEqual(calls[2][2], str(self.root / 'views' / 'rose.mp4'))
            weather.compose('cabin', weather='none', still=True, aurora=1)
            self.assertEqual(calls[3][6:], ['--aurora', '1', '72', '--still'])
            weather.compose('room', 'custom', 'snow', 32, str(path), aurora=3, aurora_strength=85)
            self.assertEqual(calls[4][2:5], [str(path), 'snow', '32'])
            self.assertEqual(calls[4][6:], ['--aurora', '3', '85'])
            framing = dict(view_zoom=2.4, view_x=-.127, view_y=1)
            weather.compose('cabin', 'custom', custom=str(path), aurora=2, still=True, **framing)
            self.assertEqual(calls[5][6:], ['--aurora', '2', '72', '--framing',
                                             '2.400', '-0.127', '1.000', '--still'])
            weather.compose('room', 'rose', **framing)
            self.assertEqual(calls[6][6:], calls[5][9:-1])
            weather.compose('room', view='original', **framing)
            self.assertEqual(calls[7][6:], [])
            rose = weather.scenery.AURORAS.index('Emerald & rose')
            weather.compose('cabin', weather='none', still=True, aurora=rose)
            self.assertEqual(calls[8][6:9], ['--aurora', str(rose), '72'])
            self.assertEqual(calls[8][9], '--palette')
            self.assertEqual(len(calls[8][10].split(',')), 30)
            self.assertEqual(calls[8][11:], ['--still'])
            colors = dict(front=['#ff0000', '#00ff00'], back=['#0000ff'], crown='#000000', flow=2)
            weather.compose('room', 'rose', aurora=len(weather.scenery.AURORAS)-1,
                            aurora_colors=colors, **framing)
            values = [float(v) for v in calls[9][10].split(',')]
            self.assertEqual(values[:7], [2, 1, 0, 0, 0, 1, 0])
            self.assertEqual(values[13:17], [1, 0, 0, 1])
            self.assertEqual(values[26:], [0, 0, 0, 2])
            self.assertEqual(calls[9][11], '--framing')

    def test_validation_before_process_launch(self):
        with patch('weather._run') as run:
            for kw in [dict(room='../other'), dict(room='room', intensity=101),
                       dict(room='room', aurora=len(weather.scenery.AURORAS)), dict(room='cabin', aurora=-1),
                       dict(room='room', aurora=8, aurora_colors=dict(front=[], back=['#ffffff'], crown='#ffffff')),
                       dict(room='room', aurora=8, aurora_colors=dict(front=['red'], back=['#ffffff'], crown='#ffffff')),
                       dict(room='cabin', aurora=True), dict(room='room', aurora_strength=-1),
                       dict(room='cabin', aurora_strength=101), dict(room='room', aurora_strength='70'),
                       dict(room='room', view_zoom=.99), dict(room='room', view_zoom=4.01),
                       dict(room='room', view_x=-1.2), dict(room='room', view_y=float('nan')),
                       dict(room='room', view_x='0.25'), dict(room='room', view_zoom=True),
                       dict(room='room', view='custom', custom='https://example.com/a.jpg'),
                       dict(room='cabin', weather='random')]:
                with self.assertRaises(ValueError):
                    weather.compose(**kw)
            run.assert_not_called()
        self.assertIsNone(weather.room_for({'path': '/tmp/room.mp4'}))
        self.assertEqual(weather.room_for(self.clip), 'room')
        self.assertEqual(weather.room_for(dict(self.clip, room='cabin')), 'cabin')

    def test_landscape_photos_use_the_room_compositors_still_input(self):
        keys = [key for group in weather.GALLERIES.values() for key in group]
        self.assertCountEqual(keys, weather.VIEWS)
        self.assertGreaterEqual(len(weather.PHOTOS), 12)
        for key, scene in weather.PHOTOS.items():
            with self.subTest(view=key):
                for room in weather.ROOMS:
                    args = weather._command(room, key, 'snow', 42, '', self.root / 'loop.mp4', False)
                    self.assertEqual(args[2:5], [str(scene.path), 'snow', '42'])
                    self.assertEqual(scene.path.suffix, '.png')

    def test_landscape_gallery_reopens_and_resets(self):
        d = self.editor()
        d.collection.setCurrentIndex(1)
        self.assertTrue(d.tiles['original'].isHidden())
        self.assertFalse(d.tiles['tarn'].isHidden())
        d.tiles['tarn'].click()
        self.assertFalse(d.tiles['tarn'].image.isNull())
        self.assertEqual(d.settings()['view'], 'tarn')
        d.collection.setCurrentIndex(2)
        d.tiles['village'].click()
        d.conditions['storm'].click()
        d.slider.setValue(48)
        with patch('weather.compose', return_value='/tmp/window-test.mp4'):
            d.accept()
            self.assertFalse(d.collection.isEnabled())
            self.finish()
        self.assertEqual(d.clip['window'], dict(view='village', weather='storm', intensity=48, custom=''))
        reopened = self.editor(d.clip)
        self.assertEqual(reopened.collection.currentIndex(), 2)
        self.assertTrue(reopened.tiles['village'].isChecked())
        self.assertFalse(reopened.tiles['village'].isHidden())
        reopened.reset()
        self.assertEqual(reopened.collection.currentIndex(), 0)
        self.assertFalse(reopened.tiles['custom'].isHidden())
        self.assertEqual(reopened.settings(), weather.DEFAULTS)

    def test_process_progress_and_cancel(self):
        events = []
        weather._run([sys.executable, '-c', 'import sys;sys.stderr.buffer.write(b"frame=192\\r\\n")'],
                     lambda: False, events.append)
        self.assertEqual(events, [.5])
        stop = threading.Event()
        timer = threading.Timer(.2, stop.set)
        timer.start()
        with self.assertRaises(weather.Cancelled):
            weather._run([sys.executable, '-c', 'import time; time.sleep(15)'],
                         stop.is_set, events.append)
        timer.join()

    def test_no_partial_file_after_cancel(self):
        stop = threading.Event()

        def run(args, cancelled, progress):
            Path(args[5]).write_bytes(b'partial')
            stop.set()

        with patch('weather._run', run), self.assertRaises(weather.Cancelled):
            weather.compose('room', cancelled=stop.is_set)
        self.assertEqual(list(self.data.iterdir()), [])

    def test_accept_and_reopen(self):
        initial = deepcopy(self.clip)
        d = self.editor()
        d.rooms['cabin'].click()
        d.tiles['aurora'].click()
        d.conditions['fog'].click()
        d.slider.setValue(83)
        self.assertEqual(d.intensity.value(), 83)
        d.detail.click()
        self.assertTrue(d.preview.detail)
        with patch('weather.compose', return_value='/tmp/window-test.mp4'):
            d.accept()
            self.finish()
        self.assertEqual(self.clip, initial)
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(d.clip['room'], 'cabin')
        self.assertEqual(d.clip['window'], dict(view='aurora', weather='fog', intensity=83, custom=''))
        for key in ('duration', 'effect', 'phase', 'start'):
            self.assertEqual(d.clip[key], initial[key])
        d2 = self.editor(d.clip)
        self.assertTrue(d2.rooms['cabin'].isChecked())
        self.assertTrue(d2.tiles['aurora'].isChecked())
        self.assertTrue(d2.conditions['fog'].isChecked())
        self.assertEqual(d2.slider.value(), 83)
        d2.reset()
        self.assertEqual(d2.settings(), weather.DEFAULTS)
        d2.reject()

    def test_aurora_preview_apply_reopen_and_reset(self):
        d = self.editor()
        self.assertFalse(d.aurora_slider.isEnabled())
        self.assertFalse(d.aurora_strength.isEnabled())
        d.aurora.setCurrentText('Violet')
        d.conditions['none'].click()
        d.tiles['peaks'].click()
        self.assertFalse(d.slider.isEnabled())
        self.assertTrue(d.aurora_slider.isEnabled())
        d.aurora_slider.setValue(46)
        self.assertEqual(d.aurora_strength.value(), 46)
        d.timer.stop()
        with patch('weather.compose', return_value=self.frame) as preview:
            d.render_preview()
            self.finish()
            self.assertTrue(preview.call_args.kwargs['still'])
            self.assertEqual(preview.call_args.kwargs['aurora'], 2)
            self.assertEqual(preview.call_args.kwargs['aurora_strength'], 46)
        d.conditions['rain'].click()
        d.slider.setValue(22)
        with patch('weather.compose', return_value='/tmp/aurora-test.mp4') as render:
            d.accept()
            self.finish()
            self.assertEqual(render.call_args.kwargs['aurora_strength'], 46)
        self.assertEqual(d.clip['window'], dict(view='peaks', weather='rain', intensity=22,
                                                custom='', aurora=2, aurora_strength=46))
        again = self.editor(d.clip)
        self.assertEqual(again.aurora.currentText(), 'Violet')
        self.assertEqual(again.aurora_slider.value(), 46)
        again.aurora.setCurrentIndex(0)
        self.assertNotIn('aurora', again.settings())
        self.assertNotIn('aurora_strength', again.settings())
        self.assertTrue(again.slider.isEnabled())
        again.aurora.setCurrentText('Ice blue')
        again.reset()
        self.assertEqual(again.settings(), weather.DEFAULTS)
        self.assertEqual(again.aurora_slider.value(), 72)
        self.assertFalse(again.aurora_strength.isEnabled())

    def test_reframe_preview_apply_reopen_and_reset(self):
        d = self.editor()
        d.show()
        self.assertFalse(d.framing.isEnabled())
        d.tiles['rose'].click()
        self.assertTrue(d.framing.isEnabled())
        width, height = d.preview.aperture_size()
        d.detail.click()
        self.assertGreater(d.preview.aperture_size()[0], width)
        self.assertGreater(d.preview.aperture_size()[1], height)
        d.framing.slider.setValue(200)
        p = d.preview.rect().center()
        QTest.mousePress(d.preview, Qt.LeftButton, pos=p)
        QTest.mouseMove(d.preview, p + QPoint(28, -18))
        QTest.mouseRelease(d.preview, Qt.LeftButton, pos=p + QPoint(28, -18))
        self.assertGreater(d.settings()['view_x'], 0)
        self.assertLess(d.settings()['view_y'], 0)
        d.timer.stop()
        with patch('weather.compose', return_value=self.frame) as preview:
            d.render_preview()
            d.framing.x.setValue(23.4)
            d.framing.y.setValue(-17.6)
            self.finish()
            self.finish()
            self.assertEqual(preview.call_count, 2)
            self.assertEqual(preview.call_args.kwargs['view_x'], .234)
            self.assertEqual(preview.call_args.kwargs['view_y'], -.176)
        with patch('weather.compose', return_value='/tmp/framed.mp4') as render:
            d.accept()
            self.assertFalse(d.framing.isEnabled())
            self.finish()
            self.assertEqual(render.call_args.kwargs['view_zoom'], 2)
        again = self.editor(d.clip)
        self.assertEqual(again.settings(), dict(view='rose', weather='snow', intensity=54,
                                                custom='', view_zoom=2, view_x=.234, view_y=-.176))
        again.tiles['original'].click()
        self.assertEqual(again.settings(), weather.DEFAULTS)
        again.tiles['rose'].click()
        again.framing.reset.click()
        self.assertEqual(again.settings(), dict(weather.DEFAULTS, view='rose'))
        again.framing.zoom.setValue(180)
        again.reset()
        self.assertEqual(again.framing.settings(), {})

    def test_custom_file_cancel_and_clear(self):
        d = self.editor()
        with patch('weather.QFileDialog.getOpenFileName', return_value=('', '')):
            d.tiles['custom'].click()
        self.assertTrue(d.tiles['original'].isChecked())
        file = str(self.root / 'views' / 'dawn.png')
        with patch('weather.QFileDialog.getOpenFileName', return_value=(file, '')):
            d.tiles['custom'].click()
        self.assertEqual(d.settings()['custom'], file)
        d.conditions['none'].click()
        self.assertFalse(d.slider.isEnabled())
        d.reject()
        self.assertEqual(d.clip, self.clip)

    def test_stale_preview_and_error_recovery(self):
        d = self.editor()
        old = d.preview.frame.cacheKey()
        with patch('weather.compose', return_value=self.frame):
            d.render_preview()
            d.set_weather('rain')
            d.timer.stop()
            self.finish()
        self.assertEqual(d.preview.frame.cacheKey(), old)
        with patch('weather.compose', side_effect=RuntimeError('Missing view')):
            d.render_preview()
            self.finish()
            self.assertFalse(d.apply.isEnabled())
            self.assertIn('Missing view', d.status.toolTip())
        d.reset()
        self.assertTrue(d.apply.isEnabled())
        d.reject()

    def test_cancel_while_render_finishes(self):
        path = self.root / 'only-this-output.mp4'
        path.write_bytes(b'movie')
        d = self.editor()
        with patch('weather.compose', return_value=str(path)):
            d.accept()
            d.reject()
            self.finish()
        self.assertEqual(d.result(), QDialog.Rejected)
        self.assertEqual(d.clip, self.clip)
        self.assertFalse(path.exists())


if __name__ == '__main__':
    unittest.main()
