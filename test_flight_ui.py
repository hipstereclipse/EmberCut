"""Exercise the sky prop editor through its Qt controls."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import shutil
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import flight
from flight_ui import FlightDialog
import util


class FlightUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def dialog(self, key='ufo', playhead=8, **changes):
        self.project = util.baseproject()
        clip = dict(name=key, track='T1', layer='prop', prop=key, path=str(flight.ART/(key+'.png')),
                    start=5., duration=60., x=.5, y=.5, w=.27)
        clip.update(changes)
        self.project.update(width=384, height=216, clips=[clip, dict(
            name='Draft', track='T1', start=0, duration=10, layer='text', text='Unsaved title')])
        self.original = deepcopy(self.project)
        d = FlightDialog(None, self.project, 0, playhead)
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.close)
        d.show()
        self.app.processEvents()
        self.assertTrue(d.project['clips'][1]['hidden'])
        self.assertTrue(all(c['muted'] for c in d.project['clips']))
        return d

    def test_motion_and_once_at_playhead(self):
        d = self.dialog()
        self.assertTrue(d.timing.isHidden())
        d.motion.setCurrentIndex(d.motion.findData('dart'))
        d.direction.setCurrentIndex(d.direction.findData('left'))
        d.travel.setValue(110)
        d.detail.setValue(66)
        d.modes['once'].click()
        self.assertTrue(d.timing.isVisible())
        self.assertFalse(d.random.isVisible())
        d.here.click()
        d.duration.setValue(2.325)
        d.fade.setValue(.375)
        self.assertEqual(d.visits, [(8, 10.325)])
        expected = dict(flight.settings(self.original['clips'][0]), motion='dart', direction='left',
                        travel=1.1, detail=.66, mode='once', delay=3., duration=2.325, fade=.375)
        self.assertEqual(d.settings(), expected)
        d.apply.click()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(self.project, self.original)

    def test_random_schedule_and_navigation(self):
        d = self.dialog('sky-lantern')
        d.modes['random'].click()
        self.assertTrue(d.random.isVisible())
        d.duration.setValue(3)
        d.gap_min.setValue(8)
        self.assertEqual(d.gap_max.value(), 8)
        d.gap_max.setValue(3)
        self.assertEqual(d.gap_min.value(), 3)
        d.gap_min.setValue(1.5)
        d.delay.setValue(12)
        seed = d.settings()['seed']
        d.reroll.click()
        self.assertNotEqual(seed, d.settings()['seed'])
        visits = flight.visits(dict(self.project['clips'][0], flight=d.settings()))
        self.assertEqual(d.visits, visits)
        self.assertGreater(d.begin, 16)
        d.next.click()
        self.assertEqual(d.selected, 1)
        self.assertAlmostEqual(d.begin, visits[1][0]-.2)
        self.assertAlmostEqual(d.finish, visits[1][1]+.2)
        d.previous.click()
        self.assertEqual(d.selected, 0)
        d.gaps.click()
        self.assertEqual((d.begin, d.finish), (5, 65))
        click = QPoint(d.strip.x(sum(visits[3])/2), 12)
        QTest.mouseClick(d.strip, Qt.LeftButton, Qt.NoModifier, click)
        self.assertEqual(d.selected, 3)
        self.assertAlmostEqual(d.seconds, visits[3][0]-.2)
        d.scrub.setValue(round((visits[4][0]+.5-d.start)*d.fps))
        self.assertEqual(d.selected, 4)
        self.assertFalse(d.playing)
        d.reject()
        self.assertEqual(self.project, self.original)
        self.assertFalse(d.timer.isActive())

    def test_split_clocks_and_no_visit_in_clip(self):
        d = self.dialog('meteor', phase=2., phase_length=62., offset=2.)
        self.assertFalse(d.visits)
        self.assertFalse(d.next.isEnabled())
        self.assertFalse(d.previous.isEnabled())
        self.assertIn('cut', d.help.text())
        d.here.click()
        self.assertEqual(d.delay.value(), 5)
        self.assertEqual(d.visits[0][0], 8)
        d.play.click()
        self.assertFalse(d.playing)
        d.duration.setValue(2)
        self.assertEqual(d.seconds, 9.)
        with patch.object(d.player, 'seek') as seek:
            d.preview()
            self.assertEqual(seek.call_args.args[1], 9.)
        d.reject()
        self.assertEqual(self.project, self.original)

    @unittest.skipUnless(shutil.which('ffmpeg') and (os.name == 'nt' or shutil.which('c++')), 'Requires FFmpeg and C++17')
    def test_live_visit_and_cancel(self):
        d = self.dialog('meteor', flight=dict(mode='once', delay=37, duration=3))
        deadline = time.monotonic()+30
        while d.seconds < 42.45:
            self.assertGreater(deadline, time.monotonic(), d.status.text())
            self.app.processEvents()
            self.assertTrue(d.playing, d.status.text())
            time.sleep(.01)
        self.assertFalse(d.monitor.frame.isNull())
        self.assertGreater(max(d.monitor.frame.pixelColor(x,y).red() for x in range(0,384,4)
                               for y in range(0,216,4)), 20)
        stream = d.player.stream
        d.reject()
        self.assertTrue(stream.cancel.is_set())
        stream.join(2)
        self.assertFalse(stream.is_alive())
        self.assertEqual(self.project, self.original)


if __name__ == '__main__':
    unittest.main()
