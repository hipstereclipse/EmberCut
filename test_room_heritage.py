"""The viewport and final detail variants share anchors and tabletop heights."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import room_heritage as heritage
from room_models import _Model


def geometry(kind, detail):
    m = _Model(detail)
    heritage.build(m, kind, '#aabbcc')
    return m.items


class HeritageTests(unittest.TestCase):
    def test_placement_and_render_variants(self):
        for kind, (_, _, _, _, height, _) in heritage.MODELS.items():
            with self.subTest(kind=kind):
                draft, final = geometry(kind, False), geometry(kind, True)
                self.assertLess(len(draft), len(final))
                self.assertLess(len(draft), 80)
                for pieces in (draft, final):
                    self.assertIn('#aabbcc', {piece[3] for piece in pieces})
                    self.assertTrue(all(min(piece[2]) > 0 for piece in pieces))
                    self.assertTrue(any(abs(z-dims[2]/2) < .001 for _,(_,_,z),dims,*_ in pieces))
                    if kind in heritage.SURFACES:
                        self.assertEqual(height, heritage.SURFACES[kind])
                        top = max(z + size[2]/2 for _,(_,_,z),size,_,_,angles,*_ in pieces
                                  if angles[:2] == (0,0))
                        self.assertAlmostEqual(top, height, delta=.0001)

    def test_table_styles_have_distinct_construction(self):
        table_keys = {k for k,v in heritage.MODELS.items() if v[1] == 'Tables'}
        self.assertEqual(table_keys, set(heritage.SURFACES))
        shapes = {tuple(piece[0] for piece in geometry(k, True)) for k in table_keys}
        self.assertEqual(len(shapes), len(table_keys))

    def test_ornaments(self):
        armor = geometry('armor', True)
        self.assertTrue({'metal', 'fabric', 'ceramic', 'wood'} <= {p[4] for p in armor})
        # A ring of vertical flutes runs the full shaft to the capital.
        reeds = [p for p in geometry('pillar', True)
                 if p[0] == 'cylinder' and p[2][0] < .08 and p[2][2] > 2]
        self.assertEqual(len(reeds), 24)
