"""Loose cushions. Dimensions describe the flat pillow, before it is propped up."""
from functools import lru_cache
from math import cos, exp, radians, sin, tau
import room_sofas

# Number of pads and thickness of each arm, in the model's local frame.
SEATS = {'sofa': (3,.169), 'chair': (1,.131), 'loveseat': (2,.092), 'loft': (2,.183)}
SEATS.update(room_sofas.SEATS)
CUTS = {
    'Square': (.424, .413, .194),
    'Lumbar': (.474, .248, .158),
    'Round': (.37, .37, .15),
    'Bolster': (.49, .176, .176),
}
PATTERNS = ('Solid', 'Border', 'Stripes', 'Windowpane', 'Tartan', 'Chevron')
TRIM = '#e9d9bc'
PRESETS = ('Bare', 'Original', 'Linen pair', 'Autumn weave', 'Coastal', 'Velvet & brass')
DEFAULT = {'sofa': 'Original', 'chair': 'Original', 'loveseat': 'Coastal', 'loft': 'Velvet & brass'}
DEFAULT.update(sectional='Coastal', marea='Velvet & brass', chesterfield='Linen pair',
               midcentury='Coastal', cloud='Autumn weave', recliner='Linen pair', canape='Coastal')


def seating(obj):
    return obj['kind'] in SEATS or (obj['kind']=='glb' and obj.get('is_sofa',False))


def frame(obj):
    """The local front of an imported sofa can be on any side of its box."""
    if obj['kind']!='glb' or not seating(obj):
        return obj
    angle = {'Front':0,'Back':180,'Left':-90,'Right':90}[obj.get('sofa_front','Front')]
    w,d = (obj['d'],obj['w']) if abs(angle)==90 else (obj['w'],obj['d'])
    return dict(obj,angle=obj['angle']+angle,w=w,d=d)


def seat(obj):
    """Clear width, depth, fore/aft centre and height above the furniture's base."""
    from room_models import MODELS
    kind = obj['kind']
    if kind == 'glb':
        facing = frame(obj)
        return (.84*facing['w'], .65*facing['d'], -.145*facing['d'], obj.get('seat_height',.52)*obj['h'])
    _, _, w, d, h, _ = MODELS[kind]
    _, arm = SEATS[kind]
    # The bounding box includes the arms and back. Stay inside the upholstered deck.
    depth, center, height = room_sofas.DECK.get(kind, (d-.38, -.166, .468))
    return ((w-2*arm)*obj['w']/w, depth*obj['d']/d, center*obj['d']/d, height*obj['h']/h)


def settings(obj):
    return (obj.get('pillow_style','Square'), tuple(obj[k] for k in 'wdh'),
            obj.get('incline',0), obj.get('tilt',0), obj.get('pattern','Solid'))


def palette(color, trim):
    rgb = bytes.fromhex(color[1:])
    return color, trim, '#'+bytes(round(c*.62) for c in rgb).hex(), '#'+bytes(round(c*.39) for c in rgb).hex()


def _round(bolster, draft):
    """Turn a filled cover around its button or along a bolster's long axis."""
    n = 32 if draft else 96
    if bolster:
        # A gathered end, double-stitched lip, and plump barrel.
        half = [(.90,.001),(.89,.13),(.96,.46),(.98,.78),(.963,.9),(.90,.96),
                (.88,.97),(.867,.94),(.85,.964),(.74,.98),(.62,.985),(.5,.99),(.38,.994),(.25,1),(.125,1)]
    else:
        half = [(.61,.001),(.64,.064),(.53,.087),(.62,.112),(.88,.31),
                (.98,.52),(.973,.68),(.87,.81),(.71,.89),(.5,.962),(.12,.99),(.055,.984),(.025,.998)]
    profile = half+[(0,1)]+[(-z,r) for z,r in reversed(half)]
    vertices, faces = [], []
    for j,(z,r) in enumerate(profile):
        for i in range(n):
            a = tau*i/n
            fold = (.5+.5*cos(16*a+.36*sin(3*a)+r))**3
            if bolster:
                x,y,t = z*(1-.044*fold*(1-r)), r*cos(a), r*sin(a)
            else:
                gather = (.15*exp(-((r-.25)/.23)**2)+.055*r**5)*fold
                x,y,t = r*cos(a), r*sin(a), z*(1-gather)
            vertices.append((x/2, y/2, t/2))
            if j:
                k = j*n+i
                b = j*n+(i+1)%n
                faces.append((k-n,k,b,b-n))
    # Tiny end caps. All faces are quads so draft triangulation is shared.
    end = len(vertices)-n
    for i in range(1,n-2,2):
        faces.append((0,i,i+1,i+2))
        faces.append((end,end+i+2,end+i+1,end+i))
    return vertices, faces


