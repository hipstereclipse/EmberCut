"""Search, frame math, project history and protected file operations."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt, QSettings, QThreadPool
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
import embercut
import navigate
import timeline
import util


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.p = dict(util.baseproject(), clips=[
            dict(name='Title one', track='T1', text='First', start=0, duration=2.1),
            dict(name='Another title', track='T1', text='Second', start=3, duration=2.02)],
            markers=[4,1.21,1.21,3.2,10])

    def editor(self):
        storage = QSettings(str(self.root/'recent.ini'),QSettings.IniFormat)
        self.enterContext(patch.object(embercut,'QSettings',return_value=storage))
        self.enterContext(patch.object(util,'DATA',self.root))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.enterContext(patch('timeline.preview_data',return_value=None))
        w = embercut.Studio()
        self.addCleanup(self.close_editor, w)
        w.autosave.blockSignals(True)
        w.switch(self.p)
        w.show()
        self.app.processEvents()
        return w

    def close_editor(self, w):
        w.dirty=False
        w.close()
        QThreadPool.globalInstance().waitForDone(8000)
        timeline._envelopes.waitForDone(4000)
        w.deleteLater()

    def test_absolute_and_relative_frame_requests(self):
        for text,t in [('2:23',143), ('01:03:00:12',3780.5), ('1:02:03',3723),
                       ('+12f', 10.5), ('-2.25s',7.75), ('0f',0), ('24f',1), ('-1:00:00:00',None),
                       ('0:01:01:24',None), ('00:60',None), ('12:00:00:00',None), ('Title',None)]:
            with self.subTest(text=text):
                self.assertEqual(navigate.parse_time(text,24,10,43200),t)
        self.assertEqual(navigate.parse_time('120f',24,0,5.02),5)

    def test_find_clip_and_marker_from_keyboard(self):
        d = navigate.JumpDialog(None,self.p,2,5.02)
        self.addCleanup(d.deleteLater)
        d.show()
        self.app.processEvents()
        d.query.setText('missing')
        self.assertFalse(d.go.isEnabled())
        d.query.setText('marker')
        self.assertEqual(d.results.rowCount(),4)
        d.query.setText('title T1')
        self.assertEqual(d.results.rowCount(),2)
        QTest.keyClick(d.query,Qt.Key_Down)
        QTest.keyClick(d.query,Qt.Key_Return)
        self.assertEqual(d.destination,(3,1))

    def test_marker_navigation_click_jump_and_last_partial_frame(self):
        w = self.editor()
        w.timeline.setFocus()
        QTest.keyClick(w.timeline,Qt.Key_Right,Qt.ShiftModifier)
        self.assertEqual(w.t,1.21)
        QTest.keyClick(w.timeline,Qt.Key_Right,Qt.ShiftModifier)
        self.assertEqual(w.t,3.2)
        QTest.keyClick(w.timeline,Qt.Key_Left,Qt.ShiftModifier)
        self.assertEqual(w.t,1.21)
        w.seek(4)
        w.jump_marker(1)
        self.assertEqual(w.t,4)
        def go(d):
            d.query.setText('another')
            d.accept()
            return d.result()
        with patch.object(navigate.JumpDialog,'exec',go):
            w.tc.click()
        self.assertEqual((w.t,w.idx),(3,1))
        self.assertFalse(w.back)
        QTest.keyClick(w.timeline,Qt.Key_End)
        self.assertEqual(w.t,5)
        w.step(1)
        self.assertEqual(w.t,5)
        w.command('marker')
        w.step(-1)
        w.command('marker')
        self.assertIn(5,w.p['markers'])
        self.assertIn(5-1/24,w.p['markers'])

    def test_recents_dedup_and_project_guards(self):
        w=self.editor()
        for i in range(12):
            w.path=self.root/f'Shot {i}.ember'
            self.assertTrue(w.save())
        first=self.root/'Shot 5.ember'
        w.read(first)
        self.assertEqual(len(w.recents()),10)
        self.assertEqual(w.recents().count(str(first)),1)
        self.assertEqual(w.recents()[0],str(first))
        w.new()
        self.assertTrue(w.start_page.recent.isVisible())
        w.fill_recent()
        w.recent_menu.actions()[0].trigger()
        self.assertEqual(w.path,first)
        w.command('marker')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel):
            w.open_recent(self.root/'Shot 11.ember')
        self.assertEqual(w.path,first)
        invalid=self.root/'bad.ember'
        util.savejson(invalid,dict(self.p,markers=['oops']))
        with patch.object(QMessageBox,'warning') as warning:
            w.read(invalid)
            warning.assert_called_once()
        self.assertEqual(w.path,first)
        self.assertTrue(w.dirty)
        w.recent_menu.actions()[-1].trigger()
        self.assertEqual(w.recents(),[])
        self.assertTrue(first.exists())

    def test_failed_save_leaves_no_partial_draft(self):
        path=self.root/'project.ember'
        util.savejson(path,self.p)
        with self.assertRaises(ValueError):
            util.savejson(path,dict(self.p,bad=float('nan')))
        self.assertEqual(list(self.root.iterdir()),[path])
        self.assertEqual(util.loadproject(path),self.p)
