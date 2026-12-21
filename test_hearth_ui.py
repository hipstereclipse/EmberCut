"""End-to-end selection, private drafts, and timing-preserving fireplace edits."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QPoint, QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
import embercut
import hearth_ui
import props
import timeline
import util
import weather


class FireplaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('timeline.preview_data',return_value=None))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.w = embercut.Studio()
        self.w.autosave.blockSignals(True)
        self.w.resize(1150,735)
        self.w.show()
        self.w.switch(props.winter_scene())
        self.base = QImage(str(util.LIB/'props/room.png')).scaled(640,360)
        self.w.monitor.draw(self.base)
        self.app.processEvents()

    def flush(self):
        for _ in range(2):
            self.assertTrue(QThreadPool.globalInstance().waitForDone(8000))
            self.app.processEvents()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        self.w.deleteLater()
        timeline._envelopes.waitForDone(4000)
        self.flush()

    def point(self,x,y):
        rect = self.w.monitor.picture_rect()
        return rect.topLeft()+QPoint(round(x*rect.width()),round(y*rect.height()))

    def choose(self, listing, key):
        item = next(listing.item(i) for i in range(listing.count())
                    if listing.item(i).data(Qt.UserRole)==key)
        listing.scrollToItem(item)
        QTest.mouseClick(listing.viewport(), Qt.LeftButton, pos=listing.visualItemRect(item).center())
        self.assertEqual(listing.currentItem(),item)

    def test_draft_cancel_apply_and_undo(self):
        w = self.w
        original = deepcopy(w.p)
        opened = []
        def edit(d):
            d.resize(995,610)
            d.show()
            self.flush()
            opened.append('logs' if d.fuels.hasFocus() else 'mantel')
            before = d.viewer.frame.copy()
            self.choose(d.mantels,'gothic')
            self.choose(d.fuels,'pine')
            self.choose(d.fuels,'birch')
            self.flush()
            self.assertNotEqual(before,d.viewer.frame)
            self.assertFalse(d.viewer.frame.isNull())
            self.assertEqual(w.p, original)
            if apply:
                d.submit.click()
            else:
                d.reset()
                self.assertEqual(d.project,original)
                d.reject()
            return d.result()
        with (patch.object(hearth_ui.HearthDialog,'exec',edit),
              patch.object(hearth_ui.HearthDialog,'load_background',lambda d,_:d.ready(self.base))):
            for apply in (False,True):
                QTest.mouseClick(w.monitor,Qt.LeftButton,pos=self.point(.245,.65 if apply else .25))
                self.flush()
                self.assertEqual(len(w.back), int(apply))
                if not apply:
                    self.assertEqual(w.p,original)
        self.assertEqual(opened,['mantel','logs'])
        self.assertEqual(w.idx,2)
        fire = w.p['clips'][2]
        self.assertEqual((fire['prop'],fire['wood']),('gothic','birch'))
        self.assertEqual(fire['path'],str(props.asset('gothic')))
        for key in ('start','duration','x','y','w','program'):
            self.assertEqual(fire[key],original['clips'][2][key])
        w.path = self.folder/'wood.ember'
        self.assertTrue(w.save())
        self.assertEqual(util.loadproject(w.path), w.p)
        w.undo()
        self.assertEqual(w.p,original)

    def test_fire_sound_and_flame_adjustments_are_one_undo(self):
        w = self.w
        original = deepcopy(w.p)

        def edit(d):
            d.controls.sliders['power'].setValue(116)
            d.controls.recording.setCurrentIndex(2)
            d.controls.volume.setValue(42)
            self.assertEqual(w.p, original)
            d.submit.click()
            return d.result()

        with (patch.object(hearth_ui.HearthDialog, 'exec', edit),
              patch.object(hearth_ui.HearthDialog, 'load_background')):
            w.pick_hearth(2, 'fire')
        fire = w.p['clips'][2]
        sound = w.p['clips'][1]
        self.assertEqual(fire['wood'], original['clips'][2]['wood'])
        self.assertEqual(fire['firelight']['power'], 1.16)
        self.assertEqual(sound['volume'], .42)
        self.assertNotEqual(sound['path'], original['clips'][1]['path'])
        self.assertEqual(sound['fire_id'], fire['fire_id'])
        self.assertEqual(len(w.back), 1)
        w.undo()
        self.assertEqual(w.p, original)

    def test_fuel_keeps_schedule_and_neighboring_steps(self):
        clip = self.w.p['clips'][2]
        schedule = dict(ignite=45,blaze=69,collapse=10,coals=60,cool=3,wood='birch')
        clip['burn'] = dict(schedule)
        hearth_ui.set_fuel(clip, 10, 'oak')
        self.assertEqual(clip.pop('burn'),dict(schedule,wood='oak'))
        cue = dict(state='oak',cycles=1,effect='drift',amount=35)
        clip.update(program=[dict(cue),dict(cue,cycles=2)], offset=1, speed=2)
        hearth_ui.set_fuel(clip,3,'pine')
        self.assertEqual(clip['program'],[cue,dict(cue,cycles=2,state='pine')])
        self.assertEqual(hearth_ui.current_fuel(clip,3),'pine')

    def test_window_preview_keeps_foreground_until_cancel(self):
        w = self.w
        original = deepcopy(w.p)
        w.timeline.select_clip(4)
        chosen = []
        def edit(d):
            chosen.append(d.room)
            d.set_view('dawn')
            d.timer.stop()
            d.render_preview()
            self.flush()
            self.assertNotEqual(d.preview.frame,self.base)
            self.assertFalse(d.preview.frame.isNull())
            self.assertEqual(w.p,original)
            d.reject()
            return d.result()
        with patch.object(weather.WeatherDialog,'exec',edit), patch.object(weather,'compose',return_value=self.base):
            QTest.mouseClick(w.monitor,Qt.LeftButton,pos=self.point(.73,.3))
        self.assertEqual(chosen,['room'])
        self.assertEqual(w.p,original)
        self.assertFalse(w.back)
        self.assertIsNone(w.weather_tasks.job)
