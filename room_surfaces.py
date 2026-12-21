"""Shelf, seat and tabletop coordinates, in local metres. Parents precede their contents."""
from math import atan2, cos, degrees, hypot, radians, sin
import room_balconies
import room_models as models
import room_pillows as pillows
import room_stairs

DECKS = ('gallery','balcony',*room_balconies.MODELS)


def usable(obj):
    return pillows.seating(obj) or obj['kind'] in models.SHELVES or obj['kind'] in models.SURFACES


def heights(obj):
    if pillows.seating(obj):
        return [obj['z']+pillows.seat(obj)[3]]
    kind=obj['kind']
    levels=models.shelf_levels(obj.get('shelves',0)) if kind in models.SHELVES else [models.SURFACES[kind]]
    return [obj['z']+height*obj['h']/models.MODELS[kind][4] for height in levels]


def local(base,x,y):
    a=radians(base['angle'])
    dx,dy=x-base['x'],y-base['y']
    return dx*cos(a)+dy*sin(a),-dx*sin(a)+dy*cos(a)


def world(base,u,v):
    a=radians(base['angle'])
    return base['x']+u*cos(a)-v*sin(a),base['y']+u*sin(a)+v*cos(a)


def join_landing(stair,deck,*,move_stair):
    """Butt two independent objects together, opening the front guard to fit."""
    kind = deck['kind']
    sx = deck['w']/models.MODELS[kind][2]
    offset,width = room_stairs.exit_edge(stair)
    if (stair['kind'] in room_stairs.TWIN) != (kind=='balcony_twin'):
        raise ValueError('Grand foyer and Palace staircases need the two openings in a Twin gallery.')
    if kind=='balcony_twin':
        # The two openings are symmetric about the centre. Match both by
        # scaling the moving piece to the same horizontal scale as its mate.
        original = models.MODELS[stair['kind']][2]
        if move_stair:
            stair['w'] = sx*original
            _,width = room_stairs.exit_edge(stair)
        else:
            sx = stair['w']/original
            deck['w'] = sx*models.MODELS[kind][2]
        offset = 0
    for access in ('Stair opening','Wide opening'):
        if sx*room_balconies.gap(kind,access) >= width-.0001:
            break
    else:
        factor = width/(sx*room_balconies.gap(kind,access))
        if move_stair:
            stair['w'] /= factor
            offset /= factor
        else:
            deck['w'] *= factor
    deck['access'] = access
    distance = (stair['d']+deck['d'])/2
    if move_stair:
        stair['x'],stair['y'] = world(deck,-offset,-distance)
        stair['angle'] = deck['angle']
        stair['h'] = heights(deck)[0]-stair['z']+room_stairs.GUARD
    else:
        deck['x'],deck['y'] = world(stair,offset,distance)
        deck['angle'] = stair['angle']
        deck['z'] = stair['z']+stair['h']-room_stairs.GUARD-(heights(deck)[0]-deck['z'])


def attach(room,item,index,level,x,y,fit=False):
    base=room['objects'][index]
    levels=heights(base)
    level=min(level,len(levels)-1)
    w,d=base['w'],base['d']
    facing=pillows.frame(base)
    u,v=local(facing,x,y)
    center=offset=0.
    clearance=100
    seat=pillows.seating(base)
    oval=base['kind'] in ('table','librarytable','side','gueridon','gateleg','endtable','stool',
                          'tambourcoffee','tulipside','rounddining')
    if seat:
        w,d,offset,_=pillows.seat(base)
        fit=True
    elif base['kind']=='diningchair':
        # Leave room for the spindles at the back of the saddle.
        d,offset,fit = .72*d,-.11*d,True
    elif base['kind'] in models.SHELVES:
        center=(1 if u>=0 else -1)*.311*w/1.32
        w*=.57/1.32
        d*=.83
        scale=base['h']/2.24
        ceiling=(levels[level+1]-.036*min(1.,6/len(levels))*scale if level+1<len(levels)
                 else base['z']+2.18*scale)
        clearance=max(.01,ceiling-levels[level]-.004)
        base['empty']=sorted(set(base.get('empty',[])) | {level})
    a=radians(item['angle']-facing['angle'])
    span=abs(cos(a))*item['w']+abs(sin(a))*item['d']
    deep=abs(sin(a))*item['w']+abs(cos(a))*item['d']
    if item['kind']=='pillow':
        span,deep=pillows.span(item,item['angle']-facing['angle'])
    if base['kind'] in room_balconies.MODELS:
        u,v,factor=room_balconies.fit(base['kind'],w,d,u,v,span,deep)
        if factor<1:
            for k in 'wdh':
                item[k]=max(.001,item[k]*factor)
        x,y=world(facing,u,v)
        item.update(x=x,y=y,z=levels[level],support=[index,level])
        return
    factor=min(1.,w/span,d/deep,clearance/item['h'])
    if oval:
        factor=min(factor,1/hypot(span/w,deep/d))
    if fit and factor<1:
        for k in 'wdh':
            item[k]=max(.001,item[k]*factor)
        span*=factor
        deep*=factor
    def clamp(delta,limit):
        return max(-max(0,limit),min(max(0,limit),delta))
    u=center+clamp(u-center,(w-span)/2)
    v=offset+clamp(v-offset,(d-deep)/2)
    if oval and hypot((2*abs(u)+span)/w,(2*abs(v)+deep)/d)>1:
        # Slide in along the centre ray until the outermost corner is on the rim.
        lo,hi=0.,1.
        for _ in range(16):
            mid=(lo+hi)/2
            if hypot((2*abs(u)*mid+span)/w,(2*abs(v)*mid+deep)/d)>1:
                hi=mid
            else:
                lo=mid
        u,v=u*lo,v*lo
    x,y=world(facing,u,v)
    item.update(x=x,y=y,z=levels[level],support=[index,level])


