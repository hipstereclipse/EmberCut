"""Sight lines and editing checks for the seven sofa layouts."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import room_fire
import room_life
import room_rug_styles
import room_starters
import room_surfaces
import room_view


class DesignerLounges(unittest.TestCase):
    def test_opening_cameras_show_sofas_and_rugs(self):
        sofas = {'sunburst': 'chesterfield', 'riviera': 'sectional', 'marais': 'canape',
                 'prairie': 'midcentury', 'tidal': 'marea', 'matinee': 'recliner', 'duvet': 'cloud'}
        for key, sofa in sofas.items():
            with self.subTest(room=key):
                room = room_starters.make(key)
                self.assertEqual(room_starters.STARTERS[key][1], 'Designer lounges')
                self.assertGreaterEqual(len({s['name'] for s in room['cameras']}), 4)
                view = room_view.Projection(room, 'camera', 320, 180)
                _, ids = room_view.draw(room, view, 'camera')
                visible = {o['kind']: o for i, o in enumerate(room['objects']) if i in ids}
                self.assertIn(sofa, visible)
                self.assertIn('rug', visible)
                rug = visible['rug']
                cut = room_rug_styles.DESIGNS[rug['name']]
                self.assertAlmostEqual(rug['w']/rug['d'], cut.w/cut.d)
                for obj in room['objects']:
                    for shot in room['cameras']:
                        if obj['z'] <= shot['z'] <= obj['z']+obj['h']:
                            x, y = room_surfaces.local(obj, shot['x'], shot['y'])
                            self.assertTrue(abs(x) > obj['w']/2 or abs(y) > obj['d']/2,
                                            (shot['name'], obj['name']))

    def test_hearth_animation_is_clear_of_foreground_furniture(self):
        for key in ('sunburst', 'marais', 'prairie', 'duvet'):
            with self.subTest(room=key):
                room = room_starters.make(key)
                self.assertTrue(room['fire_loop'])
                self.assertTrue(room_fire.visible(room, 480, 270))

    def test_pets_have_complete_cues_in_a_twelve_second_shot(self):
        for key, kind in (('matinee', 'wildlife-corgi'), ('duvet', 'wildlife-mainecoon')):
            with self.subTest(room=key):
                room = room_starters.make(key)
                animal = next(o for o in room['objects'] if o['kind'] == kind)
                self.assertTrue(room_life.cues(animal))
                for cue in room_life.cues(animal):
                    self.assertLessEqual(cue['start']+cue['duration'], 12)
                    self.assertEqual(room_life.active(animal, cue['start']), cue)
