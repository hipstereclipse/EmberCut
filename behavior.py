"""A data-only scene score. A project cannot supply FFmpeg expressions or scripts."""
from pathlib import Path
import math
try:
    from . import atelier, nature
except ImportError:
    import atelier, nature
from collections import defaultdict

ROOT=Path(__file__).resolve().parent
LIB=ROOT/'library'
ART=LIB/'props'
# Keep this order in sync with the native light filter's material slots.
MANTELS={'timber':'hickory','marble':'cherry','walnut':'cedar',
         'verdigris':'birch','rocaille':'cherry','dragonoak':'oak',
         'artdeco':'hickory','delft':'birch','alhambra':'cedar'}
HEARTHS=('stone','gothic','lodge','inset',*MANTELS)
INSET_WOOD='tavern'
# New textures share the geometry, fracture positions and fallback movies of
# a matching stack. Each still needs its own material slot in firelight.cpp.
LOG_SHAPES=('oak','birch','pine')
PHOTO_WOODS={'hickory':'oak','cherry':'birch','cedar':'pine'}
FIREWOOD=(*LOG_SHAPES,*PHOTO_WOODS)
FUEL=(*LOG_SHAPES,'embers',*PHOTO_WOODS)
WOOD={'default':'Original fire','birch':'White birch','oak':'Split oak','pine':'Pine kindling',
      'hickory':'Shagbark hickory','cherry':'Black cherry','cedar':'Red cedar',
      'embers':'Glowing embers','tavern':'Iron grate · filmed','empty':'Unlit hearth'}
SMOKE={'none':'Off','wisp':'Fine wisps','draft':'Side draft','billow':'Rolling smoke',
       'updraft':'Hot updraft','smoulder':'Low smoulder'}
# Outer flame and hot inner sheet. Use the same swatches in the editor and
# renderer. Natural leaves the native fire's radiance curve untouched.
FLAMES={
    'natural': ('Natural amber', '#ff610e', '#ffda54'),
    'blue': ('Blue', '#344fe3', '#56b3ff'),
    'green': ('Green', '#0e9980', '#9df951'),
    'violet': ('Violet', '#6046c6', '#c080eb'),
    'crimson': ('Crimson', '#c52527', '#ff7650'),
    'aurora': ('Aurora', '#6046c6', '#39d6ae'),
}

def flame_color(c):
    key=(c.get('burn') or c).get('flame_color',c.get('flame_color'))
    return key if isinstance(key,str) and key in FLAMES else 'natural'
CAT={'breathing':'Sleeping','ear-flick':'Ear twitch','tail-flick':'Tail flick','nestle':'Nestle'}
WIND={'calm':'Gentle air','gust':'Gust'}
BOTANICAL=('flowers','evergreen','curtain','cloth')
MOTION={'rest':'Stay in place','float':'Rise and settle','sway':'Sway sideways','drift':'Small oval',
        'lift':'Lift and return','pulse':'Breathe light'}
def states(c):
    key=c.get('prop')
    if key in nature.ITEMS:return nature.states(key)
    if key in atelier.ITEMS:return atelier.states(key)
    if key in HEARTHS and not c.get('burn'):return WOOD
    if key=='cat':return CAT
    if key in BOTANICAL:return WIND
    return {'default':'Original','still':'Hold still'} if key in ('beeswax','candlestick') else {'default':'Original'}

def initial(c):
    choices=states(c)
    return c.get('wood') if c.get('wood') in choices else next(iter(choices))

def fire_state(c,state):
    """Resolve the original fire without changing the saved action."""
    if state=='default' and not c.get('burn'):
        key=c.get('prop')
        return INSET_WOOD if key=='inset' else MANTELS.get(key,state)
    return state

def surround(key):
    return ROOT/'hearth'/(key+'.png') if key in MANTELS else ART/(key+'-empty.png')

def texture_path(wood):
    folder=ROOT/'hearth' if wood in PHOTO_WOODS else ART/'source'
    return folder/(wood+'.png')

def log_shape(wood):
    return PHOTO_WOODS.get(wood,wood)

def select_file(key,state):
    if key=='cat' and state in CAT:return LIB/'animals'/(state+'.mov')
    if key in BOTANICAL and state in WIND:return LIB/'breeze'/(key+'-'+state+'.mov')
    if key in ('beeswax','candlestick') and state=='still':return ART/(key+'.png')

def program(c):
    opts=states(c)
    result=[]
    for row in c.get('program',[])[:12]:
        result.append(dict(state=row['state'] if row.get('state') in opts else initial(c),
            effect=row['effect'] if row.get('effect') in MOTION else 'rest',
            amount=max(0,min(100,int(row.get('amount',40)))),
            cycles=max(1,min(60,int(row.get('cycles',1))))))
    return result or [dict(state=initial(c),effect='rest',amount=40,cycles=1)]

def time_in(c,seconds):
    return c.get('offset',0)+max(0,seconds-c['start'])*c.get('speed',1)

def action_at(c,seconds):
    rows=program(c)
    if atelier.enabled(c) and c.get('cues'):
        try:
            from . import prop_cues
        except ImportError:
            import prop_cues
        cue=prop_cues.active(c,time_in(c,seconds))
        if cue:
            rows=[dict(r,state=cue['state']) for r in rows]
    pos=time_in(c,seconds)%(sum(r['cycles'] for r in rows)*6)
    for r in rows:
        pos-=r['cycles']*6
        if pos<0:return r
    return rows[0]

