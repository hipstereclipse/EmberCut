"""Fixture-only integration tests of the analytics UI. No credentials or live data."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os, unittest, time, tempfile
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QEventLoop
from PySide6.QtWidgets import QWidget
from unittest.mock import patch
import insights
from embercut import app_init

def wait(d):
    end=time.monotonic()+5
    while d.job and time.monotonic()<end:
        loop=QEventLoop();QTimer.singleShot(20,loop.quit);loop.exec()
    assert not d.job

class TestChannel:
    info={'title':'Test account','id':'123'}
    def report(self,days,stop):
        return dict(totals=dict(views=1000,minutes=10230,subscribers=5,average=412),
            daily=[dict(date=f'2026-12-{n+1:02}',views=v,minutes=45) for n,v in enumerate([23,40,100,30,47,62])],
            terms=[dict(term='ocean waves',views=22,minutes=99)],
            videos=[dict(id='test0000001',title='Long sample',duration=43200,views=1000,minutes=9300,average=421,subscribers=2),
                    dict(id='test0000002',title='Short sample',duration=300,views=46,minutes=120,average=62,subscribers=0)])
    def disconnect(self):self.info={}

def result(*args,**kwargs):
    return dict(topics=[dict(topic=t,recent=6,previous=4,average=203.9,prior_average=172.3,change=18.3,latest='2026-12-16') for t in ('Forest','Rain')],
                videos=[dict(id='test0000001',topic='Forest',channel='Sample',period='recent',title='Test clip',duration=43200,date='2026-12-16',views=181,per_day=90.5)])
class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=app_init()
    def setUp(self):
        self.w=QWidget()
        self.w.channel=TestChannel()
        self.d=insights.Insights(self.w)
        self.d.show()
        self.app.processEvents()
    def tearDown(self):
        self.d.close();self.w.close()
        self.app.processEvents()
    def test_channel(self):
        d=self.d
        d.pages.setCurrentIndex(1)
        d.fetch();wait(d)
        self.assertEqual(d.top.rowCount(),2)
        d.long_only.setChecked(True)
        self.assertEqual(d.top.rowCount(),1)
        self.assertEqual(d.top.selected()['title'],'Long sample')
        d.grab()
        d.use_query()
        self.assertEqual(d.topics.text(),'ocean waves')
        self.assertEqual(d.pages.currentIndex(),0)
        d.change()
        self.assertIsNone(self.w.channel)
        self.assertEqual(d.terms.rowCount(),0)
    @patch('trends.discover',side_effect=result)
    def test_compare(self,discover):
        d=self.d
        d.topics.setText('Forest, rain, forest')
        d.scan();wait(d)
        self.assertEqual(len(discover.call_args.args[1]),2)
        self.assertEqual(d.stats.rowCount(),2)
        self.assertEqual(d.matches.rowCount(),1)
        d.stats.setCurrentCell(1,1)
        self.assertEqual(d.matches.rowCount(),0)
        d.showall.setChecked(True)
        self.assertEqual(d.matches.rowCount(),1)
        d.grab()
        d.create()
        self.assertEqual(d.idea,'Rain')
    def test_limit(self):
        self.d.topics.setText('1,2,3,4,5,6')
        self.d.scan()
        self.assertIsNone(self.d.job)
        self.assertIn('five',self.d.status.text())
if __name__=='__main__':unittest.main()
