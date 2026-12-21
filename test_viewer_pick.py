"""Use real mouse events on the main viewer, without starting the renderer."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QRectF, Qt, QThreadPool
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest

import embercut
import layers
import props
import timeline
import util


class ViewerPickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(util, 'DATA', self.folder))
        self.enterContext(patch('timeline.preview_data', return_value=None))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.seek = self.enterContext(patch('player.Transport.seek'))
        self.play = self.enterContext(patch('player.Transport.play'))
        self.still = self.enterContext(patch('engine.still'))
        self.window = embercut.Studio()
        self.window.autosave.blockSignals(True)
        self.window.resize(1240, 820)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.dirty = False
        self.window.close()
        QThreadPool.globalInstance().waitForDone(8000)
        timeline._envelopes.waitForDone(4000)
        self.window.deleteLater()
        self.app.processEvents()

    def overlay(self, name, x, y, width, title=False, **changes):
        path = str(self.folder / (name + '.png'))
        clip = dict(track='T1', name=name, path=path, start=0, duration=10,
                    layer='text' if title else 'image', x=x, y=y, w=width,
                    rotation=0, opacity=1)
        if title:
            clip.update(text=name, **layers.PRESETS['Subtitles'])
            image = layers.text_raster(clip, 300)
        else:
            image = QImage(120, 80, QImage.Format_ARGB32)
            image.fill(QColor('#7c52dd'))
        self.assertTrue(image.save(path))
        clip.update(changes)
        return clip

    def load(self, project, seconds=2, poster=None):
        w = self.window
        w.switch(project)
        # Retain both undo and redo history across selection changes.
        w.command('marker')
        w.go(.5)
        w.command('marker')
        w.undo()
        w.go(seconds)
        if poster is None:
            poster = QImage(project['width'], project['height'], QImage.Format_RGB32)
            poster.fill(Qt.black)
            with QPainter(poster) as painter:
                for c in project['clips']:
                    if not layers.active(c, seconds) or not layers.alpha(c, seconds):
                        continue
                    image = QImage(c['path'])
                    width = c['w'] * poster.width()
                    height = width * image.height() / image.width()
                    painter.drawImage(QRectF(c['x'] * poster.width() - width/2,
                                             c['y'] * poster.height() - height/2,
                                             width, height), image)
        self.assertFalse(poster.isNull())
        w.monitor.draw(poster)
        self.app.processEvents()
        self.assertTrue(w.monitor.isVisible())
        self.seek.reset_mock()
        self.before = deepcopy((w.p, w.back, w.next, w.dirty, w.t))

    def point(self, x, y):
        bounds = self.window.monitor.picture_rect()
        self.assertTrue(bounds.isValid())
        return bounds.topLeft() + QPoint(round(x * bounds.width()), round(y * bounds.height()))

    def click(self, point, expected):
        w = self.window
        QTest.mouseClick(w.monitor, Qt.LeftButton, Qt.NoModifier, point)
        self.app.processEvents()
        self.assertEqual(w.idx, expected)
        self.assertEqual(w.timeline.sel, expected)
        self.assertEqual(w.insp.idx, expected)
        self.assertFalse(w.insp.mixmode)
        self.assertEqual(w.scene_list.rows.currentItem().data(Qt.UserRole), expected)
        self.assertEqual(w.library.mode, 'Scene')
        self.assertEqual((w.p, w.back, w.next, w.dirty, w.t), self.before)
        self.seek.assert_not_called()
        self.play.assert_not_called()
        self.still.assert_not_called()

    def test_pick_cat_in_winter_chamber_from_mixer(self):
        project = props.winter_scene()
        self.load(project, poster=QImage(str(util.LIB / 'props' / 'room-preview.jpg')))
        index = next(i for i,c in enumerate(project['clips']) if c.get('prop') == 'cat')
        cat = project['clips'][index]
        self.window.insp.mix.click()
        self.assertTrue(self.window.insp.mixmode)
        self.click(self.point(cat['x'], cat['y']), index)

    def test_front_title_and_exposed_image_skip_invisible_or_inactive_layers(self):
        project = util.baseproject()
        project['clips'] = [
            self.overlay('Badge', .36, .4, .4),
            self.overlay('Opening title', .36, .4, .2, title=True),
            self.overlay('Hidden', .36, .4, .4, hidden=True),
            self.overlay('Transparent', .36, .4, .4, opacity=0),
            self.overlay('Ended', .36, .4, .4, duration=2),
            self.overlay('Upcoming', .36, .4, .4, start=3),
        ]
        self.load(project, seconds=2)
        self.click(self.point(.36, .4), 1)
        self.click(self.point(.51, .4), 0)

    def test_portrait_letterbox_does_not_select_or_clear(self):
        project = util.baseproject()
        project.update(width=360, height=640, clips=[
            self.overlay('Wide image', .5, .5, 1),
            self.overlay('Portrait title', .5, .8, .78, title=True)])
        self.load(project)
        self.click(self.point(.5, .8), 1)
        bounds = self.window.monitor.picture_rect()
        self.assertGreater(bounds.left(), 5)
        self.click(QPoint(bounds.left()-4, bounds.center().y()), 1)
        self.click(self.point(.5, .5), 0)


if __name__ == '__main__':
    unittest.main()
