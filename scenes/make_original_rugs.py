"""Build catalog textures from the visible weave of the scene originals.

From the Embercut source directory run
    python3 scenes/make_original_rugs.py scenes/rugs [SCENE_KEY ...]
Each scene key generates scene_<key>.png. Omit keys to rebuild the set.
"""
from pathlib import Path
import sys

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QPolygonF, QTransform


def original_fabric(path, quad, mask, w, h):
    """Rectify the photographed rug, retaining only unobstructed samples."""
    source = QImage(str(path)).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    if source.isNull():
        raise ValueError('Cannot read the original room image.')
    frame = QRectF(0, 0, 640, 360)
    outside = QPainterPath()
    outside.addRect(frame)
    # Mask before interpolation so furniture can't bleed into the weave.
    with QPainter(source) as p:
        p.scale(source.width()/640, source.height()/360)
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.setPen(QPen(Qt.black, 2.8))
        p.setBrush(Qt.black)
        p.drawPath(outside.subtracted(mask))
    texture = QImage(w, h, QImage.Format_RGBA8888_Premultiplied)
    texture.fill(Qt.transparent)
    room = QPolygonF([QPointF(*p) for p in quad])
    flat = QPolygonF([QPointF(0, 0), QPointF(w, 0), QPointF(w, h), QPointF(0, h)])
    with QPainter(texture) as p:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setTransform(QTransform.quadToQuad(room, flat))
        p.drawImage(frame, source)
    pixels = np.frombuffer(texture.bits(), np.uint8).reshape(h, w, 4)
    if not (pixels[..., 3] == 255).all():
        raise ValueError(f'An occluder intersects the sample from {path}.')
    return pixels[..., :3].copy()


# Props have slightly different outlines in the clean floor reconstruction.
OCCLUDERS = {
    'elven': [(419,330),(575,311),(575,360),(419,360)],
    'studio': [(189,334),(305,334),(305,360),(189,360)],
    'ryokan': [(256,274),(422,274),(422,337),(256,337)],
    'executive': [(0,300),(367,260),(367,360),(0,360)],
    'piano': [(187,298),(293,299),(315,360),(187,360)],
}


def visible_rug(key):
    import rug
    mask = rug._mask(key)
    if key in OCCLUDERS:
        path = QPainterPath()
        path.addPolygon(QPolygonF([QPointF(*pt) for pt in OCCLUDERS[key]]))
        path.closeSubpath()
        mask = mask.subtracted(path)
    return mask


# Each window is measured as percentages of the rectified original.
# For clipped rugs, L/R and T/B designate the visible half to reflect.
# The last two fields are the midtone level and output width.
SAMPLES = {
    'tower': (53, 3, 99, 49, 'RT', 75, 960),
    'elven': (1, 3, 58, 60, 'LT', 152, 960),
    'penthouse': (73, 57, 98, 89, 'R', 130, 768),
    'brownstone': (1, 3, 55, 54, 'LT', 95, 1152),
    'executive': (64, 1.5, 98, 30, 'RT', 99, 960),
    'studio': (34, 5, 66, 84, 'L', 130, 960),
    'captain': (19, 3, 47, 23, 'LT', 86, 768),
    'ryokan': (57, 26, 89, 58, 'R', 102, 960),
    'mariner': (58, 4, 98, 59, 'R', 175, 768),
    'piano': (65, 42, 99, 69, 'RT', 82, 768),
    'newsroom': (2, 49, 25, 75, 'LB', 74, 672),
    'desert': (60, 26, 98, 63, 'R', 129, 768),
    'atrium': (3, 43, 97, 73, 'T', 111, 1152),
    'libraryhall': (1.2, 50, 53, 98, 'LB', 89, 1152),
    'fjordlodge': (4, 28, 96, 85, 'B', 162, 1152),
    'aerie': (85, 33, 97, 73, 'R', 125, 480),
    'hacienda': (1, 50, 99, 98, 'B', 110, 1152),
    'longhall': (3, 62, 97, 95, 'B', 87, 960),
    'boathouse': (54, 51, 95, 92, 'RB', 165, 1152),
    'riad': (1, 46, 99, 94, 'B', 99, 1152),
    'snowbarn': (2, 43, 98, 98, 'B', 144, 1152),
    'parlor': (2, 6, 49, 42, 'LT', 120, 1152),
    'room': (8, 2, 56, 49, 'LT', 101, 1152),
    'cabin': (18, 7, 84, 44, 'T', 96, 1152),
    'observatory': (55, 3, 99, 54, 'RT', 91, 1152),
    'jardin': (62, 2, 92, 27, 'RT', 75, 960),
    'chalet': (1, 3, 97, 55, 'T', 91, 1152),
    'noel': (1, 3, 99, 48, 'T', 60, 1152),
    'study': (4, 5, 51, 50, 'LT', 94, 1152),
    'nordic': (4, 7, 48, 32, 'LT', 150, 1152),
    'coast': (6, 5, 96, 34, 'T', 151, 1152),
    'manor': (2, 5, 64, 18, 'LT', 137, 864),
    'tea': (2, 12, 41, 90, 'L', 155, 960),
    'loft': (3, 5, 97, 25, 'T', 130, 1152),
    'shire': (12, 17, 91, 53, 'T', 158, 1152),
    'bedchamber': (41, 3, 98, 59, 'RT', 86, 1152),
}

