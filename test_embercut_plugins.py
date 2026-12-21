"""Contract tests for Python plugins. Never scan the user's real plugin folder."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from embercut_plugins import PluginHost
import util


HEADER = """PLUGIN = {'api': 1, 'id': 'demo.tool', 'version': '1', 'name': 'Test'}
from pathlib import Path
log = Path(__file__).with_suffix('.log')
def record(value):
    with log.open('a', encoding='utf-8') as out:
        out.write(value + '\\n')
"""

PLUGIN = HEADER + """
record('loaded')
def register(api):
    assert api.version == 1
    api.command('run', 'Run', lambda ctx: record(ctx.project['title']))
    return lambda: record('closed')
"""


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.root / 'data'))
        self.enterContext(patch.dict(os.environ, EMBERCUT_NO_PLUGINS='0'))
        self.window = Mock(p=util.baseproject('Cut'), idx=-1, path=None, t=0)
        self.host = self.new_host()
        self.folder = self.host.folder
        self.folder.mkdir(parents=True)

    def new_host(self):
        host = PluginHost(self.window)
        self.addCleanup(host.close)
        host.rescan()
        return host

    def install(self, text=PLUGIN, name='one.py'):
        source = self.root / name
        source.write_text(text, encoding='utf-8')
        path = self.host.install(source)
        return next(e for e in self.host.entries if e.path == path)

    def test_explicit_approval_reload_disable_and_cleanup(self):
        entry = self.install()
        log = entry.path.with_suffix('.log')
        self.assertFalse(entry.enabled)
        self.assertFalse(log.exists())
        self.host.enable(entry)
        module = entry._module
        self.host.rescan()
        self.host.run(entry, 'run')
        self.host.close()
        self.assertNotIn(module, sys.modules)
        second = self.new_host()
        restored, = second.entries
        self.assertTrue(restored.enabled)
        second.disable(restored)
        with self.assertRaises(ValueError):
            second.run(restored, 'run')
        self.assertFalse(self.new_host().entries[0].enabled)
        self.assertEqual(log.read_text().splitlines(), ['loaded', 'Cut', 'closed', 'loaded', 'closed'])

    def test_review_exact_source_even_if_file_changes_after_scan(self):
        entry = self.install()
        new = PLUGIN.replace('loaded', 'edited')
        entry.path.write_text(new)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.host.enable(entry)
        log = entry.path.with_suffix('.log')
        self.assertFalse(log.exists())
        self.host.rescan()
        self.host.enable(self.host.entries[0])
        entry.path.write_text(PLUGIN)
        self.host.rescan()
        fresh, = self.host.entries
        self.assertFalse(fresh.enabled)
        self.assertIn('changed', fresh.error)
        self.assertEqual(log.read_text().splitlines(), ['edited', 'closed'])
        self.host.enable(fresh)
        entry.path.unlink()
        self.host.rescan()
        self.assertFalse(self.host.entries)
        self.assertEqual(log.read_text().splitlines()[-2:], ['loaded', 'closed'])

    def test_incompatible_malformed_and_duplicate_plugins_never_execute(self):
        entry = self.install()
        with self.assertRaises(ValueError):
            self.install(PLUGIN, 'two.py')
        with self.assertRaises(FileExistsError):
            self.install(PLUGIN.replace('demo.tool', 'another.tool'))
        for i, code in enumerate([PLUGIN, 'syntax error', PLUGIN.replace("'api': 1", "'api': 2"),
                                  PLUGIN.replace("'name': 'Test'", "'name': record('bad')")]):
            (self.folder / f'{i}.py').write_text(code)
        self.host.rescan()
        self.assertEqual(len(self.host.entries), 5)
        for invalid in self.host.entries:
            self.assertTrue(invalid.error)
            self.assertFalse(invalid.id)
            with self.assertRaises(ValueError):
                self.host.enable(invalid)
        self.assertFalse(any(self.folder.glob('*.log')))
        self.assertEqual(entry.path.read_text(), PLUGIN)

    def test_registration_is_atomic(self):
        for line in ("api.command('run', 'Again', print)", "api.on('typo', print)",
                     "api.command('bad', 'Bad', lambda: None)", "raise SystemExit(1)"):
            with self.subTest(line=line):
                (self.folder / 'tool.py').write_text(PLUGIN.replace('    return lambda:', f'    {line}\n    return lambda:'))
                self.host.rescan()
                entry, = self.host.entries
                with self.assertRaises(RuntimeError):
                    self.host.enable(entry)
                self.assertFalse(entry.commands)
                self.assertFalse(entry.enabled)
                self.assertTrue(entry.error)
                self.assertFalse(self.host._settings.exists())

    def test_safe_mode_and_malformed_approvals(self):
        entry = self.install()
        self.host.enable(entry)
        self.host.close()
        with patch.dict(os.environ, EMBERCUT_NO_PLUGINS='1'):
            paused = self.new_host()
            self.assertFalse(paused.entries[0].enabled)
            self.assertTrue(paused.error)
            with self.assertRaises(ValueError):
                paused.enable(paused.entries[0])
            paused.disable(paused.entries[0])
        self.assertFalse(self.new_host().entries[0].enabled)
        self.host._settings.write_text('not json')
        self.host.rescan()
        self.assertTrue(self.host.error)
        self.assertFalse(self.host.entries[0].enabled)

    def test_failed_startup_can_be_disabled(self):
        entry = self.install(PLUGIN + """
