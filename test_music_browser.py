"""Offline catalog and music discovery checks for both source pickers."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import hashlib
import json
import math
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import player
import sounds
import util
from test_score_sets import catalog


class MusicCatalogTests(unittest.TestCase):
    def test_music_metadata_and_sources(self):
        music=[r for r in catalog() if r['kind']=='Music']
        self.assertGreaterEqual(len(music),92)
        self.assertEqual(len(music),len({r['file'] for r in music}))
        tags=json.loads((util.LIB/'score_tags.json').read_text(encoding='utf-8'))
        local=json.loads((util.LIB/'score_tracks.json').read_text(encoding='utf-8'))
        tags.update({r['file']:r for r in local})
        self.assertEqual(set(tags),{r['file'] for r in music})
        for r in music:
            with self.subTest(song=r['name']):
                self.assertEqual(tags[r['file']]['category'],r['category'])
                self.assertEqual(tags[r['file']]['moods'],r['moods'])
                if 'cues' in tags[r['file']]:
                    self.assertEqual(tags[r['file']]['cues'],[t['start'] for t in r['tracks']])
                self.assertTrue(r['category'] and r['moods'] and all(r['moods']))
                self.assertEqual(len(r['moods']),len(set(r['moods'])))
                self.assertIn(r['category'],sounds.description(r))
                self.assertTrue(sounds.matches(r,r['category']+' '+r['moods'][-1]))
        new=[r for r in music if r['file'].startswith(('sessions/','minstrels/'))]
        self.assertGreaterEqual(len(new),30)
        self.assertGreater(sum(r['duration'] for r in new),4*3600)
        # A set counts once in the browser but every component must be unique.
        hashes=[t['sha256'] for r in music for t in r.get('tracks',[r]) if t.get('sha256')]
        self.assertEqual(len(hashes),len(set(hashes)))
        for r in new:
            self.assertGreater(r['duration'],300)
            self.assertEqual(len(r['sha256']),64)
            if r['file'].startswith('sessions/'):
                self.assertEqual(r['license_url'],'https://creativecommons.org/publicdomain/zero/1.0/')
                for part in r.get('tracks',[r]):
                    self.assertTrue(part['source'].startswith('https://freemusicarchive.org/music/'))
                    self.assertTrue(part['fma_id'])
            else:
                self.assertEqual(r['license'],'Embercut Originals')
                self.assertEqual(r['source'],'minstrels/scores.py')
            db=20*math.log10(r.get('level',1))
            self.assertLessEqual(r['true_peak_dbtp']+db,-1.99)
            self.assertAlmostEqual(r['lufs']+db,-20,delta=.15)

    def test_new_music_collections(self):
        rows=[r for r in catalog() if r['kind']=='Music']
        self.assertGreaterEqual(sum(sounds.MusicFilters.in_style(r,'Classical') for r in rows),144)
        self.assertGreaterEqual(sum(r['category']=='Lo-fi' for r in rows),50)
        self.assertEqual(len(rows),len({r['name'].casefold() for r in rows}))
        for r in rows:
            if r['file'].split('/')[0] not in ('recital','keyboard','festival','encore'):continue
            self.assertGreater(r['duration'],0)
            self.assertTrue(r['source'].startswith('https://'))
            self.assertIn(r['license_url'],('https://creativecommons.org/publicdomain/mark/1.0/',
                                            'https://creativecommons.org/publicdomain/zero/1.0/'))
            self.assertLessEqual(r['true_peak_dbtp']+20*math.log10(r['level']),-1.99)
            self.assertGreater(r['level'],0)
            self.assertLessEqual(r['level'],4)
            if r.get('work'):self.assertIn(r['work'],sounds.description(r))
            if r['category']=='Lo-fi':
                for query in ('lo fi beats','lo-fi beats','lofi beats'):
                    self.assertTrue(sounds.matches(r,query))

    def test_new_files_match_manifests(self):
        entries=json.loads((util.LIB/'score_tracks.json').read_text(encoding='utf-8'))
        installed={r['file'] for r in util.stock()}
        for row in entries:
            path=util.LIB/row['file']
            with self.subTest(path=path):
                self.assertEqual(path.is_file(),row['file'] in installed)
                if path.is_file():
                    with path.open('rb') as f:
                        self.assertEqual(hashlib.file_digest(f,'sha256').hexdigest(),row['sha256'])


class MusicBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.rows=catalog()
        cls.music=[r for r in cls.rows if r['kind']=='Music']
        cls.imported=dict(kind='Audio',genre='Audio',name='Field tape',duration=45,path='/test/field.wav')

    @staticmethod
    def entries(widget):
        return [r for i in range(widget.count()) if (r:=widget.item(i).data(Qt.UserRole))]

    def test_ordering_keeps_input_order(self):
        rows=self.music+[self.imported]
        before=rows[:]
        for order,field in [('Title A–Z',lambda r:sounds.plain(r['name'])),
                            ('Category',lambda r:sounds.plain(sounds.category(r))),
                            ('Artist',lambda r:sounds.plain(r.get('artist','zzz'))),
                            ('Mood',lambda r:sounds.plain(r.get('moods',['zzz'])[0])),
                            ('Shortest',lambda r:r['duration']),('Longest',lambda r:-r['duration'])]:
            with self.subTest(order=order):
                result=sounds.ordered(rows,order)
                self.assertEqual(list(map(field,result)),sorted(map(field,rows)))
                self.assertEqual(rows,before)

    def test_composer_sort_and_scrolling(self):
        from PySide6.QtTest import QTest
        with patch.object(sounds,'QSettings'),patch.object(sounds,'stock',return_value=self.rows):
            lib=sounds.Library()
        self.addCleanup(lib.close)
        lib.resize(320,670)
        lib.show()
        lib.filter.setCurrentText('Music')
        lib.music.category.setCurrentText('Classical')
        lib.sort.setCurrentText('Composer')
        QTest.qWait(40)
        rows=self.entries(lib.rows)
        authors=[sounds.plain(r['composer'].split()[-1]) for r in rows if r.get('composer')]
        self.assertEqual(authors,sorted(authors))
        self.assertEqual(len([r for r in rows if sounds.matches(r,'grieg peer gynt')]),4)
        self.assertEqual(len([r for r in rows if sounds.matches(r,'goldberg katz')]),32)
        lib.rows.scrollToBottom()
        QTest.qWait(50)
        self.assertIsNotNone(lib.rows.itemWidget(lib.rows.item(len(rows)-1)))
        lib.search.setText('bach goldberg katz')
        QTest.qWait(40)
        self.assertEqual(lib.rows.count(),32)
        self.assertIn('Variation 25',lib.rows.item(25).data(Qt.UserRole)['name'])
        self.assertIsNotNone(lib.rows.itemWidget(lib.rows.item(0)))

    def test_library_and_favorites(self):
        with patch.object(sounds,'QSettings'),patch.object(sounds,'stock',return_value=self.rows):
            lib=sounds.Library()
        self.addCleanup(lib.close)
        lib.filter.setCurrentText('Music')
        self.assertFalse(lib.music.isHidden())
        lib.music.category.setCurrentText('Folk')
        lib.music.mood.setCurrentText('Dreamy')
        lib.search.setText('minstrels harp')
        rows=self.entries(lib.rows)
        self.assertEqual([r['name'] for r in rows],['The Rowan Ford'])
        lib.fav={rows[0]['path']}
        lib.search.clear()
        lib.filter.setCurrentText('Fire')
        self.assertTrue(lib.music.isHidden())
        self.assertEqual(len(self.entries(lib.rows)),sum(r['kind']=='Fire' for r in self.rows))
        lib.showtab('Favorites')
        lib.filter.setCurrentText('Music')
        self.assertEqual(self.entries(lib.rows),rows)
        # The expanded Chiptune collection also has Dreamy music. Switch
        # to a style that lacks the current mood to exercise the reset.
        other=next(c for c,moods in lib.music.by_category.items() if 'Dreamy' not in moods)
        lib.music.category.setCurrentText(other)
        self.assertEqual(lib.music.mood.currentIndex(),0)
        self.assertEqual(self.entries(lib.rows),[])
        self.assertEqual(lib.rows.item(0).text(),'No matches')
        lib.media=[self.imported]
        lib.showtab('Media')
        self.assertEqual(self.entries(lib.rows),[self.imported])

    def test_search_and_arrangement_are_independent(self):
        screen=player.Monitor()
        transport=player.Transport(screen,silent=True)
        dlg=sounds.Playlist(None,self.rows+[self.imported],transport,0)
        self.addCleanup(dlg.reject)
        dlg.append(self.music[1])
        dlg.song_volume.setValue(45)
        dlg.append(self.music[0])
        before=dlg.entries()
        dlg.music.category.setCurrentText('Lo-fi')
        dlg.music.mood.setCurrentText('Cozy')
        dlg.sort.setCurrentText('Shortest')
        dlg.search.setText('Unwind cafe LoFi cc0')
        self.assertEqual([r['name'] for r in self.entries(dlg.songs)],['Sidewalk Café'])
        dlg.search.setText('no such music')
        self.assertEqual(dlg.songs.count(),0)
        self.assertEqual(dlg.results.text(),'No matches')
        dlg.search.clear()
        dlg.music.category.setCurrentText('Imported')
        self.assertFalse(dlg.music.mood.isEnabled())
        self.assertEqual(self.entries(dlg.songs),[self.imported])
        dlg.music.category.setCurrentIndex(0)
        self.assertTrue(dlg.music.mood.isEnabled())
        self.assertEqual(dlg.songs.count(),len(self.music)+1)
        self.assertEqual(dlg.entries(),before)
        self.assertEqual(dlg.entries()[0]['volume'],.45)
