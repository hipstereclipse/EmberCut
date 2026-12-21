"""End-to-end SubRip timing, project persistence and the caption editor."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTime
from PySide6.QtWidgets import QApplication, QFileDialog

import engine
import subtitles as cc
import util


SRT = ('\ufeff1\r\n00:00:00,333 --> 00:00:01,666\r\nA 100% café\r\n冬の夜\r\n\r\n'
       '2\r\n00:00:02.125 --> 00:00:03,010\r\nHello!\r\n')


class SubRipTests(unittest.TestCase):
    def test_read_write_and_load(self):
        cues = cc.parse_srt(SRT)
        self.assertEqual(cues[0]['text'], 'A 100% café\n冬の夜')
        self.assertAlmostEqual(cues[1]['duration'], .885)
        self.assertEqual(cc.parse_srt(cc.format_srt(reversed(cues))), cues)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'English.srt'
            cc.write_srt(path, cues)
            self.assertEqual(cc.parse_srt(path.read_text()), cues)
            p = dict(util.baseproject(), clips=cues)
            file = Path(folder)/'movie.ember'
            util.savejson(file, p)
            self.assertEqual(util.loadproject(file), p)

    def test_invalid_cues_never_silently_drop(self):
        for data in ('', '1\nbad clock\nText', '1\n00:00:01,000 --> 00:00:01,000\nText',
                     '1\n00:00:00,500 --> 00:00:01,000\n',
                     '1\n00:00:00,500 --> 12:00:01,000\nText',
                     SRT.replace('\r\n\r\n', '\r\n')):
            with self.subTest(data=data), self.assertRaises(ValueError):
                cc.parse_srt(data)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg is required')
    def test_ffmpeg_renders_only_the_active_cue(self):
        p = dict(util.baseproject(), width=320, height=180, fps=10,
                 clips=[cc.caption(.3, .8, 'Hello %\nworld!')])
        with tempfile.TemporaryDirectory() as folder:
            args = engine.command(p, folder, audio=False, preview=False)
            frames = subprocess.run([*args, '-pix_fmt', 'gray', '-f', 'rawvideo', '-'],
                                    cwd=folder, capture_output=True, timeout=10, check=True).stdout
            size = 320*180
            self.assertEqual(len(frames), 8*size)
            self.assertEqual([max(frames[i*size:(i+1)*size]) > 128 for i in range(8)],
                             [False]*3+[True]*5)


class CaptionEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.original = dict(util.baseproject(), clips=[dict(track='T1', start=0, duration=5, text='Keep')])
        self.p = deepcopy(self.original)
        self.d = cc.SubtitleDialog(None, self.p, 0, 2)
        self.addCleanup(self.d.deleteLater)
        self.addCleanup(self.d.close)

    def test_edit_change_style_and_apply(self):
        d = self.d
        d.insert(2)
        d.start.setTime(QTime(0, 0, 1, 333))
        d.stop.setTime(QTime(0, 0, 2, 512))
        d.position.setCurrentText('Top')
        d.text.setPlainText('New subtitle\nsecond line')
        d.after()
        self.assertAlmostEqual(d.cues[1]['start'], 2.512)
        d.text.setPlainText('Last cue')
        d.font_size.setValue(6)
        d.style_all()
        d.search.setText('Last')
        self.assertTrue(d.list.item(0).isHidden())
        self.assertFalse(d.list.item(1).isHidden())
        d.accept()
        self.assertTrue(d.result())
        self.assertEqual(self.p, self.original)
        self.assertEqual(d.project['clips'][0], self.original['clips'][0])
        self.assertEqual([c['size'] for c in d.project['clips'][1:]], [6, 6])
        self.assertEqual(d.project['clips'][d.index]['text'], 'Last cue')
        self.assertEqual(d.project['clips'][1]['position'], 'Top')

    def test_import_export_and_cancel(self):
        d = self.d
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'incoming.srt'
            output = Path(folder)/'out'
            source.write_text(SRT, encoding='utf-8')
            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(source), '')):
                d.import_file()
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(output), '')):
                d.export_file()
            self.assertEqual(cc.parse_srt(output.with_suffix('.srt').read_text()), cc.parse_srt(SRT))
        d.remove()
        d.reject()
        self.assertEqual(d.project, self.original)

    def test_invalid_time_focuses_cue_and_blocks_accept(self):
        d = self.d
        d.insert(1)
        d.stop.setTime(QTime(0, 0, 0))
        d.accept()
        self.assertFalse(d.result())
        self.assertIn('Cue 1', d.hint.text())
        self.assertEqual(d.project, self.original)
