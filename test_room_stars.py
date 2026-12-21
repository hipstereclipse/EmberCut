"""The offline sky uses ordinary equirectangular texel centers."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import numpy as np

import room_stars as stars


class BrightStars(unittest.TestCase):
    def sample(self,ra,dec):
        atlas = stars.atlas()
        x = int((ra/360%1)*atlas.shape[1])
        y = int((.5-dec/180)*atlas.shape[0])
        return atlas[y,x]

    def test_native_layout_and_caching(self):
        atlas = stars.atlas()
        self.assertIs(atlas,stars.atlas())
        self.assertEqual(atlas.shape,(2048,4096,3))
        self.assertEqual(atlas.dtype,np.float32)
        self.assertTrue(atlas.flags.c_contiguous)
        self.assertFalse(atlas.flags.writeable)
        self.assertEqual(atlas.min(),0)
        self.assertLess(atlas.max(),6)
        self.assertEqual(np.count_nonzero(atlas[[0,-1]]),0)

    def test_sirius_and_orion(self):
        # Independent J2000 coordinates in degrees. Mintaka has declination
        # -00:17:57, which needs the original sign of the zero-degree field.
        sirius = self.sample(101.287,-16.716)
        self.assertGreater(sirius[2],4.5)
        self.assertGreater(sirius[2],sirius[0])
        red,_,blue = self.sample(88.793,7.407)  # Betelgeuse
        self.assertGreater(red,2.)
        self.assertGreater(red,blue*2)
        for ra,dec in ((78.635,-8.202),(83.002,-.299),(84.053,-1.202),(85.190,-1.943)):
            red,_,blue = self.sample(ra,dec)  # Rigel and the three belt stars
            self.assertGreater(blue,.9)
            self.assertGreater(blue,red)

    def test_angular_footprint_and_right_ascension_wrap(self):
        # Polaris must remain round in the sky despite compression in RA.
        pole = self.sample(37.953,89.264)
        self.assertGreater(pole[0],1.)
        self.assertGreater(self.sample(41.953,89.264)[0],pole[0]*.60)
        self.assertLess(self.sample(60.,89.264)[0],pole[0]*.01)
        # HR 9076 sits a fraction of a texel from the RA seam.
        left = self.sample(359.98,-65.577)
        right = self.sample(0.,-65.577)
        self.assertGreater(left[2],.15)
        np.testing.assert_allclose(left,right,rtol=.12)
