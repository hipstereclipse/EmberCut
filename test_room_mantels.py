"""Geometry shared by the placement view and Cycles, in local metres."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import room_data
import room_mantels as mantels
import room_mantel_shelves as shelves
import room_models as models
import room_prints
import room_render
import room_rugs
import room_view
from room_surfaces import world
from room_mesh import GENERATORS


class MantelTests(unittest.TestCase):
    def test_closed_reliefs(self):
        options = [(key, choice) for key, (_, choices) in models.DECOR['fireplace'].items()
                   for choice in choices]
        for draft in (True, False):
            checked = set()
            for option in options:
                parts = models.parts('fireplace', detail=not draft, decor=(option,))
                for shape, _, size, *_ in parts:
                    if not shape.startswith('mantel_') or (shape, size) in checked:
                        continue
                    checked.add((shape, size))
                    with self.subTest(option=option, shape=shape, size=size, draft=draft):
                        build = GENERATORS[shape]
                        mesh = build(shape, size, draft=draft)
                        self.assertTrue(mesh == build(shape, size, draft=draft), 'Unstable geometry')
                        self.check_mesh(*mesh)
            self.assertLessEqual(set(shelves.SHAPES), {name for name, _ in checked})

    def check_mesh(self, vertices, faces, smooth=None):
        v, f = np.asarray(vertices), np.asarray(faces)
        self.assertTrue(np.isfinite(v).all())
        self.assertIn(f.shape[1], (3, 4))
        self.assertTrue(f.min() >= 0 and f.max() < len(v))
        if smooth is not None:
            self.assertEqual(len(smooth), len(f))
        # Each directed edge occurs once and has exactly one reverse mate.
        end = np.roll(f, -1, axis=1)
        edges = np.sort((f*len(v)+end).ravel())
        self.assertTrue((np.diff(edges)>0).all(), 'Repeated directed edge')
        np.testing.assert_array_equal(edges, np.sort((end*len(v)+f).ravel()))
        # Check both triangles of the diagonal actually used by the editor.
        a,b,c,*d = v[f].transpose(1,0,2)
        normals = np.cross(b-a, c-a)
        if d:
            other = np.cross(c-a, d[0]-a)
            self.assertTrue((np.sum(normals*other, axis=1)>0).all(), 'Folded quad')
            normals += other
        self.assertTrue((np.sum(normals**2, axis=1)>0).all(), 'Zero area face')
        self.assertGreater(np.sum(a*normals), 0, 'Inward winding')

    def test_footprint_and_clear_opening(self):
        # Build just the surround. Fuel and andirons intentionally occupy the opening.
        for style, color in models.HEARTH_COLORS.items():
            for draft in (True, False):
                first, second = models._Model(not draft), models._Model(not draft)
                for model in (first, second):
                    mantels.build(model, style, color)
                self.assertTrue(first.items == second.items, style)
                xmin, ymin, xmax, ymax = mantels.bounds(style)
                lower, upper = np.full(3, np.inf), np.full(3, -np.inf)
                for shape, pos, size, _, _, angles, _, taper in first.items:
                    with self.subTest(style=style, shape=shape, pos=pos, draft=draft):
                        if shape in GENERATORS:
                            v, f, *_ = GENERATORS[shape](shape, size, draft=draft)
                            faces = np.asarray(v)[f]
                        else:
                            faces = room_view.solid(shape, taper)*size
                        points = faces @ room_view.rotation(*angles).T + pos
                        low, high = points.min(axis=1), points.max(axis=1)
                        lower = np.minimum(lower, low.min(axis=0))
                        upper = np.maximum(upper, high.max(axis=0))
                        # room_fire._fit anchors the projected flame plate at y = -.105.
                        blocked = ((low[:,1] <= -.105) & (low[:,0] < .482) & (high[:,0] > -.482)
                                   & (low[:,2] < .862) & (high[:,2] > .121))
                        self.assertFalse(blocked.any(), 'Face obscures the fire plate')
                # Paving joints may stop just short of the declared footprint.
                with self.subTest(style=style, draft=draft):
                    gap = np.r_[lower - [xmin, ymin, 0], [xmax, ymax, 1.34] - upper]
                    self.assertTrue((gap >= -1e-7).all(), gap)
                    self.assertTrue((gap <= .005).all(), gap)

    def test_hearth_base_choices(self):
        room = room_data.default_room(False)
        fire = room_data.model('fireplace', 3, 4, hearth_style='Slate hearth')
        room['objects'] = [fire]

        def parts():
            return models.parts('fireplace', decor=models.decor_options(fire))

        original = parts()
        for choice in mantels.BASES:
            with self.subTest(choice=choice):
                fire['hearth_base'] = choice
                room_data.validate(room)
                self.assertEqual(dict(models.decor_options(fire))['hearth_base'], choice)
                items = parts()
                front = min(pos[1]-dims[1]/2 for shape, pos, dims, *_ in items
                            if shape=='box' and pos[2]<.09)
                base = 'Stone slab' if choice=='As designed' else choice
                self.assertAlmostEqual(front, -.38-mantels.BASES[base], delta=.003)
                self.assertEqual([p for p in items if p[1][2]>.09],
                                 [p for p in original if p[1][2]>.09])
        fire['hearth_base'] = 'Unknown apron'
        with self.assertRaises(ValueError):
            room_data.validate(room)

    def test_rotated_ranch_rug_clearance(self):
        room = room_data.default_room(False)
        # Scale the two axes independently. The wood store extends right only.
        fire = room_data.model('fireplace', 3.5, 2.8, 37, hearth_style='Ranch house',
                               w=1.86*.9, d=.76*1.25)
        rug = room_data.model('rug', 0, 0, 37, w=.6, d=.6)
        room['objects'] = [fire, rug]
        for dx, dy, edge in ((1,0,1.44*.9), (-1,0,.93*.9), (0,1,.38*1.25), (0,-1,.745*1.25)):
            with self.subTest(dx=dx, dy=dy):
                offset = edge + rug['w']/2
                rug['x'], rug['y'] = world(fire, dx*(offset+.255), dy*(offset+.255))
                room_rugs.check_position(room, rug)
                rug['x'], rug['y'] = world(fire, dx*(offset+.245), dy*(offset+.245))
                with self.assertRaisesRegex(ValueError, '25 cm'):
                    room_rugs.check_position(room, rug)
                if dy == -1:
                    fire['hearth_base'] = 'Flush'
                    room_rugs.check_position(room, rug)
                    fire.pop('hearth_base')

    def test_editor_materials(self):
        for style, scan in (('Marble hearth','white_marble'), ('Slate hearth','rock_01'),
                            ('Oak & tile hearth','oak_veneer_01'), ('Prairie walnut','walnut_veneer')):
            with self.subTest(style=style):
                obj = room_data.model('fireplace', 0, 0, hearth_style=style)
                textures = room_prints.print_set(dict(objects=[obj])).mantel
                self.assertTrue(textures[mantels.MAPS.index(scan)])
                if 'veneer' in scan:
                    self.assertNotIn(scan, mantels.textures(dict(obj, finish='ash')))

    def test_modular_room_round_trip(self):
        room = room_data.default_room(False)
        fire = room_data.model('fireplace', 3, 4)
        choices = dict(hearth_style='Prairie walnut', hearth_shelf='Reclaimed oak',
                       hearth_lining='Pale firebrick', hearth_base='Tiled apron',
                       hearth_grate='Brass andirons')
        defaults = dict(models.decor_options(fire))
        for key in choices.keys()-{'hearth_style'}:
            self.assertEqual(defaults[key], 'As designed')
        choices.update(hearth_shelf_color='#9e764d', hearth_base_color='#46494a')
        fire.update(choices)
        room['objects'] = [fire]
        loaded = room_data.editable(json.loads(json.dumps(room)))['objects'][0]
        self.assertLessEqual(choices.items(), dict(models.decor_options(loaded)).items())
        for key in choices:
            with self.subTest(key=key), self.assertRaises(ValueError):
                room_data.validate(dict(room, objects=[dict(fire, **{key:'Missing option'})]))

        # A custom wood finish replaces only the walnut surround.
        woods = {'oak_veneer_01', 'walnut_veneer'}
        self.assertEqual(mantels.textures(loaded) & woods, woods)
        self.assertEqual(mantels.textures(dict(loaded, finish='ash')) & woods, {'oak_veneer_01'})

    def test_interchangeable_live_grates(self):
        obj = room_data.model('fireplace', 3, 4, hearth_style='Prairie walnut',
                              hearth_shelf='Veined marble', hearth_lining='Blackened steel')
        hardware = set()
        for choice in ('Brass andirons', 'Forged iron', 'Low basket'):
            obj['hearth_grate'] = choice
            clean = models.parts('fireplace', detail=True,
                                 decor=models.decor_options(dict(obj, live_grate=True)))
            lit = models.parts('fireplace', detail=True, decor=models.decor_options(obj))
            self.assertFalse(any(p[4] in ('flame','charcoal') for p in clean))
            self.assertLess(set(clean), set(lit))
            hardware.add(tuple(p for p in clean if p[4]=='metal' and abs(p[1][0])<.48
                               and p[1][1]<.2 and p[1][2]<.5))
        self.assertNotIn((), hardware)
        self.assertEqual(len(hardware), 3)

    def test_texture_cache(self):
        room = room_data.default_room(False)
        room['objects'] = [room_data.model('fireplace', 3, 4, hearth_style='Prairie walnut')]

        def keys():
            return tuple(room_render.fingerprint(room, 320, 180, n) for n in (0, 4))

        # Change file sizes in an isolated map directory, even on coarse clocks.
        with TemporaryDirectory() as tmp, patch.object(mantels, 'MAP_DIR', Path(tmp)):
            for name in (*mantels.MAPS, 'rock_01_disp'):
                (Path(tmp)/(name+'.jpg')).touch()
            original = keys()
            (Path(tmp)/'rock_01_disp.jpg').write_bytes(b'height')
            bumped = keys()
            self.assertEqual(original[0], bumped[0])
            self.assertNotEqual(original[1], bumped[1])
            (Path(tmp)/'walnut_veneer.jpg').write_bytes(b'grain')
            self.assertTrue(all(a != b for a, b in zip(bumped, keys())))
