"""The same placement and motion should be reflected in preview and on the timeline."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication

import animal_routes
import flight
import nature
import scene_recipes
import scene_ui
import scenery
import util


def curve(a, b):
    return [dict(time=0., value=a, ease='Bézier', p1=.2, p2=.8), dict(time=6., value=b)]


def arrangement():
    project = scenery.fireplace_project(scenery.BY_KEY['chalet'].clip())
    clips = project['clips']
    base, fire_audio, fire = clips
    tag = base['scene_id']
    base.update(framing=dict(angle=2., zoom=1.2), keyframes=dict(focus_x=curve(.25, .5)),
                window_panes=[[.125, 0., .375, 1.]],
                foreground_masks=[dict(id='tree', name='Tree', ground=.8,
                    polygons=[[[.25, 0.], [.375, 0.], [.375, 1.], [.25, 1.]]],
                    holes=[[[.26, .25], [.34, .25], [.34, .5], [.26, .5]]])])
    key = 'wildlife-fox'
    fox = dict(track='T1', layer='prop', prop=key, path=str(nature.asset(key)), start=0.,
               duration=8., x=.125, y=.5, w=.1, rotation=4., outside=True, outside_scene=tag,
               keyframes=dict(rotation=curve(-6., 3.), opacity=curve(.5, 1.)),
               animal_path=dict(start=0., duration=8., smooth=True, finish='Return', pace=1.,
                                points=[[.125,.6,1.], [.25,.55,.75], [.5,.5,.5]]))
    flyby = flight.example()['clips'][2]
    flyby.update(scene_id=tag, outside_scene=tag, outside=True, keyframes=dict(x=curve(.5, .25)))
    fire_audio.update(fire_id='paired', spatial=dict(pan=-.2, distance=1., room='Cabin'))
    fire.update(fire_id='paired')
    wind = dict(fire_audio, track='A2', scene_id=tag, keyframes=dict(pan=curve(-.25,.5)))
    wind.pop('fire_id')
    other = dict(wind, track='A4', scene_id='elsewhere')
    clips.extend([fox, flyby, wind, other, dict(fox, outside_scene='elsewhere')])
    project['media'] = list(dict.fromkeys(c['path'] for c in clips))
    return util.validate_project(project)


class StarterMirror(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def dialog(self, project):
        clip = project['clips'][0]
        d = scene_ui.SceneDialog(None, scenery.spec_for(clip), clip=clip,
                                 layers=project['clips'], starter=project)
        self.addCleanup(d.deleteLater)
        self.addCleanup(d.reject)
        return d

    def test_estate_preview_then_commit(self):
        card = next(row for row in scene_recipes.catalog() if row.key=='mix_comobath')
        project = card.project()
        before = deepcopy(project)
        d = self.dialog(project)
        d.mirror.setChecked(True)
        self.assertEqual(project, before)
        clips = project['clips']
        self.assertAlmostEqual(d.preview.project['clips'][1]['x'], 1-clips[1]['x'])
        clips[0].update(d.clip)
        d.decorate(clips[0], clips)
        self.assertAlmostEqual(clips[1]['x'], 1-before['clips'][1]['x'])
        self.assertEqual(clips[1]['cues'], before['clips'][1]['cues'])
        for bed, original in zip(clips[-2:], before['clips'][-2:], strict=True):
            self.assertEqual(bed['spatial']['pan'], -original['spatial']['pan'])
        util.validate_project(project)

    def test_preview_and_cancel_leave_nested_fields_private(self):
        project = arrangement()
        before = deepcopy(project)
        d = self.dialog(project)
        initial = deepcopy(d.preview.project)
        d.mirror.setChecked(True)
        mirrored = deepcopy(d.preview.project)
        base, _, fox, flyby, other = mirrored['clips']
        self.assertEqual(base['keyframes']['focus_x'], curve(.75, .5))
        self.assertEqual(base['framing']['angle'], -2.)
        self.assertEqual(base['window_panes'], [[.5, 0., .375, 1.]])
        matte = nature.layer_mask(base, fox, 2., 400, 225)
        self.assertEqual(matte.pixelColor(120, 90).alpha(), 0)   # Left of the glass
        self.assertEqual(matte.pixelColor(280, 90).alpha(), 255) # Hole through tree
        self.assertEqual(matte.pixelColor(280, 150).alpha(), 0)  # Solid tree
        self.assertEqual(fox['keyframes']['rotation'], curve(6., -3.))
        self.assertEqual(fox['keyframes']['opacity'], curve(.5, 1.))
        self.assertEqual(fox['rotation'], -4.)
        self.assertEqual(fox['animal_path']['points'][0], [.875,.6,1.])
        self.assertEqual(other['animal_path'], before['clips'][3]['animal_path'])
        for t in (0., 2., 6.):
            pos = animal_routes.pose(fox, t, 16/9)
            old = animal_routes.pose(other, t, 16/9)
            self.assertAlmostEqual(pos[0] + old[0], 1.)
            self.assertEqual(pos[1:], old[1:])
            self.assertEqual(animal_routes.image(fox, t, 128),
                             animal_routes.image(other, t, 128).mirrored(True, False))
        self.assertEqual(flyby['flight']['direction'], 'left')
        self.assertEqual(flyby['keyframes']['x'], curve(.5, .75))
        d.update_preview()
        self.assertEqual(d.preview.project, mirrored)
        d.mirror.setChecked(False)
        self.assertEqual(d.preview.project, initial)
        d.mirror.setChecked(True)
        d.reject()
        self.assertEqual(project, before)

    def test_commit_twice_and_reopen_from_layers(self):
        project = arrangement()
        before = deepcopy(project)
        clips = project['clips']
        base, sound, fire, fox, flyby, wind, other, unrelated = clips
        d = self.dialog(project)
        d.mirror.setChecked(True)
        base.update(d.clip)
        # The Layers editor passes the separate T1 list on acceptance.
        layers = [c for c in clips if c['track']=='T1']
        d.decorate(base, layers)
        self.assertEqual(sound['spatial'], dict(pan=.2, distance=1., room='Cabin'))
        self.assertEqual(wind['keyframes']['pan'], curve(.25, -.5))
        self.assertEqual([other, unrelated], before['clips'][-2:])
        self.assertEqual(fox['animal_path'], d.preview.project['clips'][2]['animal_path'])
        self.assertEqual(base['foreground_masks'], d.preview.project['clips'][0]['foreground_masks'])
        self.assertTrue(scenery._matches_pose(fire, scenery.placement(base)))
        mirrored = deepcopy(project)
        d.decorate(base, layers)
        self.assertEqual(project, mirrored)
        util.validate_project(project)
        editor = self.dialog(project)
        editor.mirror.setChecked(False)
        base.update(editor.clip)
        editor.decorate(base, clips)
        self.assertEqual(sound, before['clips'][1])
        self.assertEqual(wind, before['clips'][5])
        self.assertEqual(fox, before['clips'][3])
        self.assertEqual(flyby['flight'], before['clips'][4]['flight'])
        self.assertEqual(flyby['keyframes'], before['clips'][4]['keyframes'])
        self.assertEqual(base['window_panes'], before['clips'][0]['window_panes'])
        util.validate_project(project)

    def test_preserve_random_flights_and_flip_stationary_animals(self):
        project = arrangement()
        base, _, _, fox, flyby = project['clips'][:5]
        del fox['animal_path']
        flyby['flight']['direction'] = 'either'
        d = self.dialog(project)
        d.mirror.setChecked(True)
        base.update(d.clip)
        d.decorate(base, project['clips'])
        self.assertTrue(fox['flip_subject'])
        self.assertEqual(flyby['flight']['direction'], 'either')
