"""Regression tests for browsing and arranging without leaving the keyboard."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
import player
import sounds


class LibraryWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.stock=[dict(kind='Music',name=f'Cafe {i}',path=f'/test/{i}.wav',duration=60+i,
                        genre='Beat',category='Lo-fi',artist='Álex',moods=['Calm'])
                   for i in range(60)]

    def setUp(self):
        self.enterContext(patch.object(sounds,'stock',return_value=self.stock))
        self.enterContext(patch.object(sounds,'QSettings')).return_value.value.return_value=[]

    def browser(self):
        lib=sounds.Library(QWidget())
        self.addCleanup(lib.close)
        lib.resize(240,465)
        lib.show()
        lib.showtab('Sounds')
        QTest.qWait(20)
        return lib

    def test_results_change_without_stale_controls(self):
        lib=self.browser()
        added,heard=[],[]
        lib.add.connect(added.append)
        lib.preview.connect(heard.append)
        first=lib.rows.itemWidget(lib.rows.item(0))
        first.star.click()
        self.assertIn(self.stock[0]['path'],lib.fav)
        with patch.object(sounds,'search_text',wraps=sounds.search_text) as index:
            lib.search.setText('alex lo fi')
            lib.search.setText('alex lo fi 59')
            self.assertEqual(index.call_count,len(self.stock))
        self.assertEqual(lib.rows.count(),1)
        current=lib.rows.itemWidget(lib.rows.item(0))
        self.assertIs(first,current)
        current.add.click()
        current.preview.click()
        self.assertEqual(added,[self.stock[-1]])
        self.assertEqual(heard,[self.stock[-1]['path']])
        current.star.click()
        self.assertIn(self.stock[-1]['path'],lib.fav)
        lib.reset.click()
        QTest.qWait(20)
        self.assertEqual(lib.rows.count(),len(self.stock))
        lib.rows.itemWidget(lib.rows.item(0)).add.click()
        self.assertEqual(added[-1],self.stock[0])

    def test_keyboard_and_independent_tabs(self):
        lib=self.browser()
        added,heard=[],[]
        lib.add.connect(added.append)
        lib.preview.connect(heard.append)
        lib.filter.setCurrentText('Music')
        lib.music.category.setCurrentText('Lo-fi')
        lib.music.mood.setCurrentText('Calm')
        lib.sort.setCurrentText('Longest')
        lib.search.setFocus()
        lib.search.setText('alex')
        QTest.keyClick(lib.search,Qt.Key_Down)
        QTest.keyClick(lib.rows,Qt.Key_Down)
        QTest.keyClick(lib.rows,Qt.Key_Space)
        QTest.keyClick(lib.rows,Qt.Key_Return)
        self.assertEqual(heard,[self.stock[-2]['path']])
        self.assertEqual(added,[self.stock[-2]])
        QTest.keyClick(lib.rows,Qt.Key_Escape)
        self.assertTrue(lib.search.hasFocus())
        lib.rows.verticalScrollBar().setValue(430)
        lib.showtab('Favorites')
        self.assertEqual(lib.search.text(),'')
        self.assertFalse(lib.filter.currentIndex())
        lib.showtab('Scene')
        lib.showtab('Sounds')
        QTest.qWait(20)
        self.assertEqual(lib.search.text(),'alex')
        self.assertEqual(lib.filter.currentText(),'Music')
        self.assertEqual(lib.music.category.currentText(),'Lo-fi')
        self.assertEqual(lib.music.mood.currentText(),'Calm')
        self.assertEqual(lib.sort.currentText(),'Longest')
        self.assertEqual(lib.rows.verticalScrollBar().value(),430)
        lib.reset.click()
        self.assertFalse(lib.music.category.currentIndex())
        self.assertFalse(lib.music.mood.currentIndex())
        self.assertFalse(lib.sort.currentIndex())
        self.assertEqual(lib.search.text(),'')

    def test_new_imports_are_visible(self):
        lib=self.browser()
        lib.showtab('Media')
        first=dict(kind='Audio',name='First',path='/test/first.mp3',genre='Audio',duration=60)
        second=dict(first,name='New',path='/test/new.mp3')
        lib.setmedia([first])
        lib.search.setText('first')
        lib.showtab('Sounds')
        lib.setmedia([first,second])
        lib.showtab('Media')
        self.assertEqual(lib.rows.count(),2)
        lib.search.setText('new')
        self.assertEqual(lib.rows.item(0).data(Qt.UserRole),second)

    def test_queue_keyboard_moves_and_restore(self):
        screen=player.Monitor()
        transport=player.Transport(screen,silent=True)
        dlg=sounds.Playlist(None,self.stock,transport,90)
        self.addCleanup(dlg.reject)
        dlg.show()
        dlg.search.setText('Cafe 2')
        QTest.keyClick(dlg.search,Qt.Key_Down)
        QTest.keyClick(dlg.songs,Qt.Key_Return)
        self.assertEqual(dlg.queue.count(),1)
        dlg.song_volume.setValue(37)
        dlg.append(self.stock[0])
        dlg.queue.setFocus()
        dlg.queue.setCurrentRow(0)
        with patch.object(transport,'listen') as listen:
            QTest.keyClick(dlg.queue,Qt.Key_Space)
            self.assertEqual(listen.call_args.args[0],self.stock[2]['path'])
        QTest.keyClick(dlg.queue,Qt.Key_Down,Qt.ShiftModifier)
        self.assertEqual(dlg.queue.currentRow(),1)
        self.assertEqual(dlg.entries()[1]['volume'],.37)
        before=dlg.entries()
        QTest.keyClick(dlg.queue,Qt.Key_Delete)
        self.assertEqual(dlg.entries(),before[:1])
        dlg.restore.click()
        self.assertEqual(dlg.entries(),before)
        self.assertEqual(dlg.song_volume.value(),37)
        with patch.object(sounds.random,'shuffle',lambda values:values.reverse()):
            dlg.shuffle_button.click()
        self.assertEqual(dlg.entries(),before[::-1])
        dlg.restore.click()
        dlg.clear_search.click()
        self.assertEqual(dlg.songs.count(),len(self.stock))
        self.assertEqual(dlg.entries(),before)
