"""Exercise the native transition pass in FFmpeg, including seeks into a cut."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import os
import shutil
import subprocess
import unittest

import numpy as np

import transition_fx as fx


def render(pair, kinds, offset, count=1, direction='left', curve='smooth'):
    """Place the same two test images through a row of effects in one invocation."""
    _, h, w, _ = pair.shape
    filters = [fx.filter_expression(k, curve, direction, offset, 1) for k in kinds]
    graph = filters[0]
    if len(filters) > 1:
        graph = (f'split={len(filters)}' + ''.join(f'[p{i}]' for i in range(len(filters))) + ';'
                 + ''.join(f'[p{i}]{f}[j{i}];' for i, f in enumerate(filters))
                 + ''.join(f'[j{i}]' for i in range(len(filters))) + f'vstack={len(filters)}')
    result = subprocess.check_output(
        ['ffmpeg', '-v', 'error', '-nostdin', '-f', 'rawvideo', '-pixel_format', 'rgba',
         '-video_size', f'{w}x{h*2}', '-framerate', '8', '-i', 'pipe:0',
         '-filter_complex', graph, '-f', 'rawvideo', 'pipe:1'],
        input=pair.tobytes()*count, env=dict(os.environ, FREI0R_PATH=str(fx.module())), timeout=20)
    return np.frombuffer(result, np.uint8).reshape(count, len(filters), h, w, 4)


@unittest.skipUnless(shutil.which('ffmpeg') and (os.name == 'nt' or shutil.which('c++')), 'Requires FFmpeg and g++')
class TransitionTests(unittest.TestCase):
    def test_all_styles_reproduce_endpoints_and_seek(self):
        pair = np.random.default_rng(73).integers(0, 256, (2, 62, 102, 4), dtype=np.uint8)
        frames = render(pair, fx.STYLES, 0, count=9)
        for i, kind in enumerate(fx.STYLES):
            with self.subTest(kind=kind):
                np.testing.assert_array_equal(frames[0, i], pair[0])
                np.testing.assert_array_equal(frames[-1, i], pair[1])
        self.assertEqual(len({f.tobytes() for f in frames[4]}), len(fx.STYLES))
        np.testing.assert_array_equal(render(pair, fx.STYLES, .375, count=2), frames[3:5])

    def test_linear_light_and_coverage(self):
        pair = np.empty((2, 48, 96, 4), dtype=np.uint8)
        pair[0] = (255, 0, 0, 255)
        pair[1] = (0, 0, 255, 255)
        pair[1, :, :48, 3] = 0
        dissolve, dip = render(pair, ['dissolve', 'dip'], .5)[0]
        np.testing.assert_array_equal(dissolve[0, 0], (255, 0, 0, 128))
        np.testing.assert_array_equal(dissolve[0, -1], (188, 0, 188, 255))
        np.testing.assert_array_equal(dip[0, -1], (0, 0, 0, 255))

    def test_direction_and_easing(self):
        pair = np.zeros((2, 96, 64, 4), dtype=np.uint8)
        pair[1] = 255
        for direction in fx.DIRECTIONS:
            with self.subTest(direction=direction):
                frame = render(pair, ['push'], .5, direction=direction, curve='in')[0, 0]
                expected = np.zeros_like(frame)
                expected[{'up': np.s_[-24:], 'down': np.s_[:24],
                          'left': np.s_[:, -16:], 'right': np.s_[:, :16]}[direction]] = 255
                np.testing.assert_array_equal(frame, expected)


if __name__ == '__main__':
    unittest.main()
