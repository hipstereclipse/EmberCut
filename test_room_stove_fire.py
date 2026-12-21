"""The stove's smaller glass door fixes the live flame to its actual opening."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication

import room_data
import room_fire
import room_models
import room_render
import room_starters
from style import Job
from test_firelight_engine import frames
import util


class StoveFire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.stove = room_data.model('stove', 3.5, 4.5)
        self.room = room_data.default_room(False)
        self.room.update(objects=[self.stove], fire_loop=True, look='Neutral')
        self.room['cameras'][0].update(x=3.5, y=2.6, z=.505, tx=3.5, ty=4.5, tz=.505, lens=45)

    def test_live_grate_removes_only_static_fuel(self):
        before = deepcopy(self.room)
        plate, poses = room_fire.prepare(self.room, 640, 360)
        self.assertEqual(self.room, before)
        self.assertEqual(len(poses), 1)
        self.assertEqual(plate['objects'][0]['power'], 0.)
        self.assertAlmostEqual(poses[0]['x'], .5)
        # The .44-wide plate opening should just clear both sides of the door.
        self.assertAlmostEqual(.44 * poses[0]['w'], .273, delta=.01)
        for obj, live in ((self.stove, False), (plate['objects'][0], True)):
            decor = room_models.decor_options(obj)
            parts = room_models.parts('stove', detail=True, decor=decor)
            self.assertTrue(any(part[4] == 'glass' for part in parts))
            self.assertEqual(any(part[0] == 'split_log' for part in parts), not live)
            self.assertEqual(any(part[4] == 'flame' for part in parts), not live)
        self.stove['power'] = 0
        self.assertFalse(room_fire.visible(self.room, 640, 360))
        self.stove.update(power=1, angle=90)
        self.assertFalse(room_fire.visible(self.room, 640, 360))

    def test_starter_angles(self):
        for key in ('trail', 'woodland'):
            room = room_starters.make(key)
            room['active'] = next(i for i,c in enumerate(room['cameras']) if c['name'] == 'Wood stove')
            pose, = room_fire.visible(room, 640, 360)
            self.assertEqual(room['objects'][pose['object']]['kind'], 'stove')
            self.assertGreater(pose['w'], .25)

    @unittest.skipUnless((util.LIB/'props/source/oak.png').is_file(), 'Requires studio fire media')
    def test_wood_and_color_change_on_a_single_rendered_shot(self):
        self.stove['fire'] = dict(wood='oak', flame_color='blue')
        with tempfile.TemporaryDirectory() as folder:
            project = room_render.shots(self.room, [0], (320,180), 0, 10, Job(None), folder)
            util.validate_project(project)
            clip, = project['clips']
            door = (slice(51,102), slice(128,192))
            blue = frames(project, .25)[0][door]
            self.assertGreater(blue[:,:,2].mean(), blue[:,:,0].mean()+15)
            fire = clip['room3d']['objects'][0]['fire']
            fire.update(flame_color='crimson')
            red = frames(project, .25)[0][door]
            self.assertGreater(red[:,:,0].mean(), red[:,:,2].mean()+15)
            fire.update(wood='empty')
            self.assertIsNone(room_fire.sound(clip))
            self.assertFalse(list(room_fire.layers(clip)))
            fire['burn'] = dict(wood='cedar', flame_color='blue', smolder=.5, ignite=1.5,
                                blaze=3, collapse=1, coals=1, cool=1, end='cold')
            util.validate_project(project)
            self.assertEqual(room_fire.sound(clip)[1]['wood'], 'cedar')
            heat = [frames(project,t)[0][door][:,:,2].mean() for t in (.25,2.5,8.5)]
            self.assertGreater(heat[1], max(heat[0],heat[2])+20)
