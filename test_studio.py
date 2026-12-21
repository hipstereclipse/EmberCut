"""Exercise the GUI and media workflows locally, with no network or live secrets."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os, time, tempfile, base64
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock
from PySide6.QtCore import QTimer, QEventLoop, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QSlider,QPushButton,QDoubleSpinBox
import embercut,engine,creator,sounds,util,style

def wait(check,limit=15):
    t=time.monotonic()
    while not check() and time.monotonic()-t<limit:
        q=QEventLoop()
        QTimer.singleShot(30,q.quit)
        q.exec()
    assert check(), 'UI timed out'

class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=embercut.app_init()
        cls.work=tempfile.TemporaryDirectory()
        cls.dir=Path(cls.work.name)
        cls.old=util.DATA
        util.DATA=cls.dir
        cls.w=embercut.Studio()
        cls.w.show()
    @classmethod
    def tearDownClass(cls):
        cls.w.dirty=False
        cls.w.close()
        style.QThreadPool.globalInstance().waitForDone()
        util.DATA=cls.old
        cls.work.cleanup()
    def setUp(self):
        self.w.switch(util.demo())
    def test_library(self):
        lib=self.w.library
        lib.showtab('Sounds')
        self.assertGreaterEqual(len(lib.stock),178)
        self.assertTrue(all(Path(item['path']).is_file() for item in lib.stock))
        lib.filter.setCurrentText('Music')
        songs=[r for r in lib.stock if r['kind']=='Music']
        self.assertEqual(lib.rows.count(),len(songs))
        self.assertGreaterEqual(len(songs),62)
        self.assertGreater(sum(r['duration'] for r in songs),14*3600)
        self.assertGreater(min(r['duration'] for r in songs),300)
        fires=[r for r in lib.stock if r['kind']=='Fire']
        self.assertGreaterEqual(len(fires),6)
        self.assertTrue(all(r['file'].startswith('recordings/') and r['duration']%48==0 for r in fires))
        for r in songs+fires:
            self.assertTrue(r['artist'] and r['license'])
            if r['license']=='Embercut Originals':
                self.assertTrue((util.LIB/r['source']).is_file())
            else:self.assertTrue(r['source'].startswith('https://'))
        for term,count in [('journeys',20),('Fireside Ballads',6)]:
            lib.search.setText(term)
            self.assertGreaterEqual(lib.rows.count(),count)
        lib.search.clear()
        lib.sort.setCurrentText('Longest')
        self.assertEqual(lib.rows.item(0).data(Qt.UserRole)['duration'],max(r['duration'] for r in songs))
        lib.sort.setCurrentIndex(0)
        lib.search.setText('silent night')
        self.assertIn('Carols',lib.rows.item(0).data(Qt.UserRole)['name'])
        lib.search.setText('dvorak')
        self.assertIn('Dvořák',lib.rows.item(0).data(Qt.UserRole)['name'])
        lib.search.setText('Christmas')
        entry=lib.rows.item(0).data(Qt.UserRole)
        self.assertIn('Christmas',entry['genre'])
        with patch.object(sounds,'QSettings'):
            lib.toggle(entry['path'])
            lib.showtab('Favorites')
            self.assertTrue(lib.rows.count()>=1)
            lib.toggle(entry['path'])
        lib.showtab('Sounds')
        w=self.w
        for kind,k in [('Wind','A2'),('Music','A3'),('Ambience','A4'),('Effects','A5')]:
            item=next(r for r in lib.stock if r['kind']==kind)
            w.add_asset(item)
            self.assertEqual(w.p['clips'][-1]['track'],k)
            self.assertAlmostEqual(w.p['clips'][-1]['duration'],item['duration'] if kind in ('Effects','Music') else w.picture_end())
            if kind=='Music':
                self.assertAlmostEqual(w.picture_end(),item['duration'])
                for c in w.p['clips'][:3]:self.assertAlmostEqual(c['duration'],item['duration'])
        w.mixer('A2','level',.5)
        self.assertAlmostEqual(util.mixed(w.p)['clips'][2]['volume'],.3)
        w.mixer('A2','off',True)
        self.assertTrue(util.mixed(w.p)['clips'][2]['hidden'])
    def test_placed_sound_controls(self):
        w=self.w
        w.switch(util.baseproject())
        row=next(r for r in w.library.stock if r['name']=='Log Collapse')
        # Two identical sounds in exactly the same spot, with the second selected.
        for _ in range(2):w.drop_asset(row['path'],'A5',0)
        self.assertEqual(w.idx,1)
        def volumes():
            return [s for s in w.insp.scroll.widget().findChildren(QSlider)
                    if s.accessibleName().startswith('Clip volume')]
        volumes()[0].setValue(35)
        w.insp.mix.click()
        first,second=volumes()
        self.assertEqual([first.value(),second.value()],[60,35])
        first.setSliderDown(True)
        first.setSliderPosition(15)
        self.assertEqual(w.p['clips'][0]['volume'],.6)
        first.setSliderDown(False)
        self.assertEqual(w.p['clips'][0]['volume'],.15)
        second.parentWidget().findChild(QDoubleSpinBox).setValue(120)
        first.parentWidget().findChild(QPushButton).click()
        self.assertEqual(w.idx,1)
        self.assertTrue(w.p['clips'][0]['muted'])
        self.assertFalse(w.p['clips'][1].get('muted'))
        self.assertEqual(w.p['clips'][1]['volume'],1.2)
        w.undo()
        self.assertFalse(w.p['clips'][0].get('muted'))
        w.redo()
        w.insp.lanes.click()
        w.mixer('A5','level',.5)
        path=self.dir/'placements.ember'
        util.savejson(path,w.p)
        restored=util.loadproject(path)
        self.assertEqual(restored,w.p)
        self.assertEqual([c['volume'] for c in util.mixed(restored)['clips']],[.075,.6])
        self.assertNotIn('volume',row)
        w.insp.clips.click()
        w.timeline.select_clip(0)
        self.assertEqual(volumes()[0].value(),15)
        w.command('copy')
        volumes()[0].setValue(90)
        w.seek(5)
        w.command('split')
        volumes()[0].setValue(0)
        self.assertEqual([c['volume'] for c in w.p['clips']],[.15,.9,0,1.2])

    def test_playlist(self):
        w=self.w
        dlg=sounds.Playlist(w,w.library.stock,w.player,192)
        dlg.show()
        # Real long songs. Force a second full cycle to test rounding at a fractional boundary.
        tracks=dlg.rows[:2]
        for r in tracks:dlg.append(r)
        cycle=sum(r['duration'] for r in tracks)-4
        dlg.seconds=cycle+30
        dlg.align.setChecked(True)
        dlg.start()
        wait(lambda:dlg.clip is not None,75)
        self.assertAlmostEqual(dlg.clip['duration'],cycle*2,places=3)
        self.assertAlmostEqual(engine.probe(dlg.clip['path'])['duration'],cycle,places=3)
        self.assertEqual(dlg.clip['cuts'],[tracks[0]['duration']-2])
        clip=dict(dlg.clip,start=10,muted=True,volume=.35,fade=1)
        edit=sounds.Playlist(w,w.library.stock,w.player,2*cycle,clip)
        edit.finish((dlg.clip['path'],cycle,dlg.clip['cuts']))
        self.assertEqual(edit.clip['start'],10)
        self.assertTrue(edit.clip['muted'])
        self.assertEqual(edit.clip['fade'],1)
    def test_playback(self):
        w=self.w
        w.seek(4)
        wait(lambda:not w.monitor.frame.isNull())
        w.toggle_play()
        wait(lambda:w.t>4.25)
        w.stop()
        self.assertIsNone(w.player.stream)
    def test_timeline(self):
        w=self.w
        w.edit('motion','Drift')
        w.edit('fade',2)
        w.seek(10)
        w.command('split')
        self.assertEqual(len(w.p['clips']),3)
        self.assertEqual(w.p['clips'][1]['phase'],10)
        self.assertEqual(w.p['clips'][1]['offset'],10)
        self.assertEqual(w.p['clips'][0]['phase_length'],480)
        w.undo()
        self.assertEqual(len(w.p['clips']),2)
        w.redo()
        w.command('delete')
        w.undo()
        output=self.dir/'saved.ember'
        w.path=output
        self.assertTrue(w.save())
        self.assertEqual(util.loadproject(output),w.p)
        timeline=w.timeline
        start=timeline.rect_for(w.p['clips'][1]).center()
        QTest.mousePress(timeline,Qt.LeftButton,pos=start)
        end=start
        from PySide6.QtCore import QPoint
        target=QPoint(end.x(),int(timeline.rows['V2'][0]+8))
        QTest.mouseMove(timeline,target)
        QTest.mouseRelease(timeline,Qt.LeftButton,pos=target)
        self.assertEqual(w.p['clips'][1]['track'],'V2')
    def test_project_export(self):
        w=self.w
        w.add_asset(next(r for r in w.library.stock if r['kind']=='Music'))
        p=util.mixed(w.p)
        for c in p['clips']:c['duration']=1.5
        p.update(width=480,height=270,quality='Draft')
        p['clips'].append(dict(track='T1',start=.2,duration=1,text='Winter',name='Title'))
        dst=str(self.dir/'clip.mp4')
        engine.render(p,dst,repeat_seconds=5)
        info=engine.probe(dst)
        self.assertTrue(info['audio'] and info['video'])
        self.assertEqual(info['duration'],5)
    @patch('creator.requests.post')
    def test_openai(self,post):
        config={'key':'offline-test-only','text':'example','image':'example'}
        post.return_value.status_code=200
        post.return_value.json.return_value={'output':[{'content':[{'type':'output_text','text':'A snowy castle'}]}]}
        self.assertEqual(creator.api_call(config,'refine','snow'),'A snowy castle')
        self.assertFalse(post.call_args.kwargs['json']['store'])
        post.return_value.json.return_value={'data':[{'b64_json':base64.b64encode((util.EXAMPLE/'studio/hall.png').read_bytes()).decode()}]}
        self.assertTrue(Path(creator.api_call(config,'art','snow')).is_file())
        post.return_value.status_code=401
        with self.assertRaisesRegex(RuntimeError,'401'):creator.api_call(config,'copy','x')

if __name__=='__main__':unittest.main()
