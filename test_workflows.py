"""User workflows across the native editor, with no live credentials."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
from burn_ui import BurnDialog
import behavior, creator, engine, gemini, props, timeline, util

class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_burn_preview_is_local_and_transient(self):
        p=util.loadproject(util.EXAMPLE/'Winter-Chamber-12h.ember')
        fire=p['clips'][2]
        d=BurnDialog(None,fire)
        self.addCleanup(d.deleteLater)
        original=d.settings()
        with patch('player.Stream.start'):
            d.play.click()
            stream=d.player.stream
            self.assertEqual(engine.length(stream.project),30)
            brief=stream.project['clips'][0]
            self.assertAlmostEqual(behavior.burn_times(brief['burn'])[-1],30.)
            self.assertEqual(brief['burn']['wood'],original['wood'])
            d.preview_time(16)
            self.assertEqual(d.chart.selected,'collapse')
            self.assertTrue(d.stage_buttons['collapse'].isChecked())
            d.reject()
            self.assertIsNone(d.player.stream)
            self.assertTrue(stream.cancel.is_set())
        self.assertEqual(original,d.settings())
        self.assertEqual(list(timeline.fire_sections(fire))[2][:2],(21600.,27180.))
        split=dict(fire,start=25000,offset=25000,duration=6000)
        self.assertEqual(list(timeline.fire_sections(split))[0][:2],(25000.,27180.))

    def test_protect_generated_and_imported_media(self):
        p=util.loadproject(util.EXAMPLE/'Winter-Chamber-12h.ember')
        for f in ('oak-burn.mov','oak-light.mov','stone-empty.png'):
            with self.assertRaises(ValueError):
                engine._destination(p,behavior.ART/f)

    def test_audio_follows_fire_after_seek(self):
        p=util.loadproject(util.EXAMPLE/'Winter-Chamber-12h.ember')
        p.update(width=96,height=54)
        p['clips']=p['clips'][1:3]
        fire=p['clips'][1]
        fire['opacity']=0
        def samples(seconds):
            with tempfile.TemporaryDirectory() as out:
                args=engine.command(p,out,start=seconds,duration=.45)
                raw=subprocess.check_output([*args[:-4],*args[-2:],'-f','f32le','pipe:1',
                                               *args[-4:-2],'-f','null','-'],cwd=out,timeout=20)
                return np.std(np.frombuffer(raw,dtype='<f4'))
        # Match the phase in the eight-minute stereo source.
        hot=samples(9600)
        warm=samples(42720)
        self.assertLess(samples(0),.16*hot)
        fire['burn']['skip_ignite']=True
        self.assertAlmostEqual(float(samples(0)/hot),1,delta=.01)
        self.assertAlmostEqual(float(samples(42720)/warm),1,delta=.01)
        self.assertGreater(hot,0)
        self.assertLess(warm,.16*hot)
        self.assertGreater(warm,.09*hot)
        fire['burn']['end']='cold'
        fire['burn']['cool']=3600
        self.assertLess(samples(42720),.0001)
        fire['burn']['sound']=False
        self.assertAlmostEqual(float(samples(42720)/hot),1,delta=.01)

    def test_gemini_routing_and_cancel(self):
        cfg=dict(gemini.defaults(),key='session-fixture')
        d=creator.Creator(None,{},props.winter_scene(),cfg,'Gemini')
        self.addCleanup(d.deleteLater)
        d.prompt.setPlainText('A winter tavern')
        with patch('creator.api_call') as other,patch('gemini.api_call') as request, \
             patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel) as confirm:
            d.ai('art')
            request.assert_not_called()
            confirm.return_value=QMessageBox.Yes
            request.return_value='An oak fire in a winter tavern'
            d.ai('refine')
            self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
            self.app.processEvents()
            self.assertEqual(d.prompt.toPlainText(),request.return_value)
            request.assert_called_once_with(cfg,'refine','A winter tavern','16:9')
            request.return_value=str(behavior.ART/'room.png')
            d.ai('art')
            self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
            self.app.processEvents()
            self.assertEqual(d.result(),QDialog.Accepted)
            self.assertEqual(d.result_clip['path'],request.return_value)
            self.assertNotIn(cfg['key'],json.dumps([d.result_clip,d.updates]))
            other.assert_not_called()
