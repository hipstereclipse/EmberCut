"""Window hit tests and the offline sampler used when the renderer's cutouts change."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest

import util
import window_pick
from window_pick import pick_window


class WindowPickerTests(unittest.TestCase):
    def setUp(self):
        self.clip = dict(room='room', track='V1', start=0, duration=30)
        self.project = dict(clips=[self.clip], width=1920, height=1080, fps=24)

    def test_three_lancets_and_the_stone_between_them(self):
        for x in (.63, .73, .82):
            self.assertEqual(pick_window(self.project, 0, x, .3), 0)
        for x in (.12, .31, .677, .772, .91):
            self.assertEqual(pick_window(self.project, 1, x, .3), -1)
        self.assertEqual(pick_window(self.project, 0, .73, .81), -1)
        del self.clip['room']
        self.clip['path'] = str(util.LIB/'props'/'cabin.mp4')
        self.assertEqual(pick_window(self.project, 0, .86, .3), 0)
        self.assertEqual(pick_window(self.project, 0, .89, .61), -1)  # blanket

    def test_time_and_track_order(self):
        self.project['clips'] = [dict(self.clip, track='V2', start=2, duration=1), self.clip,
                                 dict(track='V1', start=1, duration=4, path='video.mp4')]
        self.assertEqual(pick_window(self.project, 0, .73, .3), 1)
        self.assertEqual(pick_window(self.project, 1, .73, .3), -1)
        self.assertEqual(pick_window(self.project, 2, .73, .3), 0)
        self.assertEqual(pick_window(self.project, 3, .73, .3), -1)
        self.project['mix'] = {'V2': {'off': True}}
        self.assertEqual(pick_window(self.project, 2, .73, .3), -1)
        self.project['clips'][-1]['hidden'] = True
        self.assertEqual(pick_window(self.project, 2, .73, .3), 1)
        self.assertEqual(pick_window(self.project, 30, .73, .3), -1)

    def test_framing_zoom_and_drift(self):
        self.project.update(width=1080, height=1920)
        self.assertEqual(pick_window(self.project, 0, .73, .3), -1)
        self.assertEqual(pick_window(self.project, 0, .73, .43), 0)
        self.project.update(width=1920, height=1080)
        self.clip.update(zoom=2)
        self.assertEqual(pick_window(self.project, 3, .96, .3), 0)
        self.assertEqual(pick_window(self.project, 3, 1.01, .3), -1)
        self.clip.update(zoom=1, motion='Drift')
        self.assertEqual(pick_window(self.project, 0, .72, .3), 0)
        self.clip.update(motion='Pull out')
        self.assertEqual(pick_window(self.project, 0, .88, .3), 0)
        self.assertEqual(pick_window(self.project, 29.99, .88, .3), -1)

    @unittest.skipUnless((util.ROOT/'scenery.py').exists(), 'Classic edition')
    def test_masks_for_all_and_only_windowed_interiors(self):
        import scenery
        expected = {s.key for s in scenery.SCENES if s.windows}
        self.assertEqual(set(window_pick._MASKS), expected | {'room', 'cabin'})
        for key in expected:
            bitmap = window_pick._mask(key)
            self.assertEqual(len(bitmap), 320*180//8)
            self.assertGreater(sum(byte.bit_count() for byte in bitmap), 100)
        self.project['clips'] = [scenery.BY_KEY['chalet'].clip()]
        self.assertEqual(pick_window(self.project, 0, .73, .3), 0)
        self.project['clips'][0]['mirror'] = True
        self.assertEqual(pick_window(self.project, 0, .73, .3), -1)
        self.assertEqual(pick_window(self.project, 0, .27, .3), 0)
        self.project['clips'] = [scenery.BY_KEY['tarn'].clip()]
        self.assertEqual(pick_window(self.project, 0, .73, .3), -1)


def _sample_masks():
    """Print the _MASKS table with python3 test_window_pick.py --sample."""
    from pathlib import Path
    import base64
    import subprocess
    import tempfile
    import zlib
    import numpy as np
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImage, QImageReader

    scene_header = (util.ROOT/'glazing.hpp').exists()
    room_header = 'window/glass.hpp' if (util.ROOT/'window/glass.hpp').exists() else 'library/window/glass.hpp'
    sampler = r'''
#include <cstdio>
#include "ROOM_HEADER"
#ifdef FULL
#include "glazing.hpp"
#endif
int main(int argc, char **argv) {
    constexpr int w=320, h=180;
    int k=atoi(argv[1]);
    std::vector<uint8_t> mask(w*h);
    if(k<=1) {
        glass::Gate g=k ? glass::Gate{984,20,880,752,true} : glass::Gate{1080,0,600,690,false};
        glass::Mask m(g);
        for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
            int i=x*6+3-g.left,j=y*6+3-g.top;
            if(i>=0 && i<g.w && j>=0 && j<g.h && m.panes[j*g.w+i].coverage>=.5)
                mask[y*w+x]=255;
        }
    }
#ifdef FULL
    else {
        std::vector<Pixel> image(w*h);
        if(fread(image.data(),sizeof(Pixel),w*h,stdin)!=w*h) return 1;
        scenery::glassMask(mask,scenery::bounds(k,w,h),image.data(),w,h,k);
    }
#endif
    fwrite(mask.data(),1,w*h,stdout);
}
'''.replace('ROOM_HEADER',room_header)
    sources = [('room',0,None), ('cabin',1,None)]
    if scene_header:
        import scenery
        sources.extend((s.key,s.index,s.path) for s in scenery.SCENES if s.windows)
        sampler = '#define FULL\n' + sampler
    with tempfile.TemporaryDirectory() as directory:
        program = Path(directory)/'sample'
        subprocess.run(['c++','-std=c++17','-O2','-I',util.ROOT,'-x','c++','-','-o',program],
                       input=sampler.encode(),check=True)
        print('_MASKS = {')
        for key, index, source in sources:
            pixels = b''
            if source:
                reader = QImageReader(str(source))
                reader.setScaledSize(QSize(320,180))
                image = reader.read().convertToFormat(QImage.Format_RGBA8888)
                pixels = bytes(image.constBits())
            coverage = subprocess.check_output([program,str(index)],input=pixels)
            mask = np.packbits(np.frombuffer(coverage,dtype=np.uint8) >= 128)
            packed = base64.b64encode(zlib.compress(mask.tobytes(),9))
            print(f'    {key!r}: {packed!r},')
        print('}')


if __name__ == '__main__':
    import sys
    if '--sample' in sys.argv:
        _sample_masks()
    else:
        unittest.main()