def follow(room,before):
    """Update children after moving, rotating or resizing a support."""
    objects=room['objects']
    for i,obj in enumerate(objects):
        if 'support' not in obj:
            continue
        index,level=obj['support']
        base=objects[index]
        if not usable(base):
            # Turning off the seat setting on an imported model leaves its
            # loose contents at their current world coordinates.
            obj.pop('support')
            continue
        x,y=obj['x'],obj['y']
        refit=False
        if i<len(before['objects']) and before['objects'][i].get('support')==obj['support']:
            old=before['objects'][index]
            if old==base and obj==before['objects'][i]:
                continue
            if old!=base:
                refit=any(old.get(k)!=base.get(k) for k in ('kind','w','d','h','shelves'))
                old,base=pillows.frame(old),pillows.frame(base)
                u,v=local(old,x,y)
                x,y=world(base,u*base['w']/old['w'],v*base['d']/old['d'])
                obj['angle']=(obj['angle']+base['angle']-old['angle']+180)%360-180
        attach(room,obj,index,level,x,y,fit=refit)


def remove(room,index):
    # Remove a seat's loose pillows with it. Other objects stay freestanding.
    if pillows.seating(room['objects'][index]):
        for i in reversed(pillows.children(room,index)):
            remove(room,i)
    room['objects'].pop(index)
    for obj in room['objects']:
        if 'support' in obj:
            i,level=obj['support']
            if i==index:
                del obj['support']
            elif i>index:
                obj['support']=[i-1,level]


def validate(objects):
    for i,obj in enumerate(objects):
        if 'support' not in obj:
            continue
        index,level=obj['support']
        if (type(index)!=int or not 0<=index<i or type(level)!=int or
                not usable(objects[index]) or not 0<=level<len(heights(objects[index]))):
            raise ValueError('Invalid surface attachment.')


def camera(room,obj,aspect,level=None):
    """Position the active camera in front of an object, widening for nearby walls."""
    from room_curves import boundary
    from room_data import contains
    base=room['cameras'][room['active']]
    z=obj['z']+obj['h']*.5
    if level is not None:
        z=heights(obj)[level]+.12
    distance=max(obj['w'],(obj['h'] if level is None else .65)*aspect)*1.35
    lens=36.
    poly=boundary(room)
    from room_life import MODELS
    exterior=obj['kind'] in MODELS and not contains(poly,obj['x'],obj['y'])
    if exterior:
        # Orbit around the subject if the normal approach would cross a wall.
        from math import atan2, degrees
        cx,cy=map(lambda values:sum(values)/len(values),zip(*poly))
        facing=atan2(obj['y']-cy,obj['x']-cx)
        for angle in (obj['angle'],degrees(facing)+90):
            x,y=world(dict(obj,angle=angle),0,-obj['d']*.55-distance)
            if all(not contains(poly,obj['x']+(x-obj['x'])*i/20,obj['y']+(y-obj['y'])*i/20)
                   for i in range(1,21)):
                break
        base.update(x=x,y=y,z=z+.19*distance,tx=obj['x'],ty=obj['y'],tz=z,lens=lens)
        return
    for i in range(20):
        facing=pillows.frame(obj)
        x,y=world(facing,0,-facing['d']*.55-distance)
        if contains(poly,x,y):
            break
        distance*=.88
        lens*=.88
    base.update(x=x,y=y,z=min(room['height']-.12,z+.19*distance),tx=obj['x'],
                ty=obj['y'],tz=min(z,room['height']-.1),lens=max(10.,lens))
