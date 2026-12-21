"""Window aurora settings and Scene studio round trips."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication

import scene_ui
import scenery
import util


class AuroraEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def editor(self, key, **kwargs):
        dialog = scene_ui.SceneDialog(None, scenery.BY_KEY[key], **kwargs)
        self.addCleanup(dialog.reject)
        return dialog

    def test_settings_are_bounded_and_only_for_windows(self):
        def settings(palette, strength):
            return scenery.settings(dict(scene='tower', animation=dict(
                aurora=palette, aurora_strength=strength)))

        self.assertEqual(scenery.settings(dict(scene='tower'))['aurora'], 0)
        self.assertEqual(settings(99, -1)['aurora'], len(scenery.AURORAS)-1)
        self.assertEqual(settings(99, -1)['aurora_strength'], 0)
        self.assertEqual(settings('bad', float('nan'))['aurora_strength'], .72)
        self.assertEqual(settings('bad', 2)['aurora'], 0)
        outdoor = scenery.settings(dict(scene='arches', animation=settings(1, 1)))
        self.assertNotIn('aurora', outdoor)
        self.assertNotIn('aurora_strength', outdoor)

    def test_independent_aurora_preview_save_edit_reset(self):
        d = self.editor('adobe')
        self.assertFalse(d.aurora_strength.isEnabled())
        d.aurora.setCurrentText('Violet')
        self.assertTrue(d.aurora_strength.isEnabled())
        self.assertFalse(d.intensity.isEnabled())
        d.aurora_strength.setValue(43)
        seed = d.seed
        d.variation.click()
        self.assertNotEqual(d.seed, seed)
        d.view.setCurrentText('Arctic lights')
        d.weather.setCurrentText('Snow')
        data = d.preview.project['clips'][0]['animation']
        self.assertEqual(data, d.room['clips'][0]['animation'])
        self.assertEqual((data['aurora'], data['aurora_strength']), (2, .43))
        self.assertEqual((data['view'], data['weather']), ('aurora', 1))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'snow.ember'
            util.savejson(path, d.room)
            saved = util.loadproject(path)['clips']
        edit = self.editor('adobe', clip=saved[0], layers=saved)
        self.assertEqual(edit.aurora.currentText(), 'Violet')
        self.assertEqual(edit.aurora_strength.value(), 43)
        edit.select(edit.spec, reset=True)
        self.assertEqual(edit.aurora.currentText(), 'Off')
        self.assertEqual(edit.aurora_strength.value(), 72)
        self.assertEqual(saved[0]['animation'], data)

    def test_switching_scenes_clears_aurora(self):
        d = self.editor('parlor')
        d.aurora.setCurrentText('Ice blue')
        self.assertEqual(d.clip['animation']['aurora'], 3)
        d.select(scenery.BY_KEY['tarn'])
        self.assertTrue(d.rows['aurora'][0].isHidden())
        self.assertTrue(d.rows['aurora_strength'][0].isHidden())
        self.assertNotIn('aurora', d.clip['animation'])
        d.select(scenery.BY_KEY['parlor'])
        self.assertFalse(d.rows['aurora'][0].isHidden())
        self.assertEqual(d.aurora.currentText(), 'Off')
