"""Living lights: finding painted flames and bulbs, and flickering them in place."""
import user_sandbox  # noqa: F401  (must come first)
import math
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import engine
import glimmer
import props
import scenery
import util


def wall(w=960, h=540):
    """A dim warm wall with a little texture, like a photographed room."""
    rng = np.random.default_rng(4)
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., 0] = 58 + rng.integers(0, 9, (h, w))
    rgba[..., 1] = 40 + rng.integers(0, 7, (h, w))
    rgba[..., 2] = 28 + rng.integers(0, 5, (h, w))
    rgba[..., 3] = 255
    return rgba


def flame(rgba, x, y, height):
    """A clipped teardrop core in an amber pool of light."""
    h, w = rgba.shape[:2]
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    dx, dy = (xx - x) / (height * .22), (yy - y) / (height * .5)
    core = np.clip(1.4 - np.hypot(dx, dy + .25 * np.maximum(dy, 0)), 0, 1)
    pool = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * (height * .9) ** 2))
    add = np.stack([255 * (.42 * pool + core), 255 * (.2 * pool + core * .97), 255 * (.05 * pool + core * .85)], -1)
    rgba[..., :3] = np.clip(rgba[..., :3] + add, 0, 255).astype(np.uint8)


def glint(rgba, x, y):
    """A specular highlight on grey steel: clipped, but with no coloured pool."""
    rgba[y - 9:y + 10, x - 14:x + 15, :3] = (120, 122, 126)
    rgba[y - 2:y + 3, x - 2:x + 3, :3] = 255


def bulb(rgba, x, y, colour):
    h, w = rgba.shape[:2]
    yy, xx = np.mgrid[y - 12:y + 13, x - 12:x + 13].astype(np.float32)
    d = np.hypot(xx - x, yy - y)
    glow = np.exp(-d ** 2 / 30)[..., None] * np.array(colour, np.float32)
    patch = rgba[y - 12:y + 13, x - 12:x + 13, :3].astype(np.float32) + glow
    patch[d < 2.2] = 255
    rgba[y - 12:y + 13, x - 12:x + 13, :3] = np.clip(patch, 0, 255).astype(np.uint8)


def image(rgba):
    h, w = rgba.shape[:2]
    return QImage(np.ascontiguousarray(rgba).tobytes(), w, h, w * 4, QImage.Format_RGBA8888).copy()


def pixels(qimage):
    qimage = qimage.convertToFormat(QImage.Format_RGBA8888)
    rows = np.frombuffer(qimage.constBits(), np.uint8).reshape(qimage.height(), qimage.bytesPerLine())
    return rows[:, :qimage.width() * 4].reshape(qimage.height(), qimage.width(), 4).copy()


class Finding(unittest.TestCase):
    def test_flame_is_found_and_a_steel_glint_is_not(self):
        rgba = wall()
        flame(rgba, 300, 260, 34)
        glint(rgba, 700, 300)
        found = glimmer.find(rgba)
        self.assertEqual(len(found), 1, found)
        light = found[0]
        self.assertEqual(light['kind'], 'flame')
        self.assertAlmostEqual(light['x'], 300 / 960, delta=.01)
        self.assertAlmostEqual(light['y'], 260 / 540, delta=.03)
        self.assertGreater(light['h'], light['w'])

    def test_a_strand_of_coloured_bulbs_is_bulbs(self):
        rgba = wall()
        colours = [(255, 30, 20), (30, 230, 60), (40, 90, 255), (255, 170, 20)]
        for i in range(8):
            bulb(rgba, 220 + 70 * i, 240 + int(25 * math.sin(i)), colours[i % 4])
        found = glimmer.find(rgba)
        self.assertGreaterEqual(len(found), 6)
        self.assertTrue(all(f['kind'] == 'bulb' for f in found), [f['kind'] for f in found])

    def test_daylight_and_sunlit_walls_have_no_lights(self):
        rgba = wall()
        rgba[..., :3] = np.clip(rgba[..., :3].astype(int) * 4, 0, 255).astype(np.uint8)
        rgba[100:300, 400:700, :3] = 255
        self.assertEqual(glimmer.find(rgba), [])

    def test_identifiers_are_stable(self):
        rgba = wall()
        flame(rgba, 300, 260, 34)
        a = [glimmer.light_id(f) for f in glimmer.find(rgba)]
        b = [glimmer.light_id(f) for f in glimmer.find(rgba.copy())]
        self.assertEqual(a, b)
        self.assertRegex(a[0], r'^\d{6}$')


