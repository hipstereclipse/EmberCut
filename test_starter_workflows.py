"""Exercise the paths from suggestions to editable projects, including starting blank."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, QThreadPool, Qt
import embercut
from music_credits import queue_timing
import room_gallery
import room_starters
import scene_ui
import score_browser
import score_guide
import score_sets
import sounds
import starters
import timeline
import util


class StarterWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()
        cls.stock = util.stock()

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        settings = QSettings(str(self.folder/'ui.ini'), QSettings.IniFormat)
        for module in ('scene_start','score_browser','room_gallery','embercut'):
            self.enterContext(patch(module+'.QSettings', return_value=settings))
        self.enterContext(patch('timeline.preview_data', return_value=None))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))

    def studio(self):
        w = embercut.Studio()
        self.addCleanup(self.close_studio, w)
        w.autosave.blockSignals(True)
        return w

    def close_studio(self,w):
        w.dirty = False
        w.close()
        QThreadPool.globalInstance().waitForDone(8000)
        timeline._envelopes.waitForDone(4000)
        w.deleteLater()
        self.app.processEvents()

    def test_new_starters_and_room_search(self):
        page = self.studio().start_page
        page.group.setCurrentText('New starters')
        self.assertEqual(len(page.matches), 29)
        self.assertEqual({c.preset.group for c in page.matches},
                         {'In motion', 'Slow burns', 'Estate escapes', 'Changing light'})
        page.search.setText('burn schedule')
        self.assertEqual(len(page.matches), 5)
        self.assertTrue(all(c.preset.group == 'Slow burns' for c in page.matches))
        with patch.object(room_gallery.RoomGallery, 'load_next'):
            gallery = room_gallery.RoomGallery()
            self.addCleanup(gallery.deleteLater)
            gallery.search.setText('burn schedule')
            self.assertEqual({k for k,v in gallery.items.items() if not v.isHidden()},
                             {'fireplace', 'retreat'})
            gallery.group.setCurrentText('Designer lounges')
            gallery.search.setText('ringed planet')
            self.assertEqual(gallery.key, 'tidal')
            gallery.search.setText('animation cues')
            self.assertEqual({k for k,v in gallery.items.items() if not v.isHidden()},
                             {'duvet', 'matinee'})

    def test_gallery_preview_is_private_until_accepted_and_undoable(self):
        w = self.studio()
        page = w.start_page
        page.filters.button(5).click()
        self.assertEqual(len(page.matches), sum(c.preset.layered for c in page.cards.values()))
        page.group.setCurrentText('Reading & study')
        page.search.setText('snowbound')
        card, = page.matches
        p = card.preset.project()
        self.assertEqual(card.preset.key, 'mix_study')
        with patch.object(scene_ui.SceneDialog, 'exec', return_value=0):
            card.customize.click()
        self.assertEqual(w.p, util.baseproject())

        def customize(d):
            self.assertEqual(d.clip['animation'], p['clips'][0]['animation'])
            self.assertEqual(len(d.preview.project['clips']), 1+sum(c['track']=='T1' for c in p['clips']))
            d.weather.setCurrentText('Rain')
            d.mirror.setChecked(True)
            d.submit.click()
            return d.result()
        with patch.object(scene_ui.SceneDialog, 'exec', customize):
            card.customize.click()
        self.assertEqual(w.p['title'], p['title'])
        self.assertTrue(w.p['clips'][0]['mirror'])
        self.assertEqual(w.p['clips'][0]['animation']['weather'], 2)
        for c, old in zip(w.p['clips'],p['clips'],strict=True):
            if c['track']=='T1':
                self.assertAlmostEqual(c['x'],1-old['x'])
            if c['track'].startswith('A'):
                self.assertEqual(c['volume'],old['volume'])
        w.undo()
        self.assertEqual(w.p, util.baseproject())
        self.assertEqual(card.preset.project()['clips'][0]['animation'],p['clips'][0]['animation'])

    def test_room_and_scene_matches_cover_the_catalog(self):
        for starter in starters.catalog(True):
            _, picks = score_guide.for_picture(starter.project(),0)
            self.assertEqual(len(set(picks)),3,starter.key)
            self.assertTrue(set(picks)<=score_sets.BY_KEY.keys())
        for key, (_,group,_,_) in room_starters.STARTERS.items():
            if group!='Empty rooms':
                picks = score_guide.room_scores(room_starters.make(key))
                self.assertEqual(len(set(picks)),3,key)
                self.assertTrue(set(picks)<=score_sets.BY_KEY.keys())
        self.assertEqual(score_guide.COVERS.keys(),score_sets.BY_KEY.keys())
        for key in score_guide.COVERS:
            self.assertFalse(score_browser.cover(key).isNull(),key)

    def test_room_suggestion_and_blank_room(self):
        with patch.object(room_gallery.RoomGallery,'load_next'):
            gallery=room_gallery.RoomGallery()
            self.addCleanup(gallery.deleteLater)
            gallery.cards.setCurrentItem(gallery.items['vinyl'])
            picks=score_guide.playable(score_guide.room_scores(gallery.room))
            self.assertIn(score_sets.BY_KEY[picks[0]].name, gallery.pairing.text())
            self.assertIn('Indie', score_sets.BY_KEY[score_guide.room_scores(gallery.room)[0]].group)
            gallery.blank()
            self.assertEqual(gallery.room['objects'],[])

    def test_preview_append_replace_and_recover(self):
        w = self.studio()
        w.start_page.cards['mix_piano'].click()
        w.start_page.cards['mix_inn'].click()
        d = sounds.Playlist(w,self.stock,w.player,w.picture_end())
        self.addCleanup(d.reject)
        s = d.scores
        picks = score_guide.playable(score_guide.ARRANGEMENTS['mix_inn'])
        self.assertEqual(s.key(), picks[0])
        self.assertEqual(d.entries(),[])
        s.search.setText('waterfront')
        self.assertEqual(s.listing.count(),1)
        s.star.click()
        s.search.clear()
        s.group.setCurrentText('Favorites')
        self.assertEqual(s.listing.count(),1)
        s.songs.setCurrentIndex(1)
        with patch.object(d.player,'listen') as listen:
            s.listen.click()
            self.assertEqual(listen.call_args.args[0],s.available[s.key()][1][1]['path'])
        self.assertEqual(d.entries(),[])
        s.add.click()
        d.song_volume.setValue(28)
        d.mix_level.setValue(37)
        d.fade.setValue(3.5)
        before = d.entries()
        s.group.setCurrentText('Embercut Originals')
        s.listing.setCurrentRow(0)
        s.add.click()
        self.assertGreater(len(d.entries()),len(before))
        self.assertEqual(d.entries()[:len(before)],before)
        self.assertEqual(d.fade.value(),3.5)
        self.assertEqual(d.mix_level.value(),37)
        d.restore.click()
        s.replace.click()
        self.assertEqual(d.entries(),score_sets.BY_KEY[s.key()].rows(self.stock))
        d.restore.click()
        self.assertEqual(d.entries(),before)
        d.blank.click()
        self.assertEqual(d.entries(),[])
        self.assertEqual(d.sources.currentIndex(),1)
        self.assertFalse(d.ok.isEnabled())
        d.restore.click()
        self.assertEqual(d.entries(),before)
        self.assertEqual(d.song_volume.value(),28)
        self.assertEqual(d.mix_level.value(),37)
        self.assertFalse(any(c.get('playlist') for c in w.p['clips']))

    def test_apply_save_reopen_edit_and_undo(self):
        w = self.studio()
        w.start_page.cards['mix_piano'].click()
        original = deepcopy(w.p)
        def apply(d):
            self.assertEqual(d.scores.key(),score_guide.playable(score_guide.PICTURES['piano'])[0])
            d.scores.add.click()
            d.song_volume.setValue(51)
            d.mix_level.setValue(43)
            _,starts,total=queue_timing(d.entries(),d.fade.value())
            d.finish((d.entries()[0]['path'],total,starts[1:]))
            return d.result()
        with patch.object(sounds.Playlist,'exec',apply):
            w.scene_list.music.click()
        clip = w.p['clips'][-1]
        key = score_guide.playable(score_guide.PICTURES['piano'])[0]
        self.assertIn(score_sets.BY_KEY[key].name,clip['name'])
        self.assertEqual(clip['track'],'A3')
        self.assertEqual(clip['volume'],.43)
        self.assertTrue(all(c['duration']==clip['duration'] for c in w.p['clips']))
        path = self.folder/'Piano.ember'
        util.savejson(path,w.p)
        saved = util.loadproject(path)['clips'][-1]
        edit = sounds.Playlist(w,self.stock,w.player,w.picture_end(),saved)
        self.addCleanup(edit.reject)
        self.assertEqual(edit.entries()[0]['volume'],.51)
        edit.remove()
        self.assertEqual(len(saved['playlist']),len(edit.entries())+1)
        w.undo()
        self.assertEqual(w.p,original)
