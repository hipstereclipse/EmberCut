"""Document, geometry and surface invariants for independent throw pillows."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from copy import deepcopy
import json
import unittest

import room_data as data
import room_models as models
import room_pillows as pillows
import room_surfaces as surfaces


class PillowTests(unittest.TestCase):
    def test_upgrade_once_and_keep_existing_supports(self):
        room = data.default_room(False)
        items = room['objects'] = [
            data.model('sofa', 2, 3, 25, pillows='Coordinated', throw_color='#ad1234'),
            data.model('chair', 5, 2), data.model('table', 3, 1),
            data.model('vase', 3, 1, support=[2, 0], z=.39),
            data.model('sofa', 3, 4, pillows='None')]
        data.editable(room)
        self.assertEqual(pillows.children(room, 0), [5, 6, 7])
        self.assertEqual(items[5]['color'], '#ad1234')
        self.assertEqual(pillows.children(room, 1), [8])
        self.assertFalse(pillows.children(room, 4))
        surfaces.remove(room, 5)
        items[5].update(tilt=-14, color='#978973')
        pillows.arrange(room, 1, 'Bare')
        self.assertEqual(items[3]['support'], [2, 0])
        self.assertEqual(data.editable(json.loads(json.dumps(room))), room)

    def test_maximum_size_legacy_room_stays_editable(self):
        room = data.default_room(False)
        items = room['objects'] = [data.model('vase', 1, 2) for _ in range(499)]
        items.append(data.model('sofa', 3, 4))
        data.editable(room)
        self.assertEqual(len(items), 503)
        items.append(data.model('vase', 1, 2))
        with self.assertRaisesRegex(ValueError, '500 objects'):
            data.validate(room)

    def check_fit(self, room, index):
        base = room['objects'][index]
        w, d, offset, height = pillows.seat(base)
        for i in pillows.children(room, index):
            item = room['objects'][i]
            x, y = surfaces.local(base, item['x'], item['y'])
            sx, sy = pillows.span(item, item['angle']-base['angle'])
            self.assertLessEqual(2*abs(x)+sx, w+1e-6)
            self.assertLessEqual(2*abs(y-offset)+sy, d+1e-6)
            self.assertAlmostEqual(item['z'], base['z']+height)

    def test_layouts_preserve_fixed_pads_and_follow_the_seat(self):
        for kind in pillows.SEATS:
            for layout in pillows.PRESETS:
                with self.subTest(kind=kind, layout=layout):
                    room = data.default_room(False)
                    base = data.model(kind, 2, 3, 167)
                    room['objects'].append(base)
                    fixed = models.parts(kind, decor=models.decor_options(base))
                    pillows.arrange(room, 0, layout)
                    self.assertEqual(models.parts(kind, decor=models.decor_options(base)), fixed)
                    self.assertEqual(bool(pillows.children(room, 0)), layout!='Bare')
                    self.check_fit(room, 0)
                    before = deepcopy(room)
                    base.update(angle=-82, x=5, y=4, w=base['w']*.65, h=.74, d=.63, z=.1)
                    surfaces.follow(room, before)
                    self.check_fit(room, 0)
                    self.assertEqual(data.editable(deepcopy(room)), room)

    def test_transfer_across_other_furniture(self):
        room = data.default_room(False)
        items = room['objects']
        items.append(data.model('sofa', 2, 4, 83))
        pillows.arrange(room, 0, 'Autumn weave')
        items.extend([data.model('table', 4, 2), data.model('vase', 4, 2, support=[4, 0], z=.39),
                      data.model('chair', 5, 3, -91, pillows='None')])
        chosen = items[1]
        pillows.transfer(room, 1, 6)
        self.assertIs(items[-1], chosen)
        self.assertEqual(chosen['support'], [5, 0])
        self.assertEqual(chosen['angle'], -84)
        self.check_fit(room, 5)
        self.assertEqual(items[4]['support'], [3, 0])
        pillows.transfer(room, 6, 0)
        self.assertEqual(chosen['angle'], 90)
        self.assertEqual(chosen['support'], [0, 0])
        surfaces.remove(room, 0)
        self.assertEqual([o['kind'] for o in items], ['table', 'vase', 'chair'])
        self.assertEqual(items[1]['support'], [0, 0])
        data.validate(room)

    def test_closed_covers_and_contact(self):
        for style, size in pillows.CUTS.items():
            for draft in (True, False):
                with self.subTest(style=style, draft=draft):
                    points, faces, slots = pillows.mesh(style, size, 64, -7, 'Tartan', draft)
                    self.assertEqual(min(p[2] for p in points), 0)
                    self.assertEqual(len(slots), len(faces))
                    self.assertEqual(set(slots), {0, 1, 2, 3})
                    edges = Counter((a,b) for face in faces for a,b in zip(face,face[1:]+face[:1]))
                    self.assertTrue(all(v==1 and edges[b,a]==1 for (a,b),v in edges.items()))

    def test_invalid_cover_and_pose(self):
        room = data.default_room(False)
        for key, value in [('pillow_style','Other'), ('pattern','Other'), ('trim','oops'),
                           ('tilt',-46), ('incline',91), ('incline',float('nan'))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                room['objects'] = [dict(pillows.pillow(), **{key:value})]
                data.editable(room)
