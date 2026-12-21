"""Fire inserts follow their shot, including camera depth and foreground coverage."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import engine
import room_data
import room_fire
import util


class RoomFireTests(unittest.TestCase):
    def setUp(self):
        self.room = room_data.default_room()
        self.hearth = next(o for o in self.room['objects'] if o['kind'] == 'fireplace')
        self.job = SimpleNamespace(cancel=False)

    def test_project_both_angles(self):
        for camera in (0, 1):
            self.room['active'] = camera
            before = deepcopy(self.room)
            project = room_fire._project(self.room, 'source.png', 640, 360)
            self.assertEqual(before, self.room)
            self.assertEqual(engine.length(project), 6)
            self.assertEqual(project['fps'], 24)
            base, audio, fire = project['clips']
            self.assertEqual(base['track'], 'V1')
            self.assertTrue(audio['path'].endswith('quiet-hearth.flac'))
            self.assertEqual(fire['prop'], 'inset')
            self.assertEqual(fire['firelight']['sparks'], 0)
            self.assertEqual(fire['firelight']['density'], 0)
            self.assertAlmostEqual(fire['x'], .514 if not camera else .546, delta=.01)
            self.assertAlmostEqual(fire['w'], .256 if not camera else .475, delta=.01)
            self.assertGreater(fire['skew'] * (-1 if camera else 1), 0)

    def test_hidden_offscreen_oblique_and_cold(self):
        def unchanged():
            self.assertEqual(room_fire.animate(self.room, 'still.png', 640, 360, self.job), 'still.png')
        self.room['objects'].append(room_data.model('screen', 3.4, 4.4))
        unchanged()
        self.room['objects'].pop()
        self.hearth['angle'] = 90
        unchanged()
        self.hearth['angle'] = 0
        self.hearth['power'] = 0
        unchanged()
        self.hearth['power'] = 1
        self.room['cameras'][0].update(tx=2.1, ty=0)
        unchanged()
        self.room['objects'].clear()
        unchanged()

    def test_cancel(self):
        self.job.cancel = True
        with self.assertRaises(engine.Cancelled):
            room_fire.animate(self.room, 'still.png', 640, 360, self.job)

    @unittest.skipUnless((util.LIB/'recordings/quiet-hearth.flac').is_file()
                         and (util.LIB/'props/source/oak.png').is_file(), 'Requires studio fire media')
    def test_movie_and_cache(self):
        from PySide6.QtGui import QImage
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)/'shot.png'
            image = QImage(320, 180, QImage.Format_RGB32)
            image.fill(0xff283744)
            self.assertTrue(image.save(str(source)))
            original = source.read_bytes()
            movie = room_fire.animate(self.room, source, 320, 180, self.job)
            self.assertNotEqual(str(source), movie)
            info = engine.probe(movie)
            self.assertTrue(info['video'] and info['audio'])
            self.assertAlmostEqual(info['duration'], 6, delta=.042)
            with patch.object(engine, 'render', side_effect=AssertionError('cached loop rendered again')):
                self.assertEqual(room_fire.animate(self.room, source, 320, 180, self.job), movie)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(set(Path(temp).iterdir()), {source, Path(movie)})