class Scenes(unittest.TestCase):
    def test_sconces_in_the_banquet_hall_flicker_by_default(self):
        clip = scenery.BY_KEY['longhall'].clip()
        lights = glimmer.lights(clip)
        flames = [l for l in lights if l['kind'] == 'flame' and l['on']]
        self.assertGreaterEqual(len(flames), 6)
        self.assertTrue(glimmer.active(clip))

    def test_scene_bulbs_that_already_twinkle_are_left_alone(self):
        for key in ('parlor', 'solstice', 'noel', 'midtown'):
            lights = glimmer.lights(scenery.BY_KEY[key].clip())
            self.assertFalse([l for l in lights if l['on'] and l['kind'] != 'flame'], key)

    def test_electric_lamps_start_still(self):
        lights = glimmer.lights(scenery.BY_KEY['aerie'].clip())
        self.assertTrue(lights)
        self.assertFalse(any(l['on'] for l in lights))
        self.assertFalse(glimmer.active(scenery.BY_KEY['aerie'].clip()))

    def test_window_glass_is_never_searched(self):
        import window_pick
        clip = scenery.BY_KEY['musicroom'].clip()
        glass = np.unpackbits(np.frombuffer(window_pick._mask('musicroom'), np.uint8))[:180 * 320].reshape(180, 320)
        for light in glimmer.lights(clip):
            self.assertFalse(glass[int(light['y'] * 180), int(light['x'] * 320)], light)

    def test_outdoor_scenes_are_off_unless_chosen(self):
        clip = scenery.BY_KEY['larches'].clip()
        self.assertFalse(glimmer.settings(clip)['on'])
        clip['glimmer'] = {'on': True}
        self.assertTrue(glimmer.settings(clip)['on'])


