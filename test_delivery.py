"""Real FFmpeg checks of joining, cache reuse, recovery and the queue UI."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QEventLoop, QTimer, QSettings
from PySide6.QtWidgets import QApplication, QWidget, QMessageBox

import delivery
import delivery_ui
import engine
import util


def project():
    p = util.baseproject('Scene')
    p.update(width=128, height=80, fps=20, markers=[.5, 2.], clips=[
        dict(track='T1', text='Opening', duration=1.5, start=0., size=18),
        dict(track='T1', text='End', duration=1.5, start=1.5, size=18)])
    return p


def frames(path):
    rgb = subprocess.check_output(['ffmpeg','-v','error','-i',path,'-pix_fmt','rgb24',
                                   '-f','rawvideo','-'], timeout=10)
    return np.frombuffer(rgb, np.uint8).astype(float).reshape((-1,80,128,3))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires FFmpeg')
class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.p = project()
        self.span = delivery.Span.make(self.p)
        self.target = self.root/'test.mp4'
        self.cache = self.root/'cache'

    def tone(self):
        sound = self.root/'test.wav'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
            'sine=frequency=419.75:duration=3:sample_rate=48000',sound], check=True, timeout=10)
        self.p['clips'].append(dict(track='A1', path=str(sound), duration=3., start=0.))

    def test_audition_and_seamless_cycle(self):
        self.tone()
        span = delivery.Span.make(self.p, overlap=.5)
        data = delivery.audition(self.p, span, self.root)
        self.assertGreater(data['picture'], .1)
        self.assertGreater(data['step'], .01)
        self.assertAlmostEqual(engine.probe(self.root/'cut.mp4')['duration'], 3., places=2)
        self.assertAlmostEqual(engine.probe(self.root/'blend.mp4')['duration'], 2.5, places=2)
        delivery.render(self.p,span,self.target,cache=self.cache)
        rgb = frames(self.target)
        self.assertEqual(len(rgb), 50)
        self.assertLess(np.abs(rgb[0]-rgb[-1]).mean(),np.abs(rgb[0]-rgb[25]).mean()/3)
        sound = subprocess.check_output(['ffmpeg','-v','error','-i',self.target,'-vn','-ac','1',
                                         '-ar','48000','-f','f32le','-'],timeout=10)
        pcm = np.frombuffer(sound,'<f4')[:120000]
        self.assertLess(abs(pcm[0]-pcm[-1]),.04)

    def test_normalization_repeat_and_fallback(self):
        self.tone()
        span = delivery.Span.make(self.p, .3, 2.8, .25)
        self.assertIn('LUFS', delivery.analyze(self.p, span))
        with patch('delivery._accelerator', return_value='NVENC'), \
                patch('delivery._picture', wraps=delivery._picture) as picture:
            result = delivery.render(self.p,span,self.target,delivery.Profile(target=-14,gpu=True),
                                     cache=False,repeat=8.1)
            self.assertIn(result['backend'], ('NVENC','CPU fallback'))
            self.assertGreaterEqual(picture.call_count,1)
        self.assertAlmostEqual(engine.probe(self.target)['duration'],8.1,places=4)
        level = delivery._loudness(self.target, -14, lambda _:None, lambda:False)[0]
        self.assertAlmostEqual(float(level.split()[0]), -14., delta=1.)

    def test_cache_is_selective_and_audio_is_continuous(self):
        self.tone()
        previous = deepcopy(self.p)
        with patch('delivery.SECTION',1):
            result = delivery.render(self.p,self.span,self.target,cache=self.cache)
            self.assertEqual((result['hits'], result['sections']), (0,3))
            self.assertEqual(previous, self.p)
            self.p['clips'][2].update(volume=.5)
            again = delivery.render(self.p,self.span,self.root/'two.mp4',cache=self.cache)
            self.assertEqual(again['hits'],3)
            self.p['clips'][1].update(text='Changed')
            again = delivery.render(self.p,self.span,self.root/'three.mp4',cache=self.cache)
            self.assertEqual(again['hits'],1)
        clips = frames(self.target)
        self.assertEqual(len(clips),60)
        sound = np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',self.target,
            '-vn','-ac','1','-ar','48000','-f','f32le','-'],timeout=10),'<f4')
        self.assertGreater(np.max(np.abs(sound[47900:48100])), .06)
        self.assertLess(abs(sound[48000]-sound[47999]),.01)
        self.assertLess(abs(sound[96000]-sound[95999]),.01)
        (self.cache/'unrelated.mp4').touch()
        delivery.prune(self.cache,0)
        self.assertEqual(list(self.cache.iterdir()), [self.cache/'unrelated.mp4'])

    def test_range_bounds_rejection_and_media_guards(self):
        for bounds in ((0,0,0), (0,3,1.5), (-1,1,.1), (0,4,0)):
            with self.assertRaises(ValueError):
                delivery.Span.make(self.p,*bounds)
        self.p['media'] = [str(self.target)]
        with self.assertRaisesRegex(ValueError,'original media'):
            delivery.render(self.p,self.span,self.target,cache=False)
        self.p['media'] = []
        self.target.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'unused MP4'):
            delivery.render(self.p,self.span,self.target,cache=False)
        self.assertEqual(self.target.read_bytes(), b'keep')

    def test_cancelled_and_racing_exports_leave_no_artifacts(self):
        with self.assertRaises(engine.Cancelled):
            delivery.render(self.p,self.span,self.target,cancelled=lambda: True,cache=False)
        def competing_writer(n):
            if n > .1:
                self.target.write_bytes(b'other')
        with self.assertRaisesRegex(RuntimeError,'destination changed'):
            delivery.render(self.p,self.span,self.target,progress=competing_writer,cache=False)
        self.assertEqual(self.target.read_bytes(), b'other')
        self.assertEqual(list(self.root.iterdir()),[self.target])

    def test_odd_frame_rate_and_partial_end(self):
        self.p.update(fps=29)
        self.p['clips'][1]['duration'] += .01
        span = delivery.Span.make(self.p, .12, overlap=.2)
        report = []
        delivery.render(self.p,span,self.target,progress=report.append,cache=False)
        self.assertEqual(len(frames(self.target)),span.stop-span.first-span.blend)
        self.assertEqual(report, sorted(report))


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util,'DATA',self.root))
        self.enterContext(patch.object(delivery_ui,'QSettings',
            lambda: QSettings(str(self.root/'prefs.ini'),QSettings.IniFormat)))
        self.enterContext(patch.object(delivery,'cache_dir',lambda: self.root/'cache'))
        self.studio = QWidget()
        self.studio.stop = lambda: None
        self.studio.note = lambda *_:None
        self.studio.p = project()
        self.studio.t = .8
        self.studio.idx = 1
        self.owner = delivery_ui.Delivery(self.studio)
        self.owner.open()
        self.queue = self.owner.queue
        self.queue.folder.setText(str(self.root))

    def tearDown(self):
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
            self.owner.close()
        self.studio.close()
        self.studio.deleteLater()

    def wait(self, check):
        until = time.monotonic()+25
        while not check() and time.monotonic()<until:
            loop = QEventLoop()
            QTimer.singleShot(20,loop.quit)
            loop.exec()
        self.assertTrue(check())

    def test_snapshot_variations_and_resume(self):
        queue = self.queue
        queue.hold()
        queue.range.source.setCurrentText('Selected clip')
        self.assertEqual(queue.range.span().first,30)
        queue.range.source.setCurrentText('Between markers')
        self.assertEqual((queue.range.span().first, queue.range.span().stop),(10,40))
        queue.options['blue'].setChecked(True)
        queue.enqueue()
        self.assertEqual(len(queue.entries),2)
        self.assertNotIn('atmosphere',self.studio.p)
        self.assertIn('atmosphere',queue.entries[1].project)
        self.studio.p['clips'][0].update(text='Later')
        self.assertEqual(queue.entries[0].project['clips'][0]['text'],'Opening')
        self.assertEqual(len(json.loads(queue.journal.read_text())),2)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
            self.assertTrue(self.owner.close())
        self.owner = delivery_ui.Delivery(self.studio)
        self.owner.open()
        queue = self.owner.queue
        self.assertTrue(queue.paused)
        self.assertEqual(len(queue.entries),2)
        queue.hold()
        self.wait(lambda: not queue.job)
        self.assertEqual([e.status for e in queue.entries],['Done','Done'],
                         [e.detail for e in queue.entries])
        self.assertFalse(queue.journal.exists())
        queue.clear_finished()
        self.assertEqual(len(queue.entries),0)

    def test_cancel_and_retry(self):
        self.queue.enqueue()
        self.queue.stop()
        self.wait(lambda:not self.queue.job)
        self.assertEqual(self.queue.entries[0].status,'Cancelled')
        self.queue.restart()
        self.wait(lambda:not self.queue.job)
        self.assertEqual(self.queue.entries[0].status,'Done',self.queue.entries[0].detail)

    def test_audition_and_apply(self):
        dialog = delivery_ui.LoopStudio(self.studio)
        dialog.range.sync()
        dialog.auto()
        dialog.show()
        dialog.analyze()
        self.wait(lambda:not dialog.job)
        self.assertTrue(dialog.ready,dialog.status.text())
        self.assertTrue(dialog.blend.isChecked())
        dialog.listen(False)
        self.assertTrue(dialog.cut.isChecked())
        dialog.cleanup()
        dialog.reject()
        dialog.deleteLater()
        def apply():
            active = self.app.activeModalWidget()
            active.range.overlap.setValue(.25)
            active.apply.click()
        QTimer.singleShot(50,apply)
        self.owner.loop()
        self.assertEqual(self.queue.range.span().blend,5)

    def test_custom_range_and_repeat(self):
        q = self.queue
        q.range.start.setValue(.45)
        q.range.end.setValue(2.65)
        q.range.overlap.setValue(.2)
        q.repeat.setValue(.10)
        self.assertEqual(q.range.source.currentText(),'Custom')
        q.enqueue()
        self.assertEqual(q.entries[0].span,delivery.Span(9,53,20,4))
        self.assertEqual(q.entries[0].repeat,6)
        self.wait(lambda:not q.job)
        self.assertEqual(q.entries[0].status,'Done',q.entries[0].detail)
        self.assertAlmostEqual(engine.probe(q.entries[0].path)['duration'],6.,places=4)

    def test_custom_profile(self):
        q = self.queue
        q.profile.setCurrentText('Web · 1080p')
        q.crf.setValue(20)
        q.gpu.setChecked(True)
        with patch('delivery_ui.QInputDialog.getText',return_value=('Night review', True)):
            q.save_profile()
        self.assertEqual(q.profiles['Night review'],delivery.Profile(1920,20,192,-14,True))
        q.remove_profile()
        self.assertNotIn('Night review',q.profiles)


if __name__ == '__main__':
    unittest.main()
