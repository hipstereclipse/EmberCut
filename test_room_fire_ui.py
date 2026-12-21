"""Edit projected fires on a private draft and preserve the standard burn clock."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTime
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

import behavior
import burn_ui
import room_data
import room_fire_settings as settings
import room_fire_ui as ui


class RoomFireSettings(unittest.TestCase):
    def test_catalog_and_legacy_defaults(self):
        self.assertEqual(set(settings.WOODS), set(behavior.FIREWOOD))
        self.assertEqual(set(settings.FUELS), {*behavior.FUEL, 'empty'})
        self.assertEqual(set(settings.COLORS), set(behavior.FLAMES))
        self.assertEqual(settings.settings({}), dict(wood='oak', flame_color='natural', color_strength=1.))

    def test_room_validation_and_copy(self):
        room = room_data.default_room()
        obj = next(o for o in room['objects'] if o['kind'] == 'fireplace')
        burn = dict(wood='cedar', flame_color='green', ignite=.5, smolder=.1, blaze=3, collapse=1, coals=1, cool=1)
        obj['fire'] = dict(burn=burn)
        room_data.validate(room)
        copy = settings.settings(obj)
        self.assertEqual((copy['wood'], copy['flame_color']), ('cedar', 'green'))
        copy['burn']['blaze'] = 80
        self.assertEqual(burn['blaze'], 3)
        invalid = [[], dict(path='/tmp/wood'), dict(wood='tavern'), dict(flame_color='ice'),
                   dict(color_strength=True), dict(burn=[])]
        for change in (dict(sound=1), dict(wood='embers'), dict(end='ash'), dict(color_strength=-.1),
                       dict(smolder=.5), dict(cool=0), dict(collapse=float('nan')), dict(blaze=43200),
                       dict(intensity=1.6), dict(density=4), dict(break_volume=float('inf'))):
            invalid.append(dict(burn=dict(burn, **change)))
        for fire in invalid:
            with self.subTest(fire=fire), self.assertRaises(ValueError):
                obj['fire'] = fire
                room_data.validate(room)


class RoomFireControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.room = room_data.default_room()
        self.obj = next(o for o in self.room['objects'] if o['kind'] == 'fireplace')
        self.clip = dict(start=42, duration=16, offset=10, speed=1.5)
        self.obj['fire'] = dict(wood='cherry', flame_color='violet', color_strength=.6)
        self.original = deepcopy(self.room)

    def edit(self, configure, schedule=False):
        cls = burn_ui.BurnDialog if schedule else ui.RoomFireDialog
        with patch.object(cls, 'exec', configure):
            return ui.edit(None, self.obj, self.clip, 46, schedule=schedule)

    def test_steady_fuel_and_color_and_cancel(self):
        def configure(d):
            self.assertAlmostEqual(d.preview.clock, 16)
            for wood in (*behavior.FUEL, 'empty'):
                d.wood.setCurrentIndex(d.wood.findData(wood))
                self.assertEqual(d.preview.clip['wood'], wood)
            self.assertFalse(d.color.isEnabled())
            d.wood.setCurrentIndex(d.wood.findData('birch'))
            d.color.setCurrentIndex(d.color.findData('aurora'))
            d.strength.setValue(78)
            self.assertEqual(d.preview.clip['flame_color'], 'aurora')
            d.accept()
            return d.result()
        self.assertEqual(self.edit(configure), dict(wood='birch', flame_color='aurora', color_strength=.78))
        self.assertIsNone(self.edit(lambda d: d.reject()))
        self.assertEqual(self.original, self.room)

    def test_direct_schedule_timing_persistence_and_disable(self):
        def configure(d):
            self.assertTrue(d.extend.isHidden())
            self.assertFalse(d.extend.isChecked())
            self.assertEqual(d.color_strength.value(), 60)
            self.assertEqual(d.flame_color.currentData(), 'violet')
            self.assertTrue(d.bed['bed'])
            d.presets[1800].click()
            d.fit.click()
            self.assertEqual(sum(d.values().values()), 34)
            d.wood_buttons['pine'].click()
            d.end.setCurrentIndex(d.end.findData('cold'))
            d.times['smolder'].setTime(QTime(0, 0, 1))
            d.break_volume.setValue(45)
            d.apply.click()
            return d.result()
        fire = self.edit(configure, schedule=True)
        self.assertEqual(self.original, self.room)
        self.assertEqual(fire['wood'], 'pine')
        self.assertEqual(fire['burn']['end'], 'cold')
        self.assertEqual(fire['burn']['smolder'], 1.)
        self.assertEqual(fire['burn']['break_volume'], .45)
        self.obj['fire'] = fire
        restored = json.loads(json.dumps(self.room))
        room_data.validate(restored)
        self.assertEqual(restored, self.room)

        def disable(d):
            self.assertEqual(d.settings(), fire['burn'])
            d.enabled.setChecked(False)
            d.accept()
            return d.result()
        self.assertEqual(self.edit(disable, schedule=True), dict(wood='pine', flame_color='violet', color_strength=.6))
        self.assertIsNone(self.edit(lambda d: d.reject(), schedule=True))
        self.assertIn('burn', self.obj['fire'])

    def test_direct_timeline_preview_uses_the_studio_project_clock(self):
        # Studio.project is the menu button, Studio.p is the project.
        owner = QWidget()
        self.addCleanup(owner.deleteLater)
        owner.project = QPushButton(owner)
        owner.p = dict(wind=dict(keys=[[46, .6]]), mix={'A1': dict(off=True)})
        def preview(d):
            with patch('player.Stream.start'):
                d.play.click()
                project = d.player.stream.project
                self.assertAlmostEqual(project['wind']['keys'][0][0], 16*30/34)
                self.assertFalse(project['clips'][1]['hidden'])
            d.reject()
            return d.result()
        with patch.object(burn_ui.BurnDialog, 'exec', preview):
            self.assertIsNone(ui.edit(owner, self.obj, self.clip, 46, schedule=True))

    def test_schedule_from_unlit_and_recolor_without_retiming(self):
        self.obj['fire']['wood'] = 'empty'

        def launch(d):
            self.assertEqual(d.wood, 'oak')
            d.apply.click()
            return d.result()

        def configure(d):
            with patch.object(burn_ui.BurnDialog, 'exec', launch):
                d.schedule.click()
            old = behavior.burn_times(d.fire['burn'])
            d.wood.setCurrentIndex(d.wood.findData('hickory'))
            d.color.setCurrentIndex(d.color.findData('green'))
            d.strength.setValue(84)
            self.assertEqual(behavior.burn_times(d.fire['burn']), old)
            d.scrub.setValue(8 * d.fps)
            self.assertEqual(d.preview.clock, 22)
            self.assertEqual(d.preview.schedule['wood'], 'hickory')
            self.assertEqual(d.preview.schedule['flame_color'], 'green')
            d.accept()
            return d.result()
        fire = self.edit(configure)
        self.assertEqual(fire['burn']['color_strength'], .84)
        self.assertEqual(self.obj['fire']['wood'], 'empty')
        self.obj['fire'] = fire

        def remove(d):
            d.steady.click()
            d.accept()
            return d.result()
        self.assertEqual(self.edit(remove), dict(wood='hickory', flame_color='green', color_strength=.84))
