"""Check sky replacement against the bundled scenery, including thin foreground details."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import unittest

import numpy as np
from PySide6.QtGui import QImage

import room_data
import room_horizons


SCENES = Path(__file__).resolve().parent/'scenes'

# Half-scale reference pixels in open sky, then on objects that must occlude it.
LANDMARKS = {
    'gulfmosque': ([(150,80),(500,150)], [(426,155),(577,199),(691,130)]),
    'cairomoon': ([(75,100),(400,150)], [(131,140),(210,160),(300,216)]),
    'medinasunset': ([(50,80),(400,95)], [(248,74),(460,139)]),
    'omanidawn': ([(417,91),(590,30)], [(520,142),(740,90)]),
    'redseaharbor': ([(193,122),(339,85)], [(296,151),(565,165),(98,160)]),
    'damascus': ([(440,40),(616,85)], [(649,97),(326,95),(532,36)]),
    'highlands': ([(9,49),(129,15)], [(15,75),(142,80)]),
    'bellagio': ([(156,24),(776,78)], [(286,21),(420,153)]),
    'dunes': ([(200,43),(531,37)], [(210,110),(520,52)]),
    'lagoon': ([(136,187),(460,101),(538,156)], [(114,171),(320,109),(516,204),(805,241)]),
    'fjord': ([(290,236),(620,186)], [(88,271),(377,268),(753,254)]),
    'tarn': ([(180,165),(530,107)], [(288,236),(675,116),(590,189)]),
    'skerries': ([(26,279),(442,239)], [(422,222),(354,267),(212,311)]),
    'arches': ([(370,51),(233,258),(405,307)], [(34,257),(265,161),(524,292)]),
    'midtown': ([(65,35),(315,153),(604,197)], [(423,43),(423,95),(546,211),(253,153)]),
    'larches': ([(378,10),(620,11),(798,39)], [(110,62),(390,114),(778,82)]),
    'garden': ([(239,10)], [(51,77),(317,80)]),
    'snowwood': ([(439,7)], [(37,70),(562,42),(741,71)]),
    'redwoods': ([(664,31)], [(140,55),(352,81),(790,64)]),
}


class HorizonTests(unittest.TestCase):
    def test_coverage_and_landmarks(self):
        for stem in room_data.VIEWS:
            with self.subTest(view=stem):
                image = QImage(str(SCENES/(stem+'.png'))).convertToFormat(QImage.Format_RGB32)
                source = image.copy()
                mask = room_horizons.mask(stem,image)
                self.assertEqual(image,source)
                self.assertEqual(mask.shape,(image.height(),image.width()))
                self.assertTrue(mask.flags.c_contiguous)
                self.assertEqual(mask.dtype,np.uint8)
                self.assertGreater(np.count_nonzero((mask>0)&(mask<255)),100)
                self.assertFalse(mask[image.height()*4//5:].any())
                sky,land = LANDMARKS[stem]
                for x,y in sky:
                    self.assertGreater(mask[2*y,2*x],220,(x,y))
                for x,y in land:
                    self.assertEqual(mask[2*y,2*x],0,(x,y))
                if stem in ('larches','snowwood'):
                    self.check_branch_edges(stem,image,mask)
                if stem=='redwoods':
                    # Light scatters in the shafts even with a night sky.
                    # A hole in the mist would go completely black.
                    self.assertLess(mask.max(),240)
                    self.assertGreater(mask[22:90,990:1430].mean(),55)
                if stem=='midtown':
                    # No remaining glow in clear sky, or holes below a rooftop.
                    self.assertTrue(np.all(mask[1:]<=mask[:-1]))
                    self.assertTrue((mask[388:422,222]<65).all())

    def check_branch_edges(self,stem,image,mask):
        # Partly illuminated needle edges contain sky colour, too. Check that
        # they lose their old bright fringe against a black replacement sky.
        if stem=='larches':
            left,right,shift,low,high = 626,791,0,154,190
        else:
            left,right,shift,low,high = 787,955,8,87,120
        pixels = np.frombuffer(image.constBits(),np.uint32).reshape(mask.shape)
        channel = (pixels[:120,left:right]>>shift)&255
        edge = (channel>low)&(channel<high)
        coverage = mask[:120,left:right][edge]/255.
        self.assertGreater(coverage.size,500)
        residual = channel[edge]*np.sqrt(1-coverage)
        self.assertLess(residual.mean(),.8*channel[edge].mean())

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            room_horizons.mask('unknown',QImage(10,10,QImage.Format_RGB32))
        with self.assertRaises(ValueError):
            room_horizons.mask('lagoon',QImage())
