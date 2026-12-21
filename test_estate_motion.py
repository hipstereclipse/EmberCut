"""Check the live bath reflections and one-shot cooling with the real renderers."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import unittest

import numpy as np
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QImageReader

import motion
import scenery
import scenery_native
from test_firelight_engine import frames, scene


def preview(key, view='original'):
    spec = scenery.BY_KEY[key]
    reader = QImageReader(str(spec.path))
    reader.setScaledSize(QSize(640, 360))
    image = reader.read().convertToFormat(QImage.Format_RGBA8888)
    return image, scenery_native.Preview(image, spec.index, 73, view)


def pixels(image):
    return np.frombuffer(image.constBits(), np.uint8).reshape(360, 640, 4)[:, :, :3].copy()


class BathMotion(unittest.TestCase):
    def test_water_stays_inside_each_bowl(self):
        # Bounds around the visible water, excluding the outer finish and spout.
        boxes = {'comobath': (143, 196, 490, 226), 'alpinebath': (197, 195, 443, 221),
                 'surbath': (157, 229, 458, 268), 'kyotobath': (206, 179, 508, 224),
                 'parisbath': (195, 202, 450, 219)}
        for key, (x0, y0, x1, y1) in boxes.items():
            with self.subTest(key=key):
                source, renderer = preview(key)
                original = pixels(source)
                self.assertEqual(source, renderer.frame(0, 0, 0, 0))
                versions = []
                for style in range(3):
                    args = dict(bubble_style=style, reflection=.86, water_tint=2)
                    def shot(t):
                        return renderer.frame(t, .74, .72, 0, framing=args)
                    result = shot(1.125)
                    self.assertEqual(result, shot(17.125))
                    self.assertNotEqual(result, shot(2.125))
                    self.assertNotIn(result, versions)
                    versions.append(result)
                    changed = pixels(result) != original
                    self.assertGreater(changed.sum(), 300)
                    changed[y0:y1, x0:x1] = False
                    self.assertFalse(changed.any())
                finishes = [renderer.frame(0, 0, 0, 0, framing=dict(tub_finish=i))
                            for i in range(4)]
                self.assertEqual(len({bytes(i.constBits()) for i in finishes}), 4)

    def test_window_moves_in_still_water_only_when_reflected(self):
        # No ripple shader, bubble or steam can account for this difference.
        for key, y in [('comobath',211), ('alpinebath',208), ('surbath',240),
                       ('kyotobath',202), ('parisbath',212)]:
            with self.subTest(key=key):
                _, renderer = preview(key, 'lagoon')
                def pool(t, reflection, weather=0, **pan):
                    image = renderer.frame(t, 0, 0, 0, weather, .93,
                                           framing=dict(reflection=reflection, **pan))
                    return pixels(image)[y-3:y+3, 251:398]
                np.testing.assert_array_equal(pool(.3,0), pool(4,0,5))
                still = pool(.3,1)
                for other in (pool(4,1), pool(.3,1,5), pool(.3,1,view_zoom=2,view_x=-1)):
                    self.assertFalse(np.array_equal(still, other))

    def test_only_the_vapor_cools_above_each_tub(self):
        for key, left, right, base in [('comobath',145,489,225), ('alpinebath',197,443,221),
                                       ('surbath',158,457,268), ('kyotobath',207,508,224),
                                       ('parisbath',196,449,218)]:
            with self.subTest(key=key):
                _, renderer = preview(key)
                def shot(t, timer, amount=1):
                    options = dict(steam=amount, steam_seconds=timer, bubble_style=1,
                                   reflection=.75, water_tint=1, tub_finish=2)
                    return pixels(renderer.frame(t, .81, .72, 0, framing=options))
                hot = shot(1.5, 20)
                plain = shot(1.5, 20, 0)
                diff = np.abs(hot.astype(float)-plain)
                self.assertGreater(diff.sum(), 1000)
                self.assertFalse(diff[base:].any())
                self.assertFalse(diff[:, :left].any())
                self.assertFalse(diff[:, right:].any())
                np.testing.assert_array_equal(shot(17.5, 0), hot)
                half = np.abs(shot(17.5, 20).astype(float)-plain)
                self.assertAlmostEqual(half.sum()/diff.sum(), .5, delta=.04)
                np.testing.assert_array_equal(shot(33.5, 20), plain)
                self.assertFalse(np.array_equal(shot(33.5, 20), shot(34.5, 20)))

    def test_ffmpeg_bath_timer_leaves_the_underlying_animation_intact(self):
        c = scenery.BY_KEY['kyotobath'].clip()
        c.update(duration=40)
        c['animation'].update(steam=1, steam_seconds=18, bubble_style=2, atmosphere=.8)
        p = scene(c)
        hot = frames(p,1)
        cold = frames(p,33,count=2)
        self.assertFalse(np.array_equal(hot[0], cold[0]))
        self.assertFalse(np.array_equal(cold[0], cold[1]))
        c['animation']['steam'] = 0
        np.testing.assert_array_equal(frames(p,33,count=2), cold)
        np.testing.assert_array_equal(frames(p,1), cold[:1])

    def test_intense_steam_increases_density(self):
        for key in ('comokitchen', 'kyotobath'):
            image, renderer = preview(key)
            def change(strength):
                shot = renderer.frame(2.75, strength if key.endswith('kitchen') else 0,
                                      0, 0, framing={'steam': strength})
                return np.abs(pixels(shot).astype(float)-pixels(image)).sum()
            self.assertGreater(change(1.5), 1.2*change(1.))

    def test_export_preserves_finish_and_reflects_weather_cues(self):
        c = scenery.BY_KEY['comobath'].clip()
        c['animation'].update(strength=0, steam=0, atmosphere=0, reflection=0, weather=0)
        p = scene(c)
        base = frames(p, .5)[0]
        c['animation'].update(tub_finish=2, water_tint=3)
        toned = frames(p, .5)[0]
        self.assertFalse(np.array_equal(base[152:179, 147:230], toned[152:179, 147:230]))
        self.assertFalse(np.array_equal(base[124:132,147:230], toned[124:132,147:230]))
        a = motion.atmosphere(1)
        a['first'].update(weather=0)
        a['last'].update(weather=3, intensity=1.)
        a['last']['light'] = a['first']['light']
        p.update(atmosphere=a)
        c['animation'].update(reflection=1)
        clear, mist = frames(p, 0)[0], frames(p, 2)[0]
        self.assertFalse(np.array_equal(clear[124:132,147:230], mist[124:132,147:230]))
        np.testing.assert_array_equal(clear[154:173,147:230], mist[154:173,147:230])


class DrinkMotion(unittest.TestCase):
    def test_plumes_cool_once_after_the_first_loop(self):
        for spec in scenery.SCENES:
            if not spec.kitchen:
                continue
            with self.subTest(key=spec.key):
                image, renderer = preview(spec.key)
                def plume(t, duration):
                    return renderer.frame(t, 1, 0, 0, framing={'steam_seconds': duration})
                self.assertNotEqual(image, plume(1.5, 20))
                self.assertEqual(plume(1.5, 20), plume(17.5, 0))
                self.assertNotEqual(plume(1.5, 20), plume(17.5, 20))
                self.assertEqual(image, plume(33.5, 20))
                self.assertEqual(image, plume(20, 20))

    def test_cooling_survives_ffmpeg_seeks_speed_and_splits(self):
        clip = scenery.BY_KEY['surkitchen'].clip()
        clip.update(duration=36, speed=1.5, offset=2)
        clip['animation'].update(strength=1, steam_seconds=20)
        cold = deepcopy(clip)
        # Match the RGBA filter path with a drink already cold at the source in-point.
        cold['animation'].update(steam_seconds=1)
        p = scene(clip)
        def shot(t):
            return frames(p,t)[0,115:155,250:330]
        baseline = frames(scene(cold),0)[0,115:155,250:330]
        self.assertFalse(np.array_equal(shot(0),baseline))
        fading = shot(10.5)
        self.assertFalse(np.array_equal(fading,baseline))
        np.testing.assert_array_equal(shot(23),baseline)
        clip.update(start=10, duration=26, offset=17, phase=10, phase_length=36)
        np.testing.assert_array_equal(shot(10.5),fading)
        np.testing.assert_array_equal(shot(12.5),baseline)