class Settings(unittest.TestCase):
    def test_eligibility(self):
        scene = scenery.BY_KEY['longhall'].clip()
        self.assertEqual(glimmer.eligible(scene), 'scene')
        self.assertEqual(glimmer.eligible(dict(track='V1', path='/x/photo.jpg')), 'photo')
        self.assertEqual(glimmer.eligible(dict(track='V1', path='/x/clip.mp4')), '')
        lantern = next(p for p in props.catalog() if p['id'] == 'lantern')
        self.assertEqual(glimmer.eligible(dict(track='T1', layer='prop', prop='lantern', path=lantern['path'])), 'prop')
        for key in ('beeswax', 'stone', 'marble'):
            asset = str(props.asset(key))
            self.assertEqual(glimmer.eligible(dict(track='T1', layer='prop', prop=key, path=asset)), '', key)
        self.assertEqual(glimmer.eligible(dict(track='T1', layer='text', text='hi')), '')

    def test_bad_values_are_bounded_or_dropped(self):
        clip = dict(track='V1', path='/x/a.png', glimmer=dict(
            on='yes', strength=99, draft=float('nan'), twinkle=-4, seed='x',
            lights={'../../etc': {'on': True}, '123456': {'on': False, 'kind': 'laser', 'amount': 7}},
            added=[dict(x=4, y=-1, size=9, kind='flame'), dict(kind='rocket'), 'junk']))
        data = glimmer.settings(clip)
        self.assertIs(data['on'], True)
        self.assertEqual(data['strength'], 3.)
        self.assertEqual(data['draft'], glimmer.FIELDS['draft'][0])
        self.assertEqual(data['twinkle'], 0)
        self.assertEqual(data['lights'], {'123456': {'on': False, 'amount': 3.}})
        self.assertEqual(data['added'], [dict(x=1., y=0., size=.12, kind='flame')])

    def test_character_and_groups_are_bounded(self):
        clip = dict(track='V1', path='/x/a.png', glimmer=dict(
            lights={'123456': {'speed': 40, 'sway': -2, 'group': 3},
                    'a0': {'group': 0}, 'a1': {'group': 1000}, 'a2': {'group': '4'}},
            added=[dict(x=.5, y=.5, size=.03, kind='bulb', tint=[2, .5, 'x']),
                   dict(x=.5, y=.5, size=.03, kind='bulb', tint=[1, 2])]))
        data = glimmer.settings(clip)
        self.assertEqual(data['lights']['123456'], {'speed': 3., 'sway': 0., 'group': 3})
        for key in ('a0', 'a1', 'a2'):
            self.assertEqual(data['lights'][key], {})
        self.assertEqual(data['added'][0]['tint'], [1., .5, 1.])
        self.assertNotIn('tint', data['added'][1])

    def test_a_group_shares_one_rhythm(self):
        clip = scenery.BY_KEY['longhall'].clip()
        found = [l for l in glimmer.lights(clip) if l['on']]
        a, b, c = found[:3]
        clip['glimmer'] = dict(lights={a['id']: {'group': 2, 'speed': .5}, b['id']: {'group': 2, 'sway': 1.5}})
        rows = {i: r.split() for i, r in enumerate(glimmer.score(clip, 0.).splitlines()[2:])}
        order = [l['id'] for l in glimmer.lights(clip) if l['on']]
        ra, rb, rc = (rows[order.index(l['id'])] for l in (a, b, c))
        self.assertEqual(len(ra), 15)
        self.assertTrue(glimmer.score(clip, 0.).startswith('glimmer 3\n'))
        # One seed and one draft for the group; each keeps its own pace and sway.
        self.assertEqual(ra[10], rb[10])
        self.assertNotEqual(ra[10], rc[10])
        self.assertEqual(ra[14], rb[14])
        self.assertAlmostEqual(float(ra[14]), (a['x'] + b['x']) / 2, places=4)
        self.assertEqual((ra[12], rb[12], ra[13], rb[13]), ('0.500', '1.000', '1.000', '1.500'))
        self.assertAlmostEqual(float(rc[14]), c['x'], places=4)

    def test_similar_finds_lights_of_one_kind_and_size(self):
        clip = scenery.BY_KEY['longhall'].clip()
        merged = glimmer.lights(clip)
        first = merged[0]
        same = glimmer.similar(clip, first)
        self.assertIn(first['id'], same)
        for l in merged:
            if l['id'] in same:
                self.assertEqual(l['kind'], first['kind'])

    def test_edits_and_added_lights(self):
        clip = scenery.BY_KEY['longhall'].clip()
        first = glimmer.lights(clip)[0]
        clip['glimmer'] = dict(lights={first['id']: {'on': False}},
                               added=[dict(x=.5, y=.4, size=.04, kind='bulb')])
        merged = {l['id']: l for l in glimmer.lights(clip)}
        self.assertFalse(merged[first['id']]['on'])
        self.assertTrue(merged['a0']['on'])
        self.assertEqual(merged['a0']['kind'], 'bulb')
        rows = glimmer.score(clip, 0.).splitlines()
        self.assertEqual(int(rows[1].split()[-1]), len(rows) - 2)
        self.assertEqual(len(rows) - 2, sum(l['on'] for l in merged.values()))

    def test_mirrored_scene_flips_the_lights(self):
        clip = scenery.BY_KEY['longhall'].clip()
        plain = glimmer.score(clip, 0.).splitlines()[2].split()
        flipped = glimmer.score(clip, 0., mirror=True).splitlines()[2].split()
        self.assertAlmostEqual(float(plain[1]) + float(flipped[1]), 1, places=4)


