"""Background room edits must preserve other work and only land in the intended project."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QDialog, QWidget

import weather
from weather_tasks import WeatherTasks


class _Studio(QWidget):
    def __init__(self, source):
        super().__init__()
        self.p = dict(media=[source], clips=[dict(path=source, start=0, track='V1', duration=30,
                                                 room='room', name='Winter chamber')])
        self.history = []

    def note(self, message):
        self.message = message

    def commit(self, updated):
        self.history.append(self.p)
        self.p = updated


class WeatherTaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        original = folder/'room.mp4'
        original.write_bytes(b'original')
        self.studio = _Studio(str(original))
        self.tasks = WeatherTasks(self.studio)
        self.output = folder/'new.mp4'
        self.output.write_bytes(b'rendered')
        self.render = self.enterContext(patch.object(weather, 'compose', return_value=str(self.output)))
        self.settings = dict(weather.DEFAULTS, weather='rain')

    def finish(self):
        self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
        self.app.processEvents()

    def tearDown(self):
        self.tasks.cancel()
        self.finish()
        self.studio.deleteLater()

    def test_edit_while_rendering_and_reopen_without_extra_render(self):
        gate = threading.Event()
        def render(room, **kwargs):
            gate.wait(2)
            return str(self.output)
        self.render.side_effect = render
        self.tasks.start(0, 'cabin', self.settings)
        self.assertTrue(self.tasks.pending())
        self.assertFalse(self.tasks.isHidden())
        self.studio.p = deepcopy(self.studio.p)
        self.studio.p['clips'].insert(0, dict(track='A2', path='music.wav', start=0))
        self.studio.p['clips'][1]['brightness'] = .8
        before = deepcopy(self.studio.p)
        gate.set()
        self.finish()
        self.assertFalse(self.tasks.pending())
        self.assertEqual(self.studio.history, [before])
        result = self.studio.p['clips'][1]
        self.assertEqual(result['brightness'], .8)
        self.assertEqual(result['path'], str(self.output))
        self.assertEqual(result['window'], self.settings)
        self.assertIn(str(self.output), self.studio.p['media'])
        self.tasks.start(1, 'cabin', self.settings)
        self.assertFalse(self.tasks.pending())
        self.assertEqual(self.render.call_count, 1)

    def test_room_replaced_during_render(self):
        self.tasks.start(0, 'room', self.settings)
        self.studio.p['clips'][0]['path'] = 'sunset.mp4'
        self.finish()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.studio.history)
        self.assertFalse(self.tasks.pending())

    def test_cancel_after_worker_completion(self):
        self.tasks.start(0, 'room', self.settings)
        self.tasks.stop.click()
        self.finish()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.studio.history)

    def test_do_not_commit_under_another_dialog(self):
        editor = QDialog(self.studio)
        editor.open()
        self.tasks.start(0, 'room', self.settings)
        self.finish()
        self.assertTrue(self.tasks.pending())
        self.assertTrue(self.tasks.retry.isActive())
        self.assertFalse(self.studio.history)
        editor.reject()
        self.tasks.apply_ready()
        self.assertEqual(len(self.studio.history), 1)
        self.assertTrue(self.output.exists())

    def test_worker_failure_keeps_project(self):
        self.render.side_effect = RuntimeError('Disk full')
        self.tasks.start(0, 'room', self.settings)
        self.finish()
        self.assertIn('Disk full', self.studio.message)
        self.assertFalse(self.studio.history)
        self.assertFalse(self.tasks.pending())

    def test_superseded_result_is_discarded(self):
        latest = self.output.with_name('latest.mp4')
        latest.write_bytes(b'other')
        self.render.side_effect = lambda room, **_: str(self.output if room=='room' else latest)
        self.tasks.start(0, 'room', self.settings)
        self.tasks.start(0, 'cabin', self.settings)
        self.finish()
        self.assertFalse(self.output.exists())
        self.assertEqual(self.studio.p['clips'][0]['path'], str(latest))
        self.assertEqual(len(self.studio.history), 1)
