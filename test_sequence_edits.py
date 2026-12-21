"""Timeline multi-edits must conserve ownership, source clocks and history."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
import unittest
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

import sequence_edits as edits
from timeline import Timeline
import util


def clip(track, start=0, duration=10, **kwargs):
    return dict(track=track, name=track, start=start, duration=duration, path='/clip', **kwargs)


def scene():
    return dict(util.baseproject(), markers=[1., 5., 15.], clips=[
        clip('V1', scene_id='room', transition=dict(kind='cut')),
        clip('T1', layer='prop', outside=True, outside_scene='room', speed=1.5, offset=3, phase=2),
        clip('T1', layer='image', scene_id='room', fire_id='wood'),
        clip('A1', fire_id='wood', bed=True),
        clip('V1', 10),
        clip('A2', 10),
    ])


class EditOperations(unittest.TestCase):
    def test_linkage_and_independent_copy(self):
        p = scene()
        original = deepcopy(p)
        clips = p['clips']
        self.assertEqual(edits.related(clips, 0), {0, 1})
        self.assertEqual(edits.related(clips, 1), {1})
        self.assertEqual(edits.related(clips, 1, True), {0, 1, 2, 3})
        group = edits.group(p, set(range(4)))
        self.assertEqual(edits.related(group['clips'], 2), set(range(4)))
        self.assertEqual(edits.group(group, {1}, remove=True), p)
        new, index, chosen = edits.duplicate(group, set(range(4)), 0)
        self.assertEqual((index, chosen), (4, set(range(4, 8))))
        room, outside, fire, bed = new['clips'][4:8]
        self.assertEqual(room['start'], 10)
        self.assertNotIn('transition', room)
        self.assertNotEqual(room['scene_id'], 'room')
        self.assertEqual(room['scene_id'], outside['outside_scene'])
        self.assertEqual(room['scene_id'], fire['scene_id'])
        self.assertNotEqual(bed['fire_id'], 'wood')
        self.assertEqual(bed['fire_id'], fire['fire_id'])
        self.assertEqual(edits.related(new['clips'], 4), chosen)
        self.assertEqual(p, original)

    def test_clipboard_rebinds_room_and_single_outside_object(self):
        p = scene()
        p['media'] = ['/clip', '/unrelated']
        clipboard = edits.copy_clips(p, {0, 1}, 1)
        empty = util.baseproject()
        pasted, index, selected = edits.paste(empty, clipboard, 2.25)
        self.assertEqual((index, selected), (1, {0, 1}))
        room, ufo = pasted['clips']
        self.assertEqual(pasted['media'], ['/clip'])
        self.assertEqual(room['start'], 2.25)
        self.assertEqual(room['scene_id'], ufo['outside_scene'])
        self.assertNotEqual(room['scene_id'], 'room')
        another = edits.paste(pasted, clipboard, 12.25)[0]
        self.assertNotEqual(another['clips'][2]['scene_id'], room['scene_id'])
        solo = edits.copy_clips(p, {1}, 1)
        target = edits.paste(p, solo, 10)[0]
        self.assertEqual(target['clips'][-1]['outside_scene'], target['clips'][4]['scene_id'])
        self.assertNotIn('scene_id', p['clips'][4])
        with self.assertRaisesRegex(ValueError, 'picture'):
            edits.paste(empty, solo, 1)
        with self.assertRaisesRegex(ValueError, 'cut'):
            edits.paste(p, clipboard, 4, True)

    def test_cut_partitions_groups_and_source_clocks(self):
        original = edits.group(scene(), {0, 1, 2, 3})
        new, anchor, selected = edits.split(original, {0, 1, 2, 3}, 0, 4)
        self.assertEqual(anchor, 1)
        self.assertEqual(selected, {1, 3, 5, 7})
        a, b, x, y = new['clips'][:4]
        self.assertEqual((a['duration'], b['duration']), (4, 6))
        self.assertNotIn('transition', a)
        self.assertEqual(b['transition'], original['clips'][0]['transition'])
        self.assertEqual((x['phase_length'], y['phase_length']), (12, 12))
        self.assertEqual((y['phase'], y['offset']), (6, 9))
        self.assertEqual((b['scene_id'], b['edit_group']), (y['outside_scene'], y['edit_group']))
        self.assertEqual(edits.related(new['clips'], 1), selected)
        self.assertEqual(len(original['clips']), 6)

    def test_ripple_delete_union_protection_and_global_keys(self):
        p = scene()
        p['wind'] = dict(keys=[[1, -1], [14, .4]])
        with self.assertRaisesRegex(ValueError, 'crosses'):
            edits.delete(p, {0}, True)
        new = edits.delete(p, {0, 1, 2, 3}, True)
        self.assertEqual([c['start'] for c in new['clips']], [0, 0])
        self.assertEqual(new['markers'], [0, 5])
        self.assertEqual(new['wind']['keys'], [[0, -1], [4, .4]])
        self.assertEqual(p['markers'], [1., 5., 15.])
        p = dict(p, clips=[clip('V1', i*10) for i in range(5)])
        self.assertEqual([c['start'] for c in edits.delete(p, {1, 3}, True)['clips']], [0, 10, 20])
        p['clips'].extend([clip('A1', 0, 40), clip('A1', 40)])
        with self.assertRaisesRegex(ValueError, 'overlap'):
            edits.delete(p, {1}, True)

    def test_ripple_trim_retimes_offsets_and_cues(self):
        p = scene()
        selected = set(range(4))
        new = edits.trim(p, selected, 0, 'left', 2, True)
        outside = new['clips'][1]
        self.assertEqual((outside['start'], outside['duration'], outside['offset'], outside['phase']),
                         (0, 8, 6, 4))
        self.assertEqual((new['clips'][4]['start'], new['markers']), (8, [0, 3, 13]))
        long = edits.trim(p, selected, 0, 'right', 13, True)
        self.assertEqual([c['duration'] for c in long['clips']], [13]*4+[10]*2)
        self.assertEqual(long['clips'][4]['start'], 13)
        self.assertEqual(long['markers'], [1, 5, 18])
        regular = edits.trim(p, selected, 0, 'left', 2)
        self.assertEqual(regular['clips'][1]['start'], 2)
        self.assertEqual(regular['clips'][4]['start'], 10)
        self.assertEqual(p, scene())

    def test_late_entrance_follows_the_visible_part_of_a_trim(self):
        p = scene()
        c = p['clips'][1]
        c.update(start=2., duration=7.)
        trimmed = edits.trim(p, {0, 1, 2, 3}, 0, 'left', 3., True)
        layer = trimmed['clips'][1]
        self.assertEqual((layer['start'], layer['duration'], layer['offset'], layer['phase']), (0, 6, 4.5, 3))
        short = edits.trim(p, {0, 1, 2, 3}, 0, 'right', 7., True)
        self.assertEqual(short['clips'][1]['duration'], 5.)
        with self.assertRaisesRegex(ValueError, 'frame'):
            edits.trim(p, {0, 1, 2, 3}, 0, 'right', 1., True)

    def test_independent_cotimed_shots_are_never_linked_by_accident(self):
        p = scene()
        p['clips'].append(clip('V2', scene_id='other'))
        self.assertNotIn(6, edits.related(p['clips'], 0, True))

    def test_magnetic_reorder_and_duplication(self):
        p = scene()
        new = edits.magnetic_move(p, set(range(4)), 0, 10)
        self.assertEqual([c['start'] for c in new['clips']], [10]*4+[0]*2)
        self.assertEqual(new['markers'], [5, 11, 15])
        back = edits.magnetic_move(new, set(range(4)), 0, 0)
        self.assertEqual(back, p)
        inserted = edits.duplicate(p, set(range(4)), 0, magnetic=True)[0]
        self.assertEqual([c['start'] for c in inserted['clips']], [0]*4+[10]*4+[20]*2)
        self.assertEqual(inserted['markers'], [1., 5., 25.])


class TimelineSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.p = scene()
        self.p['clips'][0].pop('transition')
        self.idx = 0
        self.t = 3.
        self.history = []
        self.note = Mock()
        self.timeline = w = Timeline()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.resize(1137, 440)
        w.cache = {('/clip', 'V'): None, ('/clip', 'A'): None}
        w.load(self.p, self.idx)
        w.selected.connect(lambda i: setattr(self, 'idx', i))
        w.changed.connect(self.commit)
        w.command.connect(self.command)
        w.show()
        self.app.processEvents()

    def command(self, cmd):
        edits.handle(self, cmd)

    def commit(self, p, idx=None):
        self.history.append(self.p)
        self.p = deepcopy(p)
        if idx is not None:
            self.idx = idx
        self.timeline.load(self.p, self.idx)

    def center(self, i):
        return self.timeline.rect_for(self.p['clips'][i], i).center()

    def test_toggle_group_move_cancel_and_keyboard_ripple(self):
        w = self.timeline
        self.assertEqual(w.selection, {0, 1})
        QTest.mouseClick(w, Qt.LeftButton, pos=self.center(1))
        self.assertEqual(w.selection, {1})
        QTest.mouseClick(w, Qt.LeftButton, Qt.ControlModifier, self.center(2))
        self.assertEqual(w.selection, {1, 2})
        QTest.keyClick(w, Qt.Key_G, Qt.ControlModifier | Qt.AltModifier)
        self.assertEqual(len(self.history), 1)
        origin = self.center(2)
        target = origin+QPoint(100, 0)
        QTest.mousePress(w, Qt.LeftButton, pos=origin)
        QTest.mouseMove(w, target)
        self.assertEqual([c['start'] for c in w.p['clips'][:4]], [0, 2, 2, 0])
        QTest.keyClick(w, Qt.Key_Escape)
        QTest.mouseRelease(w, Qt.LeftButton, pos=target)
        self.assertEqual(w.p, self.p)
        self.assertEqual(len(self.history), 1)
        QTest.mousePress(w, Qt.LeftButton, pos=origin)
        QTest.mouseMove(w, target)
        QTest.mouseRelease(w, Qt.LeftButton, pos=target)
        self.assertEqual(len(self.history), 2)
        self.assertEqual([c['start'] for c in self.p['clips'][:4]], [0, 2, 2, 0])
        QTest.keyClick(w, Qt.Key_U, Qt.ControlModifier | Qt.AltModifier)
        self.assertFalse(any('edit_group' in c for c in self.p['clips']))
        QTest.keyClick(w, Qt.Key_A, Qt.ControlModifier)
        self.assertEqual(len(w.selection), 6)
        QTest.keyClick(w, Qt.Key_Delete, Qt.ShiftModifier)
        self.assertEqual(self.p['clips'], [])

    def test_drag_outside_object_to_another_picture(self):
        w = self.timeline
        origin = self.center(1)
        target = origin+QPoint(500, 0)
        QTest.mousePress(w, Qt.LeftButton, pos=origin)
        QTest.mouseMove(w, target)
        QTest.mouseRelease(w, Qt.LeftButton, pos=target)
        self.assertEqual(len(self.history), 1)
        p = self.p['clips']
        self.assertEqual(p[1]['start'], 10.)
        self.assertNotEqual(p[1]['outside_scene'], 'room')
        self.assertEqual(p[1]['outside_scene'], p[4]['scene_id'])
        self.assertNotIn('scene_id', self.history[0]['clips'][4])
        self.assertEqual(p[0]['start'], 0.)

    def test_clipboard_keyboard_and_blank_destination(self):
        w = self.timeline
        QTest.keyClick(w, Qt.Key_C, Qt.ControlModifier)
        self.assertFalse(self.history)
        self.t = 20
        QTest.keyClick(w, Qt.Key_V, Qt.ControlModifier)
        self.assertEqual((self.idx, w.selection), (6, {6, 7}))
        self.assertEqual(self.p['clips'][6]['scene_id'], self.p['clips'][7]['outside_scene'])
        self.assertEqual(self.p['clips'][7]['start'], 20)
        QTest.keyClick(w, Qt.Key_A, Qt.ControlModifier)
        QTest.keyClick(w, Qt.Key_X, Qt.ControlModifier)
        self.assertFalse(self.p['clips'])
        self.t = 0
        QTest.keyClick(w, Qt.Key_V, Qt.ControlModifier)
        self.assertEqual(len(self.p['clips']), 8)
        self.assertEqual(len(self.history), 3)
        self.assertEqual(len(w.selection), 8)

    def test_outside_entry_menu_subtitles_and_apply(self):
        w = self.timeline
        actions = []
        w.command.disconnect(self.command)
        w.command.connect(actions.append)
        QTest.mouseDClick(w, Qt.LeftButton, pos=self.center(1))
        self.assertEqual(actions, ['outside_scene'])
        menu = QMenu()
        w.video_menu(menu, 0)
        next(a for a in menu.actions() if 'outside' in a.text()).trigger()
        self.assertEqual(actions[-1], 'outside_scene')
        from subtitles import caption
        self.p['clips'].append(caption(2, 5, 'Opening'))
        w.load(self.p, 0)
        self.assertGreater(w.strips[6], w.strips[2])
        QTest.mouseDClick(w, Qt.LeftButton, pos=self.center(6))
        self.assertEqual(actions[-1], 'subtitles')
        self.assertFalse(w.grab().isNull())

    def test_animal_menu_and_trimmed_direction_stripe(self):
        w = self.timeline
        animal = self.p['clips'][1]
        animal.update(prop='cat', w=.2)
        import animal_routes
        route = animal_routes.preset(animal, 16/9, 'Enter from right')
        animal.update(animal_path=dict(route, start=0, duration=1, finish='Return'))
        animal_routes.validate(animal)
        w.load(self.p, 1)
        actions = []
        w.command.connect(actions.append)
        menu = QMenu()
        w.layer_menu(menu, 1)
        next(a for a in menu.actions() if 'Animal path' in a.text()).trigger()
        self.assertEqual(actions, ['animal_path'])
        self.assertFalse(w.grab().isNull())
        animal['animal_path']['duration'] = .001
        w.invalidate()
        self.assertFalse(w.grab().isNull())

    def test_magnetic_trim_and_blocked_edit(self):
        w = self.timeline
        self.command('toggle_linked')
        self.command('toggle_magnetic')
        self.assertEqual(w.selection, {0, 1, 2, 3})
        rect = w.rect_for(self.p['clips'][0], 0)
        origin = QPoint(rect.right()-2, rect.center().y())
        target = origin-QPoint(100, 0)
        QTest.mousePress(w, Qt.LeftButton, pos=origin)
        QTest.mouseMove(w, target)
        QTest.mouseRelease(w, Qt.LeftButton, pos=target)
        self.assertEqual(len(self.history), 1)
        self.assertEqual(self.p['clips'][0]['duration'], 8)
        self.assertEqual(self.p['clips'][4]['start'], 8)
        self.assertEqual(self.p['markers'], [1., 5., 13.])
        QTest.keyClick(w, Qt.Key_Escape)
        self.command('ripple_delete')
        self.assertEqual(len(self.history), 1)
        self.assertIn('crosses', self.note.call_args.args[0])


class StudioSequenceIntegration(unittest.TestCase):
    def test_shortcuts_commit_once_and_subtitle_undo(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from PySide6.QtCore import QSettings, QThreadPool
        from PySide6.QtWidgets import QPlainTextEdit
        import embercut
        import subtitles
        import timeline

        app = embercut.app_init()
        folder = Path(self.enterContext(TemporaryDirectory()))
        settings = QSettings(str(folder/'local.ini'), QSettings.IniFormat)
        for module in ('scene_start', 'sounds', 'embercut', 'command_menu'):
            self.enterContext(patch(module+'.QSettings', return_value=settings))
        for module in ('embercut', 'util', 'scene_start'):
            self.enterContext(patch(module+'.DATA', folder))
        self.enterContext(patch('player.Transport.seek'))
        self.enterContext(patch('media_tasks.MediaTasks.sync'))
        self.enterContext(patch('timeline.preview_data', return_value=None))
        w = embercut.Studio()
        try:
            w.autosave.blockSignals(True)
            p = dict(util.baseproject(), clips=[
                subtitles.caption(0, 3, 'One'), subtitles.caption(4, 6, 'Two')])
            w.switch(p)
            w.show()
            app.processEvents()
            w.timeline.setFocus()
            QTest.keyClick(w.timeline, Qt.Key_A, Qt.ControlModifier)
            QTest.keyClick(w.timeline, Qt.Key_G, Qt.ControlModifier | Qt.AltModifier)
            self.assertEqual(len(w.back), 1)
            self.assertEqual(w.p['clips'][0]['edit_group'], w.p['clips'][1]['edit_group'])
            QTest.keyClick(w.timeline, Qt.Key_C, Qt.ControlModifier)
            copied = w.timeline.clipboard
            field = w.insp.findChild(QPlainTextEdit)
            field.setFocus()
            QTest.keyClick(field, Qt.Key_C, Qt.ControlModifier)
            self.assertIs(w.timeline.clipboard, copied)
            w.timeline.setFocus()
            w.seek(3)
            QTest.keyClick(w.timeline, Qt.Key_V, Qt.ControlModifier)
            self.assertEqual((len(w.p['clips']), len(w.back)), (4, 2))
            w.undo()
            self.assertEqual(len(w.p['clips']), 2)
            w.redo()
            self.assertEqual(len(w.p['clips']), 4)
            def change(d):
                d.text.setPlainText('Revised')
                d.accept()
                return d.result()
            with patch.object(subtitles.SubtitleDialog, 'exec', change):
                w.command('subtitles')
            self.assertEqual(w.p['clips'][w.idx]['text'], 'Revised')
            self.assertEqual(len(w.back), 3)
            w.undo()
            self.assertNotIn('Revised', [c['text'] for c in w.p['clips']])
        finally:
            w.dirty = False
            w.close()
            QThreadPool.globalInstance().waitForDone(8000)
            timeline._envelopes.waitForDone(4000)
            w.deleteLater()
