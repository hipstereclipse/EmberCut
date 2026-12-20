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
