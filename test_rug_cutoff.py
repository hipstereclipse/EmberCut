"""Photographic floor clipping, saved handles, and project/export parity."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtCore import QPoint, Qt, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

import embercut
import rug
import rug_ui
import scenery
import timeline
from test_rugs import render
from test_rug_ui import drag


class CutoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = embercut.app_init()

    def test_mirrored_edit_transaction(self):
        clip = dict(scenery.BY_KEY['observatory'].clip(),mirror=True)
        saved = deepcopy(clip)
        with patch.object(rug_ui.RugDialog,'preview'):
            editor = rug_ui.RugDialog(None,dict(clips=[clip]),0,1)
            self.addCleanup(editor.deleteLater)
            self.addCleanup(editor.reject)
            editor.resize(970,630)
            editor.show()
            canvas = editor.canvas
            canvas.draw(QImage(640,360,QImage.Format_RGB32))
            self.app.processEvents()
            editor.cut_edit.click()
            self.assertEqual(editor.clip,saved)
            initial = canvas.outline()
            # Move the outermost left corner away from its neighbours.
            corner = min(range(len(initial.points)),key=lambda k:initial.points[k])
            drag(canvas,initial.grips[corner].toPoint(),QPoint(32,-10))
            points = canvas.outline().points
            self.assertLess(points[corner][0],initial.points[corner][0])
            self.assertEqual(len(editor.history),1)
            editor.undo()
            self.assertEqual(editor.clip,saved)
            editor.redo()
            self.assertEqual(canvas.outline().points,points)
            editor.cut_new.click()
            a,b,*_ = canvas.outline().grips
            drag(canvas,((a+b)/2).toPoint(),QPoint(0,12))
            self.assertEqual(len(canvas.outline().points),5)
            QTest.keyClick(canvas,Qt.Key_Delete)
            self.assertEqual(len(canvas.outline().points),4)
            start = canvas.outline()
            drag(canvas,start.path.boundingRect().center().toPoint(),QPoint(12,-16))
            self.assertLess(canvas.outline().points[0][1],start.points[0][1])
            stored = json.loads(json.dumps(editor.clip))
            self.assertEqual(rug.state(stored),rug.state(editor.clip))
            self.assertNotEqual(timeline.preview_key(clip),timeline.preview_key(stored))
            hash(timeline.preview_key(stored))
            editor.cut_reset.click()
            self.assertNotIn('cutoff',rug.state(editor.clip))
            self.assertEqual(clip,saved)
            self.assertTrue(QThreadPool.globalInstance().waitForDone(12000))

    def test_invalid_outline_and_foreground_protection(self):
        for key in rug.MASKS:
            self.assertTrue(rug.cutoff(key,rug.default_cutoff(key)),key)
        for bad in ([],[[0,250],[0,250],[2,256]], [[0,240],[640,350],[0,350],[640,240]],
                    [None,None,None],[[float('nan'),270],[240,320],[120,290]]):
            self.assertNotIn('cutoff',rug.state(dict(scene='jardin',rug=dict(cutoff=bad))))
        base = dict(scene='jardin')
        settings = dict(rug.reset(base),cutoff=[[0,204],[640,204],[640,360],[0,360]],width=2)
        full = dict(base,rug=settings)
        self.assertFalse(rug.hit(full,381/640,316/360))
        self.assertFalse(rug.hit(dict(full,mirror=True),1-381/640,316/360))
        bare = rug.classic_overlay(dict(base,rug=dict(enabled=False)),640,360)
        self.assertEqual(rug.classic_overlay(full,640,360).pixel(381,316),bare.pixel(381,316))

    def test_cut_original_keeps_photo_inside_and_design_swap_keeps_cutoff(self):
        clip = dict(scene='noel')
        self.assertEqual(rug.sources(clip),())
        clip['rug'] = dict(rug.reset(clip),cutoff=[[90,285],[315,285],[315,360],[90,360]])
        self.assertTrue(rug.sources(clip))
        photo = QImage(str(scenery.BY_KEY['noel'].path)).scaled(640,360)
        edited = QImage(photo)
        rug.paint(edited,clip)
        bare = QImage(photo)
        rug.paint(bare,dict(clip,rug={'enabled':False}))
        self.assertEqual(edited.pixel(245,342),photo.pixel(245,342))
        self.assertEqual(edited.pixel(405,342),bare.pixel(405,342))
        self.assertNotEqual(edited.pixel(405,342),photo.pixel(405,342))
        self.assertEqual(rug.select_design(clip,'sisal')['cutoff'],rug.state(clip)['cutoff'])

    def test_new_photo_uses_cutoff_in_preview_and_export(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'new.png'
            source = QImage(640,360,QImage.Format_RGB32)
            source.fill(Qt.gray)
            self.assertTrue(source.save(str(path)))
            clip = dict(track='V1',start=0,duration=3,path=str(path),mirror=True)
            self.assertFalse(rug.available(clip))
            clip['rug'] = dict(rug.reset(clip),cutoff=[[70,210],[320,210],[320,360],[70,360]])
            self.assertTrue(rug.hit(clip,.6,.9))
            self.assertFalse(rug.hit(clip,.4,.9))
            project = dict(fps=24,width=640,height=360,clips=[clip])
            for preview in (False,True):
                image = render(project,preview)
                self.assertGreater(image[310:,340:410].std(),6)
                self.assertLess(image[310:,200:275].std(),3)
