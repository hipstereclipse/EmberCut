"""Prepared rug cuts stay editable, watertight and aligned with the floor."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from copy import deepcopy
import json
import unittest

import room_data as data
import room_models
import room_rug_styles as styles
import room_rugs as rugs


class RugStyleTests(unittest.TestCase):
    def test_place_and_reopen(self):
        room = data.default_room(False)
        for label,style in styles.DESIGNS.items():
            with self.subTest(style=label):
                obj = styles.make(label,3.5,2.8)
                room['objects'] = [obj]
                rugs.check_position(room,obj)
                self.assertEqual(tuple(obj[k] for k in 'wdh'),(style.w,style.d,style.h))
                self.assertEqual(data.editable(json.loads(json.dumps(room))),room)
                if style.outline:
                    obj['rug_outline'][0][0] = .123
                    self.assertNotEqual(obj,styles.make(label,3.5,2.8))

    def test_restyle_keeps_placement_and_updates_pile_contact(self):
        room = data.default_room(False)
        obj = styles.make('Garnet round',3,2)
        obj.update(w=2.86,d=2.02,angle=38,name='By the fire')
        table = data.model('table',3,2,z=obj['h'])
        vase = data.model('vase',3,2,z=table['h']+obj['h'],support=[1,0])
        room['objects'] = [obj,table,vase]
        for label in ('Garnet runner','Cloud bouclé','Fawn hide'):
            before = deepcopy(room)
            styles.dress(obj,label)
            rugs.settle(room,before)
            self.assertEqual('rug_outline' in obj,bool(styles.DESIGNS[label].outline))
            for k in ('name','x','y','z','angle','w','d'):
                self.assertEqual(obj[k],before['objects'][0][k])
            self.assertAlmostEqual(table['z'],obj['h'])
            self.assertAlmostEqual(vase['z'],obj['h']+table['h'])

    def assertClosed(self,faces):
        edges = Counter((a,b) for face in faces for a,b in zip(face,face[1:]+face[:1]))
        self.assertTrue(all(count==1 and edges[b,a]==1 for (a,b),count in edges.items()))

    def test_binding_preserves_directed_edges_for_draft_material(self):
        size = room_models.MODELS['rug'][2:5]
        for label,style in styles.DESIGNS.items():
            if not style.outline:
                continue
            with self.subTest(style=label):
                verts,faces = rugs.mesh(style.outline,size,soft=True)
                self.assertClosed(faces)
                self.assertGreater(len({z for x,y,z in verts}),3)
                n = len(style.outline)
                marked = [(a,b) for a,b,_ in faces[-2*n::2]]
                self.assertEqual(marked,[(i,(i+1)%n) for i in range(n)])
                for i,(x,y) in enumerate(style.outline):
                    self.assertEqual(verts[i],(x*size[0],y*size[1],-size[2]/2))

    def test_runner_has_two_tasselled_ends(self):
        obj = styles.make('Garnet runner')
        parts = room_models.parts('rug',detail=True,decor=room_models.decor_options(obj))
        cloth,left,right = parts
        self.assertEqual(cloth[0],'rug_pile')
        self.assertEqual(left[1][0],-right[1][0])
        for fringe in (left,right):
            self.assertEqual(fringe[0],'rug_fringe')
            self.assertEqual(fringe[3],obj['rug_trim'])
            for draft in (True,False):
                _,faces = rugs.woven_mesh(fringe[0],fringe[2],draft)
                self.assertClosed(faces)


if __name__=='__main__':
    unittest.main()
