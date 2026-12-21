"""Per-occurrence EQ in Arrange music, including edited and bypassed previews."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QModelIndex
from PySide6.QtWidgets import QApplication
import player
import sounds


CURVE = dict(enabled=True, gains=[3, 2, 0, 0, -1, -3, -2])


class SongEQTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.screen = player.Monitor()
        self.transport = player.Transport(self.screen, silent=True)
        self.song = dict(path='/tmp/song.flac', name='Song', kind='Music',
                         genre='Piano', duration=60, level=.6)
        self.dialog = sounds.Playlist(None, [self.song], self.transport, 0)
        self.addCleanup(self.dialog.reject)

    @patch('eq_ui.edit_equalizer', return_value=CURVE)
    def test_duplicates_reorder_and_reopen(self, edit):
        d = self.dialog
        self.assertFalse(d.song_eq.isEnabled())
        d.append(self.song)
        d.song_volume.setValue(50)
        d.song_eq.click()
        clip = edit.call_args.args[1]
        self.assertEqual(clip['path'], self.song['path'])
        self.assertAlmostEqual(clip['volume'], .3)
        self.assertEqual(d.song_eq.text(), 'EQ on')
        d.song_volume.setValue(40)
        d.append(self.song)
        self.assertNotIn('eq', self.song)
        self.assertNotIn('eq', d.entries()[1])
        self.assertTrue(d.queue.model().moveRow(QModelIndex(), 0, QModelIndex(), 2))
        d.finish(('/tmp/mixed.flac', 116, [58]))
        saved = d.clip['playlist'][1]
        self.assertEqual(saved['eq'], CURVE)
        self.assertEqual(saved['volume'], .4)
        reopened = sounds.Playlist(None, [self.song], self.transport, 0, d.clip)
        self.addCleanup(reopened.reject)
        self.assertEqual(reopened.song_eq.text(), 'EQ on')
        edit.return_value = dict(enabled=True, gains=[0] * 7)
        reopened.song_eq.click()
        self.assertNotIn('eq', reopened.entries()[1])
        self.assertEqual(saved['eq'], CURVE)

    @patch('eq_ui.edit_equalizer', return_value=None)
    def test_preview_uses_eq_only_when_active(self, edit):
        d = self.dialog
        d.append(dict(self.song, kind='Audio', volume=.5, eq=CURVE))
        with patch.object(self.transport, 'listen') as listen:
            d.queue.itemDoubleClicked.emit(d.queue.currentItem())
            listen.assert_not_called()
            self.assertTrue(edit.call_args.kwargs['autoplay'])
            self.assertEqual(edit.call_args.args[1]['eq'], CURVE)
            self.assertEqual(d.entries()[0]['eq'], CURVE)  # Cancel preserves settings.
            edit.return_value = dict(CURVE, enabled=False)
            d.song_eq.click()
            self.assertEqual(d.song_eq.text(), 'EQ off')
            d.preview_song()
            listen.assert_called_once_with(self.song['path'], entry=d.queue.currentItem(), trim=.3)
            self.assertEqual(d.entries()[0]['eq'], edit.return_value)
