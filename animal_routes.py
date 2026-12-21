"""Animal tracks in screen space. Control points pin the animal's feet to the ground."""
from copy import deepcopy
from math import hypot
from functools import lru_cache
import motion
import nature

FINISH=('Hold','Fade away','Repeat','Return')
PRESETS=('Wander','Enter from left','Enter from right','Cross frame','Exit left','Exit right','To the horizon','From the horizon')


def available(c):
    return nature.placeable(c) and not nature.seasonal(c.get('prop'))


def active(c):
    return bool(c.get('animal_path') and available(c))


def validate(c):
    track=c.get('animal_path')
    if track is None:return
    def number(n,lo,hi):
        return type(n) in (int,float) and lo<=n<=hi
    if (not available(c) or not isinstance(track,dict) or track.get('finish') not in FINISH
            or not number(track.get('start'),0,86400) or not number(track.get('duration'),.001,86400)
            or not number(track.get('pace'),.2,4) or type(track.get('smooth')) is not bool
            or not isinstance(track.get('points'),list) or not 2<=len(track['points'])<=14):
        raise ValueError('Invalid animal path. Choose a new route.')
    if not number(track.get('aspect',16/9),.003,257):
        raise ValueError('Invalid path aspect ratio.')
    for row in track['points']:
        if not (isinstance(row,list) and len(row)==3 and number(row[0],-.5,1.5)
                and number(row[1],-.5,1.5) and number(row[2],.01,2.)):
            raise ValueError('Invalid animal waypoint.')


def translate(c,values):
    for k,axis in enumerate(('x','y')):
        if axis not in values:continue
        diff=values[axis]-c.get(axis,.5)
        for point in c['animal_path']['points']:
            point[k]=min(1.5,max(-.5,point[k]+diff))


def ground(c,aspect):
    item=nature.ITEMS.get(c.get('prop'),dict(aspect=.5,ground=.94))
    return c.get('w',.15)*aspect*item['aspect']*(item['ground']-.5)


def preset(c,aspect,kind):
    rise=ground(c,aspect)
    x=max(.05,min(.95,c.get('x',.5)))
    y=min(.98,max(.1,c.get('y',.6)+rise))
    dist=min(.34,c.get('w',.15)*.6+.025)
    left=[-dist,y,1.]
    right=[1+dist,y,1.]
    pos=[x,y,1.]
    far=[max(.1,min(.9,x+(.23 if x<.5 else -.23))),max(.07,y-.36),.04]
    near=[x,y,1.]
    mid=[.57*x+.43*far[0],.51*y+.49*far[1],.52]
    points={
        'Enter from left':[left,pos],
        'Enter from right':[right,pos],
        'Exit left':[pos,left],
        'Exit right':[pos,right],
        'Cross frame':[left,[.54,max(.05,y-.06),.85],right],
        'To the horizon':[near,mid,far],
        'From the horizon':[far,mid,near],
        'Wander':[pos,[max(.08,x-.26),max(.1,y-.045),.92],
                    [min(.9,x+.12),max(.07,y-.17),.67],
                    [min(.95,x+.25),max(.09,y-.07),.85],pos.copy()]
    }[kind]
    finish='Repeat' if kind=='Wander' else 'Fade away' if kind=='To the horizon' else 'Hold'
    distance=sum(hypot(b[0]-a[0],(b[1]-a[1])/aspect) for a,b in zip(points,points[1:]))
    length=max(2.,min(25.,distance/max(.02,c.get('w',.15)) * 1.45))
    return dict(points=points,finish=finish,smooth=True,pace=1.,start=c.get('phase',0),
                duration=min(length,c['duration']))


def path_duration(track,seconds):
    d=track['duration']
    t=max(0.,seconds-track['start'])
    if track['finish']=='Return':return abs((t+d)%(2*d)-d)
    if track['finish']=='Repeat':return t%d
    return min(d,t)


def clock(track,t):
    d=track['duration']
    s=f'max(0,{t}-{track["start"]:.9g})'
    if track['finish']=='Return':return f'abs(mod({s}+{d:.9g},{2*d:.9g})-{d:.9g})'
    if track['finish']=='Repeat':return f'mod({s},{d:.9g})'
    return s


def knots(track,aspect):
    return _knots(tuple(map(tuple,track['points'])),track['smooth'],track['duration'],round(aspect,5))


@lru_cache(maxsize=160)
def _knots(points,smooth,duration,aspect):
    # Corner cutting stays in the convex hull, so scale always remains positive.
    coords=[points[0]]
    for a,b,c in zip(points,points[1:],points[2:]):
        if smooth:
            coords.extend(tuple((3*u+v)*.25 for u,v in zip(b,other)) for other in (a,c))
        else:coords.append(b)
    coords.append(points[-1])
    distances=[0.]
    for a,b in zip(coords,coords[1:]):
        dist=hypot(a[0]-b[0],(a[1]-b[1])/aspect)
        distances.append(distances[-1]+max(.001,dist/max(.09,(a[2]+b[2])*.5)))
    return [(duration*d/distances[-1],*pt) for d,pt in zip(distances,coords)], distances[-1]


