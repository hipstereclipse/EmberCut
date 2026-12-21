"""Render accuracy, non-destructive export and offscreen progress checks."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget
import controls
import engine


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class ExportTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.folder / 'render.mp4'
        self.photo = self.folder / 'photo.png'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=blue:s=96x64:d=0.1', '-frames:v', '1', self.photo],
                       check=True, timeout=10)
        self.p = dict(width=96, height=64, fps=24,
                      clips=[dict(track='V1', path=str(self.photo), duration=.5)])

    def frames(self, project):
        args = engine.command(project, self.folder, preview=False, audio=False)
        return subprocess.check_output([*args, '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
                                       cwd=self.folder, timeout=10)

    def test_photo_is_flattened_once_without_freezing_later_layers(self):
        self.p['clips'][0]['brightness'] = .18
        self.p['clips'].append(dict(track='T1', text='Hi', size=20, position='Center',
                                    start=.125, duration=.25))
        frames = self.frames(self.p)
        graph = (self.folder/'graph.txt').read_text()
        self.assertLess(graph.index('eq=brightness'), graph.index('loop=loop'))
        self.assertLess(graph.index('overlay='), graph.index('loop=loop'))
        size = 96*64*3
        self.assertEqual(len(frames), size*12)
        self.assertEqual(frames[:size], frames[-size:])
        self.assertNotEqual(frames[:size], frames[4*size:5*size])
        self.p['clips'][0]['effect'] = 'Grain'
        grain = self.frames(self.p)
        self.assertNotEqual(grain[:size], grain[-size:])

    def test_still_at_end_shows_last_partial_frame(self):
        self.p['clips'][0].update(start=.49, duration=.02)
        path = self.folder/'still.jpg'
        engine.still(self.p, .51, path)
        raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path, '-pix_fmt', 'rgb24',
                                       '-f', 'rawvideo', '-'], timeout=10)
        self.assertGreater(raw[2], 200)

    def test_changed_destination_survives_render(self):
        for existing in (False, True):
            if existing:
                self.output.write_bytes(b'earlier render')
            def competing_writer(n):
                if not n:
                    self.output.write_bytes(b'new work')
            with self.assertRaisesRegex(RuntimeError, 'destination changed'):
                engine.render(self.p, self.output, progress=competing_writer)
            self.assertEqual(self.output.read_bytes(), b'new work')
            self.assertFalse(list(self.folder.glob('.embercut-*')))

    def test_destination_protects_hard_links_and_offline_sources(self):
        linked = self.folder / 'alias.png'
        linked.hardlink_to(self.photo)
        with self.assertRaisesRegex(ValueError, 'original media'):
            engine._destination(self.p, linked)
        offline = self.folder / 'missing.jpg'
        self.p['media'] = [str(offline)]
        with self.assertRaisesRegex(ValueError, 'original media'):
            engine._destination(self.p, offline)

    def test_same_size_source_replacement_refreshes_metadata(self):
        source = self.folder / 'source.ppm'
        source.write_bytes(b'P6\n6 4\n255\n' + bytes(72))
        before = source.stat()
        self.assertEqual(engine.probe(source)['width'], 6)
        replacement = self.folder / 'replacement.ppm'
        replacement.write_bytes(b'P6\n4 6\n255\n' + bytes(72))
        os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
        replacement.replace(source)
        self.assertEqual(engine.probe(source)['width'], 4)

    def test_cancel_during_preparation_skips_media_probes(self):
        self.output.write_bytes(b'original')
        started = []
        with patch.object(engine, '_info') as probe, self.assertRaises(engine.Cancelled):
            engine.render(self.p, self.output, progress=started.append, cancelled=lambda: bool(started))
        probe.assert_not_called()
        self.assertEqual(self.output.read_bytes(), b'original')
        self.assertFalse(list(self.folder.glob('.embercut-*')))

    def test_repeat_moves_mp4_index_only_on_delivery(self):
        events = []
        with patch.object(engine, '_run', wraps=engine._run) as run:
            engine.render(self.p, self.output, progress=events.append, repeat_seconds=2)
        self.assertNotIn('+faststart', run.call_args_list[0].args[0])
        self.assertIn('+faststart', run.call_args_list[-1].args[0])
        self.assertIn(engine.MIX_DONE, events)
        self.assertEqual(events, sorted(events))
        movie = self.output.read_bytes()
        self.assertLess(movie.index(b'moov'), movie.index(b'mdat'))
        self.assertAlmostEqual(engine.probe(self.output)['duration'], 2)


class ProgressTests(unittest.TestCase):
    """The export dialog only collects settings. ExportQueue renders in the background."""
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.holder = QWidget()
        self.addCleanup(self.holder.deleteLater)
        self.queue = controls.ExportQueue(self.holder)
        self.holder.exports = self.queue
        self.status = controls.ExportStatus(self.queue)
        self.status.setParent(self.holder)
        p = dict(title='Film', width=1920, height=1080, fps=30, clips=[dict(duration=90)])
        self.dialog = controls.FormatDialog(self.holder, p, True)
        self.addCleanup(self.dialog.deleteLater)
        self.enterContext(patch.object(controls.QFileDialog, 'getSaveFileName',
                                       return_value=('Film.mp4', '')))
        self.start = self.enterContext(patch.object(controls.Job, 'start'))

    def queued(self):
        d = self.dialog
        d.submit()
        self.assertEqual(d.result(), controls.QDialog.Accepted)
        return self.queue.add(d.project, d.output, d.seconds)

    def test_submit_closes_without_rendering(self):
        d = self.dialog
        d.submit()
        self.assertEqual(d.result(), controls.QDialog.Accepted)
        self.start.assert_not_called()
        self.assertTrue(self.status.isHidden())
        entry = self.queue.add(d.project, d.output, d.seconds)
        self.start.assert_called_once()
        self.assertEqual(entry['status'], 'Rendering')
        self.assertEqual(entry['path'], str(Path('Film.mp4').absolute()))
        self.assertFalse(self.status.isHidden())

    def test_repeat_phases_have_independent_estimates(self):
        d = self.dialog
        d.repeat.setCurrentIndex(10)
        d.custom.setValue(80)
        self.assertIn('Trim to  00:01:20', d.summary.text())
        d.custom.setValue(600)
        self.assertIn('Output  00:10:00', d.summary.text())
        with patch('controls.monotonic', return_value=1) as clock:
            entry = self.queued()
            self.assertEqual(entry['seconds'], 600)
            p, q = self.status.progress, self.queue
            q.advance(.1)
            clock.return_value = 5
            q.advance(.2)
            self.assertIn('00:00:16', p.remaining.text())
            self.assertIn('00:00:04', p.elapsed.text())
            self.assertIn('20%', self.status.text())
            q.advance(engine.TIMELINE_DONE)
            self.assertEqual(p.remaining.text(), '')
            self.assertIn('audio', p.stage.text())
            q.advance(engine.MIX_DONE)
            self.assertIn('MP4', p.stage.text())
            q.cancel(entry)
            q.advance(.9)
            self.assertTrue(q.job.cancel)
            self.assertIn('Cancelling', p.stage.text())
            q.failed('Export cancelled.')
            self.assertEqual(entry['status'], 'Cancelled')
            self.assertFalse(p.timer.isActive())

    def test_queue_runs_in_order_and_failures_can_be_retried(self):
        q = self.queue
        first = self.queued()
        second = q.add(self.dialog.project, 'Second.mp4')
        self.assertEqual(second['status'], 'Waiting')
        self.assertIn('1 queued', self.status.text())
        q.failed('Cannot open cancelled-take.mp4')
        self.assertEqual(first['status'], 'Failed')
        self.assertEqual(second['status'], 'Rendering')
        q.done(None)
        self.assertEqual(second['status'], 'Done')
        self.assertEqual(self.status.text(), 'Video ready')
        self.status.open()
        self.assertEqual(self.status.text(), 'Exports')
        self.status.panel.hide()
        q.retry(first)
        self.assertEqual(first['status'], 'Rendering')
        self.assertEqual(self.start.call_count, 3)
        q.done(None)
        q.clear_finished()
        self.assertEqual(q.entries, [])
        self.assertTrue(self.status.isHidden())

    def test_queued_destination_cannot_be_reused(self):
        self.queue.add({}, 'Film.mp4')
        with patch.object(controls.QMessageBox, 'warning') as warning:
            self.dialog.submit()
        warning.assert_called_once()
        self.assertNotEqual(self.dialog.result(), controls.QDialog.Accepted)

    def test_quitting_asks_and_stops_the_render(self):
        q = self.queue
        self.assertTrue(q.close())
        entry = self.queued()
        later = q.add({}, 'Later.mp4')
        with patch.object(controls.QMessageBox, 'question', return_value=controls.QMessageBox.No):
            self.assertFalse(q.close())
        self.assertEqual(entry['status'], 'Rendering')
        QTimer.singleShot(0, lambda: q.failed('Export cancelled.'))
        with patch.object(controls.QMessageBox, 'question', return_value=controls.QMessageBox.Yes):
            self.assertTrue(q.close())
        self.assertEqual((entry['status'], later['status']), ('Cancelled', 'Cancelled'))
        self.assertIsNone(q.job)


if __name__ == '__main__':
    unittest.main()