@lru_cache(maxsize=32)
def mesh(style, size, incline, tilt, pattern, draft=False):
    """Cut, sew, pose and compress the lower edge into a stable contact patch."""
    import room_models
    import room_throws
    w,d,h = size
    panels = style in ('Square','Lumbar')
    if panels:
        # Use the same seam and wrinkle generation as the sofa upholstery.
        # Work with a standard cut so resizing can't turn a pillow into a seat pad.
        a,b,c = CUTS[style]
        if incline > 30:
            points, faces = room_models.cushion((a,c,b), draft)
            coords = [(x/a,z/b,-y/c) for x,y,z in points]
        else:
            points, faces = room_models.cushion((a,b,c), draft)
            coords = [(x/a,y/b,z/c) for x,y,z in points]
    else:
        coords, faces = _round(style=='Bolster', draft)
    slots = [0]*len(faces)
    if pattern != 'Solid':
        for i,face in enumerate(faces):
            u,v = (sum(coords[j][k] for j in face)/4 for k in (0,1))
            if pattern=='Border':
                r = abs(u) if style=='Bolster' else (u*u+v*v)**.5 if style=='Round' else max(abs(u),abs(v))
                slots[i] = int(.33 < r < .413 or r>.465)
            else:
                x,y = (v*d,u*w) if style=='Bolster' else (u*w,v*d)
                slots[i] = room_throws._yarn(pattern, x, y)
    p,t = radians(incline), radians(tilt)
    vertices = []
    for u,v,f in coords:
        x,y,z = u*w, v*d*cos(p)-f*h*sin(p), v*d*sin(p)+f*h*cos(p)
        vertices.append((x*cos(t)+z*sin(t), y, z*cos(t)-x*sin(t)))
    bottom = min(z for x,y,z in vertices)
    # Flatten the low corner and taper the compression smoothly into the fill.
    compression = min(.23*h, -.33*bottom) * (.5 if incline<15 else 1)
    vertices = [(x,y,z-bottom-compression*(1-exp(-(z-bottom)/compression))) for x,y,z in vertices]
    return vertices, faces, slots


@lru_cache(maxsize=256)
def _span(style, size, incline, tilt, yaw):
    a = radians(yaw)
    vertices = mesh(style,size,incline,tilt,'Solid',True)[0]
    x = max(abs(u*cos(a)-v*sin(a)) for u,v,_ in vertices)
    y = max(abs(u*sin(a)+v*cos(a)) for u,v,_ in vertices)
    return 2*x, 2*y


def span(obj, yaw):
    return _span(*settings(obj)[:4], yaw)


def pillow(style='Square', color='#b36449', textile='fabric', pattern='Solid',
           incline=67, tilt=0, trim=TRIM, scale=1.):
    from room_data import model
    w,d,h = CUTS[style]
    return model('pillow',0,0,name=style+' pillow',w=w*scale,d=d*scale,h=h*scale,color=color,
                 textile=textile,pillow_style=style,pattern=pattern,incline=incline,tilt=tilt,trim=trim)


def reshape(obj, style):
    """Keep the existing width when changing covers and use the new cut's proportions."""
    w,d,h = CUTS[style]
    if obj['name'] == 'Throw pillow' or obj['name']==obj.get('pillow_style','Square')+' pillow':
        obj['name'] = style+' pillow'
    obj.update(pillow_style=style,d=obj['w']*d/w,h=obj['w']*h/w)
    if style=='Bolster':
        obj.update(incline=0,tilt=0)


def loose(obj):
    return obj['kind']=='pillow' or (obj['kind']=='glb' and obj.get('loose_pillow',False))


def children(room,index):
    return [i for i,o in enumerate(room['objects'])
            if o.get('support')==[index,0] and loose(o)]


