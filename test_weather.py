"""Offline tests for view selection, worker cancellation and the local renderer contract."""
from copy import deepcopy
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QColor, QImage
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
        self.enterContext(patch.object(weather.util, 'DATA', self.data))
        for folder in ['window', 'props', 'views']:
            (self.root / folder).mkdir()
        renderer = self.root / 'window' / 'compose'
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
            self.assertEqual(calls[0][-1], '--still')
            self.assertFalse(Path(calls[0][5]).exists())
            dest = weather.compose('cabin', 'custom', 'rain', 70, str(path))
            self.assertEqual(calls[1][2:5], [str(path), 'rain', '70'])
            self.assertEqual(Path(dest).read_bytes(), b'movie')
            self.assertEqual(list(self.data.iterdir()), [Path(dest)])
            weather.compose('room', 'rose', 'storm', 100)
            self.assertEqual(calls[2][2], str(self.root / 'views' / 'rose.mp4'))

    def test_validation_before_process_launch(self):
        with patch('weather._run') as run:
            for kw in [dict(room='../other'), dict(room='room', intensity=101),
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
        weather._run([sys.executable, '-c', 'import sys;print("frame=192",file=sys.stderr)'],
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
