"""End-to-end checks for starting a scene and editing while work is pending."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import threading
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, Qt, QThreadPool, QEventLoop, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QSlider, QFileDialog
import embercut
import engine
import timeline
import util


class SceneWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.enterContext(patch('timeline.preview_data',return_value=None))
        self.enterContext(patch('player.Transport.seek'))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.folder))
        self.settings = QSettings(str(self.folder/'test.ini'), QSettings.IniFormat)
        self.enterContext(patch('scene_start.QSettings', return_value=self.settings))
        self.window = embercut.Studio()
        self.window.autosave.blockSignals(True)
        self.window.resize(1024,680)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.dirty = False
        self.window.close()
        QThreadPool.globalInstance().waitForDone(8000)
        timeline._envelopes.waitForDone(4000)
        self.window.deleteLater()
        self.app.processEvents()

    def wait(self, predicate):
        deadline = time.monotonic()+8
        while not predicate() and time.monotonic()<deadline:
            loop=QEventLoop()
            QTimer.singleShot(10,loop.quit)
            loop.exec()
        self.assertTrue(predicate())

    def test_open_append_list_select_and_undo(self):
        w=self.window
        self.assertFalse(w.p['clips'])
        self.assertTrue(w.start_page.isVisible())
        self.assertGreater(w.start_page.room.art.height(),110)
        self.assertGreaterEqual(w.start_page.columns,3)
        QTest.mouseClick(w.start_page.room,Qt.LeftButton)
        self.app.processEvents()
        self.assertTrue(w.editor.isVisible())
        self.assertTrue(w.scene_list.isVisible())
        self.assertEqual(len(w.scene_list.items),5)
        self.assertEqual(w.library.mode,'Scene')
        self.assertEqual(w.idx,0)
        self.wait(lambda:not w.monitor.frame.isNull())
        first=deepcopy(w.p)
        w.add_scene()
        self.assertFalse(w.start_page.blank.isVisible())
        w.start_page.back.click()
        self.assertEqual(w.p,first)
        w.add_scene()
        w.start_page.cabin.click()
        self.assertEqual(w.idx,5)
        self.assertEqual(w.t,480)
        self.assertEqual(len(w.p['clips']),10)
        self.assertEqual({c['start'] for c in w.p['clips'][5:]},{480})
        w.scene_list.rows.setCurrentItem(w.scene_list.items[2])
        self.assertEqual(w.t,0)
        self.assertEqual(w.timeline.sel,2)
        self.assertEqual(w.insp.idx,2)
        w.undo()
        self.assertEqual(w.p,first)
        w.redo()
        self.assertEqual(len(w.scene_list.items),10)
        w.path=self.folder/'rooms.ember'
        w.save()
        w.new()
        self.assertTrue(w.start_page.isVisible())
        w.read(self.folder/'rooms.ember')
        self.assertTrue(w.editor.isVisible())
        self.assertEqual(len(w.p['clips']),10)

    def test_blank_to_picture_and_sound(self):
        w=self.window
        w.start_page.blank.click()
        self.assertTrue(w.empty_view.isVisible())
        path=str(util.LIB/'props'/'room-preview.jpg')
        with patch.object(QFileDialog,'getOpenFileName',return_value=(path,'')):
            w.choose_picture()
            self.wait(lambda:w.media_tasks.importer is None)
        self.assertEqual(w.p['media'],[path])
        self.assertEqual(w.p['clips'][0]['track'],'V1')
        self.assertEqual(w.p['clips'][0]['duration'],10)
        self.assertEqual(w.library.media[0]['kind'],'Video')
        seek=w.player.seek
        seek.reset_mock()
        w.add_asset(next(r for r in w.library.stock if r['kind']=='Wind'))
        w.edit('volume',.42)
        w.command('marker')
        seek.assert_not_called()
        self.assertEqual(w.p['clips'][1]['duration'],10)
        w.timeline.select_clip(0)
        self.assertEqual(w.scene_list.rows.currentItem(),w.scene_list.items[0])
        self.assertFalse(w.empty_view.isVisible())

    def test_deferred_import_does_not_overwrite_user_edits_or_new_project(self):
        w=self.window
        w.start_page.blank.click()
        release=threading.Event()
        started=threading.Event()
        main=threading.get_ident()
        def slow(path):
            if threading.get_ident()==main:
                raise AssertionError('Probe ran on the UI thread')
            started.set()
            release.wait(5)
            return dict(video=True,audio=False,duration=4,width=80,height=44)
        with patch.object(engine,'probe',side_effect=slow):
            w.add_media(['/example.mp4'],place=True)
            self.wait(started.is_set)
            self.assertTrue(w.media_tasks.isVisible())
            w.command('marker')
            release.set()
            self.wait(lambda: w.media_tasks.importer is None)
            self.assertEqual(w.p['markers'],[0])
            self.assertEqual(len(w.p['clips']),1)
            started.clear()
            release.clear()
            w.add_media(['/other.mp4'],place=True)
            self.wait(started.is_set)
            w.switch(util.baseproject('Next'))
            release.set()
            QThreadPool.globalInstance().waitForDone(5000)
            self.app.processEvents()
            self.assertEqual(w.p,util.baseproject('Next'))
            self.assertFalse(w.library.media)

    def test_multiple_drops_and_guarded_replacement(self):
        w=self.window
        w.start_page.blank.click()
        paths=[str(util.LIB/'props'/name) for name in ('room-preview.jpg','cabin-preview.jpg')]
        w.drop_assets(paths,'V1',3.5)
        self.wait(lambda:w.media_tasks.importer is None)
        self.assertEqual([c['path'] for c in w.p['clips']],paths)
        self.assertEqual([c['start'] for c in w.p['clips']],[3.5,3.5])
        with patch.object(QFileDialog,'getOpenFileName',return_value=(paths[0],'')):
            w.command('replace')
            w.edit('brightness',.05)
            self.wait(lambda:w.media_tasks.importer is None)
            self.assertEqual(w.p['clips'][1]['path'],paths[1])
            self.assertEqual(w.p['clips'][1]['brightness'],.05)
            w.command('replace')
            self.wait(lambda:w.media_tasks.importer is None)
            self.assertEqual(w.p['clips'][1]['path'],paths[0])

    def test_slider_previews_do_not_flood_history(self):
        w=self.window
        w.start_page.room.click()
        w.scene_list.rows.setCurrentItem(w.scene_list.items[2])
        before=deepcopy(w.p)
        slider=next(b for b in w.insp.scroll.widget().findChildren(QSlider)
                    if b.accessibleName()=='Opacity')
        w.player.seek.reset_mock()
        slider.setSliderDown(True)
        for position in range(90,40,-1):
            slider.setSliderPosition(position)
        self.assertTrue(w.player.seek.called)
        self.assertEqual(before,w.p)
        slider.setSliderDown(False)
        self.assertAlmostEqual(w.p['clips'][2]['opacity'],.41)
        w.undo()
        self.assertEqual(before,w.p)

    @unittest.skipUnless(hasattr(embercut.Studio,'gallery'),'Scene gallery edition')
    def test_direct_gallery(self):
        import scene_ui
        w=self.window
        def choose(dialog):
            dialog.search.setText('rainy library')
            dialog.accept()
            return dialog.result()
        with patch.object(scene_ui.SceneDialog,'exec',choose):
            w.start_page.cards['chalet'].customize.click()
        self.assertEqual(w.p['clips'][0]['scene'],'study')
        self.assertTrue(w.editor.isVisible())
        self.assertTrue(w.weather_button.isVisible())
        w.undo()
        self.assertFalse(w.p['clips'])

    def test_favorite_filter_and_keyboard_start(self):
        w, page = self.window, self.window.start_page
        from starters import catalog
        expected = len(catalog(hasattr(w, 'gallery')))
        self.assertEqual(len(page.matches), expected)
        page.filters.button(2).click()
        self.assertTrue(all(not c.preset.fireplace for c in page.matches))
        page.search.setText('alps moon')
        self.assertEqual([c.preset.key for c in page.matches], ['peaks'])
        card = page.cards['peaks']
        self.wait(lambda: not card.art.pixmap().isNull())
        QTest.mouseClick(card.star, Qt.LeftButton)
        self.assertFalse(w.p['clips'])
        self.assertEqual(self.settings.value('sceneFavorites', [], type=list), ['peaks'])
        page.reset()
        page.filters.button(3).click()
        self.assertEqual(page.matches, [card])
        page.search.setText('not a scene')
        self.assertTrue(page.empty.isVisible())
        QTest.keyClick(page.search, Qt.Key_Return)
        self.assertTrue(page.isVisible())
        page.search.clear()
        QTest.keyClick(page.search, Qt.Key_Return)
        self.assertTrue(w.editor.isVisible())
        self.assertEqual(w.p['clips'][0]['path'], str(util.LIB/'views/peaks.mp4'))
        w.add_scene()
        QTest.mouseClick(card.star, Qt.LeftButton)
        self.assertTrue(page.empty.isVisible())
        page.reset()
        self.assertEqual(len(page.matches), expected)
        self.assertEqual(len(w.p['clips']), 1)

    @unittest.skipUnless(hasattr(embercut.Studio,'gallery'), 'Scene gallery edition')
    def test_direct_generated_scene_and_append(self):
        w, page = self.window, self.window.start_page
        page.filters.button(1).click()
        self.assertEqual(sum(not c.preset.layered for c in page.matches), 48)
        self.assertGreater(sum(c.preset.layered for c in page.matches), 20)
        page.group.setCurrentText('City & office')
        page.search.setText('library RAIN')
        card = page.cards['study']
        self.assertEqual(page.matches, [card])
        self.wait(lambda: not card.art.pixmap().isNull())
        QTest.mouseClick(card.art, Qt.LeftButton)
        self.assertTrue(w.editor.isVisible())
        base, sound, fire = w.p['clips']
        self.assertEqual(base['scene'], 'study')
        self.assertEqual(sound['track'], 'A1')
        self.assertEqual(fire['scene_id'], base['scene_id'])
        first = deepcopy(w.p)
        w.add_scene()
        page.reset()
        page.search.setText('kyoto')
        QTest.mouseClick(page.cards['garden'].art, Qt.LeftButton)
        self.assertEqual(w.p['clips'][-1]['scene'], 'garden')
        self.assertEqual(w.p['clips'][-1]['start'], base['duration'])
        self.assertEqual(w.idx, 3)
        w.undo()
        self.assertEqual(w.p, first)

    def test_gallery_reflows_and_feature_respects_filters(self):
        w, page = self.window, self.window.start_page
        for width, height in ((1500,940), (1024,680), (1920,1080)):
            w.resize(width,height)
            self.app.processEvents()
            last = page.matches[page.columns-1]
            self.assertLessEqual(abs(page.scroll.viewport().width()-last.geometry().right()-9), 1)
            self.assertGreater(page.room.art.height(), 110)
            self.assertTrue(page.feature.isVisible())
        page.filters.button(1).click()
        self.assertFalse(page.feature.isVisible())
        page.reset()
        page.feature.click()
        self.assertTrue(w.editor.isVisible())
        self.assertEqual(w.p['clips'][0]['name'], page.cards['dawn'].preset.name)
        w.add_scene()
        self.assertFalse(page.feature.isVisible())
        page.reset()
        self.assertFalse(page.feature.isVisible())

    def test_compact_toolbar_and_scene_previews(self):
        w = self.window
        w.start_page.room.click()
        self.wait(lambda: 'cat' in w.scene_list.props)
        self.assertFalse(w.scene_list.props['cat'].isNull())
        for width in (1024, 1440, 1024):
            w.resize(width, 730)
            # Qt posts another layout request when the toolbar switches to icons.
            self.wait(lambda: 'Winter chamber' in w.project.text())
            self.assertLess(abs(w.project.geometry().center().x() - width/2), 30)
            self.assertTrue(w.analysisbutton.isVisible())
            self.assertEqual(w.analysisbutton.accessibleName(),'Insights')
        w.undo()
        self.assertFalse(w.scene_list.pictures)