@unittest.skipUnless(glimmer.supported(), 'needs a C++ compiler and FFmpeg with frei0r')
class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        rgba = wall()
        flame(rgba, 300, 260, 34)
        cls.source = image(rgba)
        cls.text = ('glimmer 1\n0 1 .35 .25 .5 29 1\n'
                    f'0 {300/960:.5f} {262/540:.5f} .016 .07 .52 1 .6 .3 1 4242 -1\n')

    def frames(self, *times, text=None):
        preview = glimmer.Preview(self.source, text or self.text)
        try:
            return [pixels(preview.render(t)) for t in times]
        finally:
            preview.close()

    def test_flame_moves_and_far_pixels_do_not(self):
        base = pixels(self.source)
        a, b = self.frames(.5, 1.7)
        self.assertGreater(np.abs(a.astype(int) - b).max(), 8)
        far = (slice(0, 540), slice(600, 960))
        np.testing.assert_array_equal(a[far], base[far])
        np.testing.assert_array_equal(a[..., 3], base[..., 3])

    def test_time_alone_decides_the_frame(self):
        a, = self.frames(2.25)
        _, b = self.frames(9.0, 2.25)
        np.testing.assert_array_equal(a, b)

    def test_version_two_with_defaults_matches_version_one(self):
        two = self.text.replace('glimmer 1', 'glimmer 2').replace(' -1\n', f' -1 1 1 {300/960:.5f}\n')
        np.testing.assert_array_equal(self.frames(1.3)[0], self.frames(1.3, text=two)[0])

    def test_speed_and_sway_change_the_flame(self):
        row = self.text.replace('glimmer 1', 'glimmer 2').replace(' -1\n', ' -1 {} {} .3125\n')
        base, = self.frames(1.3, text=row.format(1, 1))
        for speed, sway in ((2.5, 1), (1, 0), (1, 2)):
            other, = self.frames(1.3, text=row.format(speed, sway))
            self.assertGreater(np.abs(base.astype(int) - other).max(), 2, (speed, sway))

    def test_unreadable_lists_are_refused(self):
        for text in ('', 'glimmer 2\n', 'glimmer 4\n0 1 0 0 0 1 0\n',
                     # The new kinds need version 3.
                     'glimmer 2\n0 1 0 0 0 1 1\n3 .5 .5 .1 .1 .5 1 1 1 1 1 -1 1 1 .5\n',
                     'glimmer 3\n0 1 0 0 0 1 1\n9 .5 .5 .1 .1 .5 1 1 1 1 1 -1 1 1 .5\n',
                     'glimmer 2\n0 1 0 0 0 1 1\n0 .5 .5 .1 .1 .5 1 1 1 1 1 -1\n', 'glimmer 1\n0 1 0 0 0 1 1\n9 .5 .5 .1 .1 .5 1 1 1 1 1 -1\n',
                     'glimmer 1\n0 1 0 0 0 1 999999\n'):
            with self.assertRaises(ValueError):
                glimmer.Preview(self.source, text)

    def test_every_kind_animates_within_bounds(self):
        base = pixels(self.source)
        row = 'glimmer 3\n0 {strength} .35 .25 .5 29 1\n{kind} .3125 .48519 .016 .07 .52 1 .6 .3 {amount} 4242 -1 1 1 .3125\n'
        for kind, name in enumerate(glimmer.KINDS):
            text = row.format(kind=kind, strength=1, amount=1)
            preview = glimmer.Preview(self.source, text)
            try:
                times = np.arange(0, 12, .1)
                levels = [preview.levels(t)[0] for t in times]
                frames = [pixels(preview.render(t)) for t in (1.1, 2.9, 4.4)]
            finally:
                preview.close()
            self.assertTrue(all(.03 < v < 2.5 for v in levels), name)
            self.assertGreater(max(levels) - min(levels), .05, name)
            # Lamp glow only breathes; everything else shows plainly.
            threshold = 1 if name == 'glow' else 4
            self.assertTrue(any(np.abs(f.astype(int) - base).max() > threshold for f in frames), name)
        # A blink and a failing lamp go nearly dark; a sparkle flares.
        for kind, test in (('blink', lambda v: min(v) < .4), ('faulty', lambda v: min(v) < .4),
                           ('sparkle', lambda v: max(v) > 1.4), ('pulse', lambda v: max(v) > 1.25 and min(v) < .75)):
            preview = glimmer.Preview(self.source, row.format(kind=glimmer.KINDS.index(kind), strength=1, amount=1))
            try:
                self.assertTrue(test([preview.levels(t)[0] for t in np.arange(0, 20, .02)]), kind)
            finally:
                preview.close()

    def test_dramatic_is_livelier_than_subtle(self):
        def spread(strength):
            text = self.text.replace('glimmer 1', 'glimmer 3').replace('0 1 .35', f'0 {strength} .35')
            text = text.replace(' -1\n', ' -1 1 1 .3125\n')
            preview = glimmer.Preview(self.source, text)
            try:
                v = [preview.levels(t)[0] for t in np.arange(0, 10, .05)]
            finally:
                preview.close()
            return max(v) - min(v)
        values = dict(glimmer.INTENSITIES)
        self.assertGreater(spread(values['Dramatic']), 1.8 * spread(values['Subtle']))
        self.assertEqual(glimmer.settings(dict(path='a.png', glimmer=dict(strength=9)))['strength'], 3.)

    def test_export_uses_the_same_filter(self):
        project = util.baseproject('Living lights')
        clip = scenery.BY_KEY['longhall'].clip()
        clip['duration'] = 2
        project['clips'] = [clip]
        with tempfile.TemporaryDirectory() as folder:
            engine.command(project, folder, start=0, preview=True, audio=False, duration=2)
            graph = Path(folder, 'graph.txt').read_text()
            self.assertIn('embercut_glimmer', graph)
            # The scene's own animation comes first, then the lights.
            self.assertLess(graph.index('embercut_scenery'), graph.index('embercut_glimmer'))
        project['clips'][0]['glimmer'] = {'on': False}
        with tempfile.TemporaryDirectory() as folder:
            engine.command(project, folder, start=0, preview=True, audio=False, duration=2)
            self.assertNotIn('embercut_glimmer', Path(folder, 'graph.txt').read_text())

    def test_still_frame_shows_living_lights(self):
        project = util.baseproject('Living lights')
        clip = scenery.BY_KEY['longhall'].clip()
        clip['duration'] = 4
        project['clips'] = [clip]
        with tempfile.TemporaryDirectory() as folder:
            frames = []
            for t, name in ((.5, 'a.png'), (2.3, 'b.png')):
                engine.still(project, t, str(Path(folder, name)))
                frames.append(pixels(QImage(str(Path(folder, name)))))
            self.assertGreater(np.abs(frames[0].astype(int) - frames[1]).max(), 4)


class Dialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    @unittest.skipUnless(glimmer.supported(), 'needs the native filter')
    def test_turning_one_light_off_is_stored_as_an_edit(self):
        from glimmer_ui import GlimmerDialog
        project = util.baseproject('Living lights')
        project['clips'] = [scenery.BY_KEY['longhall'].clip()]
        dialog = GlimmerDialog(None, project, 0)
        try:
            first = dialog.items[0]
            dialog.pick(first['id'], False)
            dialog.toggle_animate()
            stored = dialog.settings()
            self.assertEqual(stored['lights'], {first['id']: {'on': False}})
            dialog.toggle_animate()
            self.assertEqual(dialog.settings()['lights'], {})
            dialog.choose(set())
            dialog.place(.5, .5)
            dialog.choose({'a0'})
            self.assertEqual(len(dialog.settings()['added']), 1)
            dialog.discard()
            self.assertNotIn('added', dialog.settings())
            dialog.tick()
        finally:
            dialog.done(0)

    @unittest.skipUnless(glimmer.supported(), 'needs the native filter')
    def test_several_lights_are_set_together(self):
        from glimmer_ui import GlimmerDialog
        project = util.baseproject('Living lights')
        project['clips'] = [scenery.BY_KEY['longhall'].clip()]
        dialog = GlimmerDialog(None, project, 0)
        try:
            a, b, c = (l['id'] for l in dialog.items[:3])
            dialog.pick(a, False)
            dialog.pick(b, True)
            self.assertEqual(dialog.selected, {a, b})
            self.assertEqual(len(dialog.list.selectedItems()), 2)
            dialog.apply('speed', 1.8)
            dialog.toggle_step()
            stored = dialog.settings()['lights']
            self.assertEqual(stored[a], {'speed': 1.8, 'group': 1})
            self.assertEqual(stored[b], {'speed': 1.8, 'group': 1})
            self.assertNotIn(c, stored)
            self.assertEqual(dialog.step.checkState(), Qt.Checked)
            # Mixed selections show partly checked and average their values.
            dialog.pick(c, True)
            self.assertEqual(dialog.step.checkState(), Qt.PartiallyChecked)
            self.assertEqual(dialog.character['speed'][0].value(), round((1.8 * 2 + 1) / 3 * 100))
            dialog.toggle_step()
            self.assertEqual({dialog.settings()['lights'][k]['group'] for k in (a, b, c)}, {2})
            dialog.toggle_step()
            self.assertNotIn(c, dialog.settings()['lights'])
            # A dragged box selects what lies inside it.
            from PySide6.QtCore import QRectF
            dialog.box(QRectF(0, 0, 1, 1), False)
            self.assertEqual(dialog.selected, {l['id'] for l in dialog.items})
            dialog.box(QRectF(), False)
            self.assertEqual(dialog.selected, set())
            dialog.choose({a})
            dialog.restore_found()
            self.assertNotIn(a, dialog.settings()['lights'])
        finally:
            dialog.done(0)

    @unittest.skipUnless(glimmer.supported(), 'needs the native filter')
    def test_added_lights_copy_the_selection_and_go_together(self):
        from glimmer_ui import GlimmerDialog
        project = util.baseproject('Living lights')
        project['clips'] = [scenery.BY_KEY['longhall'].clip()]
        dialog = GlimmerDialog(None, project, 0)
        try:
            model = dialog.items[0]
            dialog.choose({model['id']})
            dialog.apply('sway', 1.6)
            dialog.add.setChecked(True)
            for x in (.2, .3, .4):
                dialog.place(x, .5)
            dialog.place(.6, .5, .05)
            added = dialog.settings()['added']
            self.assertEqual(len(added), 4)
            self.assertEqual({a['kind'] for a in added}, {model['kind']})
            self.assertEqual(added[3]['size'], .05)
            for a in added:
                self.assertEqual(len(a['tint']), 3)
            for key in ('a0', 'a1', 'a2', 'a3'):
                self.assertEqual(dialog.settings()['lights'][key], {'sway': 1.6})
            # Remove two from the middle: the edit of the last one moves with it.
            dialog.apply('speed', 2.)
            dialog.choose({'a1', 'a2'})
            dialog.discard()
            self.assertEqual([a['x'] for a in dialog.settings()['added']], [.2, .6])
            self.assertEqual(dialog.settings()['lights']['a1'], {'sway': 1.6, 'speed': 2.})
            self.assertNotIn('a2', dialog.settings()['lights'])
            dialog.add.setChecked(False)
            dialog.tick()
        finally:
            dialog.done(0)

    @unittest.skipUnless(glimmer.supported(), 'needs the native filter')
    def test_changes_are_easy_to_see(self):
        from glimmer_ui import GlimmerDialog
        project = util.baseproject('Living lights')
        project['clips'] = [scenery.BY_KEY['longhall'].clip()]
        dialog = GlimmerDialog(None, project, 0)
        try:
            dialog.resize(1200, 760)
            first = dialog.items[0]
            # With nothing selected the trace follows the animated lights.
            self.assertTrue(dialog.trace.traced)
            dialog.choose({first['id']})
            self.assertEqual([n for _, _, n in dialog.trace.traced], [1])
            dialog.kind.setCurrentIndex(glimmer.KINDS.index('torch'))
            dialog.apply('kind', 'torch')
            self.assertEqual(dialog.settings()['lights'][first['id']], {'kind': 'torch'})
            self.assertIn('Torch', dialog.canvas.note)
            self.assertEqual(dialog.canvas.flashed, {first['id']})
            dialog.presets[2.6].click()
            self.assertEqual(dialog.settings()['strength'], 2.6)
            self.assertTrue(dialog.presets[2.6].isChecked())
            self.assertFalse(dialog.presets[1.].isChecked())
            self.assertIn('Liveliness 260%', dialog.canvas.note)
            # Twinkle in a room of flames says that it reaches no light.
            dialog.sliders['twinkle'].setValue(80)
            self.assertIn('only bulbs', dialog.canvas.note)
            dialog.changes.setChecked(True)
            dialog.tick()
            heat = dialog.canvas.frame
            self.assertEqual(heat.width(), (dialog.image.width() + 1) // 2)
            dialog.compare.setChecked(True)
            self.assertFalse(dialog.changes.isChecked())
            dialog.compare.setChecked(False)
            dialog.tick()
            # The close-up, the note and the trace all paint.
            self.assertFalse(dialog.canvas.grab().isNull())
            self.assertFalse(dialog.trace.grab().isNull())
            dialog.choose({first['id'], dialog.items[1]['id']})
            dialog.toggle_animate()
            self.assertIn('still', dialog.trace.caption)
        finally:
            dialog.done(0)


if __name__ == '__main__':
    unittest.main()
