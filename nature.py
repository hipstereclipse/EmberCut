"""Shared animal and seasonal plant library. Motion runs on the six-second prop clock."""
from functools import lru_cache
from pathlib import Path

if __package__:
    from . import botany, wildlife
else:
    import botany, wildlife

ITEMS = {**wildlife.ITEMS, **botany.ITEMS}
SEASONS = botany.SEASONS


def enabled(clip):
    return clip.get('layer') == 'prop' and clip.get('prop') in ITEMS


def placeable(clip):
    return enabled(clip) or (clip.get('layer') == 'prop' and clip.get('prop')=='cat')


def seasonal(key):
    return key in botany.ITEMS


def outside(clip):
    return clip.get('outside') is True and clip.get('layer') in ('image','prop','text')


def belongs(clip,base):
    owner=clip.get('outside_scene')
    return not outside(clip) or not owner or bool(base and base.get('scene_id')==owner)


def masked(base):
    return bool(base and (base.get('window_panes') or glass(base)))


def contains(base,x,y):
    if not masked(base):return True
    if not 0<=x<1 or not 0<=y<1:return False
    return mask(base,960,540).pixelColor(int(x*960),int(y*540)).alpha()>100


def sky(image,clip,base,seconds):
    import flight
    from PySide6.QtGui import QPainter
    matte=layer_mask(base,clip,seconds,image.width(),image.height())
    if not matte:return flight.paint(image,clip,seconds)
    sky=image.copy()
    pose=flight.paint(sky,clip,seconds)
    if pose:
        with QPainter(sky) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            painter.drawImage(0,0,matte)
        with QPainter(image) as painter:
            painter.drawImage(0,0,sky)
    return pose


def source(key):
    return botany if seasonal(key) else wildlife


def states(key):
    return source(key).states(key)


def asset(key):
    return source(key).asset(key)


def frame(key, state, seconds, width=480, season='summer'):
    choices = states(key)
    if state not in choices:
        state = next(iter(choices))
    if seasonal(key):
        return botany.frame(key, state, seconds, width, season if season in SEASONS else 'summer')
    from PySide6.QtGui import QImage, QPainter
    animal = wildlife.frame(key, state, seconds, width)
    result = QImage(_shadow(key,animal.width(),animal.height()))
    with QPainter(result) as p:
        p.drawImage(0,0,animal)
    return result.convertToFormat(QImage.Format_RGBA8888)


