"""Room-specific fireplace plates remain independent of the fire animation."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
import subprocess

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtGui import QImage, QImageReader
import behavior
import engine
from hearth_pick import hearth_target
import mantel
from object_pick import pick_layer
import props
from scene_overlay import paint_layers
import scenery
import util


def room(key='shire', style='artdeco', mirror=False, wood='empty'):
    p = scenery.fireplace_project(dict(scenery.BY_KEY[key].clip(), mirror=mirror), wood=wood)
    base, _, fire = p['clips']
    scenery.fit_mantel(base, fire, style, p['clips'])
    fire.update(prop=style, path=str(props.asset(style)))
    return p


class RoomMantels(unittest.TestCase):
    def test_catalog(self):
        styles = set(behavior.HEARTHS) - {'inset'}
        self.assertEqual(set(scenery.FITS), set(scenery.HEARTHS))
        self.assertEqual(set(mantel.BOUNDS), set(scenery.HEARTHS))
        for key, fits in scenery.FITS.items():
            with self.subTest(key=key):
                self.assertEqual(set(fits), styles)
                for style in styles:
                    source = scenery.variant(key, style)
                    self.assertTrue(source, style)
                    size = QImageReader(str(source)).size()
                    self.assertGreaterEqual(size.width(), 1200)
                    self.assertAlmostEqual(size.width()/size.height(), 16/9, delta=.02)
                    for mirror in (False, True):
                        p = room(key, style, mirror)
                        base, _, fire = p['clips']
                        self.assertEqual(mantel.view_for(fire, p['clips'], 0, 1280, 720), (key, style, mirror))
                        self.assertTrue(0 < fire['x'] < 1 and 0 < fire['y'] < 1 and 0 < fire['w'] < 1)
                        scenery.fit_mantel(base, fire, 'inset')
                        self.assertTrue(scenery._matches_pose(fire, scenery.placement(base)))

    def test_hillside_foreground_and_window(self):
        for mirror in (False, True):
            p = room(mirror=mirror)
            original = deepcopy(p)
            base, _, fire = p['clips']
            bg = QImage(base['path']).scaled(1280, 720)
            if mirror:
                bg = bg.mirrored(True, False)
            result = paint_layers(bg, p['clips'], 2)
            self.assertEqual(p, original)
            for x,y in [(544,283), (535,300), (485,323), (140,138)]:
                u, v = (640-x if mirror else x), y
                self.assertEqual(bg.pixelColor(u*2, v*2), result.pixelColor(u*2, v*2))
                self.assertEqual(pick_layer(p, 2, u/640, v/360), -1)
                self.assertEqual(hearth_target(p, 2, u/640, v/360), (-1, ''))
            x = (640-450 if mirror else 450)*2
            self.assertNotEqual(bg.pixelColor(x, 227), result.pixelColor(x, 227))
            self.assertEqual(hearth_target(p, 2, fire['x'], fire['y']), (2,'fire'))

    def test_no_substitution_for_custom_placement_or_unrelated_room(self):
        p = room()
        base, _, fire = p['clips']
        for data in ({'scene_id':'another'}, {'hidden':True}, {'start':5}, {'zoom':1.2}):
            self.assertIsNone(mantel.view_for(fire, [dict(base, **data)], 2, 1280, 720))
        self.assertIsNone(mantel.view_for(dict(fire, x=.1), p['clips'], 2, 1280, 720))
        self.assertIsNone(mantel.view_for(fire, p['clips']+[dict(base, track='V2', scene_id='other')], 2, 1280, 720))

    def test_old_defaults_update_in_memory_without_changing_saved_file(self):
        for mirror in (False, True):
            p = room(mirror=mirror, style='inset')
            base, _, fire = p['clips']
            expected = deepcopy(fire)
            self.assertAlmostEqual(fire['x']*640, 190 if mirror else 450)
            fire.update(scenery._pose(base, scenery.Hearth(446, 257, 221, '', '', -.038)))
            p['clips'].append(dict(fire, x=.51))
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder)/'draft.ember'
                util.savejson(path, p)
                original = path.read_bytes()
                restored = util.loadproject(path)
                self.assertEqual(restored['clips'][2], expected)
                self.assertEqual(restored['clips'][3], p['clips'][3])
                self.assertEqual(path.read_bytes(), original)
            for style in ('artdeco','stone'):
                p = room(mirror=mirror, style=style)
                base, _, fire = p['clips']
                expected = deepcopy(fire)
                fire.update(scenery._pose(base, scenery._old_box('shire')))
                scenery.refresh_fits(p['clips'])
                self.assertEqual(fire, expected)

    def test_old_monastery_alignment_and_decor_move_together(self):
        for style in ('inset', 'gothic', 'marble'):
            p = room('chapel', style)
            base, _, fire = p['clips']
            garland = scenery.decoration(base, 'spring', style)
            p['clips'].append(garland)
            original = deepcopy(p)
            fire.update(scenery._pose(base, scenery.Hearth(476, 298, 362, '', '', -.012)))
            if style == 'inset':
                garland.update(scenery._room_shelf(base, fire, (472, 92, 242, -1)))
            else:
                garland.update(scenery._replacement_shelf(fire))
            scenery.refresh_fits(p['clips'])
            self.assertEqual(original, p)
            scenery.refresh_fits(p['clips'])
            self.assertEqual(original, p)

    def test_fuel_defaults_and_program(self):
        p = room(wood='default')
        fire = p['clips'][2]
        fire['program'] = [dict(state=state, cycles=1) for state in ('default','pine','empty')]
        old = deepcopy(fire)
        fire_only = mantel.insert(fire)
        self.assertEqual(fire_only['wood'], 'hickory')
        self.assertEqual([x['state'] for x in fire_only['program']], ['hickory','pine','empty'])
        self.assertEqual(fire, old)

    def test_room_and_mantel_grade_and_mirror_as_one(self):
        frames = []
        with tempfile.TemporaryDirectory() as folder:
            for mirror in (False, True):
                p = room('shire', 'artdeco', mirror, wood='empty')
                p.update(width=640, height=360)
                base, _, fire = p['clips']
                base.update(effect='Mono')
                base['animation'].update(weather=0, intensity=0)
                source = str(scenery.variant('shire', 'artdeco'))
                self.assertIn(source, engine.source_paths(p))
                args = engine.command(p, folder, start=2, duration=1/p['fps'], audio=False)
                result = subprocess.run(args+['-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'],
                                        cwd=folder, capture_output=True, timeout=20, check=True)
                frame = np.frombuffer(result.stdout, np.uint8).reshape(360,640,3).astype(int)
                frames.append(frame[:, ::-1] if mirror else frame)
                # A separate colour overlay would leave the brass pillars gold.
                self.assertLess(np.ptp(frames[-1][100:260,350:549], axis=2).mean(), 3)
            self.assertLess(np.abs(frames[0] - frames[1]).mean(), 1.5)
            self.assertLess(frames[0][200,445].mean(), 30)

    def test_playback_with_a_later_layer_and_an_unlit_interval(self):
        p = room('brownstone', 'artdeco', wood='pine')
        base, _, fire = p['clips']
        base['animation'].update(weather=0, intensity=0)
        p.update(width=640, height=360, fps=12)
        fire.update(start=.25, duration=.5)
        with tempfile.TemporaryDirectory() as folder:
            image = QImage(20, 20, QImage.Format_RGB32)
            image.fill(0xff00ff00)
            path = str(Path(folder)/'foreground.png')
            self.assertTrue(image.save(path))
            p['clips'].append(dict(track='T1', layer='image', path=path, x=.12, y=.60, w=.04,
                                   start=0, duration=1, opacity=1))
            # The scene must also stay underneath earlier editable objects.
            p['clips'].insert(2, dict(p['clips'][-1], y=.34))
            before = deepcopy(p)
            args = engine.command(p, folder, start=0, duration=1, preview=True,
                                  playback=True, audio=False)
            result = subprocess.run(args+['-f','rawvideo','-pix_fmt','rgb24','-'], cwd=folder,
                                    capture_output=True, timeout=20, check=True)
            frames = np.frombuffer(result.stdout, np.uint8).reshape(-1, 360, 640, 3)
            self.assertEqual(len(frames), 12)
            self.assertTrue(np.all(frames[:, 216, 77, 1] > 220))
            self.assertTrue(np.all(frames[:, 122, 77, 1] > 200))
            self.assertGreater(np.abs(frames[4, 130:176, :165].astype(int)-frames[0, 130:176, :165]).mean(), 20)
            self.assertTrue(np.array_equal(frames[-1], frames[0]))
            self.assertFalse(np.array_equal(frames[4], frames[6]))
            self.assertEqual(p, before)

    def test_old_low_lintel_and_oblique_inserts_only_move_at_factory_pose(self):
        for key in ('kyotohall', 'snowbarn', 'jardin', 'observatory', 'tower',
                    'shire', 'captain', 'ryokan', 'mariner', 'piano', 'chapel'):
            for mirror in (False, True):
                with self.subTest(key=key, mirror=mirror):
                    p = room(key, 'inset', mirror=mirror)
                    base, _, fire = p['clips']
                    expected = deepcopy(fire)
                    fire.update(scenery._pose(base, scenery.HEARTHS[key]))
                    self.assertGreater(fire['w'], expected['w'])
                    moved = dict(fire, x=fire['x']+.01)
                    p['clips'].append(deepcopy(moved))
                    scenery.refresh_fits(p['clips'])
                    self.assertEqual(fire, expected)
                    self.assertEqual(p['clips'][-1], moved)
                    scenery.fit_mantel(base, fire, 'timber')
                    self.assertTrue(scenery._matches_pose(fire, scenery.placement(base, 'timber')))

    def test_close_view_masonry_leaves_floor_and_foreground_clear(self):
        # Samples either side of the sloping plinth and on the original
        # foreground. A plate carrying its old flooring or a second table
        # would overwrite the reconstructed floor on a carpet swap.
        for key, edge, outside in (
                ('observatory', [(400,290), (480,313), (557,336)], [(323,301), (271,336)]),
                ('jardin', [(75,343), (140,328), (213,312)], [(275,310), (289,328)])):
            for style in scenery.FITS[key]:
                for mirror in (False, True):
                    with self.subTest(key=key, style=style, mirror=mirror):
                        image = mantel.panel((key, style, mirror))

                        def alpha(x, y):
                            u = int(x*image.width()/640)
                            return image.pixelColor(image.width()-1-u if mirror else u,
                                                    int(y*image.height()/360)).alpha()

                        for x, y in edge:
                            self.assertEqual(alpha(x, y-6), 255)
                            self.assertEqual(alpha(x, y+5), 0)
                        for x, y in outside:
                            self.assertEqual(alpha(x, y), 0)

    def test_registered_fuel_stack_is_inside_masonry(self):
        from math import radians, cos, sin
        # Inner jambs and top centre of the clear opening, before mirroring.
        # Include asymmetric fuel ends on both sides of the fire's origin.
        for key, style, left, right, lintel in (
                ('observatory', 'delft', 395, 570, 145),
                ('jardin', 'timber', 52, 218, 117),
                ('jardin', 'gothic', 48, 222, 120),
                ('noel', 'walnut', 244, 394, 169)):
            for reverse in (True,False):
                with self.subTest(key=key,style=style,mirror=reverse):
                    p = room(key,style,reverse)
                    fire = p['clips'][2]
                    k = engine.layer_skew(mantel.insert(fire))
                    theta = radians(fire['rotation'])
                    x,y,w = fire['x']*640,fire['y']*360,fire['w']*640
                    ends = []
                    for u in (-.21,.21):
                        screen = x + w*(u*cos(theta)-.295*sin(theta))/(1+2*u*k)
                        ends.append(640-screen if reverse else screen)
                    self.assertGreater(min(ends), left+4)
                    self.assertLess(max(ends), right-4)
                    self.assertLess(abs(sum(ends)-left-right), .12*(right-left))
                    self.assertGreater(y-.125*w, lintel+3)

    def test_earlier_registered_fits_upgrade_only_at_factory_coordinates(self):
        for key,tab in scenery.PREVIOUS_FITS.items():
            box = scenery.HEARTHS[key]
            for prop,old in tab.items():
                for reverse in (False,True):
                    with self.subTest(key=key,prop=prop,mirror=reverse):
                        base = dict(scene=key, scene_id='r', start=0, duration=5,
                                    mirror=reverse, track='V1',rug=dict(enabled=True,angle=16))
                        pose = scenery._pose(base, scenery.Hearth(*old,'','',box.skew,box.rotation))
                        fire = dict(track='T1', scene_id='r', start=0, duration=5, prop=prop, **pose)
                        custom = dict(fire,x=fire['x']+.01)
                        original = deepcopy(custom)
                        scenery.refresh_fits([base,fire,custom])
                        self.assertEqual(custom,original)
                        self.assertTrue(scenery._matches_pose(fire,scenery.placement(base,prop)))
                        self.assertEqual(base['rug'],dict(enabled=True,angle=16))
                        self.assertEqual(mantel.view_for(fire,[base,fire],1,1280,720),
                                         (key,prop,reverse))
