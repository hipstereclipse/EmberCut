"""Wide rooms share the same windows in the picker, native preview and export."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage, QImageReader

import engine
from hearth_pick import hearth_target
import scenery
import scenery_native
import window_pick
import window_view


# Each source plate is 1672 by 941. Probe real panes and the nearby
# wall, window bars or chair, independently of the renderer's masks.
ROOMS = {
    'atrium': ((1000,455), (770,485)),
    'libraryhall': ((488,395), (507,395)),
    'fjordlodge': ((1300,475), (1440,630)),
    'palazzo': ((605,331), (576,334)),
    'aerie': ((388,300), (437,300)),
    'kyotohall': ((909,500), (1406,505)),
    'hacienda': ((617,446), (909,448)),
    'longhall': ((1020,375), (967,293)),
    'boathouse': ((1111,420), (1323,419)),
    'musicroom': ((981,364), (1061,350)),
    'riad': ((981,364), (1306,350)),
    'snowbarn': ((588,373), (682,481)),
}


def pixels(image):
    return np.frombuffer(image.constBits(), dtype=np.uint8).reshape(180,320,4).astype(np.int16)


class WideRoomsTests(unittest.TestCase):
    def test_preset_ids_and_linked_hearth(self):
        for index, key in enumerate(ROOMS, 55):
            with self.subTest(key=key):
                scene = scenery.BY_KEY[key]
                self.assertEqual((scene.index,scene.group), (index,'Wide rooms'))
                self.assertNotIn(key, window_view.VIEWS)
                self.assertIn(index, scenery.WINDOW_IDS)
                p = scenery.fireplace_project(scene.clip())
                base, sound, insert = p['clips']
                self.assertEqual(scenery.room_layers(base, p['clips']), [insert])
                self.assertEqual(insert['duration'], sound['duration'])
                self.assertEqual(hearth_target(p, .5, insert['x'], insert['y']), (2,'fire'))
                cx, cy, width, angle = scenery.MANTELS[key]
                self.assertEqual(hearth_target(p, .5, cx/640, cy/360), (2,'mantel'))

    def test_glass_hits_and_foreground_misses(self):
        for key, (pane, obstruction) in ROOMS.items():
            clip = scenery.BY_KEY[key].clip()
            project = dict(width=1920, height=1080, fps=24, clips=[clip])
            for mirror in (False, True):
                clip['mirror'] = mirror
                with self.subTest(key=key, mirror=mirror):
                    for (x, y), index in ((pane, 0), (obstruction, -1)):
                        u = 1-x/1672 if mirror else x/1672
                        self.assertEqual(window_pick.pick_window(project, .5, u, y/941), index)

    def test_window_matting_and_export(self):
        with tempfile.TemporaryDirectory() as directory:
            blue = QImage(320, 180, QImage.Format_RGBA8888)
            blue.fill(QColor('blue'))
            source = str(Path(directory)/'outside.png')
            self.assertTrue(blue.save(source))
            for key in ROOMS:
                with self.subTest(key=key):
                    scene = scenery.BY_KEY[key]
                    reader = QImageReader(str(scene.path))
                    reader.setScaledSize(QSize(320,180))
                    art = reader.read().convertToFormat(QImage.Format_RGBA8888)
                    self.assertFalse(art.isNull())
                    preview = scenery_native.Preview(art, scene.index, 73, source)
                    frame = preview.frame(0, 0, 0, 0)
                    mask = np.unpackbits(np.frombuffer(window_pick._mask(key), dtype=np.uint8))
                    glass = mask.reshape(180,320).astype(bool)
                    self.assertGreater(glass.sum(), 500)
                    self.assertLess(glass.sum(), 320*180//2)
                    difference = np.max(np.abs(pixels(frame)-pixels(art)), axis=2)
                    self.assertGreater(np.mean(difference[glass] > 30), .95)
                    self.assertLess(np.mean(difference[~glass] > 100), .015)
                    storm = preview.frame(1.25, 0, 0, 0, 5, .9)
                    self.assertNotEqual(frame, storm)
                    self.assertEqual(storm, preview.frame(17.25, 0, 0, 0, 5, .9))
                    animated = scenery_native.Preview(art, scene.index, 73, 'fjord')
                    self.assertNotEqual(animated.frame(0, 0, 0, 0), animated.frame(2, 0, 0, 0))
                    self.assertEqual(animated.frame(2, 0, 0, 0), animated.frame(18, 0, 0, 0))
                    clip = scene.clip()
                    clip['animation'].update(view=source, weather=0)
                    project = dict(width=320, height=180, fps=24, clips=[clip])
                    output = Path(directory)/(key+'.jpg')
                    engine.still(project, .5, output)
                    rendered = pixels(QImage(str(output)).convertToFormat(QImage.Format_RGBA8888))
                    self.assertGreater(np.mean((rendered[:,:,2]-rendered[:,:,0])[glass] > 65), .90)
