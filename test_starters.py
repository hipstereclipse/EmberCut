"""Catalog access is lightweight and each selection owns its editable layers."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest
from unittest.mock import patch

import starters
import util


class StarterTests(unittest.TestCase):
    def test_classics(self):
        with patch.object(util, 'stock', side_effect=AssertionError('catalog loaded stock')):
            entries = {s.key: s for s in starters.catalog(False)}
        self.assertEqual(set(entries), {'room', 'cabin', 'aurora', 'dawn', 'peaks', 'rose'})
        for key, item in entries.items():
            self.assertTrue(item.poster.is_file())
            project = item.project()
            base = project['clips'][0]
            self.assertEqual(base['track'], 'V1')
            self.assertIn(base['path'], project['media'])
            if key in ('room', 'cabin'):
                self.assertTrue(item.fireplace)
                self.assertEqual([c['track'] for c in project['clips']], ['V1','A1','T1','T1','T1'])
                project['clips'][2]['wood'] = 'empty'
                self.assertNotEqual(item.project()['clips'][2]['wood'], 'empty')
            else:
                self.assertEqual(base['duration'], 16)
                self.assertTrue(base['path'].endswith(key+'.mp4'))

    @unittest.skipUnless((util.ROOT/'scenery.py').is_file(), 'Classic edition')
    def test_full_catalog(self):
        import scenery
        entries = starters.originals(True)
        self.assertEqual(len({s.key for s in entries}), 82)
        self.assertEqual({item.spec for item in entries if item.spec}, set(scenery.SCENES))
        for item in entries:
            if not item.spec:
                continue
            self.assertTrue(item.poster.is_file())
            self.assertIn(item.name.casefold(), item.keywords)
            self.assertIn(scenery.WEATHER[item.spec.weather].casefold(), item.keywords)
            base, *layers = item.project()['clips']
            if item.fireplace:
                sound, insert = layers
                self.assertEqual(sound['track'], 'A1')
                self.assertEqual(scenery.room_layers(base, layers), [insert])
                self.assertNotEqual(base['scene_id'], item.project()['clips'][0]['scene_id'])
            else:
                self.assertEqual(base, item.spec.clip())
                self.assertFalse(layers)

    def test_combined_collection(self):
        with patch.object(util, 'stock', side_effect=AssertionError('catalog loaded stock')):
            entries = starters.catalog(True)
        self.assertEqual(len({s.key for s in entries}), len(entries))
        self.assertEqual(tuple(s for s in entries if not s.layered), starters.originals(True))
        self.assertGreaterEqual(sum(s.layered for s in entries), 30)

    @unittest.skipUnless((util.ROOT/'scenery.py').is_file(), 'Classic edition')
    def test_paired_estate_rooms(self):
        import scenery
        import window_view
        rooms = {s.key: s for s in starters.originals(True) if 'private estate' in s.keywords}
        estates = ('como', 'alpine', 'sur', 'kyoto', 'paris')
        self.assertEqual(len(rooms), 2 * len(estates))
        for i, (site, style) in enumerate(zip(estates, ('oval', 'slipper', 'travertine', 'ofuro', 'clawfoot'))):
            for offset, (suffix, group, effect) in enumerate((
                    ('kitchen', 'Kitchens', 'Steam'), ('bath', 'Bathrooms', 'Water ripples'))):
                item = rooms[site+suffix]
                with self.subTest(room=item.key):
                    spec = item.spec
                    self.assertEqual((spec.index, item.group, spec.primary), (67+2*i+offset, group, effect))
                    self.assertIn(spec.index, scenery.WINDOW_IDS)
                    self.assertNotIn(spec.key, window_view.VIEWS)
                    self.assertTrue(spec.uses_seed)
                    self.assertFalse(item.fireplace)
                    self.assertIn(site, item.keywords)
                    if suffix == 'bath':
                        self.assertIn('tub', item.keywords)
                        self.assertIn(style, item.keywords)
                    clip, = item.project()['clips']
                    self.assertEqual(clip['animation']['view'], 'original')
                    self.assertGreater(clip['animation']['strength'], 0)