if log.with_suffix('.flag').exists():
    raise ImportError('unavailable')
""")
        self.host.enable(entry)
        self.host.close()
        entry.path.with_suffix('.flag').touch()
        self.host.rescan()
        broken, = self.host.entries
        self.assertIn('unavailable', broken.error)
        self.assertTrue(broken.approved)
        self.assertFalse(broken.enabled)
        self.host.disable(broken)
        self.host.rescan()
        self.assertFalse(self.host.entries[0].error)

    def test_listener_failure_does_not_break_other_plugins_or_repeat(self):
        first = self.install(HEADER + """
def broken(ctx):
    record('called')
    ctx.project['title'] = 'Lost'
    raise RuntimeError('broken')
def register(api):
    api.on('project_saved', broken)
""")
        self.host.enable(first)
        second = self.install(HEADER.replace('demo.tool', 'demo.other') + """
def register(api):
    api.on('project_saved', lambda ctx: record(ctx.project['title']))
""", 'two.py')
        self.host.enable(second)
        for _ in range(2):
            self.host.emit('project_saved')
        self.assertEqual(first.path.with_suffix('.log').read_text().splitlines(), ['called'])
        self.assertIn('broken', first.error)
        self.assertEqual(second.path.with_suffix('.log').read_text().splitlines(), ['Cut', 'Cut'])
        self.assertEqual(self.window.p['title'], 'Cut')

    def test_bad_edits_and_callback_exceptions_leave_no_history(self):
        entry = self.install(HEADER + """
def fail(ctx):
    ctx.project['clips'].clear()
    raise RuntimeError('canceled')
def register(api):
    api.command('fail', 'Fail', fail)
    api.command('track', 'Track', lambda c: c.selected_clip.update(track='X1'))
    api.command('nan', 'NaN', lambda c: c.project.update(markers=[float('nan')]))
    api.command('late', 'Late', lambda c: c.selected_clip.update(start=43200))
    api.command('bad', 'Bad', lambda c: c.project.update(media=[{}]))
    api.command('speed', 'Speed', lambda c: c.selected_clip.update(speed=0))
    api.command('cuts', 'Cuts', lambda c: c.selected_clip.update(cuts=['invalid']))
    api.command('set', 'Set', lambda c: c.selected_clip.update(volume=.5))
""")
        self.host.enable(entry)
        self.window.p = util.demo()
        self.window.idx = 1
        original = deepcopy(self.window.p)
        for key in ('fail', 'track', 'nan', 'late', 'bad', 'speed', 'cuts'):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                self.host.run(entry, key)
            self.window.commit.assert_not_called()
            self.assertEqual(self.window.p, original)
        self.host.run(entry, 'set')
        changed = deepcopy(original)
        changed['clips'][1]['volume'] = .5
        self.window.commit.assert_called_once_with(changed, 1)

    def test_navigation_has_no_history(self):
        entry = self.install(HEADER + """
def jump(ctx):
    ctx.selected_index = 1
    ctx.playhead = ctx.duration / 2
    ctx.notify(ctx.selected_clip['name'])
def register(api):
    api.command('jump', 'Jump', jump)
""")
        self.host.enable(entry)
        self.window.p = util.demo()
        self.host.run(entry, 'jump')
        self.window.timeline.select_clip.assert_called_once_with(1)
        self.window.seek.assert_called_once_with(240)
        self.window.commit.assert_not_called()
        self.assertIn('Quiet Hearth', self.window.note.call_args.args[0])
