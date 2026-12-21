"""Exercise the local YouTube credits tools without an account or upload."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QPlainTextEdit
from credits_ui import MusicCreditsDialog
from music_credits import timeline
import player
import publish
import sounds
from test_score_sets import catalog


class CreditTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.stock=catalog()
        cls.songs={r['name']:r for r in cls.stock if r['kind']=='Music'}

    def setUp(self):
        a,b=self.songs['The Rowan Ford'],self.songs['Swaying']
        self.entries=[a,b]
        self.project={'clips':[dict(track='A3',start=0,duration=880,playlist=[a,b],crossfade=2)]}

    def dialog(self,**options):
        dlg=MusicCreditsDialog(None,self.project,self.stock,**options)
        self.addCleanup(dlg.reject)
        return dlg

    def test_save_copy_insert_and_undo(self):
        pub=publish.PublishDialog(None,'','Listening','Opening line.','',project=self.project)
        self.addCleanup(pub.close)
        with patch.object(MusicCreditsDialog,'exec',return_value=0) as opened:
            pub.credits.click()
            opened.assert_called_once()
        dlg=self.dialog(description=pub.description)
        dlg.links.click()
        initial=dlg.editor.toPlainText()
        self.assertIn('07:24  Swaying',initial)
        self.assertNotIn('https://',initial)
        self.assertEqual(initial.count('The Rowan Ford'),1)
        dlg.repeats.click()
        self.assertEqual(dlg.editor.toPlainText().count('The Rowan Ford'),2)
        dlg.editor.appendPlainText('Courtesy of the artist.')
        edited=dlg.editor.toPlainText()
        self.assertFalse(dlg.links.isEnabled())
        with patch('credits_ui.QApplication.clipboard') as clipboard:
            dlg.copy.click()
            clipboard.return_value.setText.assert_called_once_with(edited)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'my credits.txt'
            with patch('credits_ui.QFileDialog.getSaveFileName',return_value=(str(path),'')):
                dlg.save.click()
            self.assertEqual(path.read_text(),edited+'\n')
        dlg.insert.click()
        self.assertEqual(pub.description.toPlainText(),'Opening line.\n\n'+edited)
        pub.description.undo()
        self.assertEqual(pub.description.toPlainText(),'Opening line.')

    def test_existing_description_and_imports(self):
        field=QPlainTextEdit('x'*4990)
        dlg=self.dialog(description=field)
        self.assertFalse(dlg.links.isChecked())
        self.assertFalse(dlg.insert.isEnabled())
        self.assertIn('over',dlg.count.text())
        self.assertEqual(field.toPlainText(),'x'*4990)
        field.setPlainText(dlg.editor.toPlainText())
        self.assertFalse(self.dialog(description=field).insert.isEnabled())
        self.project={'clips':[dict(track='A4',start=97,duration=90,path='/private/me/Song.mp3')]}
        dlg=self.dialog()
        self.assertIn('01:37  Song',dlg.editor.toPlainText())
        self.assertIn('Review imported audio',dlg.review.text())
        self.assertFalse(dlg.review.isHidden())

    def test_queue_preview_before_render(self):
        screen=player.Monitor()
        transport=player.Transport(screen,silent=True)
        dlg=sounds.Playlist(None,self.stock,transport,100)
        self.addCleanup(dlg.reject)
        self.assertFalse(dlg.credits.isEnabled())
        for row in self.entries:dlg.append(row)
        dlg.fade.setValue(6)
        with patch('credits_ui.MusicCreditsDialog') as dialog:
            dlg.credits.click()
            clip=dialog.call_args.args[1]['clips'][0]
            self.assertEqual(clip['cuts'],[440])
            self.assertEqual(clip['duration'],446+self.entries[1]['duration']-12)
            dialog.return_value.exec.assert_called_once()

    def test_all_sets_and_old_queue_metadata(self):
        sets=[r for r in self.songs.values() if r.get('tracks')]
        self.assertGreaterEqual(len(sets),9)
        for row in sets:
            old=dict(row,tracks=[dict(title=t['title']) for t in row['tracks']])
            clip=dict(track='A1',start=0,playlist=[old],duration=row['duration'])
            clips=timeline({'clips':[clip]},self.stock)
            self.assertEqual([t for t,_ in clips],[p['start'] for p in row['tracks']])
            self.assertEqual([r['source'] for _,r in clips],[p['source'] for p in row['tracks']])
        self.project={'clips':[dict(track='A1',start=0,duration=120,path=self.entries[0]['path']),
                               dict(track='A1',start=120,offset=120,duration=10,path=self.entries[0]['path'])]}
        self.assertEqual(len(timeline(self.project,self.stock)),1)
