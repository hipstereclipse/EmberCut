"""Window replacements keep their original cutout and lighting."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
import unittest

import room_data as data
import room_models as models
import room_view as view


class WindowStyleTests(unittest.TestCase):
    def test_original_casement_and_validation(self):
        room = data.default_room()
        window = room['objects'][0]
        self.assertNotIn('window_style', window)
        defaults = models.decor_options(window)
        window['window_style'] = 'Casement'
        self.assertEqual(defaults, models.decor_options(window))
        for detail in (False, True):
            self.assertEqual(models.parts('window', detail=detail),
                             models.parts('window', detail=detail, decor=defaults))
        window['window_style'] = 'Unknown'
        with self.assertRaisesRegex(ValueError, 'window style'):
            data.validate(room)

    def test_frames_survive_reload_and_change_only_the_sash(self):
        room = data.default_room(False)
        window = data.model('window', 0, 3, w=3.2, z=.4, power=.85, finish='walnut')
        data.place(room, window, 0, 3)
        room['objects'].append(window)
        shell = list(view.walls(room, None, 'camera'))
        for detail in (False, True):
            frames = set()
            for style in models.WINDOW_STYLES:
                with self.subTest(style=style, detail=detail):
                    window['window_style'] = style
                    saved = data.editable(json.loads(json.dumps(room)))
                    self.assertEqual(saved['objects'][0], window)
                    self.assertTrue(all(x is y for x, y in zip(
                        shell, view.walls(saved, None, 'camera'), strict=True)))
                    options = models.decor_options(saved['objects'][0])
                    frame = models.parts('window', detail=detail, decor=options)
                    self.assertNotIn(frame, frames)
                    frames.add(frame)
