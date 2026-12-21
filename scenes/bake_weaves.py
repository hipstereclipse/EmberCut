#!/usr/bin/env python3
"""Bake Embercut's six procedural rugs and picker swatches for the 2D catalogue.

Run python3 bake_weaves.py APP_DIR OUTPUT_DIR with the app's Python packages,
a C++17 compiler and libpng. No window, GPU or Blender session is needed.
"""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

# Include the native renderer to get its actual Triangle/Frame ABI and shader.
# An identity object frame puts the object directly in local material coordinates.
SOURCE = r"""
#include "room_view.cpp"
#include <cstdio>
#include <png.h>

int main(int argc, char** argv) {
    Triangle tri{};
    V size{};
    if (argc!=2 || !std::fread(&tri,sizeof(tri),1,stdin) ||
        !std::fread(&size,sizeof(size),1,stdin) || int(tri.material)!=47) return 1;
    tri.id=0;
    const Frame frame{{0,0,0},1,0,{1,1,1},0};
    const int style=int((tri.material-47)*32);
    constexpr int w=1536, h=1024, samples=2;
    const float pixel=std::max(size.x/w,size.y/h)/samples;
    std::vector<unsigned char> out(3*w*h);
    auto channel=[](float c){
        return static_cast<unsigned char>(std::clamp(std::lround(c),0L,255L));
    };
    for (int j=0;j<h;j++) for (int i=0;i<w;i++) {
        V sum{};
        for (int sy=0;sy<samples;sy++) for (int sx=0;sx<samples;sx++) {
            float x=((i+(sx+.5f)/samples)/w-.5f)*size.x;
            float y=(.5f-(j+(sy+.5f)/samples)/h)*size.y;
            V normal{0,0,1};
            // Bake only the dye and base weave. The photo renderer adds
            // raised bindings and fine pile at the actual projected scale.
            sum=sum+room_surface::rug(tri.rgb,style,frame,{x,y,size.z},pixel,
                                      false,nullptr,{},normal,false);
        }
        V c=sum*(1.f/(samples*samples));
        int idx=3*(j*w+i);
        out[idx]=channel(c.x);
        out[idx+1]=channel(c.y);
        out[idx+2]=channel(c.z);
    }
    png_image image{};
    image.version=PNG_IMAGE_VERSION;
    image.width=w;
    image.height=h;
    image.format=PNG_FORMAT_RGB;
    if (!png_image_write_to_file(&image,argv[1],0,out.data(),0,nullptr)) {
        std::fprintf(stderr,"%s\n",image.message);
        return 2;
    }
}
"""


def bake(app, out, binary):
    sys.path.insert(0, str(app))
    import room_models
    import room_rugs
    import room_view
    from rug_catalog import WEAVES
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    subprocess.run(['g++', '-std=c++17', '-O2', '-ffp-contract=off', '-pthread',
                    '-I', str(app), '-x', 'c++', '-', '-lpng', '-o', str(binary)],
                   input=SOURCE.encode(), check=True)
    swatches = out / 'swatches'
    swatches.mkdir(parents=True, exist_ok=True)
    if set(WEAVES.values()) != set(room_rugs.DESIGNS):
        raise ValueError('3D presets and 2D catalogue differ')
    for key, design in WEAVES.items():
        obj = {'kind': 'rug'}
        room_rugs.dress(obj, design)
        # Use the production object builder to pack the two dyes, fibre, and
        # pattern exactly as in 3D. Exclude the separate tassel geometry.
        mesh = room_view.prototype('rug', obj['color'], 0, False, 0, (), (), 0,
                                   'original', room_models.decor_options(obj))
        cloth = mesh[mesh[:, 14].astype(int) == room_view.FINISH['rug']]
        if not len(cloth) or not np.all(cloth[:, 9:15] == cloth[0, 9:15]):
            raise ValueError(f'Expected one cloth surface for {design}')
        dimensions = np.ptp(cloth[:, :9].reshape(-1, 3), axis=0)
        payload = np.concatenate([cloth[0], dimensions]).astype('=f4').tobytes()
        path = out / (key+'.png')
        subprocess.run([str(binary), str(path)], input=payload, check=True)
        sample = QImage(str(path)).scaled(192,128,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        if not sample.save(str(swatches/(key+'.jpg')), quality=92):
            raise OSError('Could not save the swatch for ' + design)
        print(f'{design} -> {path.name}', flush=True)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as scratch:
        bake(args.app.resolve(), args.out, Path(scratch)/'bake')
