"""Direction, occlusion and timing of 3D room skies from the camera to the timeline."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage

import engine
import room_data as data
import room_outside
import room_render
import room_sky as sky
import room_view
from style import Job


def south_window():
    room = data.default_room(False)
    room.update(outside='tarn', height=5.5, look='Neutral')
    opening = data.model('opening', 3.5, 0, z=.32, w=4.26, h=4.65)
    data.place(room, opening, 3.5, 0)
    room['objects'].append(opening)
    room['cameras'][0].update(x=3.5, y=3., z=1.25, tx=3.5, ty=0., tz=2.2, lens=19)
    return room


class SkySettings(unittest.TestCase):
    def test_framing_belongs_to_each_shot(self):
        room = south_window()
        other = dict(room, active=1)
        key = room_render.fingerprint(other, 320, 180, 0)
        original = room_render.fingerprint(room, 320, 180, 0)
        camera = room['cameras'][0]
        camera.update(sky_zoom=1., sky_x=0., sky_y=0.)
        self.assertFalse(data.outdoor_plate(room))
        camera.update(sky_zoom=.4, sky_x=-2, sky_y=2)
        self.assertEqual(data.editable(json.loads(json.dumps(room))), room)
        self.assertTrue(data.outdoor_plate(room))
        self.assertFalse(data.outdoor_motion(room))
        self.assertFalse(data.outdoor_plate(other))
        self.assertEqual(key, room_render.fingerprint(other, 320, 180, 0))
        self.assertNotEqual(original, room_render.fingerprint(room, 320, 180, 0))
        for name,value in [('sky_zoom',.39),('sky_zoom',4.01),('sky_x',-2.1),('sky_y',2.1),
                           ('sky_zoom',True),('sky_x',float('nan'))]:
            with self.subTest(name=name,value=value), self.assertRaises(ValueError):
                data.validate(dict(other,cameras=[dict(camera,**{name:value}),room['cameras'][1]]))

    def test_legacy_and_custom_rooms(self):
        room = south_window()
        for key in ('weather', 'intensity', 'sky'):
            room.pop(key, None)
        self.assertEqual(data.editable(deepcopy(room)), room)
        self.assertFalse(data.outdoor_plate(room))
        self.assertFalse(data.outdoor_motion(room))
        self.assertEqual(data.weather_light(room), (1., 1.))
        for name, spec in sky.SKIES.items():
            with self.subTest(name=name):
                sky.select(room, name)
                self.assertEqual(data.validate(json.loads(json.dumps(room))), room)
                if spec:
                    self.assertEqual(room['sky_azimuth'], 180.)
                    self.assertEqual(tuple(sky.bodies(room)), spec.bodies)
                    self.assertTrue(data.outdoor_motion(room))
        room.update(sky='Earth night', sky_speed=0, sky_count=3, sky_distance0=.5,
                    sky_color2='#52ebff', sky_zenith='#310044')
        self.assertFalse(data.outdoor_motion(room))
        self.assertEqual(len(sky.settings(data.validate(room), 0)), 42)
        self.assertEqual(list(sky.bodies(room))[2][0], '#52ebff')
        sky.select(room, 'Twin suns')
        self.assertEqual(tuple(sky.bodies(room)), sky.SKIES['Twin suns'].bodies)
        self.assertNotIn('sky_zenith', room)

    def test_bad_values_rejected_before_native_render(self):
        room = south_window()
        for key, value in [('sky', 'Unknown'), ('sky_speed', -1), ('sky_count', True),
                           ('sky_count', 4), ('sky_distance1', 0), ('sky_latitude', 91),
                           ('moon_phase', 1.1), ('sky_offset', float('nan')),
                           ('sky_color2', 'red'), ('sidereal_time', 25), ('weather_loop', 1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                data.validate(dict(room, **{key: value}))

    def test_solar_lunar_and_sidereal_clocks(self):
        # At the equator a disc rising in the east crosses the zenith
        # after a quarter turn. The star field advances on its own clock.
        room = dict(sky='Earth night', sky_speed=1, sky_latitude=0., sidereal_time=0.,
                    sky_azimuth=90., sky_elevation=0.)
        for preset, period in [('Earth day', sky.SOLAR_DAY), ('Earth night', sky.LUNAR_DAY)]:
            room['sky'] = preset
            for turn, axis in [(0, (1,0,0)), (.25, (0,0,1)), (.5, (-1,0,0)), (1, (1,0,0))]:
                # First disc's unit direction in the native settings block.
                np.testing.assert_allclose(sky.settings(room, period*turn)[21:24], axis, atol=1e-12)
        self.assertLess(sky.SIDEREAL_DAY, sky.SOLAR_DAY)
        self.assertLess(sky.SOLAR_DAY, sky.LUNAR_DAY)

        def axes(seconds):
            return np.array(sky.settings(room, seconds)[10:19]).reshape(3,3)

        np.testing.assert_allclose(axes(sky.SIDEREAL_DAY), axes(0), atol=1e-12)
        np.testing.assert_allclose(axes(sky.SIDEREAL_DAY/4)[0], (-1,0,0), atol=1e-12)
        np.testing.assert_allclose(sky.settings(dict(room, sidereal_time=6.), 0)[10:19],
                                   axes(sky.SIDEREAL_DAY/4).ravel(), atol=1e-12)
        room.update(sky_north=90., sky_latitude=30.)
        np.testing.assert_allclose(axes(0)[2], (np.sqrt(.75),0,.5), atol=1e-12)
        np.testing.assert_allclose(axes(17) @ axes(17).T, np.eye(3), atol=1e-12)
        np.testing.assert_allclose(sky.settings(dict(room, sky_offset=2), 0), sky.settings(room, 7200))


class SkyLighting(unittest.TestCase):
    def test_land_water_and_windows_follow_the_palette(self):
        base=(.71,.83,1.)
        self.assertEqual(sky.light_color({},base),base)
        room=dict(sky='Earth night',sky_horizon='#243af5',sky_zenith='#020644')
        warm=dict(room,sky_horizon='#f84614',sky_zenith='#551107')
        blue=sky.light_color(room,base)
        amber=sky.light_color(warm,base)
        self.assertLess(blue[0],blue[2])
        self.assertGreater(amber[0],amber[2])
        for stem in ('tarn','lagoon','fjord','skerries','bellagio'):
            with self.subTest(stem=stem):
                cold=room_outside._matched(stem,sky.palette(room))
                red=room_outside._matched(stem,sky.palette(warm))
                np.testing.assert_array_equal(cold>>24,red>>24)
                self.assertTrue((cold[room_outside._coverage(stem)==0]>>24==0).all())
                strip=slice(int(.76*len(red)),int(.79*len(red)))
                self.assertGreater(((red[strip]>>16)&255).mean(),((cold[strip]>>16)&255).mean())
                self.assertGreater((cold[strip]&255).mean(),(red[strip]&255).mean())
                # Changing the camera or advancing the sky keeps this same plate.
                later=dict(warm,sky_azimuth=5.,sky_elevation=10.,sky_offset=12.)
                self.assertIs(room_outside._matched(stem,sky.palette(later)),red)

    def test_original_fjord_keeps_aurora_only_with_its_own_sky(self):
        photo=room_outside._landscape('fjord')
        original=photo.copy()
        pixels=np.frombuffer(photo.constBits(),np.uint32).reshape(photo.height(),photo.width())
        daylight=room_outside._matched('fjord',sky.palette(dict(sky='Earth day')))
        def green_excess(image):
            water=image[670:785,650:780]
            return ((water>>8)&255).mean()-(water&255).mean()
        self.assertGreater(green_excess(pixels),25)
        self.assertLess(green_excess(daylight),9)
        self.assertEqual(photo,original)


class SkyProjection(unittest.TestCase):
    def setUp(self):
        self.room = south_window()
        self.view = room_view.Projection(self.room, 'camera', 256, 144)
        self.plate, self.ids = room_view.draw(self.room, self.view, 'camera', transparent=True)

    def render(self, room, **timing):
        image = self.plate.convertToFormat(QImage.Format_RGB32)
        room_outside.fill(image, room, self.view, self.ids, room_view._renderer(), **timing)
        return np.frombuffer(image.constBits(), np.uint32).reshape(self.ids.shape).copy()

    def test_pan_and_zoom_across_window_and_original_sky(self):
        # Align pixel centres at 3x magnification and shift right/down by
        # one eighth of the frame. Only compare rays visible in both shots.
        y,x = np.nonzero(self.ids==-1)
        u = 3*x-255+32
        v = 3*y-143+18
        valid = (u>=0)&(v>=0)&(u<256)&(v<144)
        valid[valid] &= self.ids[v[valid],u[valid]]==-1
        self.assertGreater(valid.sum(),1000)
        for name in ('Original','Earth day'):
            room = dict(deepcopy(self.room),sky=name)
            base = self.render(room)
            room['cameras'][0].update(sky_zoom=3,sky_x=.125,sky_y=.125)
            shifted = self.render(room)
            self.assertGreater(np.count_nonzero(shifted!=base),1000)
            np.testing.assert_array_equal(shifted[self.ids!=-1],base[self.ids!=-1])
            np.testing.assert_allclose(shifted[v[valid],u[valid]].view(np.uint8),
                                       base[y[valid],x[valid]].view(np.uint8),atol=1)

    def test_preset_and_click_target_in_reframed_shot(self):
        room = self.room
        room['cameras'][0].update(sky_zoom=1.8,sky_x=.26,sky_y=.12)
        sky.select(room,'Earth day',(144,256))
        view = room_view.Projection(room,'camera',144,256)
        ray = room_outside.sky_ray(room,view,0,-.2)
        np.testing.assert_allclose(sky.settings(room,0)[21:24],ray/np.linalg.norm(ray),atol=.0002)

    def test_reflection_panorama_uses_reframed_direction(self):
        room = self.room
        shot = room['cameras'][0]
        shot['tz'] = shot['z']
        view = room_view.Projection(room,'camera',256,144)
        def panorama():
            image = QImage(66,33,QImage.Format_RGB32)
            room_outside.fill(image,room,view,None,room_view._renderer())
            return image
        # In this equirectangular map, pixel (16,16) points due south.
        # Pan the image so this ray now samples the next longitude.
        base = panorama()
        shot.update(sky_zoom=2,sky_x=2*np.tan(2*np.pi/66)*view.scale/view.w)
        self.assertNotEqual(base.pixel(16,16),base.pixel(17,16))
        self.assertEqual(panorama().pixel(16,16),base.pixel(17,16))

    def test_mixed_cycles_shots_use_separate_environments_and_cache(self):
        room = self.room
        room['cameras'][1] = dict(room['cameras'][0],sky_zoom=1.5)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        def trace(shot,path,w,h,samples,job):
            image = QImage(w,h,QImage.Format_ARGB32)
            image.fill(0 if data.outdoor_plate(shot) else 0xff012345)
            self.assertTrue(image.save(str(path)))
        with patch.object(room_render,'trace',side_effect=trace) as render:
            for _ in range(2):
                project = room_render.shots(room,[0,1],(128,72),4,1,Job(None),folder)
                first,second = project['clips']
                self.assertEqual(QImage(first['path']).pixel(64,36),0xff012345)
                self.assertNotEqual(QImage(second['path']).pixel(64,36),0xff012345)
                self.assertEqual(second['room3d']['cameras'][1]['sky_zoom'],1.5)
            self.assertEqual(render.call_count,2)

    def test_weather_and_garden_stay_in_place(self):
        import room_garden
        tree = room_garden.create('botany-birch',self.view)
        room = dict(deepcopy(self.room),garden=[tree],weather='Cherry blossoms',intensity=.8)
        # A constant background isolates the two nearer layers.
        flat = QImage(32,16,QImage.Format_RGB32)
        flat.fill(0xff404040)
        with patch.object(room_outside,'_landscape',return_value=flat):
            base = self.render(room,phase=.25)
            self.assertTrue(np.any(base!=self.render(dict(room,garden=[]),phase=.25)))
            self.assertTrue(np.any(base!=self.render(room,phase=.75)))
            room['cameras'][0].update(sky_zoom=.65,sky_x=.08,sky_y=-.1)
            np.testing.assert_array_equal(base,self.render(room,phase=.25))

    def test_weather_visibility_motion_and_wrap(self):
        clear = self.render(self.room)
        inside = self.ids != -1
        self.assertTrue(inside.any() and not inside.all())
        for weather in data.WEATHER:
            with self.subTest(weather=weather):
                room = data.validate(dict(self.room, weather=weather, intensity=0., weather_loop=True))
                np.testing.assert_array_equal(self.render(room), clear)
                self.assertFalse(data.outdoor_motion(room))
                if weather in data.WEATHER_FIELDS:
                    room['intensity'] = .9
                    self.assertTrue(data.outdoor_motion(room))
                    first = self.render(room)
                    later = self.render(room, phase=.25)
                    np.testing.assert_array_equal(first[inside], clear[inside])
                    np.testing.assert_array_equal(later[inside], clear[inside])
                    self.assertGreater(np.count_nonzero(first != later), 50)
                    np.testing.assert_array_equal(first, self.render(room, phase=1.))

    def test_moving_sky_preserves_terrain_and_interior(self):
        for preset in ('Twin suns', 'Earth night'):
            room = dict(self.room, sky=preset, sky_speed=1800)
            first = self.render(room)
            later = self.render(room, elapsed=3.)
            changed = first != later
            self.assertFalse(changed[self.ids != -1].any())
            # The lake and the base of the mountains occupy the low rays.
            self.assertTrue((self.ids[110:] == -1).any())
            self.assertFalse(changed[110:].any())
            self.assertGreater(changed[:60].sum(), 100)
            np.testing.assert_array_equal(first, self.render(room))
            np.testing.assert_array_equal(later, self.render(dict(room, sky_offset=1.5)))

    def test_same_rays_in_two_camera_framings(self):
        room = dict(self.room, sky='Earth night', weather='Cherry blossoms')
        wide = self.render(room, elapsed=3., phase=.25)
        # A half-width sensor crop at twice the focal length keeps the
        # scale in pixels and every viewing direction in the overlap.
        room['cameras'][0]['lens'] *= 2
        view = room_view.Projection(room, 'camera', 128, 144)
        image, ids = room_view.draw(room, view, 'camera', transparent=True)
        image = image.convertToFormat(QImage.Format_RGB32)
        room_outside.fill(image, room, view, ids, room_view._renderer(), elapsed=3., phase=.25)
        cropped = np.frombuffer(image.constBits(), np.uint32).reshape(ids.shape)
        visible = (ids == -1) & (self.ids[:,64:192] == -1)
        self.assertGreater(visible.sum(), 1000)
        np.testing.assert_array_equal(cropped[visible], wide[:,64:192][visible])

    def test_cached_still_and_continuous_draft_shots(self):
        room = dict(self.room, sky='Twin suns', sky_speed=3600, sky_offset=.1)
        room['cameras'][1] = dict(room['cameras'][0], name='Same angle')
        original = deepcopy(room)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        size, job = (160, 90), Job(None)
        path = Path(room_render.frame(room, *size, 0, job, folder))
        self.assertFalse(QImage(str(path)).hasAlphaChannel())
        stamp = path.stat().st_mtime_ns
        self.assertEqual(room_render.frame(room, *size, 0, job, folder), str(path))
        self.assertEqual(path.stat().st_mtime_ns, stamp)
        project = room_render.shots(room, [0,1], size, 0, .25, job, folder)
        self.assertEqual(room, original)
        first, second = project['clips']
        self.assertNotEqual(first['path'], second['path'])
        np.testing.assert_allclose(sky.settings(first['room3d'], .25), sky.settings(second['room3d'], 0))
        for clip in (first, second):
            self.assertAlmostEqual(engine.probe(clip['path'])['duration'], .25, delta=.01)
        raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', first['path'],
                                       '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], timeout=15)
        frames = np.frombuffer(raw, np.uint8).reshape(6, 90, 160)
        self.assertGreater(np.abs(frames[0].astype(int)-frames[-1]).max(), 10)
