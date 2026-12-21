"""The placement view shares surface dimensions and openings with Cycles."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import numpy as np

import room_data as data
import room_view as view


class ArchitectureTests(unittest.TestCase):
    def test_cached_shell_and_apertures(self):
        room=data.default_room(False)
        door=data.model('door',3,0,w=1,wall=0)
        room['objects']=[door]
        first=list(view.walls(room,None,'camera'))
        room['objects'].append(data.model('table',2,2))
        room['cameras'][0]['tx']+=.5
        self.assertTrue(all(a is b for a,b in zip(first,view.walls(room,None,'camera'))))
        self.assertIs(first[0],next(view.walls(room,None,'plan')))
        self.assertTrue((first[0][:,12]==-2).all())
        self.assertTrue((first[0][:,2:9:3]==0).all())
        # A door cuts the skirting and leaves the cornice uninterrupted.
        front=first[2]
        trim=front[front[:,14]==49,:9].reshape(-1,3,3)
        spans_door=(trim[:,:,0].min(axis=1)<3)&(trim[:,:,0].max(axis=1)>3)
        self.assertTrue(spans_door.any())
        self.assertGreater(trim[spans_door,:,2].min(),3)
        door['x']=5
        second=list(view.walls(room,None,'camera'))
        self.assertFalse(np.array_equal(first[2],second[2]))

    def test_continuous_mitres_on_curved_walls(self):
        room=data.default_room(False)
        room['curves']={'2':1.3}
        sections=list(view.walls(room,None,'camera'))[2:]
        self.assertGreater(len(sections),4)
        def corners(section):
            trim=section[section[:,14]==49,:9].reshape(-1,3)
            return set(map(tuple,trim))
        for a,b in zip(sections,sections[1:]+sections[:1]):
            self.assertEqual(len(corners(a)&corners(b)),len(view._CROWN)+len(view._SKIRT))

    def test_floor_materials(self):
        room=data.default_room(False)
        finishes=set()
        for family in data.FLOORS:
            room['floor']=family
            floor=next(view.walls(room,None,'plan'))
            finishes.update(floor[:,14])
        self.assertEqual(len(finishes),len(data.FLOORS))

    def test_parquet_changes_direction_across_two_tiles(self):
        if not view._renderer().interactive:
            self.skipTest('The installed placement view predates parquet shading.')
        room=data.default_room(False)
        room['floor']='parquet'
        # At 500 pixels per metre this frames two complete 48 cm squares.
        camera=view.Projection(room,'plan',480,240)
        camera.scale=500
        camera.eye[:2]=(7*.48,4.5*.48)
        for motion in (False,True):
            image,_=view.draw(room,camera,'plan',motion=motion)
            pixels=np.frombuffer(image.constBits(),np.uint8).reshape(240,480,4)
            for index,tile in enumerate(np.hsplit(pixels[:,:,2].astype(float),2)):
                middle=tile[3:-3,3:-3]
                across=np.abs(np.diff(middle,axis=index)).mean()
                along=np.abs(np.diff(middle,axis=1-index)).mean()
                self.assertGreater(across,2*along+.5)

    def test_rug_weave_follows_rotation_and_scale(self):
        if not view._renderer().interactive:
            self.skipTest('The installed placement view predates woven rug patterns.')
        room=data.default_room(False)
        rug=data.model('rug',3.5,2.8,angle=90,w=4.275,d=1.96)
        room['objects']=[rug]
        camera=view.Projection(room,'plan',620,620,zoom=1.2)
        for motion in (False,True):
            image,ids=view.draw(room,camera,'plan',motion=motion)
            def value(u):
                x,y=camera.screen(3.5,2.8+1.5*u)
                i,j=int(x),int(y)
                self.assertEqual(ids[j,i],0)
                return image.pixelColor(i,j).red()
            # Dark central stitches in each of the three large diamonds.
            for centre in (-.728,0,.728):
                self.assertGreater(value(centre+.16)-value(centre),30)
