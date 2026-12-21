"""Calibrated indoor surfaces, tagged clips, mirrors and FFmpeg round trips."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
from pathlib import Path
from copy import deepcopy
import subprocess
import tempfile
import unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
from PySide6.QtGui import QImage,QImageReader
import behavior
import engine
import rug
import scene_recipes
import scenery
from test_mantel_rooms import room


def render(p, preview):
    with tempfile.TemporaryDirectory() as d:
        cmd = engine.command(p,d,start=1,preview=preview,duration=1/p['fps'],audio=False)
        output = subprocess.run(cmd+['-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],
                                cwd=d,capture_output=True,timeout=30,check=True)
        return np.frombuffer(output.stdout,np.uint8).reshape(p['height'],p['width'],3).astype(int)


class Floors(unittest.TestCase):
    def test_catalog_and_grab_area(self):
        # The bakery and crofter cameras only see a raised hearth and a table.
        keys = {s.key for s in scenery.SCENES if s.windows} - {'bakery','crofter'} | {'room','cabin'}
        self.assertEqual(keys,set(rug.FLOORS))
        self.assertEqual(keys,set(rug.MASKS))
        self.assertFalse(rug.available(dict(scene='tarn')))
        for k in keys:
            with self.subTest(k=k):
                clip = dict(scene=k)
                self.assertEqual(rug.state(clip)['enabled'],k in rug.CLEAN)
                clip['rug'] = rug.reset(clip)
                for path in rug.sources(clip):
                    self.assertTrue(QImageReader(str(path)).canRead(),path)
                self.assertTrue(any(rug.hit(clip,x/640,y/360)
                                    for y in range(355,224,-6) for x in range(5,640,9)))
                for p in rug.corners(clip):
                    pt = rug._screen(clip,rug._floor(clip,p))
                    self.assertTrue(np.allclose(pt,p))
                self.assertTrue(np.allclose(rug.corners(dict(clip,mirror=True)),
                                            [(1-u,v) for u,v in rug.corners(clip)]))

    def test_inverse_drag_resize_and_rotation(self):
        for key in ('jardin','observatory','atrium','hacienda'):
            clip=dict(scene=key)
            initial=deepcopy(clip)
            x,y=rug.center(clip)
            moved=rug.drag(clip,'move',(x,y),(x+.01,y+.003))
            self.assertTrue(np.allclose(rug.center(dict(clip,rug=moved)),(x+.01,y+.003)))
            reflected=rug.drag(dict(clip,mirror=True),'move',(1-x,y),(1-x-.01,y+.003))
            self.assertAlmostEqual(moved['x'],reflected['x'])
            old=rug.corners(clip)
            resized=rug.drag(clip,0,old[0],(old[0][0]+.02,old[0][1]+.004))
            self.assertTrue(np.allclose(rug.corners(dict(clip,rug=resized))[2],old[2]))
            rotated=rug.drag(clip,'rotate',old[0],old[1])
            self.assertGreater(abs(rotated['angle']),5)
            self.assertEqual(clip,initial)

    def test_estate_floors_start_bare_and_keep_fixtures_in_front(self):
        # A wide custom cutoff can enlarge the floor but must never remove
        # a foreground island, stool leg, tub, step or floor-mounted tap.
        for key,fixture in {
                'comokitchen': (445,280), 'comobath': (445,300),
                'alpinekitchen': (488,330), 'alpinebath': (310,312),
                'surkitchen': (300,322), 'surbath': (124,315),
                'kyotokitchen': (430,270), 'kyotobath': (455,315),
                'pariskitchen': (184,315), 'parisbath': (389,333)}.items():
            with self.subTest(room=key):
                clip = scenery.BY_KEY[key].clip()
                self.assertFalse(rug.state(clip)['enabled'])
                self.assertEqual(rug.sources(clip), ())
                clip['rug'] = rug.select_design(clip, 'sisal')
                layer = rug.classic_overlay(clip,640,360)
                self.assertGreater(np.count_nonzero(rug._pixels(layer)[:,:,3]>128), 1000)
                x,y = fixture
                settings = clip['rug']
                settings['cutoff'] = [[0,204],[640,204],[640,360],[0,360]]
                # Translate the centre directly onto the protected pixel.
                cx,cz = rug._origin(key)
                px,pz = rug._floor(clip,(x/640,y/360))
                settings.update(x=px-cx, y=pz-cz)
                self.assertFalse(rug.hit(clip,x/640,y/360))
                layer = rug.classic_overlay(clip,640,360)
                self.assertEqual(rug._pixels(layer)[y,x,3],0)

    def test_replaced_carpets_cannot_paint_over_furniture(self):
        for k,points in [('jardin',[(381,316),(310,347),(469,346),(132,318),(540,303)]),
                         ('observatory',[(159,324),(505,305),(580,318)]),
                         ('keep',[(385,299),(449,324)]),('ryokan',[(396,315),(505,277)])]:
            with self.subTest(room=k):
                raw=QImage(str(scenery.BY_KEY[k].path)).scaled(640,360)
                bare=QImage(raw)
                clip=dict(scene=k)
                rug.paint(bare,dict(clip,rug=dict(enabled=False)))
                huge=dict(clip,rug=dict(rug.reset(clip),width=2,depth=2,angle=-15))
                rug.paint(raw,huge)
                self.assertNotEqual(raw,bare)
                for x,y in points:
                    self.assertFalse(rug.hit(huge,x/640,y/360))
                    self.assertEqual(raw.pixel(x,y),bare.pixel(x,y))

    def test_state_is_portable_and_bounded(self):
        clip=dict(scene='jardin',rug=dict(width=float('inf'),depth=70,color='#??????',
                                        material=[],design='../../unexpected',angle='not a number'))
        data=rug.state(clip)
        self.assertEqual((data['width'],data['depth'],data['color'],data['angle']),(1,2,'',0))
        self.assertIn(data['design'],rug.DESIGNS)
        self.assertIn(data['material'],rug.MATERIALS)
        self.assertTrue(all(path.is_relative_to(scenery.ART) for path in rug.sources(clip)))

    def test_switch_all_replacements_without_reset(self):
        for k in scenery.HEARTHS:
            p=room(k,'inset',mirror=True)
            base,_,fire=p['clips']
            if not rug.available(base):
                continue
            settings=dict(rug.reset(base),design='sisal',material='linen',color='#103f86',
                          x=12,y=-3,width=.82,depth=.92,angle=7)
            base['rug']=settings.copy()
            for design in [*scenery.FITS[k],'inset']:
                scenery.fit_mantel(base,fire,design,p['clips'])
                fire['prop']=design
                self.assertEqual(base['rug'],settings)
                self.assertTrue(scenery._matches_pose(fire,scenery.placement(base,design)))

    def test_mirroring_does_not_depend_on_visible_floor(self):
        for k in ('crofter','bakery'):
            frames=[]
            for reverse in (False,True):
                p=room(k,'gothic',mirror=reverse,wood='empty')
                p.update(width=640,height=360)
                p['clips'][0]['animation'].update(weather=0,intensity=0)
                frame=render(p,False)
                frames.append(frame[:,::-1] if reverse else frame)
            self.assertLess(np.abs(frames[0]-frames[1]).mean(),1.6)

    def test_export_changes_only_floor_and_preserves_input(self):
        for k in ('jardin','observatory','room','cabin'):
            if k in scenery.HEARTHS:
                p=room(k,'walnut',wood='empty')
                p['clips'][0]['animation'].update(weather=0,intensity=0)
            else:
                p=dict(fps=24,clips=[dict(track='V1',start=0,duration=3,room=k,
                                          path=str(behavior.ART/(k+'.mp4')))])
            p.update(width=640,height=360)
            base=p['clips'][0]
            base['rug']=dict(rug.reset(base),design='lattice',angle=4)
            before=deepcopy(p)
            edit=render(p,False)
            preview=render(p,True)
            self.assertEqual(p,before)
            self.assertLess(np.abs(preview-edit).mean(),6)
            base['rug']['enabled']=False
            removed=render(p,False)
            self.assertLess(np.abs(edit[:200]-removed[:200]).mean(),.2)
            self.assertGreater(np.abs(edit[310:]-removed[310:]).mean(),1)

    def test_legacy_placements_still_match_room_lines(self):
        # Measured endpoints on the actual slab and on the second wall.
        # Both rug edges of each family must meet its vanishing point.
        for key,edges in {
                'observatory': [(170,262,317,262), (357,277,611,352)],
                'jardin': [(323,288,637,326), (0,360,244,305)],
                'keep': [(268,248,506,248), (47,343,222,300)],
                'studio': [(225,245,424,245), (127,285,200,254)],
                'ryokan': [(244,243,610,264), (13,333,249,271)],
                'study': [(367,291,619,303), (18,314,155,280)],
                'bedchamber': [(146,252,355,252), (371,274,595,347)]}.items():
            for mirrored in (True,False):
                with self.subTest(room=key,mirror=mirrored):
                    clip = dict(scene=key, mirror=mirrored, rug=dict(
                        enabled=True, design='atlas', x=0, y=0, width=1, depth=1, angle=0))
                    self.assertFalse(rug.state(clip)['scene_fit'])
                    horizon = rug.FLOORS[key][0]
                    points = [(640*(1-u if mirrored else u),360*v) for u,v in rug.corners(clip)]
                    for i, (x1,y1,x2,y2) in enumerate(edges):
                        tilt = (y2-y1)/(x2-x1)
                        for j in (i,i+2):
                            x,y = points[j]
                            u,v = points[(j+1)%4]
                            expected = 0 if not tilt else (y-horizon)/(x-x1+(y1-horizon)/tilt)
                            distance = abs(v-y-expected*(u-x)) / np.hypot(1,expected)
                            self.assertLess(distance,.08)

    def test_every_photographed_rug_is_selectable_and_untouched_at_home(self):
        self.assertEqual(set(rug.CLEAN), set(rug.QUADS))
        self.assertEqual({rug.original(k) for k in rug.CLEAN},
                         {d for d in rug.DESIGNS if d.startswith('scene_')})
        for design in rug.DESIGNS:
            self.assertTrue(QImageReader(str(rug.texture_path(design))).canRead(), design)
            self.assertFalse(rug.swatch(design).isNull(), design)
        for key, quad in rug.QUADS.items():
            with self.subTest(key=key):
                clip = dict(scene=key)
                initial = rug.state(clip)
                self.assertEqual(initial['design'], 'scene_'+key)
                np.testing.assert_allclose(np.asarray(rug.corners(clip))*[640,360], quad, atol=1e-6)
                changed = dict(clip,rug=dict(rug.reset(clip),design='lattice', material='silk',
                                             color='#112233',x=11,y=-6,width=.6,depth=1.3,angle=23))
                back = dict(clip,rug=rug.select_design(changed, initial['design']))
                self.assertEqual(rug.state(back), initial)
                self.assertEqual(rug.sources(back), ())
                original = QImage(640,360,QImage.Format_RGB32)
                original.fill(0xff124389)
                result = QImage(original)
                rug.paint(result,back)
                self.assertEqual(result, original)

    def test_switching_design_matches_destination_including_mirrors(self):
        for k in rug.FLOORS:
            for mirror in (False, True):
                room = dict(scene=k, mirror=mirror)
                initial = rug.corners(room)
                edited = dict(room,rug=dict(rug.reset(room),design='atlas',x=20,y=11,width=.6,
                                            depth=1.34,angle=6,color='#104020',material='jute'))
                for design in rug.DESIGNS:
                    src = edited if design!='atlas' else dict(edited,rug=dict(edited['rug'],design='sisal'))
                    value = rug.select_design(src,design)
                    self.assertTrue(value['enabled'])
                    self.assertEqual(value['design'],design)
                    self.assertEqual(rug.corners(dict(room,rug=value)), initial)
                    if design!=rug.original(k):
                        self.assertEqual((value['material'], value['color']), ('jute','#104020'))

    def test_first_snow_in_kyoto_matches_starter_and_covers_the_same_floor(self):
        starter = next(c for c in scene_recipes.catalog() if c.key=='mix_ryokan')
        p = starter.project()
        p.update(width=576,height=324,fps=24)
        base = p['clips'][0]
        self.assertEqual(rug.state(base)['design'],'scene_ryokan')
        # Compare the rug region below the window and away from the animated fire.
        poster = QImage(str(starter.poster)).convertToFormat(QImage.Format_RGBA8888)
        reference = np.frombuffer(poster.constBits(),np.uint8).reshape(324,576,4)[292:,125:,:3]
        for preview in (True,False):
            frame = render(p,preview)
            self.assertLess(np.abs(frame[292:,125:] - reference).mean(),7)
        base['rug'] = rug.select_design(base,'tartan')
        for x,y in ((105,345),(175,325),(455,352),(608,335)):
            self.assertTrue(rug.hit(base,x/640,y/360),(x,y))
        for x,y in ((110,321),(300,308),(391,321),(534,262)):
            self.assertFalse(rug.hit(base,x/640,y/360),(x,y))

    def test_all_designs_preserve_user_stretch_and_reset(self):
        for k in rug.FLOORS:
            clip = dict(scene=k)
            clip['rug'] = dict(rug.reset(clip),width=.84,depth=1.25,angle=9,x=-14,y=3)
            initial = rug.corners(clip)
            for design in rug.DESIGNS:
                clip['rug']['design'] = design
                self.assertEqual(initial,rug.corners(clip))
                self.assertEqual(rug.reset(clip)['design'],design)
                self.assertEqual(rug.corners(dict(clip,rug=rug.reset(clip))),
                                 rug.corners(dict(scene=k)))

    def test_runner_weave_is_continuous_at_the_binding(self):
        t = np.linspace(0,1,16001)
        for ratio in (1,1.15,1.38,1.96,2.3,3.2,4.7,8.35):
            coords = rug._repeat(t,ratio)
            self.assertAlmostEqual(coords[0],0)
            self.assertAlmostEqual(coords[-1],1)
            self.assertLess(np.abs(np.diff(coords)).max(),.001)

    def test_fitted_pattern_preserves_real_tassels_and_shadow(self):
        # A new field must keep the original gaps between the tied cords,
        # through to the cast shadow. The binding itself takes the new dye.
        for k, x, y, inner in [('riad',296,318,(319,283)),
                               ('ryokan',155,323,(195,340))]:
            base = dict(scene=k)
            for design in ('weave_border','lattice','scene_studio'):
                with self.subTest(room=k,design=design):
                    clip = dict(base,rug=rug.select_design(base,design))
                    layer = rug.classic_overlay(clip,1280,720)
                    alpha = rug._pixels(layer)[:,:,3]
                    self.assertEqual(alpha[2*y,2*x],0)
                    self.assertEqual(alpha[inner[1]*2,inner[0]*2],255)
                    ref = QImage(str(scenery.BY_KEY[k].path)).scaled(1280,720)
                    edited = QImage(ref)
                    rug.paint(edited,clip)
                    self.assertEqual(edited.pixel(2*x,2*y),ref.pixel(2*x,2*y))
                    self.assertNotEqual(edited.pixel(inner[0]*2,inner[1]*2),ref.pixel(inner[0]*2,inner[1]*2))

    def test_bound_yarn_and_fringe_follow_placed_rug(self):
        # A continuous raised lip along a bound rug and separate woven plies
        # on the ends of the knotted rug. The weave is fixed to the object.
        import rug_textile as cloth
        x = np.linspace(-60,60,2400,dtype=np.float32)
        unit = np.full_like(x,.16)
        zero = np.zeros_like(x)
        def line(d,trim):
            ink = np.full((len(x),3),115.,np.float32)
            alpha,shade = cloth.finish('sisal','original',ink,ink[0].copy(),
                x,zero+50-d,160,100,trim,unit,unit,zero,unit,False,'riad',None)
            return ink,alpha,shade
        bound,alpha,_ = line(1.8,cloth.BOUND)
        self.assertGreater(bound.std(),8)
        self.assertGreater(alpha.min(),.99)
        ink,fringe,shadow = line(-4,(0,0,0,8))
        self.assertGreater(fringe.std(),.13)
        self.assertGreater(shadow.mean(),.15)
        np.testing.assert_array_equal(fringe,line(-4,(0,0,0,8))[1])
        self.assertTrue(np.all(line(-13,(0,0,0,8))[1]==0))

    def test_replacement_detail_is_deterministic_and_mirrors(self):
        for k,design in [('ryokan','weave_berber'),('musicroom','tabriz'),('longhall','scene_ryokan')]:
            with self.subTest(room=k):
                base = dict(scene=k)
                clip = dict(base,rug=rug.select_design(base,design))
                def frame(mirror):
                    result = QImage(832,468,QImage.Format_RGBA8888)
                    result.fill(0xff313131)
                    rug.paint(result,dict(clip,mirror=mirror))
                    return rug._pixels(result).copy()
                front = frame(False)
                rug._render.cache_clear()
                rug.rug_textile._thread.cache_clear()
                np.testing.assert_array_equal(front,frame(False))
                np.testing.assert_array_equal(front,frame(True)[:,::-1])
