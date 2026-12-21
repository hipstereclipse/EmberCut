"""Editable winter scene. Prop geometry is shared by the preset and layer palette."""
from util import LIB,baseproject
import behavior
import flight
import atelier
import nature

ART=LIB/'props'
# Positions are relative to the 16:9 stage. Each group shares a baseline.
STYLES=[
    ('stone','Yule hearth','Fireplace',.458,.245,.506),
    ('gothic','Gothic hearth','Fireplace',.458,.245,.506),
    ('beeswax','Beeswax & brass','Candle',.104,.693,.692),
    ('candlestick','Crimson taper','Candle',.104,.693,.692),
    ('lodge','Granite lodge','Fireplace',.458,.237,.502),
    ('cat','Sleeping ginger cat','Animal',.186,.416,.897),
    ('timber','Chestnut & brick','Fireplace',.458,.245,.506),
    ('marble','Calacatta marble','Fireplace',.458,.245,.506),
    ('walnut','Walnut & tile','Fireplace',.458,.245,.506),
    ('curtain','Velvet curtain','Curtain',.228,.938,.38),
    ('cloth','Sheer linen','Curtain',.219,.927,.374),
    ('evergreen','Christmas fir','Plant',.176,.483,.635),
    ('flowers','Winter bouquet','Plant',.155,.598,.641),
    ('books','Books & pocket watch','Tabletop',.115,.761,.725),
    ('lantern','Brass lantern','Tabletop',.140,.622,.647),
    ('kettle','Copper kettle','Tabletop',.109,.756,.7),
    ('logs','Willow log basket','Floor',.143,.079,.796),
    ('gifts','Wrapped presents','Floor',.167,.47,.828),
    ('inset','Firebox insert','Fireplace',.458,.5,.5),
    *flight.STYLES,
    ('verdigris','Verdigris iris','Fireplace',.458,.245,.506),
    ('rocaille','Gilded rococo','Fireplace',.458,.245,.506),
    ('dragonoak','Dragon oak','Fireplace',.458,.245,.506),
    ('artdeco','Deco sunburst','Fireplace',.458,.245,.506),
    ('delft','Delft blue','Fireplace',.458,.245,.506),
    ('alhambra','Alhambra lace','Fireplace',.458,.245,.506),
]
def asset(key):
    if key in nature.ITEMS:return nature.asset(key)
    if key in atelier.ITEMS:return atelier.asset(key)
    if key in flight.MOTIONS:return flight.ART/(key+'.png')
    if key=='inset':return ART/(behavior.INSET_WOOD+'.mov')
    if key in behavior.MANTELS:return behavior.surround(key)
    if key in behavior.HEARTHS or key in ('beeswax','candlestick'):return ART/(key+'.mov')
    if key=='cat':return LIB/'animals/breathing.mov'
    if key in behavior.BOTANICAL:return LIB/'breeze'/(key+'-calm.mov')
    return ART/'source'/(key+'.png')
def catalog():
    return [dict(id=key,name=name,group=group,path=str(asset(key)),
                 preview=str(asset(key).with_suffix('.png')),w=w,x=x,y=y)
            for key,name,group,w,x,y in STYLES] + list(nature.catalog()) + list(atelier.catalog())

def relightable(c):
    """Plain prop artwork that takes a light level from the shared gain curve.

    Nature and atelier objects apply their own light, sky objects glow on
    their own, and a fitted mantel wall is passed on as an image layer.
    """
    return (c.get('layer') == 'prop' and isinstance(c.get('prop'), str)
            and not nature.placeable(c) and not atelier.enabled(c) and not flight.enabled(c))


def _level(value, default):
    import math
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return max(0., min(1.5, value)) if math.isfinite(value) else default


def exposure(c):
    """The Light value for any prop, as the inspector shows it."""
    if nature.placeable(c):
        return max(nature.tint(c))
    return _level(c.get('exposure'), .9 if atelier.enabled(c) else 1.)


def gain(c):
    """The gain for a plain prop, or None if the artwork is unchanged.

    Projects saved before props had a Light setting render unchanged.
    """
    if not relightable(c) or 'exposure' not in c:
        return None
    level = round(_level(c['exposure'], 1.), 3)
    return None if level == 1 else level