def curves(c,aspect):
    track=c['animal_path']
    points,_=knots(track,aspect)
    rise=ground(c,aspect)
    out={k:[] for k in ('x','y','scale')}
    for t,x,y,size in points:
        for k,value in (('x',x),('y',y-rise*size),('scale',size)):
            out[k].append(dict(time=t,value=value))
    return out


def pose(c,seconds,aspect):
    t=path_duration(c['animal_path'],seconds-c['start']+c.get('phase',0))
    keys=curves(c,aspect)
    return (motion.sample(keys['x'],t),motion.sample(keys['y'],t),c['w']*motion.sample(keys['scale'],t))


def visibility(c,t):
    route=c['animal_path']
    if route['finish']!='Fade away':return 1.
    return max(0.,min(1.,(route['start']+route['duration']-t)/min(.8,route['duration']*.18)))


def speed(c,aspect):
    import animal_gaits as gait
    key=c['prop']
    route=c['animal_path']
    if key not in gait.PERIODS:return c.get('speed',1)
    length=knots(route,aspect)[1]
    stride=max(.001,c['w']*gait.STRIDES[key])
    cycles=length/stride*route['pace']
    if route['finish'] in ('Hold','Repeat','Return'):
        cycles=max(1,round(cycles))
    return min(4.,max(.2,cycles*gait.PERIODS[key]/route['duration']))


def flip_spans(c,aspect):
    import animal_gaits as gait
    if c['prop'] not in gait.PERIODS:return []
    track=c['animal_path']
    points=knots(track,aspect)[0]
    orientation=gait.facing(c['prop'])
    direction=orientation
    intervals=[]
    for a,b in zip(points,points[1:]):
        if abs(b[1]-a[1])>.00005:direction=1 if b[1]>a[1] else -1
        if direction!=orientation:
            if intervals and intervals[-1][1]==a[0]:intervals[-1][1]=b[0]
            else:intervals.append([a[0],b[0]])
    return intervals


def flip_filter(c,aspect,key_clock):
    spans=flip_spans(c,aspect)
    track=c['animal_path']
    pos=clock(track,key_clock)
    enabled='+'.join(f'gte({pos},{a:.9g})'+(f'*lt({pos},{b:.9g})' if b<track['duration']-1e-6 else '') for a,b in spans) or '0'
    if track['finish']=='Return':
        d=track['duration']
        enabled=f'abs(({enabled})-gte(mod(max(0,{key_clock}-{track["start"]:.9g}),{2*d:.9g}),{d:.9g}))'
    return f"hflip=enable='{enabled}'" if enabled!='0' else ''


def walking_frame(key,seconds,width):
    import animal_gaits as gait
    from PySide6.QtGui import QImage,QPainter
    art=gait.frame(key,seconds,width)
    if key not in nature.ITEMS:return art.convertToFormat(QImage.Format_RGBA8888)
    canvas=QImage(nature._shadow(key,art.width(),art.height()))
    with QPainter(canvas) as brush:brush.drawImage(0,0,art)
    return canvas.convertToFormat(QImage.Format_RGBA8888)


@lru_cache(maxsize=64)
def _step(key,tick,width):
    return walking_frame(key,tick/24,width)


def image(c,seconds,width):
    import animal_gaits as gait
    key=c.get('prop')
    if key not in gait.PERIODS:return None
    t=seconds-c['start']+c.get('phase',0)
    track=c['animal_path']
    d=track['duration']
    local=path_duration(track,t)
    aspect=c.get('_path_aspect',track.get('aspect',16/9))
    flip=any(a<=local<b or local==b==d for a,b in flip_spans(c,aspect))
    elapsed=max(0.,t-track['start'])
    if track['finish']=='Return' and elapsed%(2*d)>=d:flip=not flip
    if track['finish'] in ('Hold','Fade away'):elapsed=min(elapsed,d)
    frame=_step(key,int(24*elapsed*speed(c,aspect)+1e-6)%max(1,round(gait.PERIODS[key]*24)),width)
    return frame.mirrored(True,False) if flip!=bool(c.get('flip_subject')) else frame


def edit(w):
    if not 0<=w.idx<len(w.p['clips']) or not available(w.p['clips'][w.idx]):
        return w.note('Select an animal on T1 first.')
    from route_ui import RouteDialog
    w.stop()
    p=deepcopy(w.p)
    dlg=RouteDialog(w,p,w.idx,w.t)
    try:
        if dlg.exec():
            dlg.apply(p['clips'][w.idx])
            w.t=dlg.seconds()
            w.commit(p,w.idx)
            w.note('Animal path updated. Edit the route in the Inspector or from the T1 menu.')
    finally:dlg.deleteLater()
