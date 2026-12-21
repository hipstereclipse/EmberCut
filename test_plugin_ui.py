"""Exercise the Studio plugin menu, edit history and workflow notifications."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QDialog, QFileDialog, QMenu, QMessageBox, QPlainTextEdit

import embercut
import util
from plugin_ui import PluginManager


class PluginStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.enterContext(patch.dict(os.environ, EMBERCUT_NO_PLUGINS='0'))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ('util.DATA', 'embercut.DATA'):
            self.enterContext(patch(name, self.folder))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('timeline.preview_data', return_value=None))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.prompt = self.enterContext(patch.object(QMessageBox, 'exec', return_value=0))
        self.studio = embercut.Studio()
        self.host = self.studio.plugins
        self.addCleanup(self.close_studio)

    def close_studio(self):
        self.studio.dirty = False
        self.studio.close()
        self.studio.deleteLater()
        QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()

    def test_example_menu_and_history(self):
        w = self.studio
        clip = dict(name='Picture', track='V1', duration=4, path=str(self.folder / 'shot.png'))
        w.switch(dict(util.baseproject(), clips=[dict(clip, start=0), dict(clip, start=4),
                      dict(clip, start=5, hidden=True), dict(clip, start=6, track='V2')],
                      markers=[2], mix={'V2': {'off': True}}))
        manager = PluginManager(w)
        manager.example.click()
        entry, = self.host.entries
        with patch.object(QDialog, 'exec', return_value=0):
            manager.view_code(entry)
        preview = manager.findChild(QPlainTextEdit)
        self.assertTrue(preview.isReadOnly())
        self.assertIn('def register(api)', preview.toPlainText())
        manager.toggle(entry)
        self.prompt.assert_called_once()
        self.assertFalse(entry.enabled)
        def approve(box):
            next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole).click()
        with patch.object(QMessageBox, 'exec', approve):
            manager.toggle(entry)
        self.assertTrue(entry.enabled)
        menu = w.findChild(QMenu, 'pluginsMenu')
        self.assertIsNotNone(menu)
        menu.aboutToShow.emit()
        label = next(iter(entry.commands.values()))
        action, = [a for a in menu.actions() if label in a.text()]
        action.trigger()
        self.assertCountEqual(w.timeline.p['markers'], [0, 2, 4])
        self.assertTrue(w.dirty)
        action.trigger()
        self.assertEqual(len(w.back), 1)
        w.undo()
        self.assertEqual(w.p['markers'], [2])
        self.assertFalse(w.dirty)
        w.redo()
        self.assertCountEqual(w.p['markers'], [0, 2, 4])
        manager.toggle(entry)
        self.assertFalse(entry.enabled)
        menu.aboutToShow.emit()
        self.assertFalse(any(label in a.text() for a in menu.actions()))

    def test_rejected_edit_restores_project_history_and_draft_timer(self):
        w = self.studio
        w.switch(util.baseproject())
        source = self.folder / 'rename.py'
        source.write_text("""
PLUGIN = {'api': 1, 'id': 'demo.rename', 'name': 'Rename', 'version': '1'}
def register(api):
    api.command('rename', 'Rename', lambda ctx: ctx.project.update(title='After'))
""", encoding='utf-8')
        self.host.install(source)
        entry, = self.host.entries
        self.host.enable(entry)
        w.command('marker')
        w.undo()
        w.autosave.stop()
        with patch.object(w, 'refresh', side_effect=[ValueError('rejected'), None]):
            with self.assertRaisesRegex(RuntimeError, 'rejected'):
                self.host.run(entry, 'rename')
        self.assertEqual(w.p, util.baseproject())
        self.assertFalse(w.autosave.isActive())
        self.assertFalse(w.dirty)
        self.assertFalse(w.back)
        w.redo()
        self.assertEqual(w.p['markers'], [0])

    def test_project_events_receive_independent_snapshots(self):
        observer = self.folder / 'observer.py'
        observer.write_text(r"""
import json
PLUGIN = {'api': 1, 'id': 'test.observer', 'name': 'Observer', 'version': '1.0'}

def record(event, ctx):
    with ctx.path.with_suffix('.jsonl').open('a', encoding='utf-8') as log:
        log.write(json.dumps([event, ctx.project['markers'], str(ctx.output)]) + '\n')
    ctx.project['markers'].clear()

def register(api):
    for event in ('project_opened', 'project_changed', 'project_saved', 'export_finished'):
        api.on(event, lambda ctx, event=event: record(event, ctx))
""", encoding='utf-8')
        self.host.install(observer)
        self.host.enable(self.host.entries[0])
        w = self.studio
        path = self.folder / 'Film.ember'
        title = dict(name='Title', track='T1', text='Film', start=0, duration=3)
        w.switch(dict(util.baseproject(), clips=[title]), path)
        w.seek(1)
        w.command('marker')
        self.assertTrue(w.save())
        self.assertEqual(util.loadproject(path)['markers'], [1])
        output = str(self.folder / 'Film.mp4')
        with patch.object(embercut.FormatDialog, 'exec', return_value=QDialog.Rejected):
            w.export()

        # Exercise the actual Qt job and completion signal. Only the file picker
        # and encoder are simulated, so a disconnected export cannot pass.
        def submit(dialog):
            dialog.submit()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
            self.app.processEvents()
            return dialog.result()

        with patch.object(embercut.FormatDialog, 'exec', submit), \
                patch.object(QFileDialog, 'getSaveFileName', return_value=(output, '')), \
                patch('engine.render') as render:
            w.export()
            # Export renders in the background; editing stays available meanwhile.
            self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
            self.app.processEvents()
            render.assert_called_once()
        log = path.with_suffix('.jsonl').read_text(encoding='utf-8')
        self.assertEqual([json.loads(line) for line in log.splitlines()], [
            ['project_opened', [], 'None'], ['project_changed', [1], 'None'],
            ['project_saved', [1], 'None'], ['export_finished', [1], output]])
        self.assertEqual(w.p['markers'], [1])
