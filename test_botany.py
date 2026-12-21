"""Exercise all seasonal actors without a display or any installed media."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

from PySide6.QtGui import QImage

import botany


class BotanicalActors(unittest.TestCase):
    def test_assets(self):
        self.assertEqual({v['group'] for v in botany.ITEMS.values()}, {'Tree','Plant'})
        for key, data in botany.ITEMS.items():
            with self.subTest(key=key):
                plate = QImage(str(botany.asset(key)))
                self.assertTrue(plate.hasAlphaChannel())
                self.assertEqual(plate.height(), round(data['aspect'] * plate.width()))
                self.assertEqual('shed' in botany.states(key), data['group'] == 'Tree')

    def test_seasons_and_motion(self):
        for key, data in botany.ITEMS.items():
            seasons = []
            for season in botany.SEASONS:
                with self.subTest(key=key, season=season):
                    def image(state, t):
                        return botany.frame(key, state, t, 124, season)
                    neutral = image('still', 0)
                    self.assertEqual(neutral.format(), QImage.Format_RGBA8888)
                    self.assertEqual(neutral.height(), round(data['aspect'] * 124))
                    self.assertTrue(neutral.pixelColor(62, round(neutral.height()*.957)).alpha())
                    self.assertTrue(all(neutral != other for other in seasons))
                    seasons.append(neutral)
                    poses = []
                    for state in botany.states(key):
                        self.assertEqual(neutral, image(state, 6))
                        posed = image(state, 2.75)
                        self.assertEqual(posed, image(state, 8.75))
                        self.assertEqual(posed == neutral, state == 'still')
                        self.assertTrue(all(posed != other for other in poses))
                        poses.append(posed)
                        # Neither wind nor loose leaves should dislodge the roots.
                        y = int(posed.height() * .956)
                        self.assertEqual(neutral.pixel(62, y), posed.pixel(62, y))
