"""Check complete arrangements, including the layers used after insertion."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import QSize
from PySide6.QtGui import QImageReader

import atelier
import behavior
import fire_editor
import firelight
import flight
import scene_recipes
import scene_timing
import scenery
import util
import window_view


class Arrangements(unittest.TestCase):
    def test_art_and_animation(self):
        rows = scene_recipes.catalog()
        self.assertGreaterEqual(len(rows), 48)
        self.assertGreaterEqual(len({card.group for card in rows}), 6)
        self.assertEqual(len({card.name for card in rows}), len(rows))
        self.assertEqual(len({card.poster for card in rows}), len(rows))
        for card in rows:
            with self.subTest(key=card.key):
                self.assertEqual(QImageReader(str(card.poster)).size(), QSize(576, 324))
                p = util.validate_project(card.project())
                base = p['clips'][0]
                self.assertEqual((base['track'], base['name'], base['starter']), ('V1', card.name, card.key))
                self.assertEqual(base['scene'], card.spec.key)
                self.assertEqual(base['animation'], scenery.settings(base))
                settings = base['animation']
                self.assertIn(settings['view'], window_view.VIEWS)
                if settings['view'] != 'original':
                    self.assertTrue(card.spec.windows)
                self.assertEqual(settings['view'], card.mix.view)
                self.assertEqual(scenery.WEATHER[settings['weather']], card.mix.weather)
                self.assertEqual(card.fireplace, bool(card.mix.fire))
                self.assertEqual(set(p['media']), {c['path'] for c in p['clips']})
                for path in p['media']:
                    self.assertTrue(Path(path).is_file(), path)

    def test_staging_and_ownership(self):
        for card in scene_recipes.catalog():
            with self.subTest(key=card.key):
                p = card.project()
                base, *others = p['clips']
                layers = [c for c in others if c['track'] == 'T1']
                self.assertEqual(scenery.room_layers(base, others), layers)
                self.assertEqual(len(layers), len(card.mix.props) + int(card.fireplace) +
                                 int(bool(card.fireplace and card.mix.fire.garland)))
                for item in layers:
                    self.assertTrue(0 < item['x'] < 1 and 0 < item['y'] < 1)
                    self.assertTrue(.01 <= item['w'] <= 1)
                    if atelier.enabled(item):
                        self.assertEqual(behavior.program(item), item['program'])
                        self.assertTrue(0 < item['exposure'] <= 1)
                    elif flight.enabled(item):
                        self.assertTrue(flight.visits(item))
                if card.fireplace:
                    fire = layers[0]
                    self.assertTrue(firelight.enabled(fire))
                    self.assertEqual(fire['wood'], card.mix.fire.wood)
                    self.assertIn(fire['wood'], behavior.FUEL)
                    self.assertTrue(scenery._matches_pose(fire, scenery.placement(base, fire['prop'])))
                    self.assertIs(fire_editor.matching_bed(others, fire), others[0])
                    if card.mix.fire.garland:
                        self.assertEqual(layers[1]['decoration'], card.mix.fire.garland)
                        self.assertTrue(scenery._matches_pose(layers[1], scenery.shelf_pose(base, fire['prop'])))

    def test_score_lane_and_extension(self):
        for card in scene_recipes.catalog():
            with self.subTest(key=card.key):
                p = card.project()
                clips = p['clips']
                beds = [c for c in clips if c['track'].startswith('A')]
                self.assertEqual({c['track'] for c in beds}, {'A1', 'A2', 'A4'} if card.fireplace else {'A1', 'A2'})
                self.assertTrue(all(c['bed'] and 0 < c['volume'] < 1 for c in beds))
                length = clips[0]['duration']
                self.assertTrue(all(c['duration'] == length and c['start'] == 0 for c in clips))
                extended = scene_timing.extend_scene(p, 0, length+120)
                self.assertTrue(all(c['duration'] == length+120 for c in extended['clips']))

    def test_save_reopen_and_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Arrangements.ember'
            for card in scene_recipes.catalog():
                with self.subTest(key=card.key):
                    p = card.project()
                    util.savejson(path, p)
                    self.assertEqual(util.loadproject(path), p)
                    original = deepcopy(p)
                    other = card.project()
                    edit = other['clips'][0]
                    self.assertNotEqual(edit['scene_id'], p['clips'][0]['scene_id'])
                    edit['animation']['weather'] = 5
                    for c in other['clips']:
                        if c.get('program'):
                            c['program'].clear()
                        if c.get('firelight'):
                            c['firelight']['enabled'] = False
                    self.assertEqual(p, original)
