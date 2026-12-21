"""The saved scores use ordinary editable queue entries and the local music catalog."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from math import log10
import unittest
import json
from unittest.mock import patch

import music_credits
from score_sets import SCORES, BY_KEY
import util


def catalog():
    """Read all metadata for tests that do not open the optional audio files."""
    return [dict(r, path=str(util.LIB/r['file']))
            for name in ('index.json', 'score_tracks.json')
            for r in json.loads((util.LIB/name).read_text(encoding='utf-8'))]


class DistributionScores(unittest.TestCase):
    def test_programs_for_each_installation(self):
        from score_guide import playable, PICTURES, ROOMS, ARRANGEMENTS
        rows = json.loads((util.LIB/'index.json').read_text(encoding='utf-8'))
        songs = {r['file'] for r in rows if r['kind'] == 'Music'}
        for files, count in (({f for f in songs if f.startswith('ballads/')}, 3), (songs, 21)):
            available = {s.key for s in SCORES if files.issuperset(s.files)}
            self.assertEqual(len(available), count)
            self.assertEqual({f for key in available for f in BY_KEY[key].files}, files)
            for picks in [*PICTURES.values(), *ROOMS.values(), *ARRANGEMENTS.values()]:
                self.assertEqual(len(playable(picks, available)), 3)
                self.assertTrue(available.issuperset(playable(picks, available)))
                self.assertFalse(playable(picks, set()))

    def test_installed_scores_use_real_files(self):
        stock = util.stock()
        for key in ('marina', 'twilight', 'by_the_fire'):
            rows = BY_KEY[key].rows(stock)
            self.assertEqual(len(rows), 3)
            rows[0]['path'] += '.missing'
            self.assertFalse(BY_KEY[key].rows(rows))


class ScoreSets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = catalog()
        # Exercise metadata and sequencing for local collections, including
        # those intentionally excluded from the download.
        path = cls.enterClassContext(patch('score_sets.Path'))
        path.return_value.is_file.return_value = True

    def test_catalog_and_sequences(self):
        self.assertEqual(len(BY_KEY), len(SCORES))
        self.assertEqual(len({s.name for s in SCORES}), len(SCORES))
        self.assertEqual(len({frozenset(s.files) for s in SCORES}), len(SCORES))
        groups = Counter(s.group for s in SCORES)
        for key in ('Classical piano', 'Lo-fi', 'Indie'):
            self.assertGreaterEqual(groups[key], 3)
        for score in SCORES:
            with self.subTest(score=score.key):
                rows = score.rows(self.stock)
                self.assertGreaterEqual(len(rows), 3)
                self.assertEqual(tuple(r['file'] for r in rows), score.files)
                self.assertEqual(len(set(score.files)), len(rows))
                self.assertTrue(all(r['artist'] and r['license'] and r['source'] for r in rows))
                self.assertTrue(0 < score.volume <= 1)
                self.assertTrue(0 <= score.fade <= 12)
                fade, starts, length = music_credits.queue_timing(rows, score.fade)
                self.assertEqual(fade, score.fade)
                self.assertEqual(starts, sorted(set(starts)))
                self.assertTrue(0 < length <= 43200)
                self.assertTrue(all(0 < r['volume'] <= 1 for r in rows))
                # Measured loudness, adjusted for catalog trim and the song slider.
                levels = [r.get('lufs', -19.5) + 20 * log10(r.get('level', 1) * r['volume'])
                          for r in rows]
                self.assertLess(max(levels) - min(levels), .2)
                if score.group == 'Classical piano':
                    self.assertTrue(all(r['composer'] and 'solo piano' in r['genre'].lower()
                                        for r in rows))
                    self.assertEqual(fade, 0)
                if score.group in ('Lo-fi', 'Indie'):
                    self.assertTrue(all(r['category'].startswith(score.group) for r in rows))

    def test_repertoire_order_is_independent_of_browser_sort(self):
        rows = BY_KEY['goldberg'].rows(reversed(self.stock))
        self.assertEqual([r['track_number'] for r in rows], list(range(1, 33)))
        self.assertEqual({r['artist'] for r in rows}, {'Kimiko Ishizaka'})

    def test_incomplete_library_does_not_silently_shorten_a_set(self):
        score = BY_KEY['fireside']
        rows = score.rows(self.stock)
        self.assertFalse(score.rows(rows[1:]))
        rows[1]['path'] = ''
        self.assertFalse(score.rows(rows))

    def test_new_queue_owns_its_edits_and_embedded_credits(self):
        score = BY_KEY['cafe']
        rows = score.rows(self.stock)
        _, starts, length = music_credits.queue_timing(rows, score.fade)
        clip = dict(track='A3', start=0, playlist=rows, duration=length, cuts=starts[1:],
                    crossfade=score.fade, volume=score.volume)
        cues = music_credits.timeline({'clips': [clip]}, self.stock)
        titles = [part['title'] for part in rows[0]['tracks']]
        self.assertEqual([song['name'] for _, song in cues[:len(titles)]], titles)
        rows[0]['tracks'][0]['title'] = 'Changed'
        rows[0]['volume'] = 0
        fresh = score.rows(self.stock)
        self.assertEqual(fresh[0]['tracks'][0]['title'], titles[0])
        self.assertGreater(fresh[0]['volume'], 0)
        self.assertFalse(any('volume' in r for r in self.stock if r.get('file') in score.files))
