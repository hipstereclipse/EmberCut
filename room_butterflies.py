"""Life-size butterflies with separate dorsal and ventral wing markings.

Dimensions below are millimetres in the open-wing rest frame. Sculpted parts,
wing membranes, raised veins and eyespots share the same indexed pose rig.
"""
from functools import lru_cache
from math import cos, pi, sin, tau

import numpy as np


MODELS = {
    'wildlife-monarch': ('Monarch butterfly', 'Animals', .102, .066, .018, '#e86b15'),
    'wildlife-morpho': ('Blue morpho', 'Animals', .128, .080, .022, '#1686e3'),
}
ACTIONS = {
    k: {'bask':'Bask in the sun', 'flutter':'Flutter wings',
        'rest':'Rest with folded wings', 'still':'Hold still'}
    for k in MODELS
}


def _mix(a, b, t):
    x,y = bytes.fromhex(a[1:]),bytes.fromhex(b[1:])
    return '#'+bytes(round(u+(v-u)*t) for u,v in zip(x,y)).hex()


def _unit(a):
    return a/np.maximum(1e-10,np.linalg.norm(a,axis=-1,keepdims=True))


def _curve(knots, steps, closed=False):
    a = np.asarray(knots,float)
    if closed:
        q = np.vstack((a[-1],a,a[:2]))
    else:
        q = np.vstack((2*a[0]-a[1],a,2*a[-1]-a[-2]))
    p1,p2,p3,p4 = (q[i:i+len(q)-3,None,:] for i in range(4))
    t = np.arange(steps)[None,:,None]/steps
    path = p2+.5*t*(p3-p1+t*(2*p1-5*p2+4*p3-p4+t*(3*(p2-p3)+p4-p1)))
    path = path.reshape(-1,a.shape[1])
    return path if closed else np.vstack((path,a[-1]))


@lru_cache(maxsize=128)
def _sewn(rows, sides):
    ids = np.arange(rows*sides).reshape(rows,sides)
    a,b = ids[:-1],ids[1:]
    c,d = np.roll(a,-1,1),np.roll(b,-1,1)
    shell = np.stack((a,c,d,a,d,b),axis=2).reshape(-1,3)
    top = np.stack((ids[-1],np.roll(ids[-1],-1),np.full(sides,ids.size+1)),1)
    bottom = np.stack((np.roll(ids[0],-1),ids[0],np.full(sides,ids.size)),1)
    return np.vstack((shell,bottom,top))


class _Body:
    def __init__(self, morpho, color, draft):
        self.morpho, self.draft, self.color = morpho, draft, color
        self.verts, self.faces, self.inks, self.parts = [], [], [], []
        self.n = 0
        self.materials = {}
        self.dark = self.ink('#1a1210' if not morpho else '#111320','matte')
        self.light = self.ink('#fff1cc' if not morpho else '#b1a88b','matte')
        self.amber = self.ink('#b76321' if not morpho else '#615442','matte')
        self.margin = self.ink('#170f12' if not morpho else '#091322')
        self.ivory = self.ink('#fff6d7')
        self.gold = self.ink('#f8ba5f')

    def ink(self, color, material='wing'):
        return self.materials.setdefault((color,material),len(self.materials))

    def add(self, xyz, faces, ink, part=0):
        self.verts.append(xyz)
        self.faces.append(faces+self.n)
        self.inks.append(np.broadcast_to(ink,(len(faces),)))
        self.parts.append(np.full(len(xyz),part,np.int8))
        self.n += len(xyz)

    def oval(self, pos, size, ink, part=0, small=False):
        n,m = ((5,2) if self.draft else (9,5)) if small else (
            (8,4) if self.draft else (16,10))
        a = tau*np.arange(n)/n
        b = np.linspace(-pi/2,pi/2,m+2)[1:-1,None]
        xy = np.cos(b)
        shell = np.stack((xy*np.cos(a),xy*np.sin(a),
                          np.broadcast_to(np.sin(b),(m,n))),axis=2)
        xyz = np.vstack((shell.reshape(-1,3),(0,0,-1),(0,0,1)))
        self.add(xyz*size+pos,_sewn(m,n),ink,part)

    def stem(self, knots, ink, part=0, smooth=True):
        path = _curve(knots,2 if self.draft else 4) if smooth else np.asarray(knots)
        points,radius = path[:,:3],path[:,3]
        n = 4 if self.draft else 8
        tangent = _unit(np.gradient(points,axis=0))
        # Transport the cross section along the path, including the coiled mouth.
        u = np.empty_like(points)
        u[0] = _unit(np.cross(tangent[0],np.eye(3)[np.argmin(abs(tangent[0]))]))
        for j,z in enumerate(tangent[1:],1):
            u[j] = _unit(u[j-1]-z*(u[j-1]@z))
        v = np.cross(tangent,u)
        a = tau*np.arange(n)/n
        spokes = u[:,None,:]*np.cos(a)[:,None]+v[:,None,:]*np.sin(a)[:,None]
        pos = points[:,None,:]+radius[:,None,None]*spokes
        self.add(np.vstack((pos.reshape(-1,3),points[[0,-1]])),
                 _sewn(len(points),n),ink,part)

    def finish(self):
        v = np.concatenate(self.verts)
        f = np.concatenate(self.faces)
        ink = np.concatenate(self.inks)
        parts = np.concatenate(self.parts)
        pair = (parts!=0)&(parts<64)
        twin = pair[f[:,0]]
        lookup = len(v)-1+np.cumsum(pair)
        # A reflection reverses triangle winding.
        return (np.vstack((v,v[pair]*[-1,1,1])),
                np.vstack((f,lookup[f[twin,::-1]])).astype(np.int32),
                np.concatenate((ink,ink[twin])).astype(np.int32),
                tuple(self.materials),np.concatenate((parts,-parts[pair])))


