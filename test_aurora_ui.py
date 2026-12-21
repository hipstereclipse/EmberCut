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

    def test_build_foreground_and_background_colors(self):
        import aurora_palette
        d = self.editor('adobe')
        builder = d.aurora_builder
        self.assertFalse(builder.isVisibleTo(d))
        d.aurora.setCurrentText('Polar spectrum')
        self.assertTrue(builder.isVisibleTo(d))
        self.assertEqual(builder.palette, aurora_palette.preset('Polar spectrum'))
        self.assertNotIn('aurora_colors', d.clip['animation'])
        # Rearranging any colour makes the palette Custom and stores it.
        builder.move('front', 0, 'front', 3)
        self.assertEqual(d.aurora.currentText(), 'Custom')
        stored = d.clip['animation']['aurora_colors']
        self.assertEqual(stored['front'], ['#2ee6ff', '#8a5bff', '#ff4fb8', '#3dff8a'])
        # Moving a colour to the other curtain keeps one on each.
        builder.move('back', 0, 'front', 0)
        self.assertEqual(len(builder.palette['front']), 4)
        builder.remove('back', 0)
        self.assertEqual(builder.palette['back'], ['#3dff8a'])
        builder.move('back', 0, 'front', 0)
        self.assertEqual(builder.palette['back'], ['#3dff8a'])
        builder.exchange()
        self.assertEqual(builder.palette['front'], ['#3dff8a'])
        builder.set_flow(2)
        self.assertEqual(d.clip['animation']['aurora_colors']['flow'], 2)
        # Restoring a preset's exact colours selects that preset again.
        builder.palette = aurora_palette.preset('Violet')
        builder.edited()
        self.assertEqual(d.aurora.currentText(), 'Violet')
        self.assertNotIn('aurora_colors', d.clip['animation'])
        # A saved custom arrangement reopens unchanged.
        builder.palette = dict(front=['#ffd84a', '#ff4a5a'], back=['#3d8aff'], crown='#ff3dd8', flow=1)
        builder.edited()
        saved = dict(d.clip['animation'])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'custom.ember'
            util.savejson(path, d.room)
            clips = util.loadproject(path)['clips']
        edit = self.editor('adobe', clip=clips[0], layers=clips)
        self.assertEqual(edit.aurora.currentText(), 'Custom')
        self.assertEqual(edit.aurora_builder.palette, saved['aurora_colors'])

    def test_loading_a_preset_leaves_no_stray_swatches(self):
        # Scene studio is modal, and a modal loop never runs deferred deletes,
        # so swatches replaced while loading must not stay on screen.
        import aurora_palette
        import aurora_ui
        import style
        presets = style.combo(list(aurora_palette.NAMES))
        builder = aurora_ui.AuroraBuilder(presets, wide=True)
        self.addCleanup(builder.close)
        builder.resize(900, 80)
        presets.setCurrentIndex(aurora_palette.NAMES.index('Ice blue'))
        builder.show()
        swatches = [w for w in builder.findChildren(aurora_ui._Swatch) if w.isVisible()]
        self.assertEqual(len(swatches), 3)
        self.assertEqual({w.layer for w in swatches}, {'front', 'back', 'crown'})
        builder.layout().activate()
        crown = next(w for w in swatches if w.layer == 'crown')
        # The swap button sits beside the crown swatch, not at the far edge.
        self.assertLess(builder.swap.x() - crown.geometry().right(), 20)

    def test_custom_settings_are_validated(self):
        import aurora_palette
        custom = aurora_palette.CUSTOM_INDEX
        def settings(colors):
            return scenery.settings(dict(scene='tower', animation=dict(aurora=custom, aurora_colors=colors)))
        good = dict(front=['#FFFFFF'], back=['#000000', '#123456'], crown='#abcdef', flow=1)
        self.assertEqual(settings(good)['aurora_colors']['front'], ['#ffffff'])
        for bad in (None, 'red', dict(good, front=[]), dict(good, back=['#fff']), dict(good, flow=3),
                    dict(good, front=['#ffffff']*5), dict(good, crown=None)):
            self.assertEqual(settings(bad)['aurora_colors'], aurora_palette.preset('Emerald'))
        self.assertNotIn('aurora_colors', scenery.settings(dict(scene='tower', animation=dict(aurora=1))))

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
