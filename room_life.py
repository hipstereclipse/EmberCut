"""Animated furniture with the same local metre coordinates in both renderers.

Safe in Blender's Python environment. Nothing in this module depends on Qt.
The clock is passed separately so rendering never mutates the saved room.
"""
import numpy as np

import animation_cues
import room_birds
import room_butterflies
import room_botanical
import room_mammals

_MODULES = (room_mammals,room_birds,room_butterflies,room_botanical)
SOURCES = {key:module for module in _MODULES for key in module.MODELS}
MODELS = {key:source.MODELS[key] for key,source in SOURCES.items()}
ACTIONS = {key:source.ACTIONS[key] for key,source in SOURCES.items()}
SEASONS = dict(spring='Spring',summer='Summer',autumn='Autumn',winter='Winter')
GROUND = dict(auto='Automatic',grass='Meadow',leaves='Autumn grass',snow='Snow',
              stone='Stone terrace',off='None')
SPEEDS = {1:'Normal',.5:'Half speed',2:'Double time',3:'Triple time'}
PERIOD = animation_cues.CYCLE
MAX_CUES = animation_cues.MAX_CUES


def options(kind):
    return dict(action=next(iter(ACTIONS[kind])),phase=0.,pace=1,
                **({} if animal(kind) else dict(season='summer')))


def animal(kind):
    return MODELS[kind][1]=='Animals'


def action(obj):
    return obj.get('action',next(iter(ACTIONS[obj['kind']])))


def cues(obj):
    """Return an editable score in room seconds, including cues outside a trim."""
    return animation_cues.valid_rows(obj.get('cues'), ACTIONS.get(obj.get('kind')))


def active(obj,seconds):
    return animation_cues.active_row(cues(obj),seconds)


def trigger(obj,seconds,state):
    """Replace a cue at this instant, or start one complete action cycle."""
    if state not in ACTIONS.get(obj['kind'],{}):
        raise ValueError('Choose a motion available for this model.')
    if type(seconds) not in (int,float) or not 0<=seconds<=43200*4:
        raise ValueError('Choose a time inside the shot.')
    return animation_cues.trigger(cues(obj),seconds,state,PERIOD/obj.get('pace',1))


def has_cues(room):
    return any(obj['kind'] in MODELS and obj.get('cues') for obj in room['objects'])


def moving(obj):
    return obj['kind'] in MODELS and (action(obj)!='still' or bool(obj.get('cues')))


def animated(room):
    return any(map(moving,room['objects']))


def validate(obj, number):
    if action(obj) not in ACTIONS[obj['kind']]:
        raise ValueError('Choose a motion available for this model.')
    rows=obj.get('cues',[])
    if not isinstance(rows,list) or len(rows)!=len(cues(obj)):
        raise ValueError(f'Choose up to {MAX_CUES} valid animation cues for this model.')
    if obj.get('season','summer') not in SEASONS:
        raise ValueError('Choose spring, summer, autumn or winter.')
    if type(obj.get('pace',1)) not in (int,float) or obj.get('pace',1) not in SPEEDS:
        raise ValueError('Invalid animation speed.')
    number(obj.get('phase',0),0.,PERIOD)
    if obj.get('lean',0) or obj.get('taper',0):
        raise ValueError('Use scale to resize animals and plants.')


def resize(obj, factor):
    for key,base in zip('wdh',MODELS[obj['kind']][2:5]):
        obj[key]=base*factor


def mesh(obj, seconds=0., draft=True):
    kind=obj['kind']
    cue=active(obj,seconds) if obj.get('cues') else None
    if cue:
        # A cue starts at pose zero. The underlying action keeps its phase.
        state=cue['state']
        t=max(0.,seconds-cue['start'])*obj.get('pace',1)
    else:
        state=action(obj)
        t=seconds*obj.get('pace',1)+obj.get('phase',0.)
    v,f,s,palette=SOURCES[kind].mesh(kind,obj['color'],state,obj.get('season','summer'),t%PERIOD,draft)
    return (np.ascontiguousarray(v,np.float32),np.ascontiguousarray(f,np.int32),
            np.ascontiguousarray(s,np.int32),palette)


def part(kind,size,draft=False):
    """Single-material rest geometry for consumers of room_mesh.GENERATORS."""
    v,f,_,_=mesh(dict(kind=kind,color=MODELS[kind][-1]),draft=draft)
    # Primitive parts are centre-relative, posed meshes are ground-relative.
    low,high=v.min(0),v.max(0)
    v=(v-(low+high)*.5)*(np.asarray(size)/(high-low))
    return v.tolist(),f.tolist(),[True]*len(f)


def outside(room, obj):
    from room_curves import boundary
    from room_data import contains
    return not contains(boundary(room),obj['x'],obj['y'])


