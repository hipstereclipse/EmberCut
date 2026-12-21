"""Clip EQ, fire replacement and persistence across the editor's actual controls."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QComboBox, QPushButton

import embercut
import eq_ui
import equalizer
import props
import style
import util


class ClipEQTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=embercut.app_init()
        cls.window=embercut.Studio()
        cls.window.show()

    @classmethod
    def tearDownClass(cls):
        cls.window.dirty=False
        cls.window.close()
        style.QThreadPool.globalInstance().waitForDone()

    def setUp(self):
        self.w=self.window
        self.w.autosave.blockSignals(True)
        p=util.baseproject()
        # Existing projects should keep this recording until a user chooses another one.
        path=str((util.LIB/'recordings/aachen-fireside.flac').resolve())
        p['media']=[path]
        p['clips']=[dict(track='A1',name='Aachen Fireside',bed=True,start=i,
                         duration=12,offset=1.5,fade=.3,volume=.6,path=path) for i in range(2)]
        self.w.switch(p)
        self.w.select(1)
        self.w.insp.clips.setChecked(True)

    def buttons(self):
        return [b for b in self.w.insp.scroll.widget().findChildren(QPushButton)
                if b.accessibleName().startswith('Equalizer · ')]

    def test_placements_persist_undo_bypass_and_reset(self):
        w=self.w
        w.insp.mix.click()
        self.assertEqual(len(self.buttons()),2)
        with patch.object(eq_ui,'edit_equalizer',return_value=None):
            self.buttons()[1].click()
        self.assertFalse(w.dirty)
        original=deepcopy(w.p)
        gains=list(equalizer.PRESETS['Soft crackle'])
        with patch.object(eq_ui,'edit_equalizer',return_value=dict(enabled=True,gains=gains)):
            self.buttons()[0].click()
        self.assertEqual(w.idx,1)
        self.assertEqual(w.p['clips'][1],original['clips'][1])
        self.assertTrue(equalizer.active(w.p['clips'][0]))
        self.assertEqual(len(w.back),1)
        w.undo()
        self.assertEqual(w.p,original)
        w.redo()
        w.select(0)
        with patch.object(eq_ui,'edit_equalizer',return_value=dict(enabled=False,gains=gains)):
            self.buttons()[0].click()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'eq.ember'
            util.savejson(path,w.p)
            saved=util.loadproject(path)
            self.assertEqual(saved,w.p)
        self.assertFalse(equalizer.active(saved['clips'][0]))
        self.assertEqual(saved['clips'][0]['eq']['gains'],gains)
        w.command('copy')
        self.assertEqual(w.p['clips'][1]['eq']['gains'],gains)
        w.command('reset')
        self.assertNotIn('eq',w.p['clips'][1])
        self.assertIn('eq',w.p['clips'][0])

    def test_fire_options_and_switch(self):
        w=self.w
        self.assertEqual(props.winter_scene()['clips'][1]['name'],'Quiet Hearth')
        self.assertEqual(props.winter_scene(cabin=True)['clips'][1]['name'],'Cabin Embers')
        fires=[r for r in w.library.stock if r['kind']=='Fire']
        self.assertGreaterEqual(len(fires),10)
        for r in fires:
            self.assertGreaterEqual(r['duration'],240)
            self.assertEqual(r['duration']%48,0)
            self.assertTrue(Path(r['path']).is_file())
        equalizer.apply(w.p['clips'][1],dict(gains=equalizer.PRESETS['Clear sparks']))
        original=deepcopy(w.p)
        pick=next(b for b in w.insp.scroll.widget().findChildren(QComboBox)
                  if b.accessibleName()=='Fire sound')
        self.assertEqual(pick.currentText(),'Aachen Fireside')
        self.assertEqual(pick.count(),len(fires))
        pick.setCurrentText('Close to the Fire')
        self.assertEqual(w.p['clips'][0],original['clips'][0])
        self.assertEqual(w.p['clips'][1],dict(original['clips'][1],name='Close to the Fire',
                         path=str(util.LIB/'recordings/close-to-the-fire.flac')))
        w.undo()
        self.assertEqual(w.p,original)

    def test_live_preview_edit_and_cancel(self):
        w=self.w
        clip=w.p['clips'][0]
        before=deepcopy(clip)
        d=eq_ui.EqualizerDialog(w,clip,.45,start=2)
        self.addCleanup(d.reject)
        d.show()
        d.preset.setCurrentText('Warm hearth')
        self.assertEqual(d.settings()['gains'],list(equalizer.PRESETS['Warm hearth']))
        d.bands[3].setValue(35)
        self.assertEqual(d.preset.currentText(),'Custom')
        self.assertEqual(d.fields[3].value(),3.5)
        d.fields[5].setValue(-4.5)
        self.assertEqual(d.bands[5].value(),-45)
        d.toggle.click()
        def await_frame():
            loop=QEventLoop()
            d.player.position.connect(loop.quit)
            d.player.error.connect(loop.quit)
            QTimer.singleShot(5000,loop.quit)
            loop.exec()
            self.assertIsNotNone(d.player.stream,d.note.toolTip())
        await_frame()
        stream=d.player.stream
        self.assertTrue(stream.project['clips'][0]['eq']['enabled'])
        d.bypass.click()
        self.assertFalse(d.restart.isActive())
        self.assertIs(d.player.stream,stream)
        d.seek.setValue(6100)
        await_frame()
        self.assertGreaterEqual(d.cursor,6.1)
        self.assertFalse(d.player.stream.project['clips'][0]['eq']['enabled'])
        d.set_preset('Flat')
        self.assertFalse(any(d.settings()['gains']))
        d.reject()
        self.assertFalse(d.restart.isActive())
        self.assertIsNone(d.player.stream)
        self.assertEqual(clip,before)

    def test_bad_settings_never_enter_the_filter_graph(self):
        self.assertEqual(equalizer.filters(dict(gains=[1,2])),[])
        self.assertEqual(equalizer.filters(dict(gains=['2,volume=5']*7)),[])
        gains=[float('nan'),float('inf'),True,-70,70,None,{}]
        self.assertEqual(equalizer.settings(dict(gains=gains))['gains'],[0,0,0,-12,12,0,0])

    def test_full_mix_keeps_running_while_switching_clips_and_applying(self):
        w=self.w
        w.p.update(width=96,height=64)
        w.seek(1.5)
        before=deepcopy(w.p)
        w.toggle_play()
        self.addCleanup(w.stop)
        stream=w.player.stream

        def advance():
            elapsed=QEventLoop()
            w.player.position.connect(elapsed.quit)
            w.player.error.connect(elapsed.quit)
            QTimer.singleShot(7000,elapsed.quit)
            elapsed.exec()
            self.assertIs(w.player.stream,stream,stream.error)
            self.assertIsNotNone(stream.mixer,stream.static_reason)

        advance()
        start=w.t

        def adjust(dialog):
            self.assertTrue(dialog.full.isChecked())
            self.assertEqual(dialog.target.count(),2)
            dialog.preset.setCurrentText('Soft rain')
            dialog.trim.setValue(-3)
            dialog.isolate.click()
            self.assertEqual(stream.solo,1)
            dialog.target.setCurrentIndex(dialog.target.findData(0))
            self.assertEqual(stream.solo,0)
            dialog.full.click()
            dialog.bands[1].setValue(35)
            advance()
            self.assertGreater(w.t,start)
            self.assertEqual(w.p,before)
            self.assertIsNone(stream.solo)
            self.assertEqual(stream.project['clips'][0]['eq']['gains'][1],3.5)
            self.assertEqual(stream.project['clips'][1]['eq']['trim'],-3)
            dialog.accept()
            return dialog.result()

        with patch.object(eq_ui.EqualizerDialog,'exec',adjust):
            w.edit_eq(1)
        advance()
        edited=deepcopy(w.p)
        self.assertEqual(util.mixed(edited)['clips'],stream.project['clips'])
        self.assertEqual(len(w.back),1)

        def cancel(dialog):
            dialog.set_preset('Flat')
            dialog.target.setCurrentIndex(dialog.target.findData(0))
            dialog.isolate.click()
            dialog.bypass.click()
            dialog.reject()
            return dialog.result()

        with patch.object(eq_ui.EqualizerDialog,'exec',cancel):
            w.edit_eq(1)
        advance()
        self.assertEqual(w.p,edited)
        self.assertEqual(stream.curves(),[c['eq'] for c in edited['clips']])
        self.assertIsNone(stream.solo)
        w.undo()
        self.assertEqual(w.p,before)

    def test_saved_preamp_preset_in_another_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=eq_ui.QSettings(str(Path(tmp)/'eq.ini'),eq_ui.QSettings.IniFormat)
            with patch.object(eq_ui,'QSettings',return_value=store):
                a,b=self.w.p['clips']
                d=eq_ui.EqualizerDialog(self.w,a,1)
                d.bands[4].setValue(-45)
                d.trim.setValue(2.5)
                with patch.object(eq_ui.QInputDialog,'getText',return_value=('My curve',True)):
                    d.save_preset()
                d.reject()
                other=eq_ui.EqualizerDialog(self.w,b,1)
                other.preset.setCurrentText('My curve')
                self.assertEqual(other.settings(),d.settings())
                self.assertEqual(other.settings()['trim'],2.5)
                other.set_preset('Flat')
                other.trim.setValue(-3)
                self.assertTrue(equalizer.active(dict(eq=other.settings())))
                other.bypass.click()
                self.assertFalse(equalizer.filters(other.settings()))
                other.reject()
