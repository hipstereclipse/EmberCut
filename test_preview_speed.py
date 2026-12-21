"""Offscreen transport tests. No audio device, native build or renderer required."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QEventLoop, QTimer, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import engine
import player
import props


def frame(value):
    image = QImage(8, 8, QImage.Format_RGB32)
    image.fill(0xff000000 + value)
    return image


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.monitor = player.Monitor()
        self.transport = player.Transport(self.monitor, silent=True)
        self.transport.update_frame.setInterval(5)
        self.busy = []
        self.drawn = []
        self.errors = []
        self.transport.busyChanged.connect(self.busy.append)
        self.transport.error.connect(self.errors.append)
        self.monitor.frameChanged.connect(self.drawn.append)
        self.scene = dict(fps=24, clips=[dict(track='T1', start=0, duration=60, text='First')])

    def tearDown(self):
        self.transport.stop()
        self.assertTrue(QThreadPool.globalInstance().waitForDone(10000))
        self.app.processEvents()
        self.monitor.deleteLater()

    def wait(self, condition):
        until = time.monotonic() + 5
        while not condition() and time.monotonic() < until:
            loop = QEventLoop()
            QTimer.singleShot(5, loop.quit)
            loop.exec()
        self.assertTrue(condition(), self.errors)

    def show(self, t):
        self.transport.seek(self.scene, t)
        self.wait(lambda: not self.transport.busy)

    def test_scrub_keeps_one_worker_and_only_latest_snapshot(self):
        started = threading.Event()
        release = threading.Event()
        calls = []
        owner = threading.get_ident()

        def render(p, t, name, *, cancelled):
            self.assertNotEqual(owner, threading.get_ident())
            calls.append((t, p['clips'][0]['text']))
            if t == 0:
                started.set()
                release.wait(3)
                self.assertTrue(cancelled())
                raise RuntimeError('obsolete')
            frame(t).save(name, 'PNG')

        with patch.object(engine, 'still', render):
            self.transport.seek(self.scene, 0)
            self.wait(started.is_set)
            try:
                for i in range(1, 35):
                    self.transport.seek(self.scene, i)
                self.scene['clips'][0]['text'] = 'Changed after request'
                self.wait(lambda: not self.transport.update_frame.isActive())
                self.assertEqual(calls, [(0, 'First')])
            finally:
                release.set()
            self.wait(lambda: not self.transport.busy)
        self.assertEqual(calls, [(0, 'First'), (34, 'First')])
        self.assertEqual(self.drawn, [frame(34)])
        self.assertEqual(self.errors, [])
        self.assertEqual(self.busy, [True, False])

    def test_reuse_and_invalidation_by_edit_undo_time_and_source(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder)/'original.png'
            image.write_bytes(b'first')
            self.scene['clips'][0].update(layer='image', path=str(image))
            self.scene['clips'].append(dict(track='A1', duration=60, volume=.1))

            def render(p, t, name, *, cancelled):
                frame(still.call_count).save(name, 'PNG')

            with patch.object(engine, 'still', side_effect=render) as still:
                self.show(2)
                self.scene['title'] = 'Renamed'
                self.scene['markers'] = [1, 2]
                self.scene['clips'][1]['volume'] = .5
                self.show(2)
                self.scene['clips'][0]['w'] = .7
                self.show(2)
                del self.scene['clips'][0]['w']
                self.show(2)
                self.show(3)
                image.write_bytes(b'replaced image')
                self.show(2)
                self.assertEqual(still.call_count, 4)
                self.assertEqual(self.drawn, [frame(i) for i in (1, 1, 2, 1, 3, 4)])
                for i in range(4, 13):
                    self.show(i)
                self.show(2)
                self.assertEqual(still.call_count, 14)
        self.assertEqual(self.errors, [])

    def test_stop_discards_already_completed_but_queued_frame(self):
        def render(p, t, name, *, cancelled):
            frame(2).save(name, 'PNG')

        with patch.object(engine, 'still', render):
            self.transport.seek(self.scene, 2)
            self.transport.read_still()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
            self.transport.stop()
            self.app.processEvents()
        self.assertEqual(self.drawn, [])
        self.assertEqual(self.busy, [True, False])

    def test_graph_skips_inactive_actions_and_cancels_before_probing(self):
        cat = props.winter_scene()['clips'][-1]
        scene = dict(clips=[cat], fps=24)
        meta = dict(width=120, height=120, image=True)
        with tempfile.TemporaryDirectory() as folder, patch.object(
                engine, '_info', return_value=(meta, dict(index=0), None)) as probe, patch.object(
                engine, '_tool', side_effect=lambda name: name):
            with self.assertRaises(engine.Cancelled):
                engine.command(scene, folder, cancelled=lambda: True)
            probe.assert_not_called()
            engine.command(scene, folder, duration=1/24, audio=False)
            self.assertEqual(probe.call_count, 1)
            self.assertEqual(probe.call_args.args[0].name, 'breathing.mov')

    def test_stop_clear_error_and_playback_first_frame(self):
        with patch.object(engine, 'still', side_effect=RuntimeError('bad media')):
            self.show(0)
            self.assertEqual(self.errors, ['bad media'])
            self.transport.seek(self.scene, 1)
            self.transport.stop()
            self.transport.seek(self.scene, 2)
            self.transport.seek(dict(clips=[]), 0)
            self.assertTrue(self.drawn[-1].isNull())
        with patch.object(player.Stream, 'start'):
            self.transport.play(self.scene, 0)
            self.assertTrue(self.transport.busy)
            stream = self.transport.stream
            stream.frames.put(frame(6))
            stream.frames.put(frame(7))
            self.transport.tick()
            self.assertEqual(self.drawn[-1], frame(6))
            self.assertFalse(self.transport.busy)
            self.transport.play(self.scene, 0)
            self.transport.stream.error = 'playback failed'
            self.transport.tick()
        self.assertEqual(self.errors, ['bad media', 'playback failed'])
        self.assertEqual(self.busy, [True, False] * 5)

    def test_proxies_only_for_used_assets_and_never_on_submission(self):
        p = props.winter_scene()
        original = deepcopy(p)
        with patch.object(player, '_prepare') as prepare, patch.object(player.Stream, 'start'):
            self.transport.seek(p, 0)
            self.transport.play(p, 0)
            self.transport.stop()
            prepare.assert_not_called()
        with patch.object(Path, 'glob', side_effect=AssertionError('scanned the whole library')):
            result = player.preview(p)
        self.assertEqual(original, p)
        matches = result.get('_prop_proxies', {})
        self.assertTrue(all(source in engine.source_paths(p) for source in matches))
        self.assertFalse(any(source.endswith('-burn.mov') for source in matches))
        if (player._LIBRARY/'proxies'/'animals'/'nestle.mov').is_file():
            source = player._LIBRARY/'animals'/'nestle.mov'
            proxy = player._LIBRARY/'proxies'/'animals'/'nestle.mov'
            if player._current(source, proxy):
                self.assertEqual(matches[str(source)], str(proxy))


if __name__ == '__main__':
    unittest.main()
