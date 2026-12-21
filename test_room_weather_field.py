"""Check cyclic motion, tile boundaries and premultiplied storm layers."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest
from unittest.mock import patch

import numpy as np

import room_weather as weather


def pixels(image):
    return np.frombuffer(image.constBits(),np.uint8).reshape(image.height(),image.width(),4).copy()


class PetalField(unittest.TestCase):
    def test_petals_loop_seamlessly_and_show_both_faces(self):
        for kind in ('Cherry blossoms', 'Falling leaves'):
            def layer(phase):
                return pixels(weather.field(kind,.7,310,phase)).astype(int)
            first, step, seam = layer(1e-9), layer(1/144), layer(1-1/144)
            moved = np.abs(step-first).mean()
            self.assertGreater(moved, 1)
            # The last frame leads into the first as smoothly as any other step.
            self.assertLess(np.abs(seam-first).mean(), 1.5*moved)
        for variant in (0, 4, 8):
            front = pixels(weather._sprite('Cherry blossoms', variant)[4])
            back = pixels(weather._sprite('Cherry blossoms', variant, True)[4])
            self.assertFalse(np.array_equal(front, back))
            # Translucent pink: red leads blue, and the edges fade out.
            opaque = front[..., 3] > 200
            self.assertTrue((front[..., 2][opaque] >= front[..., 0][opaque]).mean() > .9)

    def test_edge_on_petals_keep_a_sliver(self):
        matrix, front = weather._orientation(weather.tau/4, 0., 0.)
        self.assertGreaterEqual(abs(matrix[0]), .1)
        self.assertTrue(weather._orientation(0., 0., 1.)[1])
        self.assertFalse(weather._orientation(weather.tau/2, 0., 0.)[1])

    def test_particle_weather_animates_unless_switched_off(self):
        import room_data
        room = dict(room_data.default_room(False), weather='Cherry blossoms')
        self.assertTrue(room_data.weather_animated(room))
        self.assertTrue(room_data.outdoor_motion(room))
        self.assertFalse(room_data.outdoor_motion(dict(room, weather_loop=False)))


class StormField(unittest.TestCase):
    def test_cloud_edges_and_bank_resets(self):
        for gale in (True,False):
            for phase in (0.,.5,.8):
                current = pixels(weather._clouds(gale,phase,.83))
                np.testing.assert_array_equal(current[:,0],current[:,-2])
                np.testing.assert_array_equal(current[:,-1],current[:,1])
                self.assertTrue((current[:,:,:3]<=current[:,:,3:]).all())
                self.assertGreater(current[:,:,3].std(),5)
                previous = pixels(weather._clouds(gale,(phase-1.e-6)%1.,.83))
                self.assertLessEqual(np.abs(current.astype(int)-previous).max(),1)

    def test_wrapped_rain_and_snow_keep_their_caps(self):
        # One near streak originating just left of the tile boundary.
        streak = np.array([[.998],[.5],[.96],[.5]])
        blank = weather._image(8)
        with patch.object(weather,'_streaks',return_value=streak), \
                patch.object(weather,'_clouds',return_value=blank), \
                patch.object(weather,'_drift'):
            for kind in ('Blizzard','Hurricane'):
                alpha = pixels(weather._paint(kind,1.,768,0.))[:,:,3]
                self.assertTrue(alpha[:,0].any() and alpha[:,-1].any())
                self.assertFalse(alpha[:,60:-60].any())

    def test_full_turn_matches_and_zero_strength_is_transparent(self):
        for kind in ('Blizzard','Hurricane'):
            def layer(phase,amount=.48):
                return pixels(weather.field(kind,amount,310,phase))
            self.assertFalse(layer(.125,0.).any())
            start = layer(.125)
            np.testing.assert_array_equal(start,layer(1.125))
            self.assertTrue((start[:,:,:3]<=start[:,:,3:]).all())
            self.assertFalse(np.array_equal(start,layer(.25)))