def match_light(c, background):
    """Sample the picture under any prop, on the scale its Light control uses."""
    level = nature.match_light(c, background)
    if nature.placeable(c) or atelier.enabled(c):
        return level
    # Nature and atelier objects sit at .9 in a typical room. Plain artwork
    # is already lit, so the same room keeps it at 100%.
    return round(min(1.5, level/.9), 2)


# Dim or brighten the body of the artwork, but leave flames, glints and lit
# windows close to their own brightness: the gain fades out toward white.
# For a gain of up to 1.5 the curve keeps rising, so no banding appears.
def curve(level):
    """The FFmpeg filter for the same curve that relight() applies."""
    k = f'{level:.4f}'.rstrip('0').rstrip('.')
    expr = f'val*{k}^(1-(val/255)^2)'
    return f'lutrgb=r={expr}:g={expr}:b={expr}'


def relight(image, level):
    """Apply the gain curve to a QImage preview and return a new image."""
    if level is None or image.isNull():
        return image
    import numpy as np
    from PySide6.QtGui import QImage
    x = np.arange(256, dtype=np.float64)/255
    table = np.clip(np.rint(255*x*level**(1-x*x)), 0, 255).astype(np.uint8)
    lit = image.convertToFormat(QImage.Format_RGBA8888)
    if lit is image:
        lit = QImage(image)
    pixels = np.frombuffer(lit.bits(), dtype=np.uint8).reshape(lit.height(), lit.bytesPerLine())
    rgba = pixels[:, :lit.width()*4].reshape(lit.height(), lit.width(), 4)
    rgba[:, :, :3] = table[rgba[:, :, :3]]
    return lit


def default_actions(key):
    if key in atelier.ITEMS or key in nature.ITEMS:return behavior.program(dict(prop=key))
    if key=='cat':
        return [dict(state=s,cycles=n,effect='rest',amount=40) for s,n in (
            ('breathing',4),('ear-flick',1),('breathing',8),('tail-flick',1),('breathing',6),('nestle',1))]
    if key in behavior.BOTANICAL:
        return [dict(state=s,cycles=n,effect='rest',amount=40) for s,n in (
            ('calm',5),('gust',1),('calm',8),('gust',2))]
    return []

def winter_scene(start=0,duration=None,cabin=False):
    duration=duration or (288 if cabin else 480)
    project=baseproject('Alpine cabin' if cabin else 'Winter chamber')
    room=str(ART/('cabin.mp4' if cabin else 'room.mp4'))
    fire=str(LIB/'recordings'/('cabin-embers.flac' if cabin else 'quiet-hearth.flac'))
    project['description']=('A wood fire burns in an alpine cabin as snow drifts over the lake.' if cabin else
        'Snow falls beyond a castle window as candlelight and a crackling wood fire warm the stone chamber.')+(
        ' Created with AI-assisted artwork, animated flames and a real stereo fire recording.')
    project['tags']='snowfall, fireplace, cabin ambience, winter, cozy' if cabin else 'winter, medieval, Christmas, snow, fireplace'
    project.update(media=[room,fire],clips=[
        dict(track='V1',name=project['title'],start=start,duration=duration,path=room,room='cabin' if cabin else 'room'),
        dict(track='A1',name='Cabin Embers' if cabin else 'Quiet Hearth',bed=True,path=fire,start=start,duration=duration)])
    lookup={p['id']:p for p in catalog()}
    for key in ('lodge' if cabin else 'stone','beeswax','cat'):
        p=lookup[key]
        if key=='beeswax' and cabin:p.update(x=.738,y=.688,w=.131)
        project['clips'].append(dict(track='T1',layer='prop',prop=p['id'],name=p['name'],
            start=start,duration=duration,path=p['path'],opacity=1.,rotation=0.,x=p['x'],y=p['y'],w=p['w'],
            program=default_actions(key)))
    project['clips'][2].update(wood='oak' if cabin else 'pine',smoke='wisp',density=.53)
    return project
