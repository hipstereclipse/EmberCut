"""Offline release installer tests. All archives and media are temporary fixtures."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import fetch_media


def spec(data):
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


class MediaSetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.zips = Path(temp.name).resolve()
        self.root = self.zips / 'repo'
        self.root.mkdir()
        self.room = self.root / 'library/props/room.mp4'
        self.proxy = self.root / 'library/proxies/props/room.mp4'
        self.music = self.root / 'library/concert/night.flac'
        self.packs = {}
        for key, path, data in [('rooms', self.room, b'room'), ('motion', self.proxy, b'preview'),
                                ('concert', self.music, b'music')]:
            name = path.relative_to(self.root).as_posix()
            archive = self.zips / (key + '.zip')
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr(name, data)
            self.packs[key] = dict(spec(archive.read_bytes()), files={name: spec(data)})
        self.enter_patch(patch.object(fetch_media, 'ROOT', self.root))
        self.enter_patch(patch.object(fetch_media, 'DEFAULT', ('rooms', 'motion')))
        self.network = self.enter_patch(patch.object(fetch_media, 'urlopen', side_effect=AssertionError))
        self.enter_patch(patch('sys.stdout', new_callable=io.StringIO))
        self.error = self.enter_patch(patch('sys.stderr', new_callable=io.StringIO))

    def enter_patch(self, p):
        self.addCleanup(p.stop)
        return p.start()

    def run_setup(self, *args):
        manifest = {'tag': 'test-v1', 'packs': self.packs}
        (self.root / 'media.json').write_text(json.dumps(manifest))
        return fetch_media.main(list(args))

    def test_offline_defaults_and_checks(self):
        self.assertEqual(self.run_setup('--check'), 1)
        self.assertFalse(self.room.parent.exists())
        self.assertEqual(self.run_setup('--from-dir', str(self.zips)), 0)
        self.assertEqual(self.room.read_bytes(), b'room')
        self.assertEqual(self.proxy.read_bytes(), b'preview')
        self.assertFalse(self.music.exists())
        self.assertEqual(self.run_setup('--check'), 0)
        self.assertEqual(self.run_setup('--all', '--check'), 1)
        self.assertEqual(self.run_setup('--all', '--from-dir', str(self.zips)), 0)
        self.assertEqual(self.music.read_bytes(), b'music')
        self.assertEqual(self.run_setup('--all'), 0)
        self.network.assert_not_called()

    def test_download_only_missing_pack_and_refresh_existing_proxy(self):
        self.proxy.parent.mkdir(parents=True)
        self.proxy.write_bytes(b'preview')
        os.utime(self.proxy, (100, 100))
        self.network.side_effect = [io.BytesIO((self.zips / 'rooms.zip').read_bytes())]
        self.assertEqual(self.run_setup(), 0)
        self.network.assert_called_once_with(fetch_media.RELEASES + '/test-v1/rooms.zip', timeout=90)
        self.assertGreaterEqual(self.proxy.stat().st_mtime_ns, self.room.stat().st_mtime_ns)

    def test_setup_can_mix_cached_and_downloaded_packs(self):
        data = self.zips / 'motion.zip'
        self.network.side_effect = [io.BytesIO(data.read_bytes())]
        data.unlink()
        self.run_setup('--check')
        self.assertEqual(fetch_media.main([], cache=self.zips), 0)
        self.network.assert_called_once_with(fetch_media.RELEASES + '/test-v1/motion.zip', timeout=90)
        self.assertEqual(self.run_setup('--check'), 0)

    def test_modified_file_is_preserved(self):
        self.room.parent.mkdir(parents=True)
        self.room.write_bytes(b'mine')
        self.assertEqual(self.run_setup('--from-dir', str(self.zips)), 1)
        self.assertIn('Move this file aside', self.error.getvalue())
        self.assertEqual(self.room.read_bytes(), b'mine')

    def test_archive_and_individual_file_are_both_verified(self):
        pack = self.packs['rooms']
        digest = pack['sha256']
        pack['sha256'] = '0' * 64
        self.assertEqual(self.run_setup('--from-dir', str(self.zips)), 1)
        self.assertFalse(self.room.parent.exists())
        pack['sha256'] = digest
        pack['files']['library/props/room.mp4'] = spec(b'fake')
        self.assertEqual(self.run_setup('--from-dir', str(self.zips)), 1)
        self.assertEqual(list(self.room.parent.iterdir()), [])

    def test_reject_unsafe_paths_and_symlinks(self):
        for name in ('../escape', r'\escape', 'C:escape', r'library\..\escape', str(self.zips / 'escape')):
            with self.assertRaises(ValueError):
                fetch_media.destination(name)
        try:
            (self.root / 'library').symlink_to(self.zips, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, 'winerror', None) != 1314:
                raise
            return  # Windows can require special privileges to create links.
        self.assertEqual(self.run_setup('--from-dir', str(self.zips)), 1)
        self.assertFalse((self.zips / 'props').exists())

    def test_only_extract_manifest_members(self):
        archive = self.zips / 'rooms.zip'
        with zipfile.ZipFile(archive, 'a') as z:
            z.writestr('../escape', b'unlisted')
            z.writestr('extra', b'unlisted')
        self.packs['rooms'].update(spec(archive.read_bytes()))
        self.assertEqual(self.run_setup('--from-dir', str(self.zips)), 0)
        self.assertFalse((self.root / 'extra').exists())
        self.assertFalse((self.zips / 'escape').exists())


if __name__ == '__main__':
    unittest.main()