def ground(room):
    """Ground for free-standing subjects beyond the envelope of the room."""
    setting=room.get('yard','auto')
    if setting=='off':
        return
    exterior=[o for o in room['objects'] if o['kind'] in MODELS and outside(room,o)]
    if not exterior:
        return
    if setting=='auto':
        seasons={o.get('season') for o in exterior}
        if 'winter' in seasons or room.get('weather') in ('Snow','Blizzard') or room['outside']=='snowwood':
            setting='snow'
        elif 'autumn' in seasons or room.get('weather')=='Falling leaves':
            setting='leaves'
        else:
            setting='grass'
    points=list(room['outline'])+[(o['x'],o['y']) for o in exterior]
    x,y=zip(*points)
    return setting,min(x)-10,min(y)-10,max(x)+10,max(y)+10


PALETTE={'grass':'#647041','leaves':'#896133','snow':'#d9e3ed','stone':'#9d9082'}


def ground_vertices(extent):
    _,x,y,u,v=extent
    return [(x,y,-.002),(u,y,-.002),(u,v,-.002),(x,v,-.002)]


def pigment(count, faces, colors):
    """Interpolate piebald markings across connected faces in bind space."""
    corners=faces.ravel()
    totals=np.bincount(corners,minlength=count)
    return (np.column_stack([np.bincount(corners,c.repeat(3),minlength=count) for c in colors.T])
            /np.maximum(1,totals[:,None])).astype(np.float32)


def clearings(room):
    """Subjects with foot contact. Do not grow grass through the interior."""
    from room_curves import boundary
    subjects=tuple((o['x'],o['y'],min(2,max(.48,o['d'])),min(o['w'],o['d']))
                   for o in room['objects'] if o['kind'] in MODELS and o['z']<.025 and outside(room,o))
    return subjects,tuple(map(tuple,boundary(room)))


