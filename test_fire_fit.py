"""Placement, fixed cutoffs and the two levels of the fireplace edit."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, Qt, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

import embercut
import fire_fit
import fire_fit_ui
import hearth_ui
import mantel
import scene_ui
import scenery
import util


class FireGeometry(unittest.TestCase):
    def test_roundtrip_and_mirror_registered_poses(self):
        for key in scenery.HEARTHS:
            fire = dict(**scenery.placement(scenery.BY_KEY[key].clip()),
                        fire_fit=dict(dx=.09, dy=-.04, scale=.85, feather=3,
                                      cutoff=[[-.16,-.1],[.21,-.08],[.27,.19],[.01,.33],[-.2,.21]]))
            old = deepcopy(fire)
            for aspect in (16/9, 1., .75):
                placed = fire_fit.placed(fire, aspect)
                region = fire_fit.region(fire, aspect)
                flipped = dict(fire)
                scene_ui._mirror_layer(flipped)
                self.assertEqual(old,fire)
                reflected = fire_fit.placed(flipped, aspect)
                self.assertAlmostEqual(placed['x'] + reflected['x'], 1)
                self.assertAlmostEqual(placed['y'], reflected['y'])
                for (x,y),(u,v) in zip(region['polygons'][0],fire_fit.region(flipped,aspect)['polygons'][0]):
                    self.assertAlmostEqual(x+u,1.)
                    self.assertAlmostEqual(y,v)
                for pos in [*fire['fire_fit']['cutoff'], (-1.1,.7), (1.8,1.4)]:
                    x,y = fire_fit.unproject(fire,aspect,*fire_fit.project(fire,aspect,*pos))
                    self.assertAlmostEqual(x,pos[0])
                    self.assertAlmostEqual(y,pos[1])
                scene_ui._mirror_layer(flipped)
                self.assertEqual(flipped['fire_fit'],fire['fire_fit'])

    def test_keyframes_keep_their_offsets_and_the_mask_stays_put(self):
        clip = dict(x=.5,y=.5,w=.25,rotation=90,
                    keyframes=dict(x=[dict(time=0,value=.4),dict(time=1,value=.5)]),
                    fire_fit=dict(cutoff=[[-.1,0],[.2,0],[0,.3]]))
        before = deepcopy(clip)
        moved = dict(clip, fire_fit=fire_fit.moved(clip, 2., -.125, .05))
        pose = fire_fit.placed(moved, 2.)
        self.assertAlmostEqual(pose['x'], .375)
        self.assertAlmostEqual(pose['y'], .55)
        self.assertEqual([k['value'] for k in pose['keyframes']['x']], [.275, .375])
        self.assertEqual(fire_fit.region(moved, 2.),fire_fit.region(clip, 2.))
        self.assertEqual(clip,before)

    def test_reject_malformed_or_crossing_boundaries_on_open(self):
        project = scenery.fireplace_project(scenery.BY_KEY['chalet'].clip())
        for value in (None, dict(scale=0), dict(dx=float('nan')), dict(dy=True), dict(extra=1),
                      dict(feather=1), dict(cutoff=[[0,0],[0,.3],[.1,1],[0,.7]]),
                      dict(cutoff=[[0,0],[1,.7],[0,1],[1,0]]),dict(cutoff=[[0,0],[1,0],[0,'1']])):
            project['clips'][2]['fire_fit'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                util.validate_project(project)


class FirePlacementEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def setUp(self):
        self.project = scenery.fireplace_project(scenery.BY_KEY['observatory'].clip(),wood='pine')
        self.fire = self.project['clips'][2]
        self.before = deepcopy(self.project)
        self.bg = QImage(960,540,QImage.Format_RGB32)
        self.bg.fill(Qt.black)
        self.enterContext(patch.object(fire_fit_ui.FireFitDialog, 'refine'))

    def tearDown(self):
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()

    def editor(self):
        d = fire_fit_ui.FireFitDialog(None, self.fire, self.bg, 1.)
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        d.resize(1060,630)
        d.show()
        self.app.processEvents()
        return d

    def drag(self, canvas, point, dx, dy):
        start = point.toPoint()
        QTest.mousePress(canvas, Qt.LeftButton, pos=start)
        QTest.mouseMove(canvas, start+QPoint(dx//2,dy//2))
        QTest.mouseMove(canvas, start+QPoint(dx,dy))
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=start+QPoint(dx,dy))

    def test_pointer_outline_history_and_reset(self):
        d = self.editor()
        c = d.canvas
        d.closeup.click()
        self.drag(c,c.fire_path().boundingRect().center(),17,-7)
        self.assertEqual(len(d.history),1)
        pose = fire_fit.placed(d.clip,d.aspect)
        self.assertAlmostEqual((pose['x']-self.fire['x'])*c.frame().width(),17)
        self.assertAlmostEqual((pose['y']-self.fire['y'])*c.frame().height(),-7)
        d.edit_edges.click()
        outline = c.outline()
        initial = deepcopy(d.fit)
        self.drag(c,(outline[1]+outline[2])/2,4,10)
        self.assertEqual(len(d.history),3)
        self.assertEqual(len(d.fit['cutoff']),7)
        after = c.outline()
        self.assertAlmostEqual((after[2]-(outline[1]+outline[2])/2).y(),10,places=5)
        QTest.keyClick(c,Qt.Key_Z,Qt.ControlModifier)
        self.assertEqual(d.fit,initial)
        d.redo()
        QTest.mouseClick(c,Qt.RightButton,pos=c.outline()[2].toPoint())
        self.assertEqual(len(d.fit['cutoff']),6)
        self.drag(c,c.outline().boundingRect().center(),-5,9)
        self.assertAlmostEqual((c.outline()[0]-outline[0]).x(), -5)
        self.assertAlmostEqual((c.outline()[0]-outline[0]).y(), 9)
        self.assertEqual(pose['x'],fire_fit.placed(d.clip,d.aspect)['x'])
        d.feather.setValue(6)
        fixed = deepcopy(d.fit['cutoff'])
        d.move_fire.click()
        QTest.keyClick(c,Qt.Key_Down)
        d.size_slider.setValue(96)
        self.assertEqual(d.fit['cutoff'],fixed)
        d.reset_position.click()
        self.assertEqual(d.fit,dict(cutoff=fixed,feather=6))
        d.reset_edges.click()
        self.assertEqual(d.fit,{})
        self.assertEqual(self.project,self.before)

    def test_nested_dialog_apply_cancel_save_reload_and_mantel(self):
        def configure(editor):
            editor.show()
            self.app.processEvents()
            editor.edit_edges.click()
            editor.feather.setValue(4)
            editor.move_fire.click()
            QTest.keyClick(editor.canvas,Qt.Key_Left)
            editor.submit.click() if accept else editor.reject()
            return editor.result()

        with patch.object(hearth_ui.HearthDialog,'load_background',lambda d,_:d.ready(self.bg)), \
                patch.object(hearth_ui.HearthDialog,'refine'), \
                patch.object(fire_fit_ui.FireFitDialog,'exec',configure):
            d = hearth_ui.HearthDialog(None,self.project,2,1.)
            self.addCleanup(d.deleteLater)
            self.addCleanup(d.reject)
            for accept in (False, True):
                d.position.click()
                self.assertEqual('fire_fit' in d.fire,accept)
                self.assertEqual(self.project,self.before)
            fitted = deepcopy(d.fire['fire_fit'])
            d.mantels.select('artdeco')
            d.change_mantel(d.mantels.currentItem())
            self.assertTrue(mantel.view_for(d.fire,d.project['clips'],1.,960,540))
            self.assertEqual(d.fire['fire_fit'],fitted)
            d.submit.click()
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder)/'shape.ember'
                util.savejson(path,d.project)
                p = util.loadproject(path)
            self.assertEqual(p,d.project)
            self.assertEqual(p['clips'][2]['fire_fit'],fitted)
            self.assertEqual(p['clips'][1],self.before['clips'][1])
