"""Check that the gallery exposes usable scene controls and complete compositions."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest
from unittest.mock import patch

import behavior
import prop_cues
import room_fire
import room_gallery
import room_life
import room_starters
import rug
import scene_recipes
import scene_timing
import scenery
import starter_details


class StarterDetails(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = {c.key.removeprefix('mix_'): c for c in scene_recipes.catalog()}

    def test_photo_coverage_and_sound_ownership(self):
        self.assertEqual({c.spec.key for c in self.cards.values()}, scenery.BY_KEY.keys())
        for key, card in self.cards.items():
            base, *layers = card.project()['clips']
            for layer in layers:
                if layer['track'].startswith('A'):
                    self.assertEqual(layer['scene_id'], base['scene_id'], key)
                    self.assertTrue('pan' in layer['spatial'] or 'pan' in layer.get('keyframes', {}), key)
                if layer.get('outside'):
                    self.assertEqual(layer['outside_scene'], base['scene_id'], key)

    def test_timed_actions_and_textiles(self):
        for key, entries in starter_details.CUES.items():
            clips = self.cards[key].project()['clips']
            for item, actions in entries.items():
                obj = next(c for c in clips if c.get('prop')=='atelier-'+item)
                cues = prop_cues.cues(obj)
                self.assertEqual([(r['start'],r['state']) for r in cues], list(actions), key)
                self.assertTrue(all(r['start']+r['duration'] <= obj['duration'] for r in cues))
        for key, expected in starter_details.RUGS.items():
            floor = rug.state(self.cards[key].project()['clips'][0])
            self.assertTrue(floor['enabled'], key)
            self.assertEqual((floor['design'], floor['material']), expected, key)

    def test_camera_and_audio_curves_return_home(self):
        for key in starter_details.LIGHT:
            base, *layers = self.cards[key].project()['clips']
            for clip in (base, layers[-1]):
                for curve in clip['keyframes'].values():
                    self.assertEqual(curve[0]['value'], curve[-1]['value'], key)
                    self.assertNotEqual(curve[0]['value'], curve[1]['value'], key)
                    self.assertEqual(curve[-1]['time'], base['duration'], key)

    def test_burn_follows_scene_length(self):
        for key in starter_details.BURNS:
            p = self.cards[key].project()
            length = p['clips'][0]['duration']
            for scene in (p, scene_timing.extend_scene(p, 0, length+120)):
                base, bed, fire = scene['clips'][:3]
                self.assertEqual(base['duration'], bed['duration'])
                self.assertAlmostEqual(behavior.burn_times(fire['burn'])[-1], bed['duration'])

    def test_room_burn_and_pet_cues_fit_opening_shot(self):
        for key in ('fireplace', 'retreat'):
            room = room_starters.make(key)
            self.assertTrue(room_fire.visible(room, 480, 270), key)
            fire = next(o['fire'] for o in room['objects'] if 'fire' in o)
            self.assertAlmostEqual(behavior.burn_times(fire['burn'])[-1], 12)
        for key, (_, group, *_) in room_starters.STARTERS.items():
            if group == 'Pets & wildlife':
                room = room_starters.make(key)
                self.assertTrue(room_life.has_cues(room), key)
                for obj in room['objects']:
                    for cue in room_life.cues(obj):
                        self.assertLessEqual(cue['start']+cue['duration'], 12, key)

    def test_bundled_room_previews_and_stale_fallback(self):
        room_gallery.poster.cache_clear()
        self.addCleanup(room_gallery.poster.cache_clear)
        with patch.object(room_gallery, 'preview') as render:
            for key in room_starters.STARTERS:
                image = room_gallery.poster(key)
                render.assert_not_called()
                self.assertEqual((image.width(),image.height()), (480,270), key)
            room_gallery.poster.cache_clear()
            with patch.object(room_gallery, 'layout_id', return_value='new camera'):
                room_gallery.poster('sunburst')
                render.assert_called_once()
