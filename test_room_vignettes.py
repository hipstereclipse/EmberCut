"""Checks for camera composition, linked furniture and the new 3D room sets."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import room_data as data
import room_fire
import room_starters
import room_surfaces
import room_view


class RoomVignettes(unittest.TestCase):
    def test_different_plans_and_clear_cameras(self):
        plans = set()
        groups = {'Fireside', 'Studios & shops', 'Gatherings', 'Hideaways'}
        for key, (_, group, _, _) in room_starters.STARTERS.items():
            if group not in groups:
                continue
            with self.subTest(room=key):
                room = room_starters.make(key)
                objects = room['objects']
                # Ignore paint, fabrics and mood lighting when comparing the layouts.
                plan = tuple((o['kind'], o['x'], o['y'], o['angle']) for o in objects)
                self.assertNotIn(plan, plans)
                plans.add(plan)
                self.assertGreaterEqual(len({cam['name'] for cam in room['cameras']}), 3)
                self.assertTrue(any(o['kind'] in ('door', 'glassdoor') for o in objects))
                self.assertTrue(any('support' in o for o in objects))
                for o in objects:
                    self.assertLessEqual(o['z']+o['h'], room['height']+.001, o['name'])
                    if o['kind'] in ('pendant','chandelier','stove','pillar'):
                        self.assertAlmostEqual(o['z']+o['h'], room['height'])
                    for cam in room['cameras']:
                        if o['z'] <= cam['z'] <= o['z']+o['h']:
                            x, y = room_surfaces.local(o, cam['x'], cam['y'])
                            self.assertTrue(abs(x) > o['w']/2 or abs(y) > o['d']/2,
                                            (cam['name'], o['name']))
        self.assertGreaterEqual(len(plans), 24)

    def test_fireside_openings_can_animate(self):
        for key, (_, group, _, _) in room_starters.STARTERS.items():
            if group == 'Fireside':
                with self.subTest(room=key):
                    room = room_starters.make(key)
                    self.assertTrue(room['fire_loop'])
                    # Includes the same visibility and skew checks as a real render.
                    project = room_fire._project(room, 'plate.png', 480, 270)
                    self.assertIsNotNone(project)
                    self.assertTrue(any(c.get('prop') == 'inset' for c in project['clips']))

    def test_outdoor_motion_and_sight_lines(self):
        for key, fraction in (('whiteout', .12), ('florist', .10), ('vigil', .24),
                              ('moons', .33), ('glimmers', .10), ('belvedere', .25)):
            with self.subTest(room=key):
                room = room_starters.make(key)
                self.assertTrue(data.outdoor_motion(room))
                view = room_view.Projection(room, 'camera', 320, 180)
                _, ids = room_view.draw(room, view, 'camera')
                self.assertGreater((ids == -1).mean(), fraction)

    def test_loft_overlook_has_a_clear_view(self):
        room = room_starters.make('loft')
        room['active'] = 1
        view = room_view.Projection(room, 'camera', 320, 180)
        _, ids = room_view.draw(room, view, 'camera')
        seen = {o['kind'] for i, o in enumerate(room['objects']) if i in ids}
        self.assertTrue({'sofa', 'window', 'table'}.issubset(seen))


if __name__ == '__main__':
    unittest.main()
