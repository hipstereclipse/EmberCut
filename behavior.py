"""A data-only scene score. A project cannot supply FFmpeg expressions or scripts."""
from pathlib import Path
import math
from collections import defaultdict

LIB=Path(__file__).resolve().parent/'library'
ART=LIB/'props'
HEARTHS=('stone','gothic','lodge','inset')
INSET_WOOD='tavern'
WOOD={'default':'Original fire','birch':'White birch','oak':'Split oak','pine':'Pine kindling',
      'embers':'Glowing embers','tavern':'Iron grate · filmed','empty':'Unlit hearth'}
SMOKE={'none':'Off','wisp':'Fine wisps','draft':'Side draft','billow':'Rolling smoke',
       'updraft':'Hot updraft','smoulder':'Low smoulder'}
CAT={'breathing':'Sleeping','ear-flick':'Ear twitch','tail-flick':'Tail flick','nestle':'Nestle'}
WIND={'calm':'Gentle air','gust':'Gust'}
BOTANICAL=('flowers','evergreen','curtain','cloth')
MOTION={'rest':'Stay in place','float':'Rise and settle','sway':'Sway sideways','drift':'Small oval',
        'lift':'Lift and return','pulse':'Breathe light'}
def states(c):
    key=c.get('prop')
    if key in HEARTHS and not c.get('burn'):return WOOD
    if key=='cat':return CAT
    if key in BOTANICAL:return WIND
    return {'default':'Original','still':'Hold still'} if key in ('beeswax','candlestick') else {'default':'Original'}

def initial(c):
    choices=states(c)
    return c.get('wood') if c.get('wood') in choices else next(iter(choices))

def fire_state(c,state):
    """Resolve an insert's original fire without changing its saved action."""
    if c.get('prop')=='inset' and state=='default' and not c.get('burn'):
        return INSET_WOOD
    return state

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
    pos=time_in(c,seconds)%(sum(r['cycles'] for r in rows)*6)
    for r in rows:
        pos-=r['cycles']*6
        if pos<0:return r
    return rows[0]

def burn_times(burn):
    times=[0.]
    for key in ('ignite','blaze','collapse','coals','cool'):
        t=float(burn[key])
        if not math.isfinite(t) or not 0<t<=43200:raise ValueError('Invalid burn schedule')
        times.append(times[-1]+t)
    return times

def burn_stage(c,seconds):
    t=time_in(c,seconds)
    b=c['burn']
    return next((index for index,end in enumerate(burn_times(b)[1:]) if t<end),5)

def files(c,action=None):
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
        yield str(ART/(key+'-empty.png')),{}
    if burn:
        wood=burn['wood']
        if wood not in ('oak','pine','birch'):raise ValueError('Choose a type of firewood')
        _,a,b,d,e,f=burn_times(burn)
        cold=burn.get('end')=='cold'
        intensity=max(.1,min(1.5,float(burn.get('intensity',1))))
        # A slow, one-way change in the solids plus independently timed light.
        yield str(ART/(wood+'-burn.mov')),{'retime':(a,b,d,e),'dim':(e,f) if cold else None}
        yield str(ART/(wood+'-light.mov')),{'ramp':(0,a,b,d),'gain':min(1,intensity*.88),'flux':1}
        if intensity>.52:
            yield str(ART/(wood+'-light.mov')),{'ramp':(a*.31,a+(b-a)*.4,b,d-(d-b)*.48),
                    'gain':(intensity-.52)*.45,'secondary':True,'flux':2}
        yield str(ART/'embers.mov'),{'ramp':(b,d,e,f) if cold else (b,d,None,None),'gain':.86}
    elif wood=='default':yield c['path'],{}
    elif wood!='empty':yield str(ART/(wood+'.mov')),{}
    obj=burn or c
    smoke=obj.get('smoke')
    if smoke in SMOKE and smoke!='none':
        args={'gain':max(0,min(1,float(obj.get('density',.55))))}
        if burn:args['ramp']=(0,min(4,a),d,e)
        if args['gain']:yield str(LIB/'smoke'/(smoke+'.mov')),args

def instances(c):
    """Combine repeated cues so each distinct stream only needs one decoder."""
    rows=program(c)
    total=6*sum(row['cycles'] for row in rows)
    periods=defaultdict(list)
    cursor=0
    for row in rows:
        key=(row['state'],row['effect'],row['amount'] if row['effect']!='rest' else 0)
        end=cursor+row['cycles']*6
        periods[key].append((cursor,end))
        cursor=end
    for (state,effect,amount),ranges in periods.items():
        for path,instructions in files(c,dict(state=state)):
            options=dict(instructions,effect=effect,strength=amount/100)
            if len(periods)>1:options.update(period=total,ranges=ranges)
            yield dict(c,path=path),options