def transfer(room,index,target):
    """Move one pillow, keeping all links to later furniture in the document valid."""
    import room_surfaces as surfaces
    items=room['objects']
    item,base=items[index],items[target]
    if not loose(item) or not seating(base) or index==target:
        raise ValueError('Select a pillow and its destination seat.')
    owner=item.get('support',[-1])[0]
    facing=frame(base)
    yaw=0.
    if owner>=0 and seating(items[owner]):
        yaw=item['angle']-frame(items[owner])['angle']
    if item['kind']=='pillow':
        item.setdefault('incline',67)
    # Parents always precede contents. Moving to a newer seat can require
    # reordering the pillow, but must never reorder any furniture.
    if target>index:
        surfaces.remove(room,index)
        items.append(item)
        target-=1
    w,d,v,_=seat(base)
    positions=[(u*w,v+offset*d) for offset in (.16,-.18) for u in (0,-.34,.34)]
    others=[surfaces.local(facing,o['x'],o['y']) for o in items
            if o is not item and o.get('support')==[target,0]]
    def clearance(point):
        x,y=point
        return min(((x-u)**2+(y-t)**2 for u,t in others),default=0)
    xy=surfaces.world(facing,*max(positions,key=clearance))
    item['angle']=(facing['angle']+yaw+180)%360-180
    surfaces.attach(room,item,target,0,*xy,fit=True)


def arrange(room,index,preset):
    """Install an editable set once. Never retain a preset that could respawn a deleted pillow."""
    import room_surfaces as surfaces
    import room_throws
    base = room['objects'][index]
    if not seating(base) or preset not in (*PRESETS,'Linen','Coordinated'):
        raise ValueError('Unknown seat or pillow layout.')
    for i in reversed(children(room,index)):
        surfaces.remove(room,i)
    if base['kind'] in SEATS:
        base['pillows'] = 'None'
    if preset=='Bare':
        if room_throws.sofa(base):
            base['throw']='None'
        return
    width,depth,center,_ = seat(base)
    facing = frame(base)
    single = width < 1.
    scale = min(1.,width/(.62 if single else 1.32),depth/.53)
    edge = width/2-.244*scale
    rear = center+depth/2-.137*scale
    def add(item,u=0,v=rear,yaw=0):
        for k in 'wdh':
            item[k]*=scale
        item['angle']=(facing['angle']+yaw+180)%360-180
        surfaces.attach(room,item,index,0,*surfaces.world(facing,u,v),fit=True)
        room['objects'].append(item)
    if preset in ('Original','Linen','Coordinated'):
        pine,clay,linen = '#3b5551','#b36040','#ebe1ce'
        if preset=='Coordinated':
            pine,linen,clay,_ = room_throws.palette(base)
        if preset=='Linen':
            pine=clay=linen
        if single:
            add(pillow('Lumbar',linen,incline=62,tilt=2,scale=.96),yaw=4)
        else:
            add(pillow('Square',pine,incline=69,tilt=-11,scale=.97),-edge,yaw=12)
            add(pillow('Square',clay,incline=71,tilt=9,scale=.94),edge,yaw=-9)
            add(pillow('Lumbar',linen,incline=48,tilt=-4,scale=.88),edge*.71,rear-.185*scale,-6)
    elif preset=='Linen pair':
        for side in (-1,1):
            add(pillow('Square','#dfd2bf',pattern='Border',trim='#907252',tilt=7*side,scale=.86 if single else 1.),
                side*(.102*scale if single else edge),rear-(.197*scale if single and side>0 else 0),-side*8)
    elif preset=='Autumn weave':
        add(pillow('Square','#7e392d','velvet',tilt=-10),-.06*scale if single else -edge,yaw=7)
        if not single:
            add(pillow('Square','#a97536','boucle',tilt=9),edge,yaw=-9)
        add(pillow('Lumbar','#963e31',pattern='Tartan',incline=51,trim='#f0c485',scale=.87),
            .047*scale if single else -.68*edge,rear-.219*scale,-4)
    elif preset=='Coastal':
        add(pillow('Square','#345569',pattern='Stripes',trim='#f4ead6',tilt=-5),0 if single else -edge,yaw=8)
        if not single:
            add(pillow('Round','#abc0bc','velvet',incline=71),edge,yaw=-4)
    elif preset=='Velvet & brass':
        add(pillow('Round','#b77d34','velvet',incline=66),0 if single else -edge,yaw=11)
        if not single:
            add(pillow('Square','#304841','velvet','Border',69,7,'#c1a16c'),edge,yaw=-7)
        add(pillow('Bolster','#643d39','velvet','Border',0,0,'#c1a16c'),
            0 if single else edge*.67,center-.101*scale,-5)


def expand(room):
    """Convert old sewn-in sets after construction, preserving every existing index."""
    for index,base in enumerate(room['objects'][:]):
        kind = base['kind']
        if kind in SEATS and base.get('pillows')!='None':
            preset = base.get('pillows',DEFAULT[kind])
            if children(room,index):
                base['pillows']='None'
            else:
                arrange(room,index,preset)
    return room
