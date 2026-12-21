"""Offline checks for the source checkout and the downloadable examples."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import fetch_media
import util


def project_text(data):
    """Replace only the project file's text. Modules imported lazily still read their own data."""
    read = Path.read_text
    def text(self, *args, **kwargs):
        return json.dumps(data) if self.suffix == '.ember' else read(self, *args, **kwargs)
    return patch.object(Path, 'read_text', text)


class DistributionTests(unittest.TestCase):
    def setUp(self):
        packs = json.loads((util.ROOT / 'media.json').read_text(encoding='utf-8'))['packs']
        self.core = {p for key in fetch_media.DEFAULT for p in packs[key]['files']}
        self.all_files = [p for pack in packs.values() for p in pack['files']]

    def test_media_catalogue(self):
        rows = json.loads((util.LIB / 'index.json').read_text(encoding='utf-8'))
        paths = {'library/' + row['file'] for row in rows}
        self.assertEqual(len(paths), len(rows))
        self.assertEqual(len(set(self.all_files)), len(self.all_files))
        self.assertFalse(paths.difference(self.all_files))
        self.assertTrue(paths.intersection(self.core))

    def test_examples_use_core_assets(self):
        import firelight, flight, props, scenery
        projects = [props.winter_scene(), props.winter_scene(cabin=True),
                    util.demo(), firelight.example(), flight.example(), scenery.sampler()]
        examples = list(util.EXAMPLE.glob('*.ember'))
        self.assertGreaterEqual(len(examples), 12)
        projects.extend(util.loadproject(path) for path in examples)
        for p in projects:
            with self.subTest(project=p['title']):
                for path in p['media'] + [c['path'] for c in p['clips'] if c.get('path')]:
                    relative = Path(path).relative_to(util.ROOT).as_posix()
                    if relative.startswith(('library/', 'WinterHearth/')):
                        self.assertIn(relative, self.core)
                    else:
                        self.assertTrue(Path(path).is_file(), relative)

    def test_bundled_project_rejects_escaping_paths(self):
        for path in ('../../unrelated.mp4', '../hearth/unknown.png',
                     '../scenes/unknown.png', '../scenes/../util.py'):
            bad = {'clips': [], 'media': [path]}
            with project_text(bad):
                with self.assertRaises(ValueError):
                    util.loadproject(util.EXAMPLE / 'invalid.ember')

    def test_scene_and_transition_examples(self):
        import engine, transitions, transition_fx
        sampler = util.loadproject(util.EXAMPLE / 'Embercut-by-Firelight.ember')
        self.assertEqual(engine.length(sampler), 48)
        self.assertEqual(sum(c['track'] == 'V1' for c in sampler['clips']), 12)
        reel = util.loadproject(util.EXAMPLE / 'Twelve-Transitions.ember')
        self.assertEqual(engine.length(reel), 26)
        joins = transitions.joins(reel)
        self.assertEqual(len(joins), 12)
        self.assertEqual({join.settings['kind'] for join in joins.values()}, set(transition_fx.STYLES))

    def test_bundled_mantels_are_portable(self):
        media = [f'../hearth/{key}.png' for key in ('timber', 'marble', 'walnut')]
        with project_text(dict(clips=[], media=media)):
            project = util.loadproject(util.EXAMPLE / 'mantels.ember')
        self.assertEqual(project['media'], [str((util.EXAMPLE / name).resolve()) for name in media])
