"""Motion, placement, local lighting and window occlusion through real editor paths."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from actions import Actions
import behavior
import engine
from layers import LayerEditor
import nature
from prop_preview import PropChooser
import props
import scenery
import util


class NatureLayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def editor(self):
        p=util.baseproject()
        p['clips'].append(scenery.BY_KEY['ryokan'].clip())
        with patch.object(LayerEditor,'load_frame'):
            d=LayerEditor(None,p,0,'browse')
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        self.enterContext(patch.object(d.shelf,'record_add'))
        return d

    def test_catalog_size_and_actions(self):
        d=self.editor()
        for key,item in nature.ITEMS.items():
            with self.subTest(key=key):
                index=d.prop_choice.findData(key)
                self.assertGreaterEqual(index,0)
                d.add_prop(index,position=(.5,.54))
                c=d.current()
                self.assertTrue(Path(c['path']).is_file())
                self.assertGreaterEqual(len(behavior.states(c)),4)
                self.assertTrue(all(row['state'] in nature.states(key) for row in nature.natural(key)))
                def feet():
                    return c['y']+d.aspect*c['w']*item['aspect']*(item.get('ground',.965)-.5)
                y=feet()
                d.fields['w'].setValue(10.)
                self.assertAlmostEqual(c['w'],.10)
                self.assertAlmostEqual(y,feet())
                d.place_nature(1)
                self.assertTrue(nature.outside(c))
                self.assertFalse(d.art(c).isNull())
                self.assertEqual(c['prop'],key)
                d.undo()
                self.assertFalse(nature.outside(d.current()))

    def test_choose_outside_season_and_save(self):
        d=self.editor()
        def choose(dialog):
            dialog.season.setCurrentText('Autumn')
            dialog.motion.setCurrentIndex(dialog.motion.findData('gust'))
            dialog.outdoors.click()
            dialog.accept()
            return dialog.result()
        with patch.object(PropChooser,'exec',choose):
            d.browse_prop(d.prop_choice.findData('botany-birch'))
        c=d.current()
        self.assertEqual((c['program'][0]['state'],c['season'],c['outside']),('gust','autumn',True))
        d.flip_subject.click()
        d.nature_light.setValue(67)
        d.change(opacity=.81)
        d.season.activated.emit(3)
        self.assertEqual(c['season'],'winter')
        dialog=Actions(d,c)
        dialog.natural()
        d.change(program=dialog.program)
        dialog.reject()
        self.assertGreater(len(c['program']),2)
        d.accept()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'Snow.ember'
            util.savejson(path,d.project)
            saved=util.loadproject(path)['clips'][-1]
            self.assertEqual(saved,c)
            self.assertEqual((saved['flip_subject'],saved['exposure'],saved['opacity']),(True,.67,.81))

    def test_light_and_matte(self):
        c=dict(prop='wildlife-dog',x=.5,y=.5,w=.31)
        bg=QImage(320,180,QImage.Format_RGBA8888)
        bg.fill(0xff202020)
        dim=nature.match_light(c,bg)
        bg.fill(0xffd0d0d0)
        self.assertLess(dim,nature.match_light(c,bg))
        for spec in scenery.SCENES:
            if spec.windows:
                self.assertTrue(nature.glass(spec.clip()).is_file())
        for room in ('cabin','room'):
            self.assertTrue(nature.glass(dict(room=room)).is_file())

    def test_real_window_animation_and_seek(self):
        project=util.baseproject()
        project.update(width=480,height=270)
        base=scenery.BY_KEY['ryokan'].clip()
        base.update(animation=dict(strength=0,atmosphere=0,weather=0,intensity=0))
        key='wildlife-rabbit'
        obj=dict(track='T1',layer='prop',prop=key,x=.635,y=.44,w=.36,outside=True,
                 name='Rabbit',start=0,duration=20,path=str(props.asset(key)),
                 program=[dict(state='listen'),dict(state='forage')])
        def render(clips,at,frames):
            with tempfile.TemporaryDirectory() as tmp:
                cmd=engine.command(dict(project,clips=clips),tmp,start=at,duration=frames/24,audio=False)
                raw=subprocess.check_output(cmd+['-pix_fmt','rgb24','-f','rawvideo','pipe:1'],cwd=tmp,timeout=60)
                return np.frombuffer(raw,dtype=np.uint8).reshape(frames,270,480,3)
        original=render([base],0,1)
        motion=render([base,obj],0,150)
        self.assertGreater(np.max(abs(motion[0].astype(int)-motion[40])),5)
        # The window begins at x=.51. The rabbit straddles the woodwork.
        diff=abs(motion[0].astype(int)-original[0])
        self.assertLess(np.mean(diff[:,:220]),4)
        self.assertGreater(np.max(diff[:,265:]),45)
        seek=render([base,obj],6.125,1)
        self.assertLess(np.mean(abs(motion[147].astype(int)-seek[0])),2.5)
        self.assertEqual(obj['program'][0],dict(state='listen'))
