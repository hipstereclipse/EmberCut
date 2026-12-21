"""Regression checks for RGB frame ownership, silent playback and warm seeks."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import shutil
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QEvent, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import player


class FramePipeTests(unittest.TestCase):
    def test_frames_survive_partial_reads_and_row_padding(self):
        # Cover many frames per pipe read as well as many reads per frame.
        for width, height, count in ((32, 32, 8), (320, 240, 3), (322, 240, 3)):
            with self.subTest(width=width):
                # Vary every row to detect padding or a shifted frame boundary.
                command = [sys.executable, '-c', (
                    'import sys\n'
                    f'for i in range({count}):\n'
                    f'    for y in range({height}):\n'
                    f'        sys.stdout.buffer.write(bytes((i+1, y, 91))*{width})')]
                project = dict(width=width, height=height, fps=25, clips=[])
                stream = player.Stream(project, 0, silent=True)
                with patch.object(player.engine, 'command', return_value=command):
                    stream.start()
                    stream.join(10)
                    stream.cancel.set()
                self.assertTrue(stream.finished)
                self.assertFalse(stream.error, stream.error)
                self.assertEqual(stream.frames.qsize(), count)
                for i in range(count):
                    frame = stream.frames.get_nowait()
                    for y in (0, 1, height//2, height-1):
                        self.assertEqual(frame.pixelColor(width-1, y).getRgb(), (i+1, y, 91, 255))

    def test_failed_process_start_closes_both_ends(self):
        pipe = os.pipe()
        with (patch.object(player.engine, 'command', return_value=['unused']),
              patch.object(player.os, 'pipe', return_value=pipe),
              patch.object(player.subprocess, 'Popen', side_effect=OSError('Launch failed'))):
            stream = player.Stream(dict(clips=[]), 0, silent=True)
            stream.run()
        self.assertEqual(stream.error, 'Launch failed')
        for fd in pipe:
            with self.assertRaises(OSError):
                os.fstat(fd)


class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.monitor = player.Monitor()
        self.player = player.Transport(self.monitor, silent=True)
        self.addCleanup(self.monitor.deleteLater)
        self.addCleanup(self.player.stop)
        self.project = dict(width=80, height=48, fps=25,
                            clips=[dict(track='A1', start=0, duration=.2, path='missing.wav')])

    @unittest.skipUnless(shutil.which('ffmpeg'), 'Requires FFmpeg')
    def test_muted_viewer_never_decodes_missing_soundtrack(self):
        self.player.play(self.project, 0)
        stream = self.player.stream
        stream.join(10)
        self.assertTrue(stream.finished)
        self.assertFalse(stream.error, stream.error)
        self.assertEqual(stream.frames.qsize(), 5)
        self.assertFalse(stream.pcm)

    def test_destroying_a_viewer_cancels_its_stream(self):
        screen = player.Monitor()
        transport = player.Transport(screen, silent=True)
        with patch.object(player.Stream, 'start'):
            transport.play(self.project, 0)
            stream = transport.stream
            screen.deleteLater()
            self.app.sendPostedEvents(screen, QEvent.DeferredDelete)
            self.assertTrue(stream.cancel.is_set())

    def test_matte_remains_opaque_after_aspect_and_alpha_changes(self):
        self.monitor.resize(101, 71)
        for w, h in ((16, 9), (9, 16), (101, 71)):
            frame = QImage(w, h, QImage.Format_RGB888)
            frame.fill(0xffcc5522)
            self.monitor.draw(frame)
            target = self.monitor.picture_rect()
            image = self.monitor.grab().toImage().scaled(self.monitor.size())
            for point in (image.rect().topLeft(), image.rect().bottomRight(), target.center()):
                expected = '#cc5522' if target.contains(point) else '#0f1014'
                self.assertEqual(image.pixelColor(point).name(), expected)
        clear = QImage(101, 71, QImage.Format_ARGB32)
        clear.fill(0)
        self.monitor.draw(clear)
        self.assertEqual(self.monitor.grab().toImage().pixelColor(50, 35).name(), '#0f1014')

    def test_revisit_skips_debounce_and_validates_grade(self):
        t = self.player
        t.update_frame.setInterval(60000)
        calls = []
        self.project['clips'].append(dict(track='V1', start=0, duration=.2))

        def still(project, seconds, name, *, cancelled):
            value = project['color_grade']['contrast']
            calls.append(value)
            image = QImage(8, 8, QImage.Format_RGB32)
            image.fill(0xff000000 + value)
            image.save(name, 'PNG')

        with patch.object(player.engine, 'still', still):
            for i, level in enumerate((10, 10, 20, 10)):
                self.project['color_grade'] = dict(contrast=level)
                self.project['clips'][1].update(volume=i/4, muted=bool(i%2), eq=dict(trim=i))
                t.seek(self.project, 0)
                self.project['color_grade']['contrast'] = 90
                if i == 0:
                    t.read_still()
                else:
                    self.assertFalse(t.update_frame.isActive())
                    self.assertIsNotNone(t.one)
                self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
                self.app.processEvents()
                self.assertFalse(t.busy)
                self.assertEqual(self.monitor.frame.pixelColor(0, 0).blue(), level)
        self.assertEqual(calls, [10, 20])


if __name__ == '__main__':
    unittest.main()
