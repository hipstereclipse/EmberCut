"""Drawn motion paths: the model, the FFmpeg render, depth and the sky renderer."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import flight
import motion_path as paths
import props
import util

W, H = 320, 180


def layer(folder, **fields):
    return dict(dict(track='T1', layer='image', name='Dot', start=0., duration=4.,
                     path=str(folder/'dot.png'), x=.5, y=.5, w=.1, rotation=0., opacity=1.), **fields)


def picture(folder, **fields):
    return dict(dict(track='V1', name='Plate', start=0., duration=4., path=str(folder/'plate.png')), **fields)


def project(*clips):
    return dict(util.baseproject(), width=W, height=H, fps=10, clips=list(clips))


def frame(p, folder, seconds):
    import engine
    args = engine.command(p, folder, start=seconds, duration=.1, audio=False, preview=False)
    raw = subprocess.check_output([*args, '-frames:v', '1', '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1'],
                                  cwd=folder, timeout=60)
    return np.frombuffer(raw, np.uint8)[:W*H].reshape(H, W)


def centroid(gray, level=128):
    ys, xs = np.nonzero(gray > level)
    return (xs.mean()+.5)/W, (ys.mean()+.5)/H


class Model(unittest.TestCase):
    def test_presets_are_valid_and_monotonic(self):
        c = dict(track='T1', layer='image', path='/a.png', start=1., duration=8., x=.4, y=.4, w=.2)
        for kind in paths.PRESETS:
            with self.subTest(kind=kind):
                track = paths.preset(c, 16/9, kind)
                paths.validate(dict(c, motion_path=track))
                rows, _, way = paths.knots(track, 16/9)
                self.assertEqual(len(way), len(track['points']))
                self.assertTrue(all(b[0] > a[0] for a, b in zip(rows, rows[1:])))
                self.assertAlmostEqual(rows[-1][0], track['duration'])
                # A smooth path passes through every waypoint.
                for t, point in zip(way, track['points']):
                    row = min(rows, key=lambda r: abs(r[0]-t))
                    self.assertAlmostEqual(row[1], point[0], places=6)
                    self.assertAlmostEqual(row[2], point[1], places=6)

    def test_easing_keeps_endpoints_and_slows_the_ends(self):
        c = dict(track='T1', layer='image', path='/a.png', start=0., duration=8., w=.2)
        track = dict(paths.preset(c, 16/9, 'Fly across'), smooth=False, duration=4.,
                     points=[[0., .5, 1.], [1., .5, 1.]], behind=[False, False])
        steady = paths.pose(dict(c, motion_path=dict(track, ease='Steady')), .4, 16/9)[0]
        eased = paths.pose(dict(c, motion_path=dict(track, ease='Ease in & out')), .4, 16/9)[0]
        self.assertAlmostEqual(steady, .1, places=6)
        self.assertLess(eased, .05)
        middle = paths.pose(dict(c, motion_path=dict(track, ease='Ease in & out')), 2., 16/9)[0]
        self.assertAlmostEqual(middle, .5, places=3)

    def test_validation_rejects_bad_input(self):
        c = dict(track='T1', layer='image', path='/a.png', start=0., duration=4., w=.2)
        good = paths.preset(c, 16/9, 'Swoop')
        for change in (dict(points=[[0, 0, 1]]), dict(behind=[True]), dict(finish='Bounce'),
                       dict(ease=3), dict(duration=0), dict(points=[[0, 0, 1], [9, 0, 1]], behind=[1, 0]),
                       dict(facing='Sideways'), dict(mirror='yes')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                paths.validate(dict(c, motion_path=dict(good, **change)))
        with self.assertRaises(ValueError):
            util.validate_project(dict(util.baseproject(), clips=[dict(c, path='/a.png', motion_path=dict(good, start=-1))]))
        # Lights, fireplaces and animals keep their own placement systems.
        self.assertFalse(paths.available(dict(c, layer='prop', prop='beeswax')))
        self.assertFalse(paths.available(dict(c, layer='prop', prop='stone')))
        self.assertFalse(paths.available(dict(c, layer='prop', prop='wildlife-fox')))
        self.assertTrue(paths.available(dict(c, layer='prop', prop='ufo')))
        self.assertTrue(paths.available(dict(c, layer='text')))

    def test_translate_moves_whole_path(self):
        c = dict(track='T1', layer='image', path='/a.png', start=0., duration=4., x=.5, y=.5, w=.2)
        c['motion_path'] = paths.preset(c, 16/9, 'Arc over')
        before = deepcopy(c['motion_path']['points'])
        paths.translate(c, dict(x=.6))
        for a, b in zip(before, c['motion_path']['points']):
            self.assertAlmostEqual(b[0], min(1.5, a[0]+.1))
            self.assertEqual(a[1:], b[1:])

    def test_depth_changes_at_waypoints_and_repeats(self):
        c = dict(track='T1', layer='image', path='/a.png', start=2., duration=20., phase=1., w=.2, outside=True)
        track = dict(paths.preset(c, 16/9, 'Fly across'), smooth=False, ease='Steady', start=1.,
                     duration=4., finish='Repeat', points=[[0., .5, 1.], [.5, .5, 1.], [1., .5, 1.]],
                     behind=[True, False, True])
        c['motion_path'] = track
        # Layer clock = seconds - start + phase; the path starts at 1 on that clock.
        self.assertTrue(paths.behind(c, 2.5))
        self.assertFalse(paths.behind(c, 4.5))
        self.assertTrue(paths.behind(c, 6.5))
        self.assertFalse(paths.behind(c, 8.5))
        import occlusion
        mask = dict(id='m', name='M', polygons=[[[0, 0], [1, 0], [1, 1]]], enabled=True)
        self.assertFalse(occlusion.hidden(mask, c, 4.5, 16/9))
        self.assertTrue(occlusion.hidden(mask, c, 6.5, 16/9))
        c['motion_path'] = dict(track, behind=[False]*3)
        self.assertFalse(occlusion.applies(mask, c))


class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        plate = QImage(W, H, QImage.Format_RGB32)
        plate.fill(Qt.black)
        self.assertTrue(plate.save(str(self.folder/'plate.png')))
        dot = QImage(40, 40, QImage.Format_RGB32)
        dot.fill(Qt.white)
        self.assertTrue(dot.save(str(self.folder/'dot.png')))

    def test_render_matches_canvas_pose(self):
        from object_pick import geometry
        c = layer(self.folder)
        c['motion_path'] = dict(paths.preset(c, W/H, 'Swoop'), duration=3., start=0.)
        p = project(picture(self.folder), c)
        util.validate_project(p)
        for t in (0., 1.1, 2.3, 3.5):
            with self.subTest(t=t):
                x, y, width, _ = paths.pose(c, t, W/H)
                gray = frame(p, self.folder, t)
                if not 0 < x < 1:
                    continue
                cx, cy = centroid(gray)
                tx, rect = geometry(c, t, QRectF(0, 0, W, H), QImage(str(self.folder/'dot.png')).size())
                center = tx.map(rect.center())
                self.assertAlmostEqual(cx, center.x()/W, delta=.012)
                self.assertAlmostEqual(cy, center.y()/H, delta=.02)
                self.assertAlmostEqual((gray > 128).sum(), (width*W)**2, delta=.25*(width*W)**2+40)

    def test_follow_curve_flip_and_return_render(self):
        c = layer(self.folder, w=.15)
        track = dict(paths.preset(c, W/H, 'Arc over'), duration=1.5, start=0., finish='Return',
                     facing='Follow the curve', mirror=True)
        c['motion_path'] = track
        p = project(picture(self.folder), c)
        for t in (.4, 2.4):
            gray = frame(p, self.folder, t)
            self.assertGreater((gray > 128).sum(), 100)

    def test_depth_gate_hides_behind_mask_then_shows_in_front(self):
        mask = dict(id='ridge', name='Ridge', polygons=[[[0, 0], [1, 0], [1, 1], [0, 1]]], feather=0,
                    enabled=True)
        shot = picture(self.folder, scene_id='shot', foreground_masks=[mask])
        c = layer(self.folder, outside=True, outside_scene='shot')
        c['motion_path'] = dict(paths.preset(c, W/H, 'Fly across'), smooth=False, ease='Steady',
                                start=0., duration=4., finish='Hold',
                                points=[[.2, .5, 1.], [.5, .5, 1.], [.8, .5, 1.]], behind=[True, False, False])
        p = project(shot, c)
        util.validate_project(p)
        self.assertLess(frame(p, self.folder, .5).max(), 20)
        self.assertGreater((frame(p, self.folder, 3.).astype(int) > 128).sum(), 100)
        # The canvas preview uses the same depth.
        import nature
        image = QImage(W, H, QImage.Format_RGBA8888)
        image.fill(Qt.black)
        self.assertIsNotNone(nature.layer_mask(shot, c, .5, W, H))

    def test_sky_visit_follows_path_natively(self):
        clip = dict(track='T1', layer='prop', prop='meteor', name='Meteor', path=str(props.asset('meteor')),
                    start=0., duration=4., x=.5, y=.3, w=.12, rotation=0., opacity=1.,
                    flight=flight.settings(dict(prop='meteor', flight=dict(mode='once', delay=0., duration=4.,
                                                                               fade=0.))))
        clip['motion_path'] = dict(paths.preset(clip, W/H, 'Fly across'), smooth=False, ease='Steady',
                                   points=[[.15, .2, 1.], [.85, .7, 1.]], behind=[False, False])
        paths.validate(clip)
        boxes = []
        for t in (1., 3.):
            image = QImage(W, H, QImage.Format_RGBA8888)
            image.fill(0xff000000)
            box = flight.paint(image, clip, t)
            self.assertIsNotNone(box)
            boxes.append(box)
        (x1, y1, _, a1), (x2, y2, _, _) = boxes
        self.assertAlmostEqual(x1, .15+.7*.25, delta=.01)
        self.assertAlmostEqual(y1, .2+.5*.25, delta=.05)
        self.assertGreater(x2, x1+.25)
        self.assertGreater(y2, y1+.15)
        # Heading follows the drawn slope rather than the preset streak.
        self.assertAlmostEqual(a1, np.arctan2(.5*H, .7*W), delta=.05)
        p = project(picture(self.folder), clip)
        gray = frame(p, self.folder, 1.)
        self.assertGreater(gray.max(), 60)


class Dialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_edits_and_applies(self):
        from path_ui import PathDialog
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        dot = QImage(40, 40, QImage.Format_RGB32)
        dot.fill(Qt.white)
        dot.save(str(folder/'dot.png'))
        plate = QImage(W, H, QImage.Format_RGB32)
        plate.fill(Qt.darkGray)
        plate.save(str(folder/'plate.png'))
        p = project(picture(folder), layer(folder))
        dlg = PathDialog(None, p, 1, 1.)
        try:
            dlg.resize(900, 560)
            dlg.show()
            dlg.preset.setCurrentIndex(paths.PRESETS.index('Circle')+1)
            dlg.choose(dlg.preset.currentIndex())
            self.assertEqual(len(dlg.points), 9)
            dlg.pick(2)
            dlg.midpoint()
            self.assertEqual(len(dlg.points), 10)
            self.assertEqual(len(dlg.track['behind']), 10)
            dlg.remove()
            dlg.reverse()
            dlg.canvas.grab()
            dlg.toggle()
            dlg.stop()
            dlg.accept()
            target = deepcopy(p['clips'][1])
            dlg.apply(target)
            paths.validate(target)
            self.assertEqual(target['motion_path']['finish'], 'Repeat')
        finally:
            dlg.done(0)
            dlg.deleteLater()

    def test_sky_dialog_previews_one_visit(self):
        from path_ui import PathDialog
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        plate = QImage(W, H, QImage.Format_RGB32)
        plate.fill(Qt.black)
        plate.save(str(folder/'plate.png'))
        ufo = dict(track='T1', layer='prop', prop='ufo', name='UFO', path=str(props.asset('ufo')),
                   start=0., duration=10., x=.5, y=.3, w=.13, rotation=0., opacity=1.,
                   flight=flight.new_settings('ufo'))
        dlg = PathDialog(None, project(picture(folder, duration=10.), ufo), 1, 2.)
        try:
            self.assertTrue(dlg.sky)
            self.assertEqual(dlg.slider.maximum(), round(dlg.visit_length()*10))
            flight.renderer()
            dlg.sky_ready = True
            dlg.slider.setValue(dlg.slider.maximum()//2)
            dlg.canvas.resize(640, 360)
            dlg.canvas.grab()
            self.assertEqual(dlg.seconds(), 2.)
        finally:
            dlg.done(0)
            dlg.deleteLater()


class Integration(unittest.TestCase):
    """The Inspector, Layers and main-window command reach the same path."""
    @classmethod
    def setUpClass(cls):
        import embercut
        cls.app = embercut.app_init()

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, color, size in (('plate', Qt.black, (W, H)), ('dot', Qt.white, (40, 40))):
            image = QImage(*size, QImage.Format_RGB32)
            image.fill(color)
            image.save(str(self.root/(name+'.png')))
        self.p = project(picture(self.root), layer(self.root))
        self.p['media'] = [str(self.root/'plate.png')]

    def studio(self):
        from unittest.mock import patch
        from PySide6.QtCore import QSettings, QThreadPool
        import embercut
        import timeline
        storage = QSettings(str(self.root/'recent.ini'), QSettings.IniFormat)
        self.enterContext(patch.object(embercut, 'QSettings', return_value=storage))
        self.enterContext(patch.object(util, 'DATA', self.root))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.enterContext(patch('timeline.preview_data', return_value=None))
        w = embercut.Studio()

        def close():
            w.dirty = False
            w.close()
            QThreadPool.globalInstance().waitForDone(8000)
            timeline._envelopes.waitForDone(4000)
            w.deleteLater()
        self.addCleanup(close)
        w.autosave.blockSignals(True)
        w.switch(self.p)
        w.show()
        self.app.processEvents()
        return w

    def test_command_inspector_and_drag(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QPushButton
        import path_ui
        w = self.studio()
        w.idx = 1
        w.t = 1.
        self.app.processEvents()

        def accept(dlg):
            dlg.choose(paths.PRESETS.index('Arc over')+1)
            return True
        with patch.object(path_ui.PathDialog, 'exec', accept):
            w.command('motion_path')
        track = w.p['clips'][1].get('motion_path')
        self.assertIsNotNone(track)
        self.assertEqual(len(track['points']), 4)
        before = deepcopy(track['points'])
        w.idx = 1
        w.edit('x', w.p['clips'][1]['x']+.05)
        after = w.p['clips'][1]['motion_path']['points']
        self.assertAlmostEqual(after[1][0], before[1][0]+.05)
        self.app.processEvents()
        texts = {b.text() for b in w.findChildren(QPushButton)}
        self.assertIn('Edit motion path…', texts)
        # Each edit is one undo step: first the drag, then the new path.
        w.undo()
        self.assertEqual(w.p['clips'][1]['motion_path']['points'], before)
        w.undo()
        self.assertNotIn('motion_path', w.p['clips'][1])

    def test_layers_button_and_handler(self):
        from unittest.mock import patch
        from PySide6.QtCore import QThreadPool
        import layers
        import path_ui
        dlg = layers.LayerEditor(None, self.p, 1., 'edit', 1)
        try:
            dlg.resize(1100, 610)
            dlg.show()
            self.app.processEvents()
            self.assertFalse(dlg.path_button.isHidden())
            self.assertEqual(dlg.path_button.text(), 'Motion path…')
            with patch.object(path_ui.PathDialog, 'exec', lambda d: True):
                dlg.motion_path()
            self.assertIn('motion_path', dlg.current())
            self.assertEqual(dlg.path_button.text(), 'Edit motion path…')
        finally:
            dlg.reject()
            dlg.deleteLater()
            QThreadPool.globalInstance().waitForDone(3000)
            self.app.processEvents()


if __name__ == '__main__':
    unittest.main()