RUNNERS = {'longhall', 'newsroom'}


def _blur(a, radius):
    for dim in (0,1):
        padding = [(0,0)]*a.ndim
        padding[dim] = (radius+1, radius)
        summed = np.pad(a, padding, mode='reflect').cumsum(axis=dim)
        size = 2*radius+1
        a = ((summed[size:]-summed[:-size]) if not dim else
             (summed[:,size:]-summed[:,:-size])) / size
    return a


def _level(rgb, target):
    """Reduce the original room's colour cast, shadows and light pools."""
    rgb = rgb.astype(np.float32)
    mean = rgb.mean(axis=(0,1))
    rgb *= (mean.mean()/np.maximum(mean, 1))**.25
    lum = rgb @ np.array([.3,.58,.12],np.float32)
    radius = max(2,min(lum.shape)//7)
    broad = _blur(_blur(lum,radius),radius)
    rgb *= (target/np.maximum(8,broad)**.78/lum.mean()**.22)[...,None]
    rgb += .44*(rgb-_blur(rgb,2))
    return (rgb+.5).clip(0,255).astype(np.uint8)


# Warp and weft spacing in texels, pile contrast and woven inset design.
PLAIN = {
    'ryokan': (4.9, 3.2, .23, 'stitch'),
    'studio': (4.0, 4.1, .18, 'rib'),
    'boathouse': (5.4, 3.8, .22, 'braid'),
    'aerie': (3.7, 3.6, .12, 'silk'),
    'penthouse': (3.8, 3.3, .14, 'silk'),
    'shire': (4.6, 3.9, .20, 'rib'),
    'loft': (4.4, 3.3, .24, 'stitch'),
    'coast': (6.5, 4.2, .25, 'braid'),
    'tea': (4.8, 3.3, .21, 'rib'),
    'nordic': (4.3, 3.6, .23, 'braid'),
    'fjordlodge': (4.0, 3.6, .19, 'stitch'),
}
PATTERN = {'desert', 'mariner', 'captain', 'newsroom', 'longhall', 'piano', 'manor',
           'jardin', 'cabin', 'hacienda'}


def _quilt(key, photo, rng, w, h):
    """Use soft overlapping patches of actual yarn, avoiding a mirrored centre seam."""
    # The camera compresses rows of weft together at glancing angles.
    # Undo their excessive elongation before sampling small areas of cloth.
    step = 64 if key in ('aerie','penthouse') else 36
    dy = 1 if key in ('aerie','penthouse') else min(len(photo)//(step*2), 3)
    sample = photo[:(len(photo)//dy)*dy].reshape(-1,dy,photo.shape[1],3).mean(axis=1)
    grain = sample/_blur(sample, step).clip(10)
    mean = photo.mean(axis=(0,1))
    detail = .48 if key in ('ryokan','aerie') else .76
    sample = mean * (1 + detail*(grain-1).clip(-.58, .59))
    feather = np.sin(np.pi*(np.arange(2*step)+.5)/(2*step))**2
    window = (feather[:,None]*feather[None,:])[...,None].astype(np.float32)
    cloth = np.zeros((h+step*4,w+step*4,3),np.float32)
    for y in range(0,h+step,step):
        for x in range(0,w+step,step):
            a,b = rng.integers([sample.shape[0]-2*step+1,sample.shape[1]-2*step+1])
            patch = sample[a:a+2*step,b:b+2*step]
            patch = np.rot90(patch,rng.integers(4))
            cloth[y:y+2*step,x:x+2*step] += window*patch
    return cloth[step:h+step,step:w+step]


def _threads(key, pixels, rng):
    """Crossing yarns have rounded crowns with slightly irregular spacing."""
    h,w = pixels.shape[:2]
    y,x = np.indices((h,w), dtype=np.float32)
    sx,sy,contrast,trim = PLAIN.get(key,(3.2,3.7,.13,None))
    def noise():
        return rng.standard_normal((h,w),dtype=np.float32)
    u = x/sx + .95*_blur(noise(),5) + 2*_blur(noise(),18)
    v = y/sy + .95*_blur(noise(),5) + 2*_blur(noise(),18)
    a,b = np.cos(np.pi*u),np.cos(np.pi*v)
    # Alternating crowns in plain weave. A twill row shifts every other pick.
    crown = a*b if trim != 'braid' else np.cos(np.pi*(u+v*.5))*b
    relief = .55*crown + .37*(a*a+b*b-1)
    relief += .49*noise() + .94*_blur(noise(),2)
    relief += .15*rng.standard_normal(w,dtype=np.float32)[None,:]
    relief += .21*rng.standard_normal(h,dtype=np.float32)[:,None]
    pixels *= (1 + contrast*relief)[...,None]
    if trim:
        # A narrow self-coloured guard woven just inside the binding.
        across,along = np.minimum(x,w-1-x),np.minimum(y,h-1-y)
        d = np.minimum(across,along) + .48*_blur(noise(),2)
        t = np.where(across<along, y, x)
        guard = -.33*(np.abs(d-21)<1.8) + .22*(np.abs(d-26)<1.4)
        if trim=='stitch':
            guard += .51*((np.abs(d-38)<2) & (t%15<9))
            guard += .40*((np.abs(d-45)<1.8) & ((t+7)%15<9))
        elif trim=='braid':
            guard += .22*np.cos(t*.72 - np.abs(d-37)*.85)*(np.abs(d-37)<6)
            guard -= .22*(np.abs(d-44)<1.3)
        elif trim=='rib':
            guard -= .15*(np.abs(d-38)<5)
            guard += .21*(np.abs(d-45)<2)
        else:
            guard += .17*(np.abs(d-35)<1.5)
        pixels *= (1+guard)[...,None]
    return (pixels+.5).clip(0,255).astype(np.uint8)


def _finish(key, raw):
    rng = np.random.default_rng(int.from_bytes(key.encode(),'big'))
    w,h = 1152,768
    if key in PLAIN:
        cloth = _quilt(key,raw.astype(np.float32),rng,w,h)
    else:
        rh,rw = raw.shape[:2]
        image = QImage(raw.data,rw,rh,3*rw,QImage.Format_RGB888)
        image = image.scaled(w,h,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        image = image.convertToFormat(QImage.Format_RGB888)
        cloth = np.frombuffer(image.bits(),np.uint8).reshape(h,w,3).astype(np.float32)
        if key == 'manor':
            # Stagger the middle row of the short château sample. The
            # interlaced seam falls on the undecorated edge of each repeat.
            mid = cloth[h//3:2*h//3]
            blend = np.sin(np.pi*np.arange(len(mid))/len(mid)).clip(0)**.45
            blend = np.minimum(1,1.7*blend)[:,None,None]
            mid[:] += (np.roll(mid,w//2,axis=1)-mid)*blend
        # Recover the dye edges softened by the original steep perspective.
        cloth += .55*(cloth - _blur(cloth,9))
        # Follow the dye pattern with individual knots, not mirrored noise.
        y,x = np.indices((h,w), dtype=np.float32)
        for pos in (x,y):
            pos += 12*_blur(rng.standard_normal((h,w),dtype=np.float32),5)
        i,j = (np.clip(np.round(t/3)*3,0,n-1).astype(np.int32)
               for t,n in ((y,h),(x,w)))
        cloth = cloth*.22 + cloth[i,j]*.78
        if key in ('desert','manor','newsroom','mariner','longhall','captain'):
            d = np.minimum(np.minimum(x,w-1-x),np.minimum(y,h-1-y))
            if key in ('desert','manor'):
                # Linked diamonds in two tones of the original dyes.
                t = np.where(np.minimum(x,w-1-x)<np.minimum(y,h-1-y), y, x)
                ring = np.abs(t%48-24) + 1.3*np.abs(d-36)
                flax = np.array([222,183,139],dtype=np.float32)
                rust = np.array([136,62,42],dtype=np.float32)
                inside = np.abs(d-36)<17
                cloth[inside] = .37*cloth[inside]+.63*rust
                chain = inside & ((np.abs(ring-19)<3) | (ring<6))
                cloth[chain] = .18*cloth[chain]+.82*flax
                cloth[(np.abs(d-15)<3) | (np.abs(d-57)<3)] *= .52
            else:
                edge = (np.abs(d-20)<3) | (np.abs(d-42)<2)
                cloth[edge] *= .71
                cloth[np.abs(d-30)<3] *= 1.20

    pixels = _threads(key,cloth,rng)
    return QImage(pixels.data,w,h,3*w,QImage.Format_RGB888).copy()


def bake(key):
    from rug_fits import QUADS
    import rug
    from behavior import ART
    folder = ART if key in ('room','cabin') else rug.ART.parent
    source = folder/(key+'.png')
    l,t,r,b,reflect,level,width = SAMPLES[key]
    height = width*2//3
    if key in RUNNERS:
        height,width = width,height
    repeats = {'loft': 2, 'coast': 2, 'nordic': 2, 'manor': 3}.get(key,1)
    height //= repeats
    if 'L' in reflect or 'R' in reflect:
        width //= 2
    if 'T' in reflect or 'B' in reflect:
        height //= 2
    corners = QPolygonF([QPointF(*pt) for pt in QUADS[key]])
    square = QPolygonF([QPointF(0,0),QPointF(100,0),QPointF(100,100),QPointF(0,100)])
    tx = QTransform.quadToQuad(square, corners)
    sample = [tx.map(QPointF(x,y)).toTuple() for x,y in ((l,t),(r,t),(r,b),(l,b))]
    pixels = original_fabric(source,sample,visible_rug(key),width,height)
    pixels = _level(pixels,level)
    if key in PLAIN:
        return _finish(key,pixels)
    if 'L' in reflect or 'R' in reflect:
        pixels = np.hstack((pixels, pixels[:,::-1]) if 'L' in reflect else (pixels[:,::-1], pixels))
    if 'T' in reflect or 'B' in reflect:
        pixels = np.vstack((pixels, pixels[::-1]) if 'T' in reflect else (pixels[::-1], pixels))
    if repeats > 1:
        pixels = np.tile(pixels,(repeats,1,1))
    if key in RUNNERS:
        pixels = np.rot90(pixels).copy()
    if key in PATTERN:
        return _finish(key,pixels)
    h,w,_ = pixels.shape
    # The source camera undersamples the weft at grazing angles. Restore
    # a light woven grain so the field still reads as cloth in close-up.
    y,x = np.ogrid[:h,:w]
    rng = np.random.default_rng(11)
    grain = rng.standard_normal((h,w), dtype=np.float32)
    relief = np.cos(x*2.45 + .37*np.sin(y*1.41))*np.cos(y*2.17) + grain*.65
    pixels = (pixels*(1+.050*relief[:,:,None])+.5).clip(0,255).astype(np.uint8)
    return QImage(pixels.data,w,h,3*w,QImage.Format_RGB888).copy()


if __name__ == '__main__':
    import argparse
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('keys',nargs='*')
    args = parser.parse_args()
    args.folder.mkdir(exist_ok=True)
    for key in args.keys or SAMPLES:
        path = args.folder/('scene_'+key+'.png')
        image = bake(key)
        if not image.save(str(path)):
            raise OSError(f'Could not write {path}')
        print(key,image.width(),image.height(),flush=True)
    # Regenerate picker previews for all installed textiles.
    from rug import DESIGNS
    swatches = args.folder/'swatches'
    swatches.mkdir(exist_ok=True)
    for design in DESIGNS:
        source = args.folder/(design+'.png')
        if source.is_file():
            sample = QImage(str(source)).scaled(192,128,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
            if not sample.save(str(swatches/(design+'.jpg')), quality=92):
                raise OSError('Could not save the swatch for ' + design)
