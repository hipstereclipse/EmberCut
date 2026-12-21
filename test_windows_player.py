"""Exercise the standard-handle playback path without media or audio hardware."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import shutil
import time
import unittest
from unittest.mock import patch

from player import Stream


@unittest.skipUnless(shutil.which('ffmpeg'), 'Requires FFmpeg')
class PlaybackPipeTests(unittest.TestCase):
    def start(self, seconds=.20, **options):
        clip = dict(track='A1', start=0, duration=seconds, hidden=True)
        stream = Stream(dict(width=80, height=48, fps=25, clips=[clip]), 0, **options)
        self.addCleanup(stream.join, 5)
        self.addCleanup(stream.cancel.set)
        stream.start()
        return stream

    def test_rgb_and_pcm_stay_separate(self):
        for silent in (False, True):
            with self.subTest(silent=silent):
                stream = self.start(silent=silent)
                stream.join(10)
                self.assertTrue(stream.finished)
                self.assertFalse(stream.error, stream.error)
                self.assertEqual(stream.frames.qsize(), 5)
                frame = stream.frames.get_nowait()
                self.assertEqual((frame.width(), frame.height()), (80, 48))
                self.assertEqual(stream.pcm, bytes(0 if silent else 9600 * 4))

    def test_cancel_when_frame_queue_is_full(self):
        stream = self.start(60)
        deadline = time.monotonic() + 10
        while not stream.frames.full() and not stream.finished and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(stream.frames.full(), stream.error)
        stream.cancel.set()
        stream.join(5)
        self.assertTrue(stream.finished)
        self.assertFalse(stream.error, stream.error)

    def test_stderr_stays_available_on_failure(self):
        args = ['ffmpeg', '-nostdin', '-v', 'error', '-i', 'missing-file.wav', '-map', '0:a']
        with patch('player.engine.command', return_value=args):
            stream = self.start()
            stream.join(10)
        self.assertTrue(stream.finished)
        self.assertIn('missing-file.wav', stream.error)
        self.assertFalse(stream.pcm)
