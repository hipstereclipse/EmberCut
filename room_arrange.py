"""Bookcase runs and shelf collections. Every bay remains independently editable."""
from copy import deepcopy
import math
from random import Random

from room_curves import curve_point,limit,length as wall_length
from room_surfaces import world

COLLECTIONS = {
    'Classic library': ('books',),
    'Empty shelves': ('empty',),
    'Collectors’ gallery': ('tomes','ceramics','books','curios','archive','folios'),
    'Medieval scriptorium': ('archive','scrolls','tomes','folios','tomes','scrolls'),
    'Astronomer’s study': ('tomes','instruments','books','folios','instruments','archive'),
    'Apothecary': ('ceramics','alchemy','tomes','plants','alchemy','curios'),
    'Listening room': ('records','books','records','instruments','records','ceramics'),
    'Natural history': ('archive','plants','curios','folios','tomes','plants'),
    'Modern ceramics': ('empty','ceramics','books','ceramics','plants','empty'),
    'Rare books': ('tomes','folios','archive','books','tomes'),
}


def layout(room,edge,i,count,depth):
    def arc(t):
        return curve_point(room,edge,t)
    length=wall_length(room,edge)
    if length<.75*count:
        raise ValueError('This wall is too short for its bookcases. Detach some bays first.')
    margin=min(.16,.26/length)
    t=margin+i*(1-2*margin)/count
    end=margin+(i+1)*(1-2*margin)/count
    a,b=arc(t),arc(end)
    size=math.dist(a,b)
    u,v=(b[0]-a[0])/size,(b[1]-a[1])/size
    bend=room.get('curves',{}).get(str(edge),0)
    turn=math.atan2(abs(bend),limit(room,edge))
    # On an inward bend the midpoint of the arc lies in front of the chord.
    sag=.5*size*math.tan(turn*(end-t)) if bend<0 else 0
    shift=depth/2+.02+sag
    x,y=(a[0]+b[0])/2-v*shift,(a[1]+b[1])/2+u*shift
    angle=math.degrees(math.atan2(-v,-u))
    w=max(.3,size-.022-2*depth*math.tan(2*turn*(end-t))) if bend>0 else size-.022
    return dict(x=x,y=y,angle=angle,w=w)


def fit_runs(room,before):
    """Keep attached modules on the edited perimeter. A free move detaches one bay."""
    resized=room['height']!=before['height']
    changed=room['outline']!=before['outline'] or room.get('curves')!=before.get('curves')
    for i,obj in enumerate(room['objects']):
        if 'bay' not in obj:
            continue
        edge,pos,count=obj['bay']
        old=before['objects'][i] if i<len(before['objects']) else None
        if old and old.get('bay')==obj['bay'] and any(old[k]!=obj[k] for k in ('x','y','w','angle')):
            obj.pop('bay')
            continue
        if changed or (old and obj['d']!=old['d']):
            obj.update(layout(room,edge,pos,count,obj['d']))
        if resized:
            obj['h']=max(.1,room['height']-obj['z']-.075)


def extend(room,index,side):
    source=room['objects'][index]
    bay=deepcopy(source)
    for k in ('support','bay','empty'):
        bay.pop(k,None)
    bay['x'],bay['y']=world(source,side*(source['w']+.006),0)
    bay['seed']=(bay.get('seed',0)+1)%10000
    if bay.get('collection'):
        set_collection(bay,bay['collection'])
    room['objects'].append(bay)


def set_collection(obj,name):
    seq=COLLECTIONS[name]
    seed=obj.get('seed',0)
    offset=seed%len(seq)
    rows=list(seq[offset:]+seq[:offset])
    count=obj.get('shelves') or 6
    # Keep each mix intact, with a different order above eye level in tall cases.
    rng=Random(f'{name}/{seed}')
    while len(rows)<count:
        group=list(seq)
        rng.shuffle(group)
        if rows[-1]==group[0] and len(group)>1:
            group.reverse()
        rows.extend(group)
    obj.update(rows=rows[:count],stocked=True,empty=[],collection=name)


def vary(obj):
    obj['seed']=(obj.get('seed',0)+1)%10000
    if obj.get('collection'):
        set_collection(obj,obj['collection'])


def arrange_row(room,index,level,style):
    if any(o.get('support')==[index,level] for o in room['objects']):
        raise ValueError('Move or detach the items on this row first.')
    obj=room['objects'][index]
    rows=obj.setdefault('rows',[])
    if not obj.get('stocked',True):
        rows=['empty']*(obj.get('shelves') or 6)
    rows.extend(['books']*(level+1-len(rows)))
    rows[level]=style
    obj.update(stocked=True,rows=rows,empty=[i for i in obj.get('empty',[]) if i!=level])
    obj.pop('collection',None)


def apply_run(room,index):
    source=room['objects'][index]
    edge=source['bay'][0]
    for i,obj in enumerate(room['objects']):
        if i==index or obj.get('bay',[-1])[0]!=edge:
            continue
        for key in ('kind','color','finish','stocked','shelves','rows','collection'):
            if key in source:
                obj[key]=deepcopy(source[key])
            else:
                obj.pop(key,None)
        obj['name']=source['name']
        if obj.get('collection') in COLLECTIONS:
            set_collection(obj,obj['collection'])
        else:
            obj['empty']=[k for k in source.get('empty',()) if k<(obj.get('shelves') or 6)]


def set_levels(obj,count):
    obj['shelves']=count
    if obj.get('collection'):
        set_collection(obj,obj['collection'])
    else:
        obj['empty']=[i for i in obj.get('empty',[]) if i<count]
        if 'rows' in obj:
            obj['rows']=obj['rows'][:count]
