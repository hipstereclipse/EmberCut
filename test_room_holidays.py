"""Shared holiday palette, placement and candle arrangements."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import room_data
import room_holidays as holidays
import room_models
import room_view


class HolidayTests(unittest.TestCase):
    def test_placement_and_detail(self):
        for kind in holidays.MODELS:
            with self.subTest(kind=kind):
                self.assertTrue(holidays.HOLIDAYS[kind])
                obj = room_data.model(kind, 1., 1.)
                self.assertEqual(obj['z'], holidays.ELEVATIONS.get(kind, 0.))
                self.assertLess(len(room_models.parts(kind)), len(room_models.parts(kind, detail=True)))
                mesh = room_view.furniture(obj, 0)
                self.assertLess(len(mesh), 16000)
                vertices = mesh[:, :9].reshape(-1, 3)
                # Keep tabletop decorations inside their declared footprints.
                for axis, dim in enumerate('wd'):
                    self.assertLessEqual(abs(vertices[:, axis]-1.).max(), obj[dim]/2+.012)

    def test_shades_and_flames_follow_light_power_in_draft(self):
        for kind in holidays.LIGHTS:
            with self.subTest(kind=kind):
                self.assertIn(kind, room_models.LIGHTS)
                obj = room_data.model(kind, 1., 1.)
                self.assertGreater(room_view.furniture(obj, 0)[:, 13].max(), 0.)
                obj['power'] = 0.
                self.assertEqual(room_view.furniture(obj, 0)[:, 13].max(), 0.)

    def test_candle_arrangements(self):
        for detail in (False, True):
            for kind, count in (('menorah', 9), ('kinara', 7), ('advent', 4), ('diya', 1)):
                with self.subTest(kind=kind, detail=detail):
                    pieces = room_models.parts(kind, detail=detail)
                    flames = sorted(p[1] for p in pieces if p[4]=='flame' and p[0]=='sphere')
                    self.assertEqual(len(flames), count)
                    if kind == 'menorah':
                        centre = flames.pop(4)
                        self.assertEqual(centre[0], 0.)
                        self.assertEqual(len({z for x,y,z in flames}), 1)
                        self.assertGreater(centre[2], flames[0][2])
