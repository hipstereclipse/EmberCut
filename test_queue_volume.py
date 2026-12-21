"""Check queue controls, audition gain and the actual samples in a mixed cycle."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock,patch

import numpy as np
from PySide6.QtCore import QModelIndex,QUrl
from PySide6.QtWidgets import QApplication
import player,sounds,style,util


class QueueVolumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        work=tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.folder=Path(work.name)
        path=str(cls.folder/'tone.wav')
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=r=48000:d=1','-ac','2',path],check=True)
        cls.song=dict(kind='Music',name='Tone',genre='Test',path=path,duration=1,level=.5)

    def setUp(self):
        self.screen=player.Monitor()
        self.transport=player.Transport(self.screen)
        self.dialog=sounds.Playlist(None,[self.song],self.transport,0)
        self.addCleanup(self.dialog.reject)

    def test_duplicate_reorder_save_and_edit(self):
        d=self.dialog
        self.assertFalse(d.song_volume.isEnabled())
        d.append(self.song)
        d.song_volume.setValue(25)
        d.append(self.song)
        self.assertEqual(d.percent.value(),100)
        d.percent.setValue(150)
        self.assertNotIn('volume',self.song)
        self.assertTrue(d.queue.model().moveRow(QModelIndex(),0,QModelIndex(),2))
        self.assertEqual([r['volume'] for r in d.entries()],[1.5,.25])
        with patch('sounds.random.shuffle',lambda rows:rows.reverse()):
            d.shuffle()
        d.queue.setCurrentRow(0)
        self.assertEqual(d.song_volume.value(),25)
        d.finish((self.song['path'],2,[1]))
        p=util.baseproject()
        p['clips'].append(dict(d.clip,volume=.3))
        path=self.folder/'playlist.ember'
        util.savejson(path,p)
        saved=util.loadproject(path)['clips'][0]
        edit=sounds.Playlist(None,[self.song],self.transport,0,saved)
        self.assertEqual(edit.song_volume.value(),150)
        edit.song_volume.setValue(0)
        edit.finish((self.song['path'],2,[1]))
        self.assertEqual([r['volume'] for r in edit.clip['playlist']],[.25,0])
        self.assertEqual(saved['playlist'][1]['volume'],1.5)
        self.assertEqual(edit.clip['volume'],.3)
        edit.remove()
        self.assertEqual(edit.percent.value(),25)
        edit.remove()
        self.assertFalse(edit.percent.isEnabled())

    def test_audition_tracks_the_playing_copy(self):
        d,t=self.dialog,self.transport
        t.out=MagicMock()
        t.audition=MagicMock()
        t.audition.source.return_value=QUrl.fromLocalFile(self.song['path'])
        t.audition.isPlaying.return_value=True
        t.volume(.4)
        t.levels[self.song['path']]=.5
        d.append(self.song)
        d.preview_song()
        d.song_volume.setValue(25)
        t.out.setVolume.assert_called_with(.05)
        d.append(self.song)
        d.song_volume.setValue(0)
        t.out.setVolume.assert_called_with(.05)
        d.preview_song()
        t.out.setVolume.assert_called_with(0)
        t.listen(self.song['path'])
        self.assertEqual(t.audition.play.call_count,3)
        d.song_volume.setValue(150)
        t.out.setVolume.assert_called_with(.2)

    def test_only_remix_if_sources_or_mix_settings_changed(self):
        rows=[dict(self.song,volume=.5)]*2
        job=style.Job(None)
        with patch.object(util,'DATA',self.folder):
            path,duration,cuts=sounds.sequence(rows,.1,job)
        saved=dict(playlist=rows,path=path,crossfade=.1,cuts=cuts)
        with patch.object(sounds,'sequence',return_value=None) as mix:
            d=sounds.Playlist(None,[self.song],self.transport,6,saved)
            d.lane.setCurrentText('A5')
            d.extend.setChecked(False)
            d.finish(sounds.mix_queue(d.entries(),d.fade.value(),saved,job))
            mix.assert_not_called()
            self.assertEqual(d.clip['track'],'A5')
            self.assertEqual(d.clip['duration'],6)
            self.assertEqual(d.clip['path'],path)
            self.assertIsNone(sounds.mix_queue(rows,.2,saved,job))
            self.assertIsNone(sounds.mix_queue([dict(rows[0],volume=1),rows[1]],.1,saved,job))
            os.utime(path,ns=(1,1))
            self.assertIsNone(sounds.mix_queue(rows,.1,saved,job))
            self.assertEqual(mix.call_count,3)

    def test_rendered_song_gains(self):
        # A legacy row has no volume. Its recording trim still applies.
        rows=[dict(self.song,volume=.25),self.song,dict(self.song,volume=0)]
        def samples(path):
            pcm=subprocess.check_output(['ffmpeg','-v','error','-i',path,'-f','f32le','-'])
            return np.abs(np.frombuffer(pcm,'<f4').reshape(-1,2))
        original=samples(self.song['path']).max()
        for fade in [0,.1]:
            with self.subTest(fade=fade),patch.object(util,'DATA',self.folder):
                path,length,cuts=sounds.sequence(rows,fade,style.Job(None))
                self.assertAlmostEqual(length,3*(1-fade))
                mixed=samples(path)
                for start,expected in zip([0,*cuts],[.125,.5,0.]):
                    offset=round((start+.3)*48000)
                    self.assertAlmostEqual(mixed[offset:offset+9600].max()/original,expected,places=4)
