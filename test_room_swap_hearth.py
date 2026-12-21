"""Every fireplace surround shares the same usable mantel and live fire."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import room_data
import room_fire
import room_models
import room_surfaces


class HearthSwapTests(unittest.TestCase):
    def test_surrounds_and_grates(self):
        hearth = room_data.model('fireplace', 3.72, 5.21)
        self.assertEqual(dict(room_models.decor_options(hearth))['hearth_style'], 'Marble hearth')
        for detailed in (False, True):
            surrounds = set()
            for style in room_models.HEARTH_STYLES:
                with self.subTest(detailed=detailed, style=style):
                    obj = dict(hearth, hearth_style=style)
                    parts = room_models.parts('fireplace', detail=detailed, decor=room_models.decor_options(obj))
                    surrounds.add(tuple(p[:3] for p in parts))
                    self.assertTrue(any(p[4]=='flame' for p in parts))
                    self.assertTrue(any(p[2]==(1.824,.696,.082) and
                                        abs(p[1][2]+p[2][2]/2-room_surfaces.heights(obj)[0])<1e-6
                                        for p in parts))
                    clean = room_models.parts('fireplace', detail=detailed,
                                              decor=room_models.decor_options(dict(obj, live_grate=True)))
                    self.assertFalse(any(p[4] in ('flame','charcoal') for p in clean))
                    self.assertTrue(set(clean) < set(parts))
            self.assertEqual(len(surrounds), len(room_models.HEARTH_STYLES))

    def test_registered_fire_plate(self):
        room = room_data.default_room(False)
        hearth = room_data.model('fireplace', 3.72, 5.21)
        room.update(objects=[hearth], fire_loop=True)
        original = room_fire.visible(room, 480, 270)
        self.assertTrue(original)
        for style in room_models.HEARTH_STYLES:
            hearth['hearth_style'] = style
            room_data.validate(room)
            plate, fires = room_fire.prepare(room, 480, 270)
            self.assertEqual(fires, original)
            self.assertEqual(plate['objects'][0]['hearth_style'], style)
            self.assertTrue(plate['objects'][0]['live_grate'])
        hearth['hearth_style'] = 'Unknown surround'
        with self.assertRaises(ValueError):
            room_data.validate(room)
