"""Replay generated artwork locally without calling a provider or storing prompts."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import base64
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QBuffer, QIODevice, QSettings, Qt, QThreadPool
from PySide6.QtGui import QImage, QImageWriter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox

import backgrounds
import creator
import embercut
import gemini
import timeline
import util
import weather


class GeneratedBackgrounds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.root))
        self.enterContext(patch('creator.Creator.preview'))
        self.enterContext(patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes))
        self.post = self.enterContext(patch('creator.requests.post'))
        self.frame = QImage(128, 72, QImage.Format_RGB32)
        self.frame.fill(Qt.blue)
        self.addCleanup(self.flush)

    def flush(self):
        self.assertTrue(QThreadPool.globalInstance().waitForDone(8000))
        self.app.processEvents()

    def generate(self, provider='OpenAI', fmt='PNG'):
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        self.assertTrue(self.frame.save(buf, fmt))
        data = base64.b64encode(buf.data()).decode()
        inline = dict(mimeType='image/'+fmt.lower(), data=data)
        self.post.return_value.status_code = 200
        self.post.return_value.json.return_value = (
            dict(data=[dict(b64_json=data)]) if provider == 'OpenAI' else
            dict(candidates=[dict(content=dict(parts=[dict(inlineData=inline)]))]))
        session = dict(gemini.defaults(), key='private-session-key')
        editor = creator.Creator(None, session, util.baseproject(), session, provider)
        self.addCleanup(editor.deleteLater)
        editor.theme.setCurrentText('Night train')
        editor.prompt.setPlainText('Private generation request')
        editor.motion.setCurrentText('Pull out')
        editor.effect.setCurrentText('Snow')
        editor.length.setValue(37)
        editor.ai('art')
        self.flush()
        self.assertEqual(editor.result(), QDialog.Accepted, editor.status.text())
        return editor.result_clip

    def test_generators_keep_reusable_controls_without_prompts_or_credentials(self):
        originals = [self.generate(), self.generate('Gemini', 'JPEG')]
        self.assertEqual(self.post.call_count, 2)
        backgrounds._read.cache_clear()
        self.assertEqual(len(backgrounds.catalog()), 2)
        names = {c['path'] for c in originals}
        self.assertEqual(set(backgrounds.window_images()), names)
        for item in backgrounds.catalog():
            p = item.project()
            clip = p['clips'][0]
            self.assertIn(clip['path'], names)
            self.assertEqual((clip['duration'], clip['motion'], clip['effect']), (37, 'Pull out', 'Snow'))
            self.assertEqual(p['prompt'], '')
            p['clips'].clear()
            self.assertEqual(len(item.project()['clips']), 1)
        for file in (self.root/'backgrounds').glob('*.json'):
            text = file.read_text()
            self.assertNotIn('Private generation request', text)
            self.assertNotIn('private-session-key', text)
            self.assertEqual(set(json.loads(text)), {'theme', 'ratio', 'duration', 'motion', 'effect'})
        self.assertEqual(self.post.call_count, 2)

    def test_earlier_generations_ignore_unrelated_broken_and_missing_files(self):
        for name in ('Scene 04f2ac.png', 'Title 04f2ac.png', 'Scene personal.png', 'arbitrary.jpg'):
            self.assertTrue(self.frame.save(str(self.root/name)))
        (self.root/'Gemini scene abcdef.jpg').write_bytes(b'not an image')
        (self.root/'Scene 123456.png').symlink_to(self.root/'arbitrary.jpg')
        item, = backgrounds.catalog()
        self.assertEqual(item.poster.name, 'Scene 04f2ac.png')
        self.assertEqual(item.project()['clips'][0]['duration'], 16)
        item.poster.unlink()
        self.assertIsNone(item.project())
        self.assertFalse(backgrounds.catalog())

    @unittest.skipUnless(b'webp' in map(bytes, QImageWriter.supportedImageFormats()), 'WebP plugin')
    def test_gemini_webp_keeps_original_and_caches_compatible_window_copy(self):
        clip = self.generate('Gemini', 'WEBP')
        path, = backgrounds.window_images()
        self.assertTrue(path.endswith('.png'))
        self.assertEqual(str(backgrounds.window_source(path)), clip['path'])
        self.assertFalse(Path(path).exists())
        self.assertEqual(weather._custom(path), path)
        self.assertEqual(QImage(path).size(), self.frame.size())
        modified = Path(path).stat().st_mtime_ns
        self.assertEqual(backgrounds.prepare_window(path), path)
        self.assertEqual(Path(path).stat().st_mtime_ns, modified)
        item, = backgrounds.catalog()
        self.assertEqual(item.project()['media'], [clip['path']])

    def test_start_add_favorite_and_undo_refresh_in_running_editor(self):
        self.enterContext(patch('timeline.preview_data', return_value=None))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.enterContext(patch('player.Transport.seek'))
        settings = QSettings(str(self.root/'test.ini'), QSettings.IniFormat)
        self.enterContext(patch('scene_start.QSettings', return_value=settings))
        w = embercut.Studio()
        w.autosave.blockSignals(True)
        w.resize(1024, 680)
        w.show()
        page = w.start_page
        try:
            self.assertFalse(page.backgrounds)
            clip = self.generate()
            page.prepare(False)
            self.app.processEvents()
            self.assertLessEqual(w.width(), 1024)
            page.search.setText('unrelated query')
            page.filters.button(4).click()
            card, = page.matches
            self.assertEqual(page.search.text(), '')
            card.star.click()
            card.click()
            self.assertEqual(w.p['clips'][0]['path'], clip['path'])
            self.assertEqual(w.p['prompt'], '')
            original = deepcopy(w.p)
            w.add_scene()
            page.filters.button(3).click()
            self.assertEqual(page.matches, [card])
            card.click()
            self.assertEqual(w.p['clips'][1]['start'], 37)
            w.undo()
            self.assertEqual(w.p, original)
            self.assertEqual(self.post.call_count, 1)
        finally:
            w.dirty = False
            w.close()
            timeline._envelopes.waitForDone(5000)
            self.flush()
            w.deleteLater()

    def test_original_room_window_collection_reopens_selected_artwork(self):
        path = self.generate('Gemini', 'JPEG')['path']
        clip = dict(room='room', start=0, duration=16)
        self.enterContext(patch('weather.compose', return_value=self.frame))
        d = weather.WeatherDialog(None, clip, background=True)
        d.collection.setCurrentText(backgrounds.GROUP)
        self.assertTrue(d.tiles[path].isChecked())
        self.assertEqual(d.settings()['custom'], path)
        self.assertEqual(d.settings()['view'], 'custom')
        d.apply.click()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertNotIn('window', clip)
        reopened = weather.WeatherDialog(None, dict(clip, window=d.settings()))
        self.assertEqual(reopened.collection.currentText(), backgrounds.GROUP)
        self.assertTrue(reopened.tiles[path].isChecked())
        reopened.reset()
        self.assertEqual(reopened.settings(), weather.DEFAULTS)
        reopened.reject()
        d.deleteLater()
        reopened.deleteLater()

    @unittest.skipUnless(hasattr(embercut.Studio, 'gallery'), 'Scene gallery edition')
    def test_room_thumbnail_selects_saved_image_before_applying(self):
        import scene_ui
        import scenery
        self.enterContext(patch.object(scene_ui.ScenePreview, '_start'))
        render = self.enterContext(patch.object(scene_ui.scenery_native, 'Preview'))
        render.return_value.frame.return_value = self.frame
        path = self.generate()['path']
        scene = scenery.BY_KEY['keep']
        clip = scene.clip()
        d = scene_ui.SceneDialog(None, scene, clip=clip)
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        d.resize(1004, 630)
        d.show()
        self.flush()
        i = d.view.findData(path)
        self.assertGreater(i, 0)
        item = d.outside.item(i)
        p = d.outside.visualItemRect(item).center()
        QTest.mouseClick(d.outside.viewport(), Qt.LeftButton, Qt.NoModifier, p)
        self.flush()
        self.flush()
        self.assertEqual(d.clip['animation']['view'], path)
        self.assertEqual(d.preview.project['clips'][0]['animation']['view'], path)
        self.assertEqual(clip['animation']['view'], 'original')
        self.assertTrue(d.submit.isEnabled())
        d.submit.click()
        self.assertEqual(d.result(), QDialog.Accepted)


if __name__ == '__main__':
    unittest.main()