def burn_times(burn):
    """Boundaries on the source clock. Keep both durations for reversible starts."""
    times=[0.]
    for key in ('ignite','blaze','collapse','coals','cool'):
        t=float(burn[key])
        if not math.isfinite(t) or not 0<t<=43200:raise ValueError('Invalid burn schedule')
        times.append(times[-1]+t)
    if burn.get('skip_ignite') is True:
        times[1]=0.  # Full blaze absorbs ignition without moving any later boundaries.
    return times

def smolder_time(burn):
    """Optional flameless part of ignition. Older scores rise immediately."""
    if burn.get('skip_ignite') is True:
        return 0.
    try:
        seconds=float(burn.get('smolder',0))
    except (TypeError,ValueError,OverflowError):
        return 0.
    ignite=float(burn['ignite'])
    return seconds if math.isfinite(seconds) and 0<seconds<ignite else 0.

# Each pair is a fraction of the collapse interval and an impact strength.
# Positions correspond to the numbered pieces of each wood texture in hearth.hpp.
_IMPACTS={
    'oak':   ((.16,.59),(.37,.68),(.28,.78),(.56,1.),(.72,.87)),
    'birch': ((.17,.58),(.34,.67),(.68,.89),(.50,.94)),
    'pine':  ((.54,.80),(.72,.69),(.39,.91),(.16,.60),(.28,.48)),
}

def break_events(burn):
    """One common clock for the moving log pieces and their stereo impacts."""
    start,stop=burn_times(burn)[2:4]
    return sorted((start+(stop-start)*fraction,piece,force)
                  for piece,(fraction,force) in enumerate(_IMPACTS[log_shape(burn['wood'])],1))

def burn_stage(c,seconds):
    t=time_in(c,seconds)
    b=c['burn']
    return next((index for index,end in enumerate(burn_times(b)[1:]) if t<end),5)

def files(c,action=None,*,native=False):
    """Yield locally known assets with optional timing instructions."""
    key=c.get('prop')
    if key not in HEARTHS:
        alt=select_file(key,(action or {}).get('state',initial(c)))
        yield str(alt or c.get('path','')),{}
        return
    burn=c.get('burn') or {}
    wood=(action or {}).get('state',initial(c))
    if wood not in WOOD:wood='default'
    wood=fire_state(c,wood)
    # An insert uses the existing firebox in the room photograph. All fuel,
    # light and smoke plates still share the same 960-square coordinates.
    if key!='inset' and (burn or wood!='default'):
        yield str(surround(key)),{}
    # The native fire pass supplies its own fuel and smoke. Retain original
    # surround footage, empty hearths and the filmed grate in mixed programs.
    if native and (burn or wood in FUEL):
        return
    if burn:
        if burn['wood'] not in FIREWOOD:raise ValueError('Choose a type of firewood')
        wood=log_shape(burn['wood'])
        _,a,b,d,e,f=burn_times(burn)
        cold=burn.get('end')=='cold'
        intensity=max(.1,min(1.5,float(burn.get('intensity',1))))
        # A slow, one-way change in the solids plus independently timed light.
        yield str(ART/(wood+'-burn.mov')),{'retime':(a,b,d,e),'dim':(e,f) if cold else None}
        smolder=smolder_time(burn)
        yield str(ART/(wood+'-light.mov')),{'ramp':(smolder,a,b,d),'gain':min(1,intensity*.88),'flux':1}
        if intensity>.52:
            yield str(ART/(wood+'-light.mov')),{'ramp':(smolder+(a-smolder)*.31,a+(b-a)*.4,b,d-(d-b)*.48),
                    'gain':(intensity-.52)*.45,'secondary':True,'flux':2}
        yield str(ART/'embers.mov'),{'ramp':(b,d,e,f) if cold else (b,d,None,None),'gain':.86}
    elif wood=='default':yield c['path'],{}
    elif wood!='empty':yield str(ART/(log_shape(wood)+'.mov')),{}
    obj=burn or c
    smoke=obj.get('smoke')
    if not native and smoke in SMOKE and smoke!='none':
        args={'gain':max(0,min(1,float(obj.get('density',.55))))}
        if burn:args['ramp']=(0,min(4,a),d,e)
        if args['gain']:yield str(LIB/'smoke'/(smoke+'.mov')),args

def instances(c,*,native=False):
    """Combine repeated cues so each distinct stream only needs one decoder."""
    if c.get('animal_path') and nature.placeable(c):
        yield c,dict(effect='rest',strength=0,nature_state='walk')
        return
    rows=program(c)
    total=6*sum(row['cycles'] for row in rows)
    periods=defaultdict(list)
    cursor=0
    for row in rows:
        # The object filter reads all states from one score. Only separate
        # spatial motions still require different overlay expressions.
        state=initial(c) if atelier.enabled(c) else row['state']
        key=(state,row['effect'],row['amount'] if row['effect']!='rest' else 0)
        end=cursor+row['cycles']*6
        periods[key].append((cursor,end))
        cursor=end
    for (state,effect,amount),ranges in periods.items():
        for path,instructions in files(c,dict(state=state),native=native):
            options=dict(instructions,effect=effect,strength=amount/100)
            if nature.enabled(c):options['nature_state']=state
            if len(periods)>1:options.update(period=total,ranges=ranges)
            yield dict(c,path=path),options
