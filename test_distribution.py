"""Offline checks for the source checkout and the downloadable examples."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import fetch_media
import util


class DistributionTests(unittest.TestCase):
    def setUp(self):
        packs = json.loads((util.ROOT / 'media.json').read_text())['packs']
        self.core = {p for key in fetch_media.DEFAULT for p in packs[key]['files']}
        self.all_files = [p for pack in packs.values() for p in pack['files']]

    def test_media_catalogue(self):
        rows = json.loads((util.LIB / 'index.json').read_text())
        paths = {'library/' + row['file'] for row in rows}
        self.assertEqual(len(paths), len(rows))
        self.assertEqual(len(set(self.all_files)), len(self.all_files))
        self.assertFalse(paths.difference(self.all_files))
        self.assertTrue(paths.intersection(self.core))

    def test_examples_use_core_assets(self):
        import firelight, flight, props
        projects = [props.winter_scene(), props.winter_scene(cabin=True),
                    util.demo(), firelight.example(), flight.example()]
        examples = list(util.EXAMPLE.glob('*.ember'))
        self.assertGreaterEqual(len(examples), 5)
        projects.extend(util.loadproject(path) for path in examples)
        for p in projects:
            with self.subTest(project=p['title']):
                for path in p['media'] + [c['path'] for c in p['clips'] if c.get('path')]:
                    relative = str(Path(path).relative_to(util.ROOT))
                    if relative.startswith(('library/', 'WinterHearth/')):
                        self.assertIn(relative, self.core)
                    else:
                        self.assertTrue(Path(path).is_file(), relative)

    def test_bundled_project_rejects_escaping_paths(self):
        bad = {'clips': [], 'media': ['../../unrelated.mp4']}
        with patch.object(Path, 'read_text', return_value=json.dumps(bad)):
            with self.assertRaises(ValueError):
                util.loadproject(util.EXAMPLE / 'invalid.ember')