@lru_cache(maxsize=2)
def _lenses(draft):
    """Build the corneal facets as the dual of a subdivided icosahedron.

    The pair of face centres either side of each directed edge are neighbours
    on one lens rim. Their positions meet the next lens precisely, but normals
    are split, so each ommatidium reflects its own patch of the scene.
    """
    from itertools import combinations
    phi = (1+5**.5)*.5
    vertices = np.array([np.roll([0,i,j*phi],k)
                         for k in range(3) for i in (-1,1) for j in (-1,1)])
    faces = np.array(list(combinations(range(12),3)))
    a,b,c = vertices[faces].transpose(1,0,2)
    faces = faces[np.maximum.reduce([np.linalg.norm(x-y,axis=1)
                                     for x,y in ((a,b),(b,c),(c,a))]) < 2.01]
    a,b,c = vertices[faces].transpose(1,0,2)
    rev = (np.cross(b-a,c-a)*a).sum(axis=1)<0
    faces[rev] = faces[rev,::-1]
    vertices = _unit(vertices)
    for _ in range(1 if draft else 4):
        a,b,c = faces.T
        pairs = np.stack((faces,np.roll(faces,-1,axis=1)),axis=2).reshape(-1,2)
        edges,lookup = np.unique(np.sort(pairs,axis=1),axis=0,return_inverse=True)
        d,e,f = lookup.reshape(-1,3).T+len(vertices)
        faces = np.vstack([np.column_stack(tri) for tri in
                           ((a,d,f),(b,e,d),(c,f,e),(d,e,f))])
        vertices = np.vstack((vertices,_unit(vertices[edges].mean(1))))
    first = faces.ravel()
    last = np.roll(faces,-1,axis=1).ravel()
    key = first*len(vertices)+last
    order = key.argsort()
    opposite = order[np.searchsorted(key[order],last*len(vertices)+first)]
    # The next corner of the reversed edge also belongs to this lens.
    peer = (opposite//3)*3+(opposite+1)%3
    rim = _unit(vertices[faces].mean(axis=1)).repeat(3,axis=0)
    topology = np.column_stack((first,len(vertices)+peer,len(vertices)+np.arange(len(first))))
    rise = .012 if draft else .0033
    return np.vstack((vertices*(1.+rise),rim)),topology,vertices


def _eyes(b):
    pos = np.array((1.56,-7.39,7.27))
    size = np.array((1.22,1.38,1.46))
    points,topology,axis = _lenses(b.draft)
    # Dark interlocking lenses surrounded by a thin, scaly orbital rim.
    base = ['#101110','#171811','#232418','#2b2b1b','#383724','#41402f']
    if b.morpho:
        base = ['#0c1012','#131616','#192120','#242826','#2a332e','#343d34']
    tones = np.array([b.ink(code,'compound') for code in base])
    grade = (2.17+1.68*axis[:,2]+.54*np.sin(9*axis[:,1]-5*axis[:,2])
             +np.random.default_rng(42).normal(0,.57,len(axis)))
    values = tones[np.clip(np.rint(grade).astype(int),0,len(tones)-1)]
    b.add(points*size+pos,topology,values[topology[:,0]],5)


def _setae(b, roots, tips, inks, part, width, seed):
    """Tapered chitin hairs and flattened scales, oriented along the coat."""
    rng = np.random.default_rng(seed)
    count = len(roots)
    delta = tips-roots
    side = _unit(np.cross(delta,rng.normal(size=delta.shape)))
    base = side*rng.uniform(.45,1.18,(count,1))*width
    if b.draft:
        pts = np.stack((roots-base,roots+base,tips),axis=1)
        b.add(pts.reshape(-1,3),np.arange(3*count).reshape(-1,3),inks,part)
    else:
        middle = .46*delta+roots+np.cross(delta,side)*rng.uniform(.05,.21,(count,1))
        pts = np.stack((roots-base,roots+base,middle-base*.64,middle+base*.64,tips),axis=1)
        tri = np.array([[0,1,3],[0,3,2],[2,3,4]])
        faces = tri+np.arange(count)[:,None,None]*5
        b.add(pts.reshape(-1,3),faces.reshape(-1,3),np.repeat(inks,3),part)


def _pile(b, center, size, count, length, slope, part, seed, pale=False):
    """Lay the pile over the head, palps, thorax and folded forelegs."""
    rng = np.random.default_rng(seed)
    n = max(21,count//13) if b.draft else count
    q = _unit(rng.normal(size=(n,3)))
    normals = _unit(q/size)
    start = center+q*size*(.84 if b.draft else .967)
    drift = _unit(slope+normals*.81+rng.normal(0,.22,q.shape))
    height = length*rng.uniform(.38,1.27,(n,1))
    end = center+q*size+height*(drift+.31*normals)
    dark = b.ink('#2a221a' if not b.morpho else '#1b222e','matte')
    brown = b.ink('#433629' if not b.morpho else '#293547','matte')
    pale_tone = b.ink('#d6c8a7' if not b.morpho else '#8d7c56','matte')
    ink = rng.choice([b.dark,b.dark,dark,brown],n)
    x,y,z = q.T
    if pale:
        ivory = z>-.51
    elif part==65:
        ivory = ((abs(x)<.32)&(y<-.5)&(z>.06)&(z<.53))|((z>.71)&(abs(x)>.32))
    else:
        # Interrupted white stripes along the sides of a monarch's thorax.
        ivory = ((abs(x)>.34)&(abs(x)<.71)&(z>.52)&(np.cos(17*y+2*x)>.16))
        ivory |= (abs(x)>.75)&(z<.32)&(z>-.18)&(np.cos(19*y)>.22)
    if b.morpho:
        ivory &= rng.random(n)<.22
    ink[ivory] = np.where(rng.random(n)[ivory]>.34,b.light,pale_tone)
    _setae(b,start,end,ink,part,.071 if b.draft else .022,seed+7)


def _head(b):
    dark = b.dark
    plate = b.ink('#423427' if not b.morpho else '#272b2b','matte')
    b.oval((0,-6.94,7.15),(2.03,1.84,1.80),dark,65)
    _pile(b,(0,-6.94,7.15),(2.03,1.84,1.80),1510,.31,(0,-.14,1.),65,2348)
    _eyes(b)
    # Paired labial palps shelter the opening of the coiled proboscis.
    b.stem([(.49,-7.49,5.86,.45),(.62,-8.32,5.97,.41),
            (.54,-9.18,6.42,.29),(.48,-9.45,6.96,.10)],dark,5)
    _pile(b,(.59,-8.58,6.13),(.37,.69,.395),208,.324,(.13,-.94,.68),5,64,True)
    b.stem([(.51,-9.15,6.44,.153),(.48,-9.45,6.97,.068)],plate,5,False)
    # Ribbed scape, narrow flagellum and dark orange-tipped club.
    b.oval((.88,-7.94,8.32),(.303,.359,.32),plate,5)
    path = _curve([(.88,-7.94,8.32,.173),(1.37,-9.23,8.94,.125),
                   (3.47,-13.18,10.19,.093),(7.41,-18.53,10.89,.089),
                   (9.84,-21.19,11.63,.13),(11.3,-22.55,12.23,.244),
                   (11.93,-23.24,12.67,.16),(12.09,-23.53,12.88,.052)],2 if b.draft else 6)
    b.stem(path,dark,3,False)
    b.stem([(11.92,-23.23,12.67,.153),(12.08,-23.49,12.87,.091),
            (12.09,-23.56,12.91,.032)],b.amber,3,False)
    if not b.draft:
        for j in range(4,len(path)-4,2):
            pos = path[j,:3]
            r = path[j,3]*1.06
            b.oval(pos,(r,r,.97*r),plate,3,True)
    # Grooved mouthparts are two slender half-tubes spiralling together.
    angle = np.linspace(0,tau*2.21,24 if b.draft else 81)
    radius = 1.38-.081*angle
    curl = np.column_stack((np.full(len(angle),.067),-8.49-radius*np.sin(angle),
                            4.79+radius*np.cos(angle),.116-.0042*angle))
    b.stem(curl,plate,5,False)


_LEGS = (
    ((1.32,-2.42,5.97),(4.89,-5.77,6.13),(6.33,-8.72,1.37),(7.19,-11.72,.145)),
    ((1.48,1.25,5.98),(5.01,4.87,5.71),(6.98,9.29,1.35),(7.71,12.34,.145)),
)


def _legs(b):
    velvet = b.ink('#2d251e' if not b.morpho else '#1a1a22','matte')
    stripe = b.ink('#d1c8ac' if not b.morpho else '#57534a','matte')
    # Nymphalids have four walking legs plus a short, hairy pair folded up.
    b.stem([(1.38,-4.1,5.66,.35),(2.54,-5.86,4.73,.23),
            (1.46,-7.01,5.2,.21),(.96,-7.61,5.61,.15)],velvet,6)
    _pile(b,(1.67,-6.82,5.19),(.28,.45,.21),116,.37,(.27,-1.,.34),6,108,True)
    for j,(hip,knee,heel,toe) in enumerate(np.asarray(_LEGS)):
        part = 10+j
        b.stem([(*hip,.365),(*(.68*hip+.32*knee),.39),(*knee,.183)],b.dark,part)
        b.oval(knee,(.274,.291,.285),velvet,part,True)
        b.stem([(*knee,.209),(*heel,.112)],b.dark,part,False)
        b.stem([(*heel,.135),(*toe,.093)],velvet,part+10,False)
        for side in (-1,1):
            b.stem([(*toe,.09),(toe[0]+side*.19,toe[1]+(j*2-1)*.54,.066,.045)],
                   b.dark,part+10,False)
        if not b.draft:
            for u in (.09,.21,.67,.73,.83):
                point = (1-u)*knee+u*heel
                direction = _unit(heel-knee)
                radius = .214-.098*u
                b.stem([(*point,radius),(*(point+.138*direction),radius*.97)],stripe,part,False)
            # Backward-pointing tibial bristles taper towards the tarsus.
            rng = np.random.default_rng(473+j)
            fraction = rng.random((106,1))
            axis = _unit(heel-knee)
            side = _unit(np.cross(rng.normal(size=(len(fraction),3)),axis))
            root = knee+fraction*(heel-knee)+side*(.185-.093*fraction)
            tip = root+(side*.267+axis*.38)*rng.uniform(.27,1.03,(len(side),1))
            _setae(b,root,tip,rng.choice([velvet,b.dark],len(side)),part,.017,18+j)
            for u in (.14,.49,.69,.85):
                point = (1-u)*heel+u*toe
                b.oval(point,(.131,.13,.126),b.dark,part+10,True)


def _anatomy(b):
    """Segmented abdomen, compound eyes, palps, coiled proboscis and brush feet."""
    dark,light = b.dark,b.light
    velvet = b.ink('#34231c' if not b.morpho else '#202737','matte')
    stripe = b.ink('#e3bd85' if not b.morpho else '#655843','matte')
    b.oval((0,-1.7,6.8),(2.45,5.2,2.28),dark)
    _pile(b,(0,-1.7,6.8),(2.45,5.2,2.28),3270,.59,(.07,1.,.11),0,672)
    # The abdomen tapers to a dark point through eight overlapping tergites.
    n = 7 if b.draft else 16
    a = tau*np.arange(n)/n
    rings,inks = [],[]
    for j in range(8):
        u = j/7
        y = 2.91+j*1.99
        z = 6.79-.58*u+.47*sin(pi*u)
        w = (1.66+.26*sin(pi*u)-.77*u**3)
        for shift,taper in ((-.95,.89),(-.43,1.),(.46,.99),(.83,.95)):
            radius = w*taper
            if j==7:
                radius *= 1-.49*(shift+.95)
            rings.append(np.column_stack((radius*np.cos(a),np.full(n,y+shift),
                                          z-.83*radius*np.sin(a))))
            inks.append(velvet if shift>.6 else dark)
        if j<7:
            b.oval((w*.91,y,z+.31),(.22,.59,.34),stripe,4,True)
            if not b.draft:
                b.oval((.46*w,y+.47,z+.71*w),(.17,.29,.18),light,4,True)
    forms = np.vstack(rings+[rings[0].mean(0),rings[-1].mean(0)])
    b.add(forms,_sewn(len(rings),n),np.repeat(inks,n*2))
    _head(b)
    _legs(b)


# Costal margin, apex, scalloped outer margin, tornus, and inner margin.
# A width beside each landmark describes the extent of the dark border.
_FORE = (
    (1.2,-2.8,.13),(6,-10.2,.081),(14,-19.4,.073),(23,-27.1,.077),
    (31,-31.5,.49),(39,-34.1,.54),(46.6,-34.2,.53),(50,-31.7,.48),
    (51.6,-27.3,.41),(51.7,-21.9,.34),(50.6,-16.2,.248),(48.8,-10.7,.21),
    (46.3,-5.2,.191),(42.8,.1,.18),(38.1,4.7,.181),(32.2,8.2,.14),
    (26.3,8.5,.086),(17,5.8,.047),(8.7,2.87,.056),(1.25,.37,.12))
_HIND = (
    (1.44,-.16,.12),(14.1,-2.92,.103),(28.1,-3.1,.12),(36.34,.5,.157),
    (39.11,6.8,.175),(38.71,12.1,.197),(36.46,17.9,.188),(32.06,23.2,.205),
    (26.39,27.44,.19),(20.72,30.17,.21),(14.01,31.28,.218),(8.81,30.11,.209),
    (4.84,26.77,.163),(2.72,21.58,.094),(1.62,12.14,.059),(1.34,4.84,.104))
_BLUE_FORE = (
    (1.2,-2.8,.19),(5.3,-11.73,.12),(12.5,-20,.106),(21,-27.8,.097),
    (29.3,-32,.108),(37.3,-33.6,.167),(44.2,-32.8,.22),(49.3,-29.8,.235),
    (51.8,-24.4,.216),(51.3,-17.6,.163),(50.2,-11.2,.141),(47.9,-5.1,.132),
    (45.1,.5,.149),(41.9,6,.128),(36.4,10.2,.142),(30.5,12.9,.15),
    (23.7,12.3,.089),(14.1,8.1,.057),(6,3.4,.064),(1.26,.54,.172))
_BLUE_HIND = (
    (1.44,-.16,.24),(16.3,-1.1,.12),(30.1,2.2,.117),(39.3,6.1,.111),
    (41.8,11.7,.099),(41.1,16.8,.102),(38.4,21.3,.126),(34.04,25.6,.157),
    (28.6,28.6,.147),(22.7,30.31,.151),(16.82,31.09,.133),(11.18,30.71,.154),
    (6,28.15,.18),(3.21,22.7,.156),(1.7,13.26,.119),(1.34,4.84,.12))


class _Wing:
    """Curved two-sided shell. Markings use the same material coordinates."""
    def __init__(self, body, fore):
        self.b = body
        self.fore = fore
        self.part = 1 if fore else 2
        self.step = 3 if body.draft else 7
        if body.morpho:
            knots = _BLUE_FORE if fore else _BLUE_HIND
            self.center = np.array([23.,-9.] if fore else [18.,14.])
        else:
            knots = _FORE if fore else _HIND
            self.center = np.array([22.,-10.] if fore else [17.,13.])
        rim = _curve(knots,self.step,True)
        u = np.arange(len(rim))/self.step
        self.inset = rim[:,2]*(1+.042*np.sin(4.24*u)+.031*np.cos(11.9*u))
        # The edge recedes between the slightly worn scallops.
        scallop = .017*np.cos(tau*u)+.004*np.cos(2.43*tau*u)+.003*np.sin(3.36*tau*u)
        r = np.where((u>7 if fore else u>3)&(u<16 if fore else u<13),1-scallop,1.)
        self.ray = (rim[:,:2]-self.center)*r[:,None]

    def edge(self, u, inset=0.):
        t = u*self.step
        a = int(t)%len(self.ray)
        b = (a+1)%len(self.ray)
        r = t-int(t)
        amount = self.inset[a]*(1-r)+self.inset[b]*r
        return self.center+(self.ray[a]*(1-r)+self.ray[b]*r)*(1-inset*amount)

    def plane(self, xy, offset, faces, ink):
        points = np.column_stack((xy,np.full(len(xy),offset)))
        self.b.add(points,faces if offset>0 else faces[:,::-1],ink,self.part)

    def membrane(self):
        b = self.b
        n = len(self.ray)
        layers = 5 if b.draft else 13
        pos = np.linspace(0,1,layers+1)[1:,None]*(1-self.inset)
        radial = np.vstack((pos,1-self.inset*.88,1-self.inset*.47,1-self.inset*.12,np.ones(n)))
        ring = self.center+radial[:,:,None]*self.ray[None,:,:]
        xy = np.vstack((self.center,ring.reshape(-1,2)))
        ids = np.arange(1,len(xy)).reshape(-1,n)
        u,v = ids[:-1],ids[1:]
        w,x = np.roll(u,-1,1),np.roll(v,-1,1)
        triangles = np.stack((u,v,x,u,x,w),axis=2).reshape(-1,3)
        fan = np.stack((np.zeros(n,int),ids[0],np.roll(ids[0],-1)),axis=1)
        faces = np.vstack((fan,triangles))
        boundary = len(faces)-8*n
        centers = xy[faces].mean(1)
        tip_x,tip_y = centers.T
        rim_indices = []
        fields = []
        for side in (1,-1):
            dorsal = side>0
            if b.morpho:
                if dorsal:
                    middle = _mix(b.color,'#103fc1',.32)
                    dark = _mix(middle,'#0d143e',.79)
                    bright = _mix(b.color,'#63ddeb',.41)
                    tone = (tip_x*.179-.00314*tip_x**2+.51+.19*np.sin(tip_x*.44+.37*tip_y)
                            +.16*np.cos(tip_y*.38-.14*tip_x))
                    edge = b.margin
                else:
                    dark,middle,bright = '#32221c','#664d33','#92724d'
                    tone = 2.1+.87*np.sin(.21*tip_x+.416*tip_y)+.33*np.sin(tip_y*.84)
                    edge = b.ink('#36281e')
            else:
                middle = _mix(b.color,'#a72c08',.16) if dorsal else _mix(b.color,'#cf9957',.58 if self.fore else .8)
                dark = _mix(middle,'#421500',.67)
                bright = _mix(middle,'#ffa733',.41)
                tone = .51+.114*tip_x-.00144*tip_x**2+.068*np.sin(tip_x*.43+.55*tip_y)
                edge = b.margin
            # A gradient along each cell, preserving the editable base colour.
            palette = [_mix(dark,middle,j/5) for j in range(5)]
            palette.extend(_mix(middle,bright,j/5) for j in range(6))
            grade = np.clip(np.rint(tone*2.5),0,10).astype(int)
            paint = np.array([b.ink(c) for c in palette])
            colors = paint[grade]
            colors[boundary:] = edge
            if b.morpho and not dorsal:
                colors[-4*n:-2*n] = b.ink('#85613e')
            # Split normals and colour interpolation at the dark outer band.
            # Both copies of its inner rim follow identical hinge coordinates.
            split = 1+n*(layers-1)
            self.plane(xy[:split+n],side*.037,faces[:boundary],colors[:boundary])
            rim_indices.append(b.n+ids[-1]-split)
            self.plane(xy[split:],side*.037,faces[boundary:]-split,colors[boundary:])
            fields.append((grade,paint,side))
        a,c = rim_indices
        seam = np.stack((a,c,np.roll(c,-1),a,np.roll(c,-1),np.roll(a,-1)),axis=1)
        b.faces.append(seam.reshape(-1,3))
        b.inks.append(np.full(n*2,b.margin))
        if not b.draft:
            # Fine marginal scales project just beyond the membrane.
            rng = np.random.default_rng(n)
            ids = np.repeat(np.arange(n),4)
            a,c = self.ray[ids],self.ray[(ids+1)%n]
            origin = self.center+a+(c-a)*rng.random((len(a),1))
            right = _unit(c-a)
            outward = np.column_stack((right[:,1],-right[:,0]))
            root = origin-outward*.105
            tip = root+outward*rng.uniform(.15,.48,(len(root),1))
            scale = np.stack((root+right*.073,root-right*.073,tip),axis=1)
            f = np.arange(len(scale)*3).reshape(-1,3)
            self.plane(scale.reshape(-1,2),.021,f,b.margin)
            # Slightly raised rows of coloured scales interrupt the broad
            # fields, individually swept away from the insertion at the thorax.
            triangles = xy[faces[:boundary]]
            a,c,d = triangles.transpose(1,0,2)
            e,g = c-a,d-a
            weights = abs(e[:,0]*g[:,1]-e[:,1]*g[:,0])
            for grade,paint,side in fields:
                keys = rng.choice(len(triangles),1290,p=weights/weights.sum())
                centres = (triangles[keys]*rng.dirichlet([1,1,1],len(keys))[:,:,None]).sum(1)
                direction = _unit(centres-[1.6,0.]+rng.normal(0,.81,centres.shape))
                width = rng.uniform(.019,.067,(len(keys),1))
                cross = np.column_stack((-direction[:,1],direction[:,0]))*width
                end = centres+direction*rng.uniform(.082,.31,(len(keys),1))
                scales = np.stack((centres,end-cross,end+cross),axis=1)
                shade = grade[keys]+rng.choice([-3,-2,-1,1,2],len(keys))
                tone = paint[np.clip(shade,0,10)]
                self.plane(scales.reshape(-1,2),side*.052,
                           np.arange(scales.size//2).reshape(-1,3),tone)

    def spot(self, xy, width, height, angle, ink, side, layer=.147, irregular=.17):
        n = (6 if self.b.draft else 14) if width<1.1 else (10 if self.b.draft else 20)
        a = tau*np.arange(n)/n
        jitter = 1.+irregular*(.42*np.sin(3*a+angle)+.22*np.cos(5*a))
        x,y = width*np.cos(a)*jitter,height*np.sin(a)*jitter
        u,v = cos(angle),sin(angle)
        points = np.vstack((xy,np.column_stack((u*x-v*y,v*x+u*y))+xy))
        corners = np.arange(1,n+1)
        f = np.stack((np.zeros(n,int),corners,np.roll(corners,-1)),axis=1)
        if self.b.draft:
            self.plane(points,side*layer,f,ink)
            return
        # Spots are inset into the cuticle rather than hovering over it.
        expanded = xy+(points[1:]-xy)*1.026
        shell = np.vstack((points,expanded))
        z = np.concatenate((np.full(n+1,.05+.56*layer),np.full(n,.009)))
        a,c = corners,np.roll(corners,-1)
        hem = np.stack((a,a+n,c+n,a,c+n,c),axis=1).reshape(-1,3)
        faces = np.vstack((f,hem))
        self.b.add(np.column_stack((shell,z*side)),faces if side>0 else faces[:,::-1],ink,self.part)

    def stripe(self, knots, width, ink, side, layer=.099, taper=.75, vein=False):
        curve = _curve(knots,3 if self.b.draft else 6)
        unit = _unit(np.gradient(curve,axis=0))
        radii = width*.5*np.linspace(1,taper,len(curve))
        normal = np.column_stack((-unit[:,1],unit[:,0]))*radii[:,None]
        if vein and not self.b.draft:
            # The cambered tubular vein sits proud of both wing surfaces.
            t = np.linspace(0,1,len(curve))
            offsets = np.array([-1.,-.57,0.,.57,1.])
            levels = np.array([.019,.079,layer+.026,.079,.019])
            xy = curve[:,None,:]+normal[:,None,:]*offsets[:,None]
            z = levels*(1-.13*t[:,None])
            a = (np.arange(len(curve)-1)[:,None]*5+np.arange(4)).ravel()
            f = np.stack((a,a+5,a+6,a,a+6,a+1),axis=1).reshape(-1,3)
            xyz = np.column_stack((xy.reshape(-1,2),side*z.ravel()))
            self.b.add(xyz,f if side>0 else f[:,::-1],ink,self.part)
            return
        points = np.stack((curve-normal,curve+normal),axis=1).reshape(-1,2)
        a = np.arange(0,len(points)-2,2)
        f = np.stack((a,a+2,a+3,a,a+3,a+1),axis=1).reshape(-1,3)
        self.plane(points,side*layer,f,ink)

    def veins(self, side):
        """Discal cell, radial branches and the curved cubital and anal veins."""
        b = self.b
        color = (b.ink('#183276') if side>0 else b.ink('#3e2a20')) if b.morpho else b.margin
        width = .393 if b.morpho else .91 if self.fore else 1.08
        if self.fore:
            stem = [(1.64,-1.8),(10,-8.5),(18.8,-14.43),(25.3,-17.5),(33.,-21.4)]
            paths = [stem,[(1.6,-.86),(12.24,-3.43),(20.3,-5.4),(26.35,-8.2),
                           (25.93,-11.3),(28.17,-14.5),(25.3,-17.5)],
                     [(1.57,-.49),(13.7,1.14),(26.31,2.69),self.edge(15)],
                     [(1.86,-2.45),(8.3,-10.35),(17.8,-18.9),self.edge(4)],
                     [(11.,-9.2),(15.,-15.4),self.edge(3)],
                     [(18.8,-14.43),(23.4,-20.1),self.edge(5)],
                     [(25.3,-17.5),(35.1,-22.7),self.edge(6)],
                     [(33.,-21.4),(40.2,-23.3),self.edge(7)],
                     [(33.,-21.4),(40.8,-20.6),self.edge(8)],
                     [(28.17,-14.5),(40.7,-16.2),self.edge(9)],
                     [(26.05,-11.5),(39.3,-11.2),self.edge(10)],
                     [(26.35,-8.2),(37.6,-6.6),self.edge(11)],
                     [(20.3,-5.4),(31.1,-2.6),self.edge(12)],
                     [(12.24,-3.43),(28.9,.08),self.edge(13)],
                     [(22.5,2.26),(30.8,3.88),self.edge(14)]]
        else:
            paths = [[(1.65,1.16),(11.3,4.57),(18.9,9.12),(18.7,12),(15.4,14.3),
                      (12.56,16.33),(9.23,13.82),(5.5,8.87),(1.65,1.16)],
                     [(1.67,1.44),(16.31,2.32),(29.1,3.91),self.edge(4)],
                     [(11.3,4.57),(25.6,7.03),self.edge(5)],
                     [(18.9,9.12),(26.8,11.18),self.edge(6)],
                     [(18.7,12),(25.9,16.67),self.edge(7)],
                     [(15.4,14.3),(20.7,20.33),self.edge(8)],
                     [(12.56,16.33),(16.4,22.46),self.edge(9)],
                     [(9.23,13.82),(12.4,23.53),self.edge(10)],
                     [(5.5,8.87),(7.81,19.87),self.edge(11)],
                     [(1.63,1.44),(3.6,15.11),self.edge(12)]]
        for j,points in enumerate(paths):
            # Bring the vein tips inside the dark hem so the raised strips
            # do not protrude into the wing's fine fringe.
            points = np.asarray(points,float)
            if j>=(3 if self.fore else 1):
                points[-1] += (self.center-points[-1])*.041
            weight = width*(1.15 if j<2 else .82)
            self.stripe(points,weight,color,side,.085+.0021*j,.77,True)
            if b.morpho and side>0 and not b.draft:
                shine = b.ink(_mix(b.color,'#5bceff',.28))
                self.stripe(points+[.11,.27],.069,shine,side,.079,.28)

    def monarch(self, side):
        b = self.b
        # Double rows of ivory marks inside the black scalloped margin.
        for j in range(5 if self.fore else 3,16 if self.fore else 13):
            for u,w,d in ((j+.28,.61,.235),(j+.72,.49,.245),(j+.47,.79,.66)):
                if self.fore and j<10 and d>.4:
                    continue
                point = self.edge(u,d)
                axis = self.edge(u+.1)-self.edge(u-.1)
                angle = np.arctan2(axis[1],axis[0])
                factor = .95+.18*sin(j*3.29+u*2.05)
                self.spot(point,w*factor,.84*w,angle,b.ivory,side,irregular=.28)
        if self.fore:
            # The subapical cream band turns into amber windows further in.
            for x,y,w,h,a,cream in (
                (27.21,-28.39,1.42,.61,-.73,1),(31.14,-29.91,1.21,.63,-.59,1),
                (34.66,-30.93,1.08,.52,-.58,1),(38.84,-30.67,1.01,.73,-.37,1),
                (40.92,-28.,1.95,.89,-.67,1),(43.47,-24.18,2.01,1.18,-.49,1),
                (45.64,-19.97,1.16,.82,-.57,1),(30.65,-23.4,2.12,.95,-.80,0),
                (33.07,-20.41,2.55,1.22,-.36,0),(34.54,-17.05,2.23,1.17,-.22,0),
                (36.6,-13.38,1.59,.91,-.17,0)):
                self.spot((x,y),w,h,a,b.ivory if cream else b.gold,side,.151,.34)
        else:
            self.spot((22.11,20.82),1.06,.72,.72,b.margin,side)

    def blue(self, side):
        b = self.b
        if side>0:
            for j in (5,6,7,8) if self.fore else (6,8,10):
                self.spot(self.edge(j+.44,.53),.71,.51,-.3,b.ivory,side)
            return
        # Concentric ventral eyespots: ochre surround, black iris and moon.
        brown = b.ink('#4a2914')
        ochre = b.ink('#ce9447')
        moon = b.ink('#ffe0a6')
        slate = b.ink('#615145')
        if self.fore:
            eyes = [(36.6,-24.8,3.95),(40.3,-16.1,3.41),(39.2,-7.46,3.81),
                    (35.6,1.61,3.16)]
            band = [(22.1,-27.6),(27.1,-20.77),(29.7,-11.91),(29.2,-3.4),(24.4,9.4)]
            base = [(6.1,-10.95),(12.1,-9.31),(15,-4.24),(14.,6.26)]
        else:
            eyes = [(34.61,12.92,3.67),(29.39,19.84,3.36),(21.28,22.55,3.76),
                    (13.51,22.23,3.41),(7.42,17.41,2.16)]
            band = [(29.7,4.9),(25.8,12.2),(20.4,15.12),(14.2,15.18),(3.8,12.11)]
            base = [(17.36,2.5),(14.4,7.2),(9.8,9.1),(3.4,8.5)]
        for path in (band,base):
            self.stripe(path,2.24,brown,side,.134)
            self.stripe(path,1.06,moon,side,.15)
        for x,y,r in eyes:
            colors = (brown,moon,ochre,slate,b.margin)
            if b.draft:
                for j,(f,ink) in enumerate(zip((1.,.865,.74,.58,.46),colors)):
                    self.spot((x,y),r*f,r*f*.95,.73,ink,side,.17+.021*j,.103)
                level = .282
            else:
                self.ocellus(x,y,r,colors)
                level = .201
            self.spot((x-.17*r,y-.126*r),.227*r,.119*r,-.41,b.ivory,side,level)
            self.spot((x+.17*r,y+.15*r),.093*r,.093*r,0,moon,side,level)
        for j in range(5 if self.fore else 4,15 if self.fore else 12):
            self.spot(self.edge(j+.5,.96),.85,.44,-.53,moon,side)

    def ocellus(self, x, y, radius, inks):
        """One contoured patch of ventral scales, with eccentric colour rings."""
        n = 27
        a = np.arange(n)*tau/n
        width = 1.+.034*np.sin(3*a+x)+.022*np.sin(5*a-y)+.013*np.cos(11*a)
        rings = []
        for t in (.461,.578,.739,.861,1.,1.021):
            r = radius*t*width
            px = x+.102*radius*(1.-t)+r*np.cos(a)
            py = y-.073*radius*(1.-t)+r*(.948+.086*sin(y))*np.sin(a)
            z = np.full(n,-.122 if t<=1. else -.012)
            rings.append(np.column_stack((px,py,z)))
        ids = np.arange(len(rings)*n).reshape(-1,n)
        i,j = ids[:-1],ids[1:]
        k,l = np.roll(i,-1,1),np.roll(j,-1,1)
        shell = np.stack((i,k,l,i,l,j),axis=2).reshape(-1,3)
        centre = np.stack((np.full(n,ids.size),np.roll(ids[0],-1),ids[0]),axis=1)
        tri = np.vstack((centre,shell))
        colors = np.repeat([inks[4],inks[3],inks[2],inks[1],inks[0],inks[0]],
                           [n]+[n*2]*5)
        self.b.add(np.vstack(rings+[[x,y,-.122]]),tri,colors,self.part)

    def build(self):
        self.membrane()
        for side in (1,-1):
            self.veins(side)
            if self.b.morpho:
                self.blue(side)
            else:
                self.monarch(side)


@lru_cache(maxsize=10)
def _rig(kind, color, draft):
    b = _Body(kind=='wildlife-morpho',color,draft)
    _anatomy(b)
    _Wing(b,True).build()
    _Wing(b,False).build()
    v,f,s,mats,parts = b.finish()
    wing = np.nonzero((abs(parts)==1)|(abs(parts)==2))[0]
    feeler = np.nonzero(abs(parts)==3)[0]
    sign = np.sign(parts[wing])
    fore = abs(parts[wing])==1
    x,y,height = v[wing].T
    radius = abs(x)-1.73
    # The forewings lie slightly above the hindwings at the overlapping bases.
    height += np.where(fore,.38,-.41)
    height += (-.00113*(radius-21)**2+.00045*y*y+.007*y)
    height += .081*np.sin(.44*radius+.15*y)*np.minimum(1,abs(radius)*.14)
    # All anchors are measured in the bind pose. Tag 65 marks the single
    # (unmirrored) head, 5 the paired eyes, palps and feeding apparatus.
    yaw = np.nonzero(np.isin(abs(parts),[3,5,65]))[0]
    limbs = []
    for side in (-1,1):
        for j,(hip,knee,heel,toe) in enumerate(np.asarray(_LEGS)):
            pivot = hip*[side,1,1]
            axle = _unit(heel*[side,1,1]-pivot)
            limbs.append((np.nonzero(parts==side*(10+j))[0],pivot,axle,
                          side*1.23+j*2.46,False))
        limbs.append((np.nonzero(parts==side*6)[0],[side*1.38,-4.1,5.66],
                      _unit(np.array([side,.14,.4])),side*1.36,True))
    abdomen = np.nonzero(((parts==0)|(abs(parts)==4))&(v[:,1]>2.))[0]
    hinge = (wing,sign,radius,height,feeler,yaw,limbs,abdomen)
    v[:,2] -= v[:,2].min()
    at_rest = _pose(v,hinge,'still',0.)
    low,high = at_rest.min(0),at_rest.max(0)
    dims = MODELS[kind][2:5]
    scale = np.array(dims)/(high-low)
    center = .5*(low+high)
    center[2] = low[2]
    return v,hinge,center,scale,f,s,mats


def _flex(v, ids, pivot, axis, angle):
    """Rotate about an arbitrary joint axis, preserving segment length."""
    p = v[ids]-pivot
    c,s = cos(angle),sin(angle)
    axial = (p*axis).sum(1,keepdims=True)
    v[ids] = pivot+p*c+np.cross(axis,p)*s+axis*axial*(1-c)


def _pulse(angle):
    return (.5+.5*cos(angle))**5


def _pose(body, hinge, action, phase):
    wing,sign,radius,height,feeler,head,limbs,abdomen = hinge
    v = body.copy()
    # Bursts of quick strokes alternate with settling and slower repositioning.
    # The fore and hind wing of each side share a hinge axis. Flex near the
    # tip follows each reversal with a short phase delay.
    if action=='flutter':
        stroke = phase*31+.85*sin(phase*4)-.44*sin(phase*5)
        burst = .064+.93*_pulse(phase-1.35)+.764*_pulse(phase-4.72)
        angle = .161+burst*.594*(1.-cos(stroke))
        bend = -.103*sin(stroke)*burst
    elif action=='rest':
        angle = 1.459-.028*cos(phase*2)-.108*_pulse(phase-2.91)
        bend = .012*sin(phase*3)
    elif action=='bask':
        opening = 1.146*_pulse(phase-2.07)+.462*_pulse(phase-4.97)
        angle = .163+opening+.048*sin(phase*3)+.021*sin(phase*6)
        bend = -.044*sin(phase*2)
    else:
        angle,bend = .193,0.
    tilt = angle+bend*radius*.02
    if action!='still':
        tilt += sign*(.018*sin(phase*3)+.009*sin(phase*5))
        tilt += bend*(body[wing,1]*.0043)
    c,s = np.cos(tilt),np.sin(tilt)
    v[wing,0] = sign*(1.73+radius*c-height*s)
    v[wing,2] = 7.18+radius*s+height*c
    if action!='still':
        # The two antennae sample the air independently. Rotate each scape
        # at the socket and let the light flagellum flex towards its club.
        x,y,z = v[feeler].T
        side = np.sign(x)
        arc = np.clip((-y-7.91)/15.5,0,1)
        sweep = .062*np.sin(phase*3+side*1.48)
        sweep += .104*side*(.5+.5*np.cos(phase*4-side*.62))**6
        sweep += arc*.022*np.sin(phase*7-side*.91)
        x = x-side*.88
        y = y+7.94
        v[feeler,0] = side*.88+x*np.cos(sweep)-y*np.sin(sweep)
        v[feeler,1] = -7.94+x*np.sin(sweep)+y*np.cos(sweep)
        v[feeler,2] += .82*arc*np.sin(phase*4+side*.94-.53*arc)
        # All palps, lenses, sockets and the base of the mouth turn together.
        pivot = np.array([0,-5.7,7.04])
        turn = .104*_pulse(phase-1.94)-.074*_pulse(phase-4.83)
        _flex(v,head,pivot,np.array([0,0,1.]),turn)
        _flex(v,head,pivot,np.array([1.,0,0]),.037*sin(phase*2)+.018*sin(phase*5))
        for ids,hip,axle,offset,brush in limbs:
            # Four tarsi stay planted. The femur and tibia swivel about
            # the line joining hip to heel, keeping both joint lengths.
            adjustment = .19 if brush else .071
            angle = adjustment*(_pulse(phase*2+offset)-.44*_pulse(phase*3-offset))
            _flex(v,ids,hip,axle,angle)
        lever = np.clip((v[abdomen,1]-2.)/16.,0.,1.)
        v[abdomen,2] += lever**1.6*(.29*sin(phase*3)+.14*sin(phase*4+.42))
        v[abdomen,0] += lever**2*.17*sin(phase*2)
    return v


def mesh(kind, color, action, season, seconds, draft=True):
    """Ground-relative metre vertices, triangle indices, face slots, materials."""
    v,hinge,center,scale,f,s,mats = _rig(kind,color or MODELS[kind][5],bool(draft))
    posed = _pose(v,hinge,action,(seconds%6)*tau/6)
    return ((posed-center)*scale).astype(np.float32),f,s,list(mats)