def meadow(anchors, outline, draft=False):
    """Local stands of grass. Each bent blade rises from the soil plane."""
    rng=np.random.default_rng(713)
    patches=[]
    quota=min(3400 if draft else 27000,(12000 if draft else 115000)//max(len(anchors),1))
    for x,y,size,foot in anchors:
        # Several blades share a root, with different directions of growth.
        angle=rng.uniform(0,2*np.pi,quota)
        dist=rng.uniform(0,1,quota)**.83*(1.95+size*.62)
        xx=x+dist*np.cos(angle)
        yy=y+dist*np.sin(angle)
        interior=np.zeros(quota,bool)
        for (a,b),(c,d) in zip(outline,outline[1:]+outline[:1]):
            if d!=b:
                interior ^= ((b>yy)!=(d>yy)) & (xx<a+(yy-b)*(c-a)/(d-b))
        cover=(.69+.16*np.sin(xx*6+yy*4)+.10*np.cos(yy*14-xx*5))
        # Shorter growth in the shade of a subject and on the edge of a patch.
        lift=np.clip(dist/(foot+.08),.34,1)*np.clip((2.+size*.62-dist)*.9,0,1)
        h=rng.uniform(.021,.090,quota)*cover*lift
        patches.append(np.column_stack((xx,yy,h))[~interior])
    root=np.concatenate(patches)
    if not draft:
        root=root.repeat(3,axis=0)
    n=len(root)
    h=root[:,2]*rng.uniform(.68,1.29,n)
    root[:,2]=-.0023
    angle=rng.uniform(0,2*np.pi,n)
    lean=np.column_stack((np.cos(angle),np.sin(angle),np.zeros(n)))
    width=np.column_stack((-lean[:,1],lean[:,0],lean[:,2]))*rng.uniform(.0009,.0027,(n,1))
    root+=width*rng.uniform(-1.1,1.1,(n,1))
    tip=lean*rng.uniform(.12,.93,(n,1))
    tip[:,0]+=.21*np.sin(root[:,0]*3+root[:,1])
    tip[:,2]=1.
    tip*=h[:,None]
    if draft:
        tri=np.stack((root-width*1.72,root+width*1.72,root+tip),1)
        return tri.astype(np.float32),rng.uniform(.66,1.32,(n,1))
    mid=root+tip*(.31,.31,.6)
    v=np.stack((root-width,root+width,mid-width*.69,mid+width*.69,root+tip),1)
    f=np.arange(n,dtype=np.int32)[:,None,None]*5+np.array([[[0,1,2],[2,1,3],[2,3,4]]],np.int32)
    return v.reshape(-1,3).astype(np.float32),f.reshape(-1,3)


def border(extent):
    """A natural perimeter of low fern clumps beyond all subject positions."""
    terrain,l,b,r,t=extent
    rng=np.random.default_rng(757)
    clusters=[]
    for axis,low,high,u,v in ((0,l,r,b,t),(1,b,t,l,r)):
        for edge,sign in ((low,1),(high,-1)):
            count=min(110,int((v-u)*1.46))
            across=np.linspace(u+2,v-2,count)+rng.normal(0,.35,count)
            inset=rng.uniform(2.3,7.42,count)
            x,y=edge+inset*sign,across
            if axis:
                x,y=y,x
            h=rng.uniform(.31,.82,count)*(.82+.18*np.sin(across*1.8))
            clusters.extend(zip(x,y,h))
    return np.array(clusters)


def verge(extent):
    """Low-detail sprays for the garden boundary in the placement view."""
    center=border(extent)
    rng=np.random.default_rng(712)
    rings,steps=13,7
    count=len(center)*rings
    base=center.repeat(rings,axis=0)
    h=base[:,2]*rng.uniform(.76,1.09,count)
    base[:,2]=-.014
    a=np.arange(count)*2.399963+np.sin(base[:,1])
    vec=np.column_stack((np.cos(a),np.sin(a),np.zeros(count)))
    xx=np.column_stack((np.sin(a),-np.cos(a),np.zeros(count)))
    t=np.linspace(0,1,steps)[None,:,None]
    reach=rng.uniform(.53,1.84,(count,1,1))
    p=base[:,None,:]+t*vec[:,None,:]*reach*h[:,None,None]
    p[:,:,2]+=h[:,None]*(np.sin(t[:,:,0]*2.4)+t[:,:,0]*(.67-.53*reach[:,:,0]))
    blade=xx[:,None,:]*(.175*np.sin(t*3.14)+.007)*h[:,None,None]
    tips=np.stack([p+blade,p-blade],axis=2).reshape(count,-1,3)
    strip=np.arange(steps*2-2)[:,None]+np.arange(3)
    faces=tips[:,strip].reshape(-1,3,3)
    tones=('#293517','#414e22','#52602a','#6a783d','#77884a','#93a047')
    slots=rng.integers(0,6,count).repeat(len(strip))
    return faces.astype(np.float32),slots,tones


FAMILIES = {
    'Cats': ('cat','siamese','tuxedo','persian','mainecoon'),
    'Dogs': ('dog','labrador','beagle','corgi','dachshund'),
    'Birds': ('robin','owl','snowy','jay','cardinal','mallard','hen'),
    'Woodland': ('fox','squirrel','rabbit','deer','stag'),
    'Butterflies': ('monarch','morpho'),
}
FAMILY = {'wildlife-'+slug:family for family,keys in FAMILIES.items() for slug in keys}
SHORT = {
    'cat':'Ginger tabby','siamese':'Siamese','tuxedo':'Tuxedo cat','persian':'White Persian',
    'mainecoon':'Maine Coon','dog':'Golden retriever','labrador':'Black Labrador',
    'beagle':'Beagle','corgi':'Welsh corgi','dachshund':'Dachshund','deer':'Doe','stag':'Buck',
    'rabbit':'Cottontail','squirrel':'Red squirrel','monarch':'Monarch','robin':'Robin',
    'cardinal':'Cardinal','cherry':'Cherry','bonsai':'Maple bonsai','spruce':'Blue spruce',
    'lemon':'Lemon tree','lavender':'Lavender',
}


def tags(kind):
    if kind not in MODELS:
        return ''
    group=FAMILY.get(kind,'Plants')
    extra={'Cats':'kitten pet feline','Dogs':'puppy pet canine','Birds':'avian',
           'Butterflies':'butterfly insect','Plants':'spring summer autumn fall winter'}.get(group,'')
    if kind in ('wildlife-hen','wildlife-mallard'):
        extra+=' duck'
    if kind=='wildlife-stag':
        extra+=' deer antlers'
    return f'{group} {extra} animated wildlife garden 3d outside'


def period(room):
    return PERIOD*2 if any(moving(o) and o.get('pace')==.5 for o in room['objects']) else PERIOD


def switch(obj, kind):
    """Swap a breed in place, keeping the user's scale, name and timing."""
    previous=obj['kind']
    if previous not in FAMILY or FAMILY[previous]!=FAMILY.get(kind):
        raise ValueError('Choose a related animal.')
    ratio=obj['h']/MODELS[previous][4]
    if obj['name']==MODELS[previous][0]:
        obj['name']=MODELS[kind][0]
    if obj['color']==MODELS[previous][-1]:
        obj['color']=MODELS[kind][-1]
    if action(obj) not in ACTIONS[kind]:
        obj['action']=next(iter(ACTIONS[kind]))
    obj['kind']=kind
    if 'cues' in obj:
        obj['cues']=cues(obj)
    resize(obj,ratio)
