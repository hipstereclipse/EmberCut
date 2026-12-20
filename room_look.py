"""Restrained, repeatable finishing for a camera plate, separate from the light transport."""
from hashlib import sha256
import os
from pathlib import Path
import tempfile

import numpy as np
from PySide6.QtGui import QImage

# Contrast, saturation, RGB split tone, black point, edge falloff, grain in 8-bit levels.
STOCKS = {
    'Natural film': (.94, .88, (3.,1.,-3.), 3., .135, 1.55),
    'Amber print': (1.04, .89, (8.,2.,-8.), 6., .22, 2.25),
    'Blue hour': (1.025, .76, (-6.,1.,9.), 4., .20, 1.8),
    'Silver screen': (1.09, 0., (1.,0.,-1.), 5., .24, 2.8),
}


def grade(image,room):
    look=room.get('look','Neutral')
    strength=room.get('grade',.75)
    if look=='Neutral' or not strength:
        return image
    contrast,saturation,tone,black,edge,grain=STOCKS[look]
    result=image.convertToFormat(QImage.Format_RGBA8888)
    h,w=result.height(),result.width()
    if not h or not w:
        raise ValueError('Cannot finish an empty shot.')
    pixels=np.frombuffer(result.bits(),np.uint8).reshape(h,w,4)
    rng=np.random.default_rng(371)
    x=np.linspace(-1.,1.,w,dtype=np.float32)**2
    y=np.linspace(-1.,1.,h,dtype=np.float32)**2
    tint=np.array(tone,np.float32)
    # Work in strips even for 8K. Grain is fixed in the shot, with less in the highlights.
    for top in range(0,h,96):
        src=pixels[top:top+96,:,:3]
        rgb=src.astype(np.float32)
        luma=(rgb @ np.array([.23,.68,.09],np.float32))[:,:,None]
        f=luma/255
        mid=4*f*(1-f)
        falloff=(.5*(x+y[top:top+96,None]))[:,:,None]**2
        stock=(rgb-luma)*saturation+(luma-112)*contrast+112
        stock+=black*(1-f)**2-11*f**5
        stock+=tint*(1.5*f-.54)*mid
        stock*=1-edge*falloff
        stock+=rng.standard_normal(luma.shape,dtype=np.float32)*grain*(.3+.7*mid)
        src[:]=np.clip(rgb+(stock-rgb)*strength+.5,0,255)
    return result


def finish(source,room):
    if room.get('look','Neutral')=='Neutral' or not room.get('grade',.75):
        return str(source)
    stamp=sha256(repr((room['look'],room.get('grade',.75),STOCKS[room['look']])).encode()).hexdigest()[:12]
    path=Path(source)
    dest=path.with_name(path.stem+'-'+stamp+'.png')
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            png=Path(temp)/'finished.png'
            if not grade(QImage(str(path)),room).save(str(png)):
                raise OSError('Could not save the finished shot.')
            os.replace(png,dest)
    return str(dest)
