"""Offline color proofs, saved settings, FFmpeg parity and editor integration."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QSettings, QPoint, QThreadPool, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
import color_grade as grade
import embercut
import engine
import grade_ui
import player
import timeline
import util


def pixels(image):
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(),image.width(),4)


def fixture():
    im = QImage(256, 48, QImage.Format_RGBA8888)
    im.fill(QColor('#cb8048'))
    pixels_data = np.frombuffer(im.bits(), np.uint8).reshape(48, 256, 4)
    pixels_data[:, :, 0] = np.arange(256, dtype=np.uint8)
    pixels_data[:, :, 1] = np.arange(256, dtype=np.uint8)[::-1]
    return im


class GradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.folder))
        self.settings = QSettings(str(self.folder/'prefs.ini'), QSettings.IniFormat)
        self.enterContext(patch.object(grade_ui, 'QSettings', return_value=self.settings))
        self.image = fixture()
        self.path = str(self.folder/'source.png')
        self.assertTrue(self.image.save(self.path))
        self.p = dict(util.baseproject(), width=256, height=48, clips=[
            dict(track='V1', name='Bars', path=self.path, start=0, duration=.5)])

    def test_grade_neutral_and_validation(self):
        initial = self.image.copy()
        for zero in (None, {}, grade.DEFAULT, dict(exposure=100, strength=0)):
            self.assertEqual(grade.filters(zero), '')
            self.assertIs(grade.apply(self.image, zero), self.image)
        for values in (True, 'x', dict(strength=-1), dict(tint=102), dict(fade=float('nan')), dict(warmth='50')):
            with self.assertRaises(ValueError):
                util.validate_project(dict(self.p, color_grade=values))
        after = grade.apply(self.image, grade.LOOKS['Silver'])
        self.assertTrue((pixels(after)[:,:,0]==pixels(after)[:,:,2]).all())
        self.assertEqual(self.image, initial)

    def test_render_matches_proof_at_extremes_and_across_looks(self):
        cases = [*list(grade.LOOKS.values())[1:],
                 dict(exposure=200, contrast=-100, shadows=100, highlights=-100,
                      warmth=-100, tint=-100, saturation=100),
                 dict(exposure=-200, fade=100, warmth=100, tint=100, contrast=100, saturation=63)]
        for data in cases:
            with self.subTest(grade=data):
                cmd = ['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgba','-s','256x48',
                       '-i','-','-vf',grade.filters(data),'-f','rawvideo','-pix_fmt','rgba','-']
                raw = subprocess.check_output(cmd, input=self.image.constBits(), timeout=10)
                rgb = np.frombuffer(raw, np.uint8).reshape(48,256,4)[:,:,:3]
                proof = grade.apply(self.image, data)
                delta = np.abs(pixels(proof)[:,:,:3].astype(np.int16)-rgb)
                self.assertLessEqual(delta.max(), 4)

    def test_neutral_axis_is_monotonic_even_at_extremes(self):
        axis = np.linspace(0., 1., 1024)
        for value in (-100, 100):
            lut, _ = grade._transform(grade.settings(dict(contrast=value, fade=100,
                warmth=value, tint=-value, highlights=-100, shadows=100)), axis)
            self.assertGreaterEqual(np.diff(lut, axis=0).min(), 0.)

    def test_lut_order_and_ffmpeg_readback(self):
        values = grade.LOOKS['Ember']
        lut = self.folder/'look.cube'
        lut.write_bytes(grade.cube(values))
        self.assertEqual(len(lut.read_bytes().splitlines()), 33**3+2)
        raw = subprocess.check_output(['ffmpeg','-v','error','-i',self.path,'-vf','lut3d=look.cube',
            '-pix_fmt','rgba','-f','rawvideo','-'], cwd=self.folder, timeout=10)
        proof = grade.apply(self.image, values)
        actual = np.frombuffer(raw, np.uint8).reshape(48,256,4)[:,:,:3]
        self.assertTrue(np.allclose(actual, pixels(proof)[:,:,:3], atol=2))

    def test_static_grade_precedes_repeat_only_for_a_single_picture(self):
        self.p['color_grade'] = grade.LOOKS['Frost']
        def frames():
            args = engine.command(self.p, self.folder, audio=False)
            graph = (self.folder/'graph.txt').read_text()
            raw = subprocess.check_output([*args, '-pix_fmt','rgb24','-f','rawvideo','-'],
                                          cwd=self.folder,timeout=10)
            self.assertEqual(len(raw), 12*256*48*3)
            return raw, graph
        before, graph = frames()
        self.assertLess(graph.index('curves='), graph.index('loop=loop'))
        self.p['clips'].append(dict(track='T1',name='Empty',text='',start=0,duration=.5))
        after, graph = frames()
        self.assertGreater(graph.index('curves='), graph.index('loop=loop'))
        self.assertEqual(before,after)

    def test_applied_once_after_layers_and_exported(self):
        self.p['color_grade'] = grade.LOOKS['Silver']
        overlay = self.folder/'overlay.png'
        top = fixture()
        top.fill(QColor('#de4520'))
        self.assertTrue(top.save(str(overlay)))
        self.p['clips'].append(dict(track='T1', layer='image', path=str(overlay),
            name='Red tile', start=0.,duration=.5, w=.4, x=.5, y=.5))
        saved = self.folder/'grade.ember'
        util.savejson(saved,self.p)
        p = util.loadproject(saved)
        self.assertEqual(p, self.p)
        engine.command(player._snapshot(p), self.folder, audio=False)
        graph = (self.folder/'graph.txt').read_text()
        self.assertEqual(graph.count('colorchannelmixer=rr='), 1)
        self.assertGreater(graph.rfind('curves='), graph.rfind('overlay='))
        video = self.folder/'proof.mp4'
        engine.render(p, video)
        self.assertAlmostEqual(engine.probe(video)['duration'], .5, delta=.001)
        raw = subprocess.check_output(['ffmpeg','-v','error','-i',str(video),'-frames:v','1',
            '-pix_fmt','rgb24','-f','rawvideo','-'],timeout=10)
        im = np.frombuffer(raw, np.uint8).reshape(48,256,3)
        self.assertLess(np.ptp(im[24,128]), 6)
        self.assertGreater(im[24,128,0], 42)

    def test_preview_changes_do_not_redecode_or_write_project(self):
        original = deepcopy(self.p)
        with patch.object(player.Transport, 'seek') as seek:
            d = grade_ui.ColorStudio(None, self.p, 0)
            self.addCleanup(d.deleteLater)
            d.show()
            self.app.processEvents()
            d.screen_view.draw(self.image)
            d.looks['Frost'].click()
            d.sliders['strength'].setValue(76)
            d.fields['exposure'].setValue(-.34)
            d.proof()
            self.assertEqual(d.values['exposure'], -34)
            self.assertEqual(d.values['strength'], 76)
            self.assertNotEqual(d.screen_view.after, self.image)
            d.scopes.button(1).click()
            self.assertFalse(d.scope.trace.isNull())
            d.modes.button(1).click()
            r=d.screen_view.picture_rect()
            QTest.mouseClick(d.screen_view,Qt.LeftButton,pos=QPoint(r.left()+r.width()//4,r.center().y()))
            self.assertAlmostEqual(d.screen_view.cut,.25,delta=.01)
            self.assertFalse(d.grab().isNull())
            self.assertEqual(seek.call_count,1)
            d.cursor.setValue(6)
            self.assertEqual(seek.call_args.args[-1],.25)
            d.reset.click()
            self.assertEqual(d.values,grade.DEFAULT)
            d.reject()
        self.assertEqual(original,self.p)

    def test_named_looks_and_write_lut(self):
        with patch.object(player.Transport,'seek'):
            d = grade_ui.ColorStudio(None, self.p, 0)
        self.addCleanup(d.deleteLater)
        d.load(grade.LOOKS['Grove'])
        class PickLast(grade_ui.QMenu):
            def exec(self, *_):
                return self.actions()[-1]
        with patch.object(grade_ui,'QMenu',PickLast), patch.object(grade_ui.QInputDialog,'getText',return_value=('Birch',True)):
            d.my_looks()
            d.load({})
            d.my_looks()
        self.assertEqual(d.values, grade.settings(grade.LOOKS['Grove']))
        with patch.object(grade_ui.QFileDialog,'getSaveFileName',return_value=(str(self.folder/'Birch'),'')):
            d.export_lut()
        self.assertEqual((self.folder/'Birch.cube').read_bytes(), grade.cube(d.values))
        d.reject()

    def test_one_undo_step_and_cancel(self):
        with patch('timeline.preview_data',return_value=None), patch('media_tasks.MediaTasks.sync'), \
                patch.object(player.Transport,'seek') as seek:
            w=embercut.Studio()
            try:
                w.switch(self.p)
                def apply(d):
                    d.looks['Velvet'].click()
                    d.sliders['strength'].setValue(54)
                    return True
                with patch.object(grade_ui.ColorStudio,'exec',apply):
                    w.color_button.click()
                self.assertEqual(len(w.back),1)
                self.assertEqual(seek.call_args.args[0]['color_grade']['strength'],54)
                w.undo()
                self.assertNotIn('color_grade',w.p)
                w.redo()
                with patch.object(grade_ui.ColorStudio,'exec',return_value=False):
                    w.color_studio()
                self.assertEqual(w.p['color_grade']['strength'],54)
                self.assertEqual(len(w.back),1)
            finally:
                w.dirty=False
                w.close()
                QThreadPool.globalInstance().waitForDone(8000)
                timeline._envelopes.waitForDone(4000)
                w.deleteLater()