@lru_cache(maxsize=48)
def _shadow(key,w,h):
    """Soft contact at the body, paws, hooves or waterline, in animal coordinates."""
    from PySide6.QtCore import Qt, QPointF
    from PySide6.QtGui import QImage,QPainter,QRadialGradient,QColor
    name=key.removeprefix('wildlife-')
    y=ITEMS[key]['ground']
    # Centre, ground level, radii and opacity of each contact.
    shapes = {
        'deer':[(.61,.916,.38,.046,57),*((x,.922,.065,.014,118) for x in (.397,.535,.69,.854))],
        'robin':[(.37,.909,.17,.021,110)],
        'owl':[(.50,.927,.32,.024,135)],
        'dog':[(.50,.895,.50,.100,116),(.36,.925,.34,.048,120)],
        'rabbit':[(.55,y,.34,.058,145)],
        'fox':[(.55,.905,.45,.078,148),(.26,.902,.22,.037,144)],
        'squirrel':[(.43,y,.33,.056,142)],
        'mallard':[(.46,.84,.41,.075,93)],
    }
    out=QImage(w,h,QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    with QPainter(out) as p:
        for x,y,rx,ry,alpha in shapes.get(name,[(.5,y,.32,.05,110)]):
            gradient=QRadialGradient(QPointF(0,0),1.)
            for t,v in ((0,1),(.4,.73),(.82,.095),(1.,0)):
                gradient.setColorAt(t,QColor(8,13,19,round(alpha*v)))
            p.save()
            p.translate(x*w,y*h)
            p.scale(rx*w,ry*h)
            p.fillRect(-1,-1,2,2,gradient)
            p.restore()
    return out


@lru_cache(maxsize=30)
def _poster(key, state, tick, width, season):
    return frame(key, state, tick/24, width, season)


def poster(clip, seconds, width=384):
    if __package__:
        from . import behavior
    else:
        import behavior
    if clip.get('animal_path'):
        import animal_routes
        walking=animal_routes.image(clip,seconds,width)
        if walking is not None:return walking
    tick = int(24*behavior.time_in(clip, seconds)) % 144
    state=behavior.action_at(clip, seconds)['state']
    if clip['prop']=='cat':
        from PySide6.QtGui import QImage
        im=QImage(str(behavior.select_file('cat',state).with_suffix('.png')))
    else:
        im=_poster(clip['prop'], state, tick, width, clip.get('season','summer'))
    return im.mirrored(True,False) if clip.get('flip_subject') else im


def natural(key):
    if not seasonal(key) and hasattr(wildlife, 'natural'):
        return wildlife.natural(key)
    a,b,c = tuple(states(key))[:3]
    return [dict(state=s,cycles=n,amount=40,effect='rest') for s,n in
            ((a,3),(b,1),(a,2),(c,1),(a,4),(c,1))]


def catalog():
    for key, item in ITEMS.items():
        path = str(asset(key))
        w = item['w']
        group = item['group'] if seasonal(key) else 'Animal'
        yield dict(item, id=key, path=path, preview=path, thumbnail=path, group=group,
                   room='Outdoors', tags=item.get('tags','') + ' outside window garden nature ' +
                   ('seasons trees leaves spring summer fall autumn winter' if seasonal(key)
                    else 'wildlife creature animal pet'),
                   animations=list(states(key).values()), x=.32,
                   y=max(.25, .92-.46*w*item['aspect']*16/9))


def glass(base):
    """A built-in window plate or classic room. Never derive a file from user text."""
    if not base:
        return None
    if __package__:
        from . import scenery
    else:
        import scenery
    scene = scenery.spec_for(base)
    key = None
    if scene and scene.windows:
        key = scene.key
    elif base.get('room') in ('room','cabin'):
        key = base['room']
    else:
        path = Path(base.get('path') or '')
        if path.parent == Path(__file__).parent/'library'/'props' and path.stem in ('room','cabin'):
            key = path.stem
    if key:
        return Path(__file__).parent/'window'/'mattes'/(key+'.png')


def picture(project, seconds):
    from window_pick import top_picture
    i = top_picture(project, seconds)
    return project['clips'][i] if i >= 0 else None


@lru_cache(maxsize=12)
def _mask(path, flip, width, height):
    from PySide6.QtGui import QImage
    from PySide6.QtCore import Qt
    # The glass is opaque white and the walls fully transparent.
    image = QImage(str(path))
    if image.isNull():
        raise ValueError('Missing Embercut window matte.')
    if flip:
        image = image.mirrored(True, False)
    image = image.scaled(width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    from PySide6.QtGui import QPainter
    matte = QImage(image.size(),QImage.Format_ARGB32_Premultiplied)
    matte.fill(Qt.white)
    matte.setAlphaChannel(image)
    mask = QImage(width,height,QImage.Format_ARGB32_Premultiplied)
    mask.fill(Qt.transparent)
    with QPainter(mask) as p:
        p.drawImage((width-matte.width())//2,(height-matte.height())//2,matte)
    return mask


@lru_cache(maxsize=10)
def pane_mask(panes,width,height):
    from PySide6.QtGui import QPainter,QImage
    from PySide6.QtCore import Qt,QRectF
    matte=QImage(width,height,QImage.Format_ARGB32_Premultiplied)
    matte.fill(Qt.transparent)
    with QPainter(matte) as brush:
        brush.setRenderHint(QPainter.Antialiasing)
        for x,y,w,h in panes:
            brush.fillRect(QRectF(x*width,y*height,w*width,h*height),Qt.white)
    return matte


def mask(base, width, height):
    if base and base.get('window_panes'):
        return pane_mask(tuple(map(tuple,base['window_panes'])),width,height)
    path = glass(base)
    return _mask(path, bool(base.get('mirror')), width, height) if path else None


def place(clip, base, aspect=16/9):
    """Find a wide unobstructed patch of glass with space for the subject."""
    import numpy as np
    height=max(2,round(480/max(.2,aspect)))
    matte = mask(base, 480, height)
    if not matte:
        return {}
    pixels = np.frombuffer(matte.constBits(), dtype=np.uint8).reshape(height,480,4)[:,:,3] > 128
    y,x = np.nonzero(pixels)
    if not len(x):
        return {}
    item=ITEMS.get(clip.get('prop'), dict(w=clip.get('w',.186),aspect=.5,group='Animal'))
    tree=item.get('group')=='Tree'
    # Prefer a lower pane and move the roots behind the sill.
    w = max(8, min(round((x.max()-x.min())*(.76 if tree else .32)),
                   round((y.max()-y.min())*(1.15 if tree else .4)/item['aspect']),
                   round(item['w']*480)))
    h = max(6, round(w*item['aspect']))
    probe_h = max(4, round(h*(.7 if tree else .86)))
    sat=np.pad(pixels,((1,0),(1,0))).cumsum(0,dtype=int).cumsum(1,dtype=int)
    area=sat[probe_h:,w:]-sat[:-probe_h,w:]-sat[probe_h:,:-w]+sat[:-probe_h,:-w]
    if clip.get('prop') in ('ufo','meteor','sky-lantern') or not clip.get('prop'):
        ideal_x=(x.mean()-w/2)
        ideal_y=(y.min()+.4*(y.max()-y.min())-h/2)
        score=area/(1+((np.arange(area.shape[0])[:,None]-ideal_y)/height)**2+
                    ((np.arange(area.shape[1])[None,:]-ideal_x)/480)**2)
    else:
        score=area*(1+np.arange(area.shape[0])[:,None]/720)
    j,i=np.unravel_index(int(score.argmax()),score.shape)
    return dict(x=float(i+w/2)/480, y=min(.99,float(j+h/2)/height), w=w/480)


def tint(c):
    """Keep local color in the shadows, with cooler reflected light behind glass."""
    import math
    if c.get('prop')=='cat' and not outside(c) and 'exposure' not in c:
        return (1.,1.,1.)
    try:
        amount=float(c.get('exposure',.76 if outside(c) else .9))
    except (ValueError,TypeError):
        amount=.9
    amount=max(0.,min(1.5,amount)) if math.isfinite(amount) else .9
    return (amount*.89,amount*.96,amount) if outside(c) else (amount,amount*.96,amount*.9)


def lit(c, seconds, width=384):
    from PySide6.QtGui import QImage
    import numpy as np
    image=poster(c, seconds, width).convertToFormat(QImage.Format_RGBA8888)
    pixels=np.frombuffer(image.bits(),dtype=np.uint8).reshape(image.height(),image.width(),4)
    pixels[:,:,:3]=np.minimum(255,pixels[:,:,:3]*np.asarray(tint(c),dtype=np.float32))
    return image


def layer_mask(base,c,seconds,width,height):
    if not outside(c) or not base:return None
    matte=mask(base,width,height)
    if base.get('foreground_masks'):
        import occlusion
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage,QPainter
        regions=[r for r in base['foreground_masks'] if occlusion.hidden(r,c,seconds,width/height)]
        if regions:
            if matte:matte=matte.copy()
            else:
                matte=QImage(width,height,QImage.Format_ARGB32_Premultiplied)
                matte.fill(Qt.white)
            with QPainter(matte) as p:
                p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
                for region in regions:p.drawImage(0,0,occlusion.mask(region,width,height))
    return matte


def draw(image, c, base, tx, rect, art, opacity, seconds=0.):
    """Match the timeline's glass cutout in still previews and during a drag."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    matte=layer_mask(base,c,seconds,image.width(),image.height())
    layer=image
    if matte:
        layer=QImage(image.size(),QImage.Format_ARGB32_Premultiplied)
        layer.fill(Qt.transparent)
    with QPainter(layer) as p:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setTransform(tx)
        p.setOpacity(opacity)
        p.drawImage(rect,art)
        if matte:
            p.resetTransform()
            p.setOpacity(1.)
            p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            p.drawImage((image.width()-matte.width())//2,(image.height()-matte.height())//2,matte)
    if matte:
        with QPainter(image) as p:
            p.drawImage(0,0,layer)


def placement(clip, base, outdoors):
    fields=dict(outside=outdoors)
    if outdoors:
        fields.update(place(clip,base))
    return fields


def resize(clip, width, ratio):
    """Keep paws, waterline and roots fixed while a centered sprite changes size."""
    import math
    item=ITEMS.get(clip['prop'],dict(aspect=.5,ground=.94))
    rise=(clip['w']-width)*item['aspect']*(item.get('ground',.965)-.5)
    a=math.radians(clip.get('rotation',0))
    return dict(x=min(1.,max(0.,clip['x']-rise*math.sin(a))),
                y=min(1.,max(0.,clip['y']+rise*ratio*math.cos(a))))


def match_light(clip, background):
    """Sample the local illumination of the clean frame underneath the object."""
    if background.isNull():
        return .76 if outside(clip) else .9
    import numpy as np
    from PySide6.QtGui import QImage
    width,height=background.width(),background.height()
    x,y=clip['x']*width,clip['y']*height
    size=max(6,min(width*.3,clip['w']*width*.52))
    patch=background.copy(round(x-size),round(y-size*.64),round(size*2),round(size*1.28))
    patch=patch.convertToFormat(QImage.Format_RGBA8888)
    rgb=np.frombuffer(patch.constBits(),dtype=np.uint8).reshape(-1,4)
    rgb=rgb[rgb[:,3]>64,:3]
    if len(rgb)==0:
        return .9
    y=np.percentile(rgb@np.array([.2126,.7152,.0722]),65)
    return round(float(min(1.18, .44+.0042*y)),2)
