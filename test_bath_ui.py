"""Estate scene controls, previews and portable clip settings."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QRect, QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QPushButton

import controls
import embercut
import scene_ui
import scenery
import util


class EstateControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.enterContext(patch.object(scene_ui.ScenePreview, '_start'))
        self.renderer = self.enterContext(patch.object(scene_ui.scenery_native, 'Preview'))
        self.renderer.return_value.frame.return_value = QImage(160, 90, QImage.Format_RGB32)

    def flush(self):
        for _ in range(2):
            self.assertTrue(QThreadPool.globalInstance().waitForDone(8000))
            self.app.processEvents()

    def editor(self, key, clip=None):
        d = scene_ui.SceneDialog(None, scenery.BY_KEY[key], clip=clip)
        self.addCleanup(d.deleteLater)
        self.addCleanup(self.flush)
        self.addCleanup(d.reject)
        d.show()
        self.flush()
        return d

    def test_defaults_and_bounded_values_are_scene_specific(self):
        for scene in scenery.SCENES:
            data = scene.clip()['animation']
            self.assertEqual('steam_seconds' in data, scene.group in ('Kitchens', 'Bathrooms'))
            self.assertEqual('tub_finish' in data, scene.group == 'Bathrooms')
            if scene.tub:
                self.assertEqual(data['steam_seconds'], 0)
                self.assertEqual((data['steam'], data['reflection']), (.22, .66))
                self.assertEqual(data['atmosphere'], .15 if scene.key == 'kyotobath' else .27)
            elif scene.kitchen:
                self.assertEqual((data['strength'], data['steam_seconds']), (.35, 0))
        edits = dict(tub_finish=50, water_tint=-1, bubble_style=7, steam=float('nan'),
                     reflection=99, steam_seconds=99999)
        bath = scenery.settings(dict(scene='comobath', animation=edits))
        self.assertEqual((bath['tub_finish'], bath['water_tint'], bath['bubble_style']), (3, 0, 2))
        self.assertEqual((bath['steam'], bath['reflection']), (.22, 1))
        self.assertEqual(bath['steam_seconds'], 43200)
        self.assertEqual(scenery.settings(dict(scene='comobath', animation={'steam_seconds': -3}))['steam_seconds'], 0)
        kitchen = scenery.settings(dict(scene='kyotokitchen', animation=edits))
        self.assertEqual(kitchen['steam_seconds'], 43200)
        self.assertEqual(edits.keys() & kitchen.keys(), {'steam_seconds'})
        self.assertFalse(edits.keys() & scenery.settings(dict(scene='parlor', animation=edits)).keys())

    def test_search_and_switch_scenes(self):
        d = self.editor('comokitchen')
        d.search.setText('private estate copper tub')
        self.assertEqual(d.spec.key, 'alpinebath')
        self.assertTrue(d.tub_finish.isVisible())
        self.assertEqual(d.tub_name.text(), d.spec.tub)
        self.assertTrue(d.steam_seconds.isVisible())
        d.steam_seconds.setValue(25)
        d.tub_finish.setCurrentText('Graphite')
        d.search.setText('Kyoto kitchen')
        self.assertFalse(d.bath_bar.isVisible())
        self.assertTrue(d.steam_seconds.isVisible())
        self.assertEqual(d.steam_seconds.text(), 'Continuous')
        self.assertEqual(d.primary.accessibleName(), 'Steam')
        self.assertNotIn('tub_finish', d.clip['animation'])
        d.search.setText('ofuro')
        self.assertEqual(d.tub_finish.currentText(), 'Original')
        self.assertEqual(d.secondary.value(), 15)

    def test_bath_preview_and_round_trip_on_a_small_screen(self):
        screen = self.enterContext(patch.object(QDialog, 'screen'))
        screen.return_value.availableGeometry.return_value = QRect(0, 0, 800, 600)
        clip = scenery.BY_KEY['alpinebath'].clip()
        original = deepcopy(clip)
        d = self.editor('alpinebath', clip)
        self.assertFalse(d.mirror.isVisible())
        self.assertTrue(d.steam_seconds.isVisible())
        self.assertEqual(d.steam_seconds.text(), 'Continuous')
        d.steam_seconds.setFocus()
        d.steam_seconds.selectAll()
        QTest.keyClicks(d.steam_seconds, '48.25')
        d.tub_finish.setFocus()
        self.assertEqual(d.clip['animation']['steam_seconds'], 48.25)
        d.tub_finish.setCurrentText('Bronze')
        d.water_tint.setCurrentText('Mineral')
        d.bubble_style.setCurrentText('Spa jets')
        d.primary.setValue(84)
        d.secondary.setValue(42)
        d.reflection.setValue(80)
        d.steam.setSliderDown(True)
        d.steam.setValue(11)
        self.flush()
        self.assertEqual(self.renderer.return_value.frame.call_args.kwargs['framing'], d.clip['animation'])
        d.steam.setSliderDown(False)
        d.weather_tab.click()
        self.assertTrue(d.mirror.isVisible())
        self.assertFalse(d.steam_seconds.isVisible())
        d.view.setCurrentText('Midnight fjord')
        d.framing.zoom.setValue(200)
        d.mirror.setChecked(True)
        self.flush()
        self.assertTrue(d.weather.isVisible())
        self.assertLessEqual(d.height(), 570)
        d.tub_tab.click()
        self.flush()
        self.assertLessEqual(d.width(), 800)
        self.assertLessEqual(d.height(), 570)
        self.assertTrue(d.steam.isVisible())
        self.assertEqual(d.steam_seconds.value(), 48.25)
        self.assertTrue(d.steam_seconds.isVisible())
        self.assertTrue(d.clip['mirror'])
        self.assertEqual(d.preview.project['clips'][0]['animation'], d.clip['animation'])
        self.assertEqual(d.clip['animation'], dict(original['animation'], tub_finish=3, water_tint=2,
                         bubble_style=2, strength=.84, atmosphere=.42, reflection=.80, steam=.11,
                         steam_seconds=48.25, view='fjord', view_zoom=2))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'Bath.ember'
            util.savejson(path, dict(util.baseproject(), clips=[d.clip]))
            saved, = util.loadproject(path)['clips']
        d.reject()
        self.assertEqual(clip, original)
        reopened = self.editor('alpinebath', saved)
        self.assertEqual(reopened.clip, saved)
        self.assertEqual(reopened.steam_seconds.value(), 48.25)
        for slider in (reopened.primary, reopened.secondary, reopened.steam):
            slider.setValue(0)
        settings = reopened.clip['animation']
        self.assertEqual((settings['strength'], settings['atmosphere'], settings['steam']), (0, 0, 0))
        self.assertEqual((settings['tub_finish'], settings['water_tint']), (3, 2))
        reopened.select(reopened.spec, reset=True)
        self.assertEqual(reopened.clip['animation'], original['animation'])
        self.assertEqual(reopened.steam_seconds.text(), 'Continuous')
        self.assertFalse(reopened.mirror.isChecked())

    def test_existing_bath_preserves_style_without_a_timer(self):
        clip = scenery.BY_KEY['comobath'].clip()
        clip['animation'].pop('steam_seconds')
        clip['animation'].update(steam=.44, water_tint=2, bubble_style=1, tub_finish=2)
        d = self.editor('comobath', clip)
        self.assertEqual(d.steam_seconds.text(), 'Continuous')
        self.assertEqual(d.clip['animation'], dict(clip['animation'], steam_seconds=0))
        d.steam_seconds.setValue(12)
        d.steam_seconds.setValue(0)
        self.assertEqual(d.clip['animation'], dict(clip['animation'], steam_seconds=0))

    def test_timed_drink_and_continuous_steam(self):
        d = self.editor('surkitchen')
        field = d.steam_seconds
        self.assertEqual(field.text(), 'Continuous')
        self.assertEqual(d.clip, scenery.BY_KEY['surkitchen'].clip())
        d.mirror.click()
        field.setFocus()
        field.selectAll()
        QTest.keyClicks(field, '60.5')
        d.primary.setFocus()
        self.assertEqual(d.clip['animation']['steam_seconds'], 60.5)
        self.assertEqual(d.preview.project['clips'][0]['animation'], d.clip['animation'])
        edit = self.editor('surkitchen', d.clip)
        self.assertEqual(edit.steam_seconds.value(), 60.5)
        self.assertTrue(edit.mirror.isChecked())
        edit.steam_seconds.setValue(0)
        self.assertEqual(edit.clip['animation']['steam_seconds'], 0)

    def test_intense_steam_does_not_extend_other_control_ranges(self):
        d = self.editor('alpinekitchen')
        d.primary.setValue(150)
        self.assertEqual(d.clip['animation']['strength'], 1.5)
        d.select(scenery.BY_KEY['alpinebath'])
        self.assertEqual(d.primary.maximum(), 100)
        d.steam.setValue(150)
        self.assertEqual(d.clip['animation']['steam'], 1.5)
        self.assertEqual(d.clip['animation']['strength'], .65)
        d.select(scenery.BY_KEY['lagoon'])
        self.assertEqual(d.primary.maximum(), 100)
        self.assertNotIn('steam', d.clip['animation'])

    def test_inspector_opens_scene_settings(self):
        panel = controls.Inspector()
        self.addCleanup(panel.deleteLater)
        panel.media_info = {}
        commands = []
        panel.command.connect(commands.append)
        for key, label in (('parisbath', 'Tub, bubbles'), ('pariskitchen', 'Steam')):
            panel.load(dict(util.baseproject(), clips=[scenery.BY_KEY[key].clip()]), 0)
            buttons = panel.scroll.widget().findChildren(QPushButton)
            next(b for b in buttons if b.text().startswith(label)).click()
        self.assertEqual(commands, ['scene', 'scene'])
