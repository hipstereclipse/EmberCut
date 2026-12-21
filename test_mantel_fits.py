"""Verify per-room replacement geometry, fire isolation and native projection."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QImage

import behavior
import engine
import firelight
from hearth_pick import hearth_target
from object_pick import geometry
import props
import scenery
import starters


class MantelTests(unittest.TestCase):
    def test_room_and_mantel_inspection_needs_no_external_process(self):
        import timeline
        clip = scenery.BY_KEY['palazzo'].clip()
        with patch('subprocess.run', side_effect=AssertionError('external decoder')):
            self.assertEqual(timeline.preview_data(clip).width(), 160)
            for path in (clip['path'], props.asset('delft')):
                size = QImage(str(path)).size()
                meta = engine.probe(path)
                self.assertTrue(meta['image'])
                self.assertEqual((meta['width'], meta['height']), (size.width(), size.height()))

    def test_registered_photos_have_real_transparency_and_an_opaque_firebox(self):
        keys = ('verdigris','rocaille','dragonoak','artdeco','delft','alhambra')
        self.assertEqual(firelight.SOURCES[9:15], keys)
        catalog = {row['id']:row for row in props.catalog()}
        for key in keys:
            with self.subTest(key=key):
                self.assertEqual(catalog[key]['group'], 'Fireplace')
                self.assertEqual(Path(catalog[key]['path']), behavior.surround(key))
                image = QImage(catalog[key]['path'])
                self.assertGreaterEqual(image.width(), 960)
                self.assertEqual(image.width(), image.height())
                self.assertLess(image.pixelColor(1,1).alpha(), 4)
                center = image.pixelColor(image.width()//2, image.height()//2)
                self.assertGreater(center.alpha(), 248)
                self.assertLess(center.lightness(), 45)

    def test_all_surrounds_follow_both_views_and_restore_room_insert(self):
        photos = [c for c in starters.originals(True) if c.spec and c.fireplace]
        self.assertEqual(sum(c.group=='Wide rooms' for c in photos), 12)
        for card in photos:
            for mirror in (False, True):
                p = scenery.fireplace_project(dict(card.spec.clip(),mirror=mirror), decor='spring')
                base, bed, fire, decor = p['clips']
                before = deepcopy(p)
                for choice in behavior.HEARTHS:
                    if choice == 'inset':
                        continue
                    with self.subTest(room=card.key, mirror=mirror, choice=choice):
                        scenery.fit_mantel(base, fire, choice, p['clips'])
                        fire['prop'] = choice
                        self.assertEqual(fire['wood'], before['clips'][2]['wood'])
                        self.assertEqual(fire['scene_id'], base['scene_id'])
                        self.assertAlmostEqual(engine.layer_skew(fire)*.44, fire['skew'])
                        self.assertEqual(bool(fire['skew']), bool(scenery.HEARTHS[card.key].skew))
                        if fire['skew']:
                            k = engine.layer_skew(fire)
                            self.assertAlmostEqual(k, -engine.layer_skew(dict(fire,skew=-fire['skew'])))
                            self.assertTrue(any('perspective=' in f for f in engine._perspective(fire,480,480)[0]))
                        self.assertTrue(scenery._matches_pose(decor, scenery.shelf_pose(base, choice)))
                        scenery.fit_mantel(base, fire, 'inset', p['clips'])
                        fire['prop'] = 'inset'
                        self.assertEqual(p, before)

    def test_clicked_parts_and_light_filter_on_oblique_view(self):
        p = scenery.fireplace_project(scenery.BY_KEY['keep'].clip())
        base, sound, fire = p['clips']
        scenery.fit_mantel(base, fire, 'artdeco')
        fire.update(prop='artdeco', path=str(props.asset('artdeco')))
        frame = QRectF(0, 0, *engine.dimensions(p))
        tx, bounds = geometry(fire, .5, frame, QSize(960, 960))
        for offset, key in ((-.27,'mantel'), (.03,'fire'), (.235,'logs')):
            pt = tx.map(QPointF(.05*bounds.width(), offset*bounds.height()))
            target = hearth_target(p, .5, pt.x()/frame.width(), pt.y()/frame.height(), 2)
            self.assertEqual(target, (2, key))
        scene = firelight._scene(fire, 0, None, 384, 0)
        options = next(row for row in scene.splitlines() if row.startswith('384 '))
        self.assertAlmostEqual(float(options.split()[1]), engine.layer_skew(fire), places=6)

    def test_preserve_hand_placement_and_other_room(self):
        room = scenery.fireplace_project(scenery.BY_KEY['tower'].clip(), decor='spring')
        base, sound, fire, garland = room['clips']
        other = scenery.fireplace_project(scenery.BY_KEY['tower'].clip(), decor='spring')
        before = deepcopy(other)
        garland['y'] += .04
        saved = deepcopy(garland)
        scenery.fit_mantel(base, fire, 'delft', room['clips'] + other['clips'])
        self.assertEqual(other, before)
        self.assertEqual(garland, saved)
        fire.update(prop='delft', x=.5)
        moved = deepcopy(fire)
        scenery.fit_mantel(base, fire, 'inset')
        self.assertEqual(fire, moved)

    def test_fast_frame_respects_wood_mirror_and_overlapping_pictures(self):
        from scene_viewer import SceneMonitor
        p = scenery.fireplace_project(scenery.BY_KEY['aerie'].clip())
        base, _, fire = p['clips']
        p['clips'] = [base]
        background = SceneMonitor.room_draft(p, 2)
        base['mirror'] = True
        self.assertEqual(SceneMonitor.room_draft(p, 2), background.mirrored(True, False))
        base['mirror'] = False
        scenery.fit_mantel(base, fire, 'artdeco')
        fire.update(prop='artdeco', path=str(props.asset('artdeco')))
        p['clips'].append(fire)
        image = SceneMonitor.room_draft(p, 2)
        self.assertFalse(image.isNull())
        self.assertNotEqual(image, background)
        fire['wood'] = 'empty'
        self.assertNotEqual(image, SceneMonitor.room_draft(p, 2))
        p['clips'].append(dict(base, track='V2'))
        self.assertIsNone(SceneMonitor.room_draft(p, 2))

    def test_old_or_late_drafts_cannot_replace_the_current_frame(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from player import Transport
        draw = Mock()
        player = SimpleNamespace(generation=4, busy=True, stream=None,
                                 screen=SimpleNamespace(draw=draw))
        Transport.show_draft(player, 3, 'stale')
        player.busy = False
        Transport.show_draft(player, 4, 'late')
        player.busy = True
        player.stream = object()
        Transport.show_draft(player, 4, 'playing')
        player.stream = None
        Transport.show_draft(player, 4, 'current')
        draw.assert_called_once_with('current')
