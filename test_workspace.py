"""Native keyboard workflows, review mode, project drops and gallery resource limits."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QSettings, QThreadPool, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

import command_menu
import embercut
import timeline
import util


class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=embercut.app_init()

    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config=QSettings(str(self.folder/'test.ini'),QSettings.IniFormat)
        for module in ('scene_start','embercut','sounds'):
            self.enterContext(patch(module+'.QSettings',return_value=self.config))
        for name in ('embercut.DATA','util.DATA','scene_start.DATA'):
            self.enterContext(patch(name,self.folder))
        self.enterContext(patch('timeline.preview_data',return_value=None))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.w=w=embercut.Studio()
        w.autosave.blockSignals(True)
        w.resize(1240,800)
        w.show()
        self.app.processEvents()
        self.addCleanup(self.shutdown)

    def shutdown(self):
        self.w.dirty=False
        self.w.close()
        QThreadPool.globalInstance().waitForDone(10000)
        timeline._envelopes.waitForDone(5000)
        self.w.deleteLater()
        QTest.qWait(5)

    def wait(self, condition):
        deadline=time.monotonic()+6
        while not condition() and time.monotonic()<deadline:
            self.app.processEvents()
            time.sleep(.004)
        self.app.processEvents()
        self.assertTrue(condition())

    def test_gallery_keyboard_preview_favorite_and_density(self):
        w=self.w
        page=w.start_page
        page.search.setText('nocturne')
        QTest.keyClick(page.search,Qt.Key_Down)
        card=page.matches[0]
        self.assertTrue(card.hasFocus())
        with patch.object(w,'customize_preset') as preview:
            QTest.keyClick(card,Qt.Key_Space)
            preview.assert_called_once_with(card.preset)
        QTest.keyClick(card,Qt.Key_S)
        self.assertEqual(page.totals[3].text(),'1')
        self.assertFalse(w.p['clips'])
        QTest.keyClick(card,Qt.Key_F,Qt.ControlModifier)
        self.assertTrue(page.search.hasFocus())
        QTest.keyClick(page.search,Qt.Key_Escape)
        self.assertEqual(page.search.text(),'')
        page.order.click()
        names=[c.sort_name for c in page.matches]
        self.assertEqual(names,sorted(names))
        columns=page.columns
        page.density.click()
        self.assertGreater(page.columns,columns)
        self.assertTrue(self.config.value('compactGallery',False,type=bool))

    def test_gallery_eviction_reloads_and_keeps_append_position(self):
        w=self.w
        page=w.start_page
        first=page.matches[0]
        scroll=page.scroll.verticalScrollBar()
        self.wait(lambda:page.loader is None and first in page.loaded)
        for i in (20,40,60,80,100):
            card=page.matches[i]
            scroll.setValue(card.y())
            self.wait(lambda:page.loader is None and card in page.loaded)
        self.assertLessEqual(len(page.loaded),page.POSTER_LIMIT)
        self.assertTrue(first.art.pixmap().isNull())
        old=scroll.value()
        w.show_editor()
        w.add_scene()
        self.app.processEvents()
        self.assertAlmostEqual(old,scroll.value(),delta=3)
        scroll.setValue(0)
        self.wait(lambda:not first.art.pixmap().isNull())
        self.assertTrue(first.customize.isVisible())

    def test_keyboard_commands_focus_and_independent_panels(self):
        w=self.w
        w.start_page.room.click()
        self.app.processEvents()
        old_height=w.monitor.height()
        initial=w.split.sizes()
        QTest.keyClick(w.timeline,Qt.Key_1,Qt.ControlModifier)
        self.assertTrue(w.library.isHidden())
        QTest.keyClick(w.timeline,Qt.Key_F)
        self.app.processEvents()
        self.assertTrue(w.timeline_panel.isHidden())
        self.assertTrue(w.review.isVisible())
        self.assertGreater(w.monitor.height(),old_height)
        w.review.scrub(w.review.width())
        self.assertEqual(w.t,w.last_frame())
        w.review.scrub(0)
        self.assertEqual(w.t,0)
        QTest.keyClick(w.monitor,Qt.Key_Escape)
        self.app.processEvents()
        self.assertFalse(w.review.isVisible())
        self.assertTrue(w.library.isHidden())
        self.assertTrue(w.insp.isVisible())
        self.assertEqual(initial,w.split.sizes())
        w.reset_layout()
        self.assertTrue(w.library.isVisible())
        self.assertEqual(len(w.back),1)

    def test_command_menu_search_dispatch_and_shortcuts_only(self):
        w=self.w
        w.start_page.room.click()
        self.app.processEvents()
        observed=[]
        def choose():
            menu=self.app.activeModalWidget()
            if not isinstance(menu,command_menu.CommandMenu):
                return
            menu.query.setText('nonsense xzy')
            menu.accept()
            observed.append((menu.results.count(),menu.isVisible()))
            menu.query.setText('mixer')
            observed.append(menu.results.currentItem().text())
            QTest.keyClick(menu.query,Qt.Key_Return)
        QTimer.singleShot(10,w,choose)
        QTest.keyClick(w.timeline,Qt.Key_P,Qt.ControlModifier)
        self.assertEqual(observed,[(0,True),'Audio mixer'])
        self.assertTrue(w.insp.mixmode)
        menu=command_menu.CommandMenu(w,keys_only=True)
        self.addCleanup(menu.deleteLater)
        self.assertGreater(menu.results.count(),10)
        self.assertTrue(all(menu.results.item(i).data(Qt.UserRole).keys for i in range(menu.results.count())))
        menu.query.setText('ctrl+shift+c')
        self.assertEqual(menu.results.currentItem().text(),'Color studio')

    def test_open_dropped_project_without_overwriting_unsaved_work(self):
        w=self.w
        file=self.folder/'Snow.ember'
        util.savejson(file,util.baseproject('Snow'))
        w.start_page.room.click()
        title=w.p['title']
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel):
            w.drop_assets([str(file)],'V1',30)
        self.assertEqual(w.p['title'],title)
        self.assertTrue(w.dirty)
        w.drop_assets([str(file),'test.wav'],'A1',0)
        self.assertEqual(w.p['title'],title)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Discard):
            w.drop_assets([str(file)],'V1',0)
        self.assertEqual(w.path,file)
        self.assertEqual(w.p['title'],'Snow')
        w.new()
        self.assertEqual(w.start_page.paths[0].toolTip(),str(file))
        w.start_page.paths[0].click()
        self.assertEqual(w.path,file)

    def test_edit_shortcuts_leave_append_gallery_alone(self):
        w=self.w
        w.start_page.room.click()
        w.seek(475.)  # The new selection will be the five-second tail.
        w.add_scene()
        self.app.processEvents()
        QTest.keyClick(w.start_page.search,Qt.Key_K,Qt.ControlModifier)
        self.assertEqual(len(w.back),1)
        w.show_editor()
        self.app.processEvents()
        self.assertNotIn('go back',w.msg.text())
        QTest.keyClick(w.timeline,Qt.Key_K,Qt.ControlModifier)
        self.assertEqual(len(w.back),2)
        QTest.keyClick(w.timeline,Qt.Key_Z)
        self.assertGreater(w.zoom.value(),0)
        QTest.keyClick(w.timeline,Qt.Key_Backslash)
        self.assertEqual(w.zoom.value(),0)

    def test_picture_context_recomputed_only_at_cuts(self):
        w=self.w
        w.start_page.room.click()
        with patch('rug_ui.room_at',return_value=-1) as active:
            for t in range(20):
                w.go(t/24)
            active.assert_not_called()
            w.go(480)
            active.assert_called_once()
            w.go(1.5)
            self.assertEqual(active.call_count,2)
