"""Updates against a throwaway installation and local Git repositories. No network."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import fetch_media
import update


def spec(data):
    return dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))


class UpdateCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        self.app, self.source = self.top / 'app', self.top / 'source'
        for target, name, value in ((update, 'ROOT', self.app), (update, 'STAGE', self.app / '.update'),
                                    (update, 'WINDOWS', False), (fetch_media, 'ROOT', self.app)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def put(self, root, files):
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def run_update(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = update.main(list(args))
        return code, out.getvalue()


class InstalledTests(UpdateCase):
    MEDIA = b'{"packs": {"rooms": {"files": {}}, "motion": {"files": {}}, "acoustic": {"files": {}}, "interiors": {"files": {}}}}'

    def setUp(self):
        super().setUp()
        old = {'a.py': b'old', 'same.py': b'same', 'retired.py': b'gone', 'media.json': self.MEDIA,
               'WinterHearth/one.ember': b'one', 'WinterHearth/two.ember': b'two'}
        self.put(self.app, {**old, 'windows/bin/light.dll': b'dll1', 'mine.txt': b'personal',
                            'windows/files.txt': ''.join(n + '\n' for n in old).encode(),
                            'windows/examples.json': json.dumps(
                                {n: spec(d)['sha256'] for n, d in old.items() if n.endswith('.ember')}).encode()})
        (self.app / 'WinterHearth/two.ember').write_bytes(b'edited by the user')
        self.new = {'a.py': b'new', 'same.py': b'same', 'fresh/b.py': b'b', 'media.json': self.MEDIA,
                    'WinterHearth/one.ember': b'one v2', 'WinterHearth/two.ember': b'two v2',
                    'windows/native/light.dll': b'dll2', 'windows/native/Embercut.exe': b'exe'}
        self.put(self.source, self.new)
        self.manifest()

    def manifest(self):
        self.put(self.source, {'windows/release.json': json.dumps(
            {'files': {n: spec(d) for n, d in self.new.items()}}).encode()})

    def snapshot(self):
        return {p.relative_to(self.app).as_posix(): p.read_bytes() for p in self.app.rglob('*')
                if p.is_file() and '.update' not in p.parts}

    def test_only_differences_are_installed(self):
        code, out = self.run_update('--from-dir', str(self.source))
        self.assertEqual(code, 0, out)
        files = self.snapshot()
        self.assertEqual(files['a.py'], b'new')
        self.assertEqual(files['fresh/b.py'], b'b')
        self.assertEqual(files['windows/bin/light.dll'], b'dll2')
        self.assertEqual(files['Embercut.exe'], b'exe')
        self.assertEqual(files['WinterHearth/one.ember'], b'one v2')
        self.assertEqual(files['WinterHearth/two.ember'], b'edited by the user')
        self.assertEqual(files['mine.txt'], b'personal')
        self.assertNotIn('retired.py', files)
        self.assertFalse((self.app / '.update').exists())
        code, out = self.run_update('--from-dir', str(self.source))
        self.assertEqual(code, 0, out)
        self.assertIn('up to date', out)
        self.assertEqual(self.snapshot(), files)

    def test_check_changes_nothing(self):
        before = self.snapshot()
        code, out = self.run_update('--check', '--from-dir', str(self.source))
        self.assertEqual(code, 0, out)
        self.assertIn('changed files', out)
        self.assertEqual(self.snapshot(), before)

    def test_bad_download_changes_nothing(self):
        before = self.snapshot()
        (self.source / 'a.py').write_bytes(b'bad')
        code, out = self.run_update('--from-dir', str(self.source))
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)

    def test_failure_partway_is_rolled_back(self):
        before = self.snapshot()
        copy, calls = shutil.copyfile, []
        def fail(src, dst):
            calls.append(dst)
            if len(calls) == 3:
                Path(dst).write_bytes(b'partial')
                raise OSError('disk full')
            return copy(src, dst)
        with patch.object(update.shutil, 'copyfile', fail):
            code, out = self.run_update('--from-dir', str(self.source))
        self.assertEqual(code, 1)
        self.assertIn('undone', out)
        self.assertEqual(self.snapshot(), before)

    def test_unsafe_names_are_refused(self):
        before = self.snapshot()
        self.new['../escape.py'] = b'x'
        self.manifest()
        code, _ = self.run_update('--from-dir', str(self.source))
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.top / 'escape.py').exists())

    def test_unknown_copy_is_left_alone(self):
        (self.app / 'windows/files.txt').unlink()
        code, out = self.run_update()
        self.assertEqual(code, 1)
        self.assertIn('no update information', out)


@unittest.skipUnless(shutil.which('git'), 'needs Git')
class GitTests(UpdateCase):
    def git(self, folder, *args):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com',
                   GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.com')
        subprocess.run(['git', *args], cwd=folder, env=env, check=True, capture_output=True)

    def commit(self, files, message):
        self.put(self.source, files)
        self.git(self.source, 'add', '-A')
        self.git(self.source, 'commit', '-qm', message)

    def setUp(self):
        super().setUp()
        self.source.mkdir()
        self.git(self.source, 'init', '-qb', 'main')
        self.commit({'.gitattributes': b'* -text\n', 'a.py': b'old\n', 'media.json': InstalledTests.MEDIA}, 'First')
        self.git(self.top, 'clone', '-q', str(self.source), 'app')
        patcher = patch.object(update, 'rebuild_window')
        self.rebuild = patcher.start()
        self.addCleanup(patcher.stop)

    def test_fast_forward(self):
        self.commit({'a.py': b'new\n'}, 'Second')
        code, out = self.run_update('--check')
        self.assertEqual(code, 0, out)
        self.assertIn('Second', out)
        self.assertEqual((self.app / 'a.py').read_bytes(), b'old\n')
        code, out = self.run_update()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.app / 'a.py').read_bytes(), b'new\n')
        self.rebuild.assert_called_once()
        self.assertIn('up to date', self.run_update()[1])

    def test_local_edits_survive(self):
        self.commit({'a.py': b'new\n'}, 'Second')
        (self.app / 'a.py').write_bytes(b'mine\n')
        code, out = self.run_update()
        self.assertEqual(code, 1)
        self.assertIn('a.py', out)
        self.assertEqual((self.app / 'a.py').read_bytes(), b'mine\n')


class MenuTests(unittest.TestCase):
    def test_check_reports_and_offers(self):
        import embercut
        import update_ui
        from PySide6.QtCore import QThreadPool
        from PySide6.QtWidgets import QMessageBox
        app = embercut.app_init()
        w = embercut.Studio()
        self.addCleanup(w.close)
        for available in (False, True):
            plan = dict(available=available, summary='1 new change', notes=['Better snow'])
            with (patch.object(update, 'check', return_value=plan),
                  patch.object(QMessageBox, 'information') as info,
                  patch.object(QMessageBox, 'exec', return_value=QMessageBox.Yes),
                  patch.object(update_ui, 'install') as install):
                w.command('update')
                QThreadPool.globalInstance().waitForDone()
                for _ in range(20):
                    app.processEvents()
                self.assertEqual(info.called, not available)
                self.assertEqual(install.called, available)
                self.assertIsNone(w.update_job)


if __name__ == '__main__':
    unittest.main()
