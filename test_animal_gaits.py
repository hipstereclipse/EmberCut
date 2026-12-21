"""Seamless travel cycles use the same size and foot anchors as resting animals."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import numpy as np
from PySide6.QtGui import QImage

import animal_gaits as gaits
import wildlife


def rgba(key, seconds, width=256):
    image = gaits.frame(key, seconds, width)
    assert image.format() == QImage.Format_RGBA8888
    return np.frombuffer(image.constBits(), np.uint8).reshape((image.height(),image.width(),4)).copy()


class GaitTests(unittest.TestCase):
    def test_coverage_size_ground_and_loop(self):
        self.assertEqual(set(gaits.PERIODS),set(wildlife.ITEMS) | {'cat'})
        for key, period in gaits.PERIODS.items():
            with self.subTest(key=key):
                self.assertIn(gaits.facing(key), (-1,1))
                self.assertGreater(gaits.STRIDES[key],0)
                self.assertEqual(round(period*24),period*24)
                original = rgba(key,0.)
                item = wildlife.ITEMS.get(key,dict(aspect=.5,ground=.94))
                self.assertEqual(original.shape[:2],(round(item['aspect']*256),256))
                alpha = original[:,:,3]
                self.assertTrue(np.any(alpha==255))
                self.assertLess(alpha.mean(),211)
                self.assertLess(abs(np.where(alpha>170)[0].max()/len(alpha)-item['ground']),.055)
                self.assertTrue(np.array_equal(original,rgba(key,period)))
                offset = rgba(key, period*.66)
                self.assertGreater(np.abs(original.astype(float)-offset).mean(),.9)

    def test_hooves_track_the_ground_and_swing(self):
        stride = gaits.STRIDES['wildlife-deer'] * 920
        x0,lift0,_ = gaits._foot(.1,stride,50)
        x1,lift1,_ = gaits._foot(.4,stride,50)
        self.assertEqual((lift0,lift1),(0.,0.))
        self.assertAlmostEqual(x1-x0,.3*stride)
        self.assertGreater(gaits._foot(.8,stride,50)[1],45)
        key = 'wildlife-deer'
        # At least one foot remains in contact through each phase of the walk.
        for i in range(12):
            a = rgba(key, gaits.PERIODS[key]*i/12)[:,:,3]
            self.assertGreater(a[int(.9*len(a)):].max(),160)

    def test_hops_clear_the_ground(self):
        for species in ('rabbit','squirrel','robin','owl'):
            key = 'wildlife-'+species
            bottom = lambda u: np.where(rgba(key,u*gaits.PERIODS[key])[:,:,3]>180)[0].max()
            with self.subTest(key=key):
                self.assertLess(bottom(.69),bottom(0.)-5)

    def test_unknown_key(self):
        with self.assertRaises(KeyError):
            gaits.frame('missing',0,100)


if __name__ == '__main__':
    unittest.main()
