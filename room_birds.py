"""White-tailed deer and garden birds. Shared indexed geometry for Draft and Cycles.

The sculpt is in millimetres, with +Z up and the animal looking down -Y.
Profiles run from hoof to shoulder, or from bill to tail. Each anatomical
part has a fixed set of vertex indices, even during a blink or an ear flick.
At render time only the pose changes. No remeshing or frame-dependent LOD.
"""
from functools import lru_cache
from math import sin, cos, pi, tau, radians
from random import Random

import numpy as np


MODELS = {
    'wildlife-deer': ('White-tailed doe', 'Animals', .36, 1.44, 1.36, '#9a6845'),
    'wildlife-robin': ('European robin', 'Animals', .063, .138, .101, '#796349'),
    'wildlife-owl': ('Tawny owl', 'Animals', .226, .272, .402, '#906246'),
    'wildlife-mallard': ('Mallard', 'Animals', .21, .536, .315, '#b7b4ab'),
    'wildlife-stag': ('White-tailed buck', 'Animals', .58, 1.76, 1.76, '#79543a'),
    'wildlife-snowy': ('Snowy owl', 'Animals', .296, .34, .50, '#e7e6de'),
    'wildlife-hen': ('Hen mallard', 'Animals', .20, .51, .295, '#987046'),
    'wildlife-cardinal': ('Northern cardinal', 'Animals', .084, .222, .165, '#bc3325'),
    'wildlife-jay': ('Blue jay', 'Animals', .099, .286, .19, '#436fa9'),
}
ACTIONS = {
    'wildlife-deer': {'graze':'Graze', 'lift':'Raise head', 'ear-flick':'Twitch ears'},
    'wildlife-robin': {'perch':'Look around', 'sing':'Sing', 'tail':'Flick tail'},
    'wildlife-owl': {'watch':'Keep watch', 'tilt':'Tilt head', 'hoot':'Hoot'},
    'wildlife-mallard': {'bob':'Float', 'drink':'Dip bill', 'ruffle':'Ruffle feathers'},
}
for _animal,_relative in (('stag','deer'),('snowy','owl'),('hen','mallard'),
                         ('cardinal','robin'),('jay','robin')):
    ACTIONS['wildlife-'+_animal] = ACTIONS['wildlife-'+_relative].copy()
    if _relative=='robin':
        ACTIONS['wildlife-'+_animal]['crest'] = 'Lift crest'
for _choices in ACTIONS.values():
    _choices['still'] = 'Hold still'


def _mix(a,b,f):
    first,second = bytes.fromhex(a.lstrip('#')),bytes.fromhex(b.lstrip('#'))
    return '#'+bytes(round(x+(y-x)*f) for x,y in zip(first,second)).hex()


def _rx(angle):
    c,s = cos(angle),sin(angle)
    return np.array(((1,0,0),(0,c,-s),(0,s,c)))


def _ry(angle):
    c,s = cos(angle),sin(angle)
    return np.array(((c,0,s),(0,1,0),(-s,0,c)))


def _rz(angle):
    c,s = cos(angle),sin(angle)
    return np.array(((c,-s,0),(s,c,0),(0,0,1)))


def _unit(v):
    return v/np.linalg.norm(v)


def _axes(facing):
    """Face frame with local -Y pointing outward, local Z toward the brow."""
    y = -_unit(np.asarray(facing,float))
    x = _unit(np.array((y[1],-y[0],0.)))
    return np.column_stack((x,y,np.cross(x,y)))


def _curve(rows, steps):
    """Interpolate profile centres and radii together, with monotone tangents."""
    p = np.asarray(rows, float)
    if steps==1:
        return p
    d = np.diff(p,axis=0)
    m = np.zeros_like(p)
    m[1:-1] = np.where(d[1:]*d[:-1]>0,2*d[1:]*d[:-1]/np.where(d[1:]+d[:-1]==0,1,d[1:]+d[:-1]),0)
    m[0],m[-1] = d[0],d[-1]
    t = np.arange(steps)[None,:,None]/steps
    values = (p[:-1,None] + t*(m[:-1,None]*(1-t)**2 +
              t*(d[:,None]*(3-2*t) - m[1:,None]*(1-t))))
    return np.vstack((values.reshape(-1,p.shape[1]),p[-1]))


@lru_cache(maxsize=192)
def _sewn(rows,n):
    """A closed manifold. The two pole vertices are shared by their fans."""
    a = np.arange((rows-1)*n,dtype=np.int32)
    b = np.where(a%n==n-1,a-n+1,a+1)
    panels = np.column_stack((a,b,b+n,a,b+n,a+n)).reshape(-1,3)
    x = np.arange(n,dtype=np.int32)
    y = (x+1)%n
    low = np.column_stack((y,x,np.full_like(x,rows*n)))
    high = np.column_stack((x+(rows-1)*n,y+(rows-1)*n,np.full_like(x,rows*n+1)))
    return np.vstack((panels,low,high))


class _Mesh:
    def __init__(self,draft,coat,surface):
        self.draft = draft
        self.coat = coat
        self.surface = surface
        self.vertices,self.faces,self.slots,self.materials = [],[],[],[]
        self.groups = {}
        self.optics = []
        self.part = 'body'
        self.total = 0

    def mat(self,color,kind=None):
        if isinstance(color,int):
            return color
        entry = ('#'+color.lstrip('#'),kind or self.surface)
        if entry not in self.materials:
            self.materials.append(entry)
        return self.materials.index(entry)

    def tone(self,target,f):
        return self.mat(_mix(self.coat,target,f))

    def sew(self,rows,color,poles=None):
        count,n = rows.shape[:2]
        if poles is None:
            poles = rows[[0,-1]].mean(axis=1)
        xyz = np.vstack((rows.reshape(-1,3),poles))
        indices = _sewn(count,n)
        self.vertices.append(xyz)
        self.faces.append(indices+self.total)
        self.groups.setdefault(self.part,[]).append(np.arange(self.total,self.total+len(xyz),dtype=np.int32))
        self.total += len(xyz)
        if isinstance(color,np.ndarray):
            self.slots.append(np.r_[color.repeat(2),color[0],color[-1]].astype(np.int32))
        elif callable(color):
            # A pattern is painted once, in rest space, before skinning.
            shade = color(*xyz[indices].mean(axis=1).T)
            self.slots.append(np.broadcast_to(shade,(len(indices),)).astype(np.int32))
        else:
            self.slots.append(np.full(len(indices),self.mat(color),np.int32))

    def loft(self,rows,color,n=12,axis='z',steps=2):
        """Sections (x,y,z,half width,half depth or height) in increasing axis order."""
        n = n if self.draft else n*2
        u = np.arange(n)*tau/n
        p = _curve(rows,1 if self.draft else steps)
        points = np.repeat(p[:,None,:3],n,axis=1)
        points[:,:,0] += p[:,3,None]*np.cos(u)
        points[:,:,1 if axis=='z' else 2] += p[:,4,None]*np.sin(u)*(1 if axis=='z' else -1)
        self.sew(points,color)

    def egg(self,c,r,color,n=9,frame=None):
        n = n if self.draft else n*2
        m = max(4,n//2)
        phi = np.linspace(-pi/2,pi/2,m+1)[1:-1,None]
        u = np.arange(n)*tau/n
        xyz = np.stack((np.cos(phi)*np.cos(u),np.cos(phi)*np.sin(u),
                        np.broadcast_to(np.sin(phi),(m-1,n))),axis=-1)*r
        poles = np.array(((0.,0.,-1.),(0.,0.,1.)))*r
        if frame is not None:
            xyz,poles = xyz@frame.T,poles@frame.T
        self.sew(xyz+c,color,poles+c)

    def wire(self,path,color,n=5):
        """A tapered round section following the centreline of a claw or shaft."""
        p = _curve(path,1 if self.draft else 2)
        n = n if self.draft else max(8,n+3)
        axis = np.gradient(p[:,:3],axis=0)
        axis /= np.linalg.norm(axis,axis=1)[:,None]
        ref = np.eye(3)[np.max(abs(axis),axis=0).argmin()]
        x = np.cross(axis,ref)
        x /= np.linalg.norm(x,axis=1)[:,None]
        y = np.cross(axis,x)
        u = np.arange(n)[:,None]*tau/n
        self.sew(p[:,None,:3] + p[:,None,3:]*(x[:,None]*np.cos(u)+y[:,None]*np.sin(u)),color)

    def plume(self,start,end,width,depth,normal,color,bend=0.,fine=False):
        """A cambered feather with a rounded shoulder and tapered tip."""
        a,b = np.asarray(start,float),np.asarray(end,float)
        z = _unit(b-a)
        x = _unit(np.cross(normal,z))
        y = np.cross(z,x)
        if fine:
            profile = ((.09,.44),(.53,1.),(.88,.62))
            n = 4 if self.draft else 6
        else:
            profile = ((.045,.38),(.25,.82),(.61,1.),(.86,.72),(.96,.39))
            n = 6 if self.draft else 10
        t,r = _curve(profile,1 if self.draft or fine else 2).T
        c = a+t[:,None]*(b-a)+(bend*4*t*(1-t))[:,None]*y
        u = np.arange(n)[:,None]*tau/n
        ring = width*np.cos(u)*x + depth*np.sin(u)*y
        self.sew(c[:,None]+r[:,None,None]*ring,color,(a,b))

    def finish(self):
        v = np.vstack(self.vertices)
        groups = {k:np.concatenate(idx) for k,idx in self.groups.items()}
        v,f,slots = _refine_orbits(v,np.vstack(self.faces),np.concatenate(self.slots),
                                  groups,self.optics,self.draft)
        _sockets(v,groups,self.optics)
        return v,f,slots,self.materials,groups


def _move(points,groups,parts,pivot,matrix,offset=(0,0,0)):
    for part in parts:
        i = groups[part]
        points[i] = (points[i]-pivot)@matrix.T + (np.asarray(pivot)+offset)


def _pulse(t,start,end):
    if t <= start or t >= end:
        return 0.
    return sin(pi*(t-start)/(end-start))**2


def _step(t,a,b):
    f = min(1.,max(0.,(t-a)/(b-a)))
    return f*f*(3-2*f)


def _hold(t,a,b,c,d):
    return _step(t,a,b)*(1-_step(t,c,d))


def _eye(m,s,center,normal,r,iris,shape=1.,rim='2b1b15',pupil=.73):
    """Recessed eye with a wet lid margin and two independently driven lids.

    Work in eye radii, around the viewing axis. The optical surfaces remain
    rigid during closure. The lid margin follows the curvature of the cornea
    and pulls the fold of the upper lid along behind it.
    """
    deer = m.surface=='fur'
    owl = not deer and r>10
    frame = _axes(normal)
    c = np.array(center)+frame[:,1]*r*(-.15 if deer else -.115 if owl else -.375)
    m.part = 'eye'+str(s)
    n = 16 if m.draft else 48
    angle = np.arange(n)*tau/n
    x,z = np.cos(angle),np.sin(angle)
    def xyz(u,h,d):
        return np.stack(np.broadcast_arrays(u,-d,h),axis=-1)*r@frame.T+c
    def dome(rho):
        return .392-.30*rho-.06*rho**2
    def disk(a,b,offset,mat):
        q = np.array([.98,1,.72,.37] if m.draft else
                     [.98,1,.96,.89,.79,.67,.52,.37,.21,.09])[:,None]
        u,h = x*a*q,z*b*q
        d = dome(u*u+h*h)+offset
        d[0] = d[1]-(.17 if a>=1 else .051)
        poles = np.stack((xyz(0,0,-.58),xyz(0,0,.392+offset)))
        m.sew(xyz(u,h,d),mat,poles)
    globe = m.mat('171215' if deer else '161516','eye')
    disk(1.105,1.105,-.033,globe)
    first = m.total
    disk(1,1,0.,m.mat(iris,'iris'))
    last = m.total
    # Cervid pupils are horizontal. Their rounded ends stay inside the iris.
    disk(pupil,pupil*(.446 if deer else 1.),.022,m.mat('09080a','pupil'))
    glance = np.arange(first,m.total)
    if m.draft:
        m.egg(xyz(-.23,.24,.410),np.array((.078,.049,.068))*r,m.mat('e1e4e6','glint'),6,frame)
    else:
        disk(1.045,1.045,.057,m.mat('e0e4e8','cornea'))
    # Scroll the folded rim from the deep attachment, over the brow,
    # around the tarsal plate and back beneath the lid. The canthi are
    # stationary at both ends of the palpebral fissure.
    skin = m.mat(rim,'skin')
    shadow = m.mat('32221d' if deer else '252020','skin')
    line = m.mat('251a19' if deer else '16151a','lid')
    moist = m.mat('613f36' if deer else '473c3a','lid')
    # Carry the colour of the surrounding feathers into the outer fold.
    # Leave just a narrow edge of bare skin at the opening.
    surround = {'45352b':'a25225','343124':'1c4232','725231':'634b37',
                '443b35':'b8b3a9','352823':'563d2e'}
    edge = m.tone('d3b18e',.17) if deer else m.mat(surround.get(rim,rim))
    fold = m.mat(_mix(rim,'78614d',.25),'skin')
    # Radial location, lid travel, clearance, material of following interval.
    sections = [(1.56,0.,-.49,edge),(1.42,0.,-.072,edge),
                (1.285,.03,.042,edge),(1.224,.08,.058,edge),
                (1.17,.14,.049,skin),(1.139,.25,.066,fold),
                (1.11,.41,.08,skin),(1.079,.62,.085,skin),
                (1.053,.81,.081,line),(1.026,.94,.069,line),
                (1.006,1.,.051,moist),(.994,1.,.015,shadow),
                (.995,.92,-.078,shadow),(1.07,.39,-.24,shadow)]
    if not deer:
        sections[4] = (1.156,.14,.044,edge)
        sections[5] = (1.117,.25,.056,skin)
    if m.draft:
        sections = [sections[i] for i in (0,2,4,7,9,10,12)]
    radius,travel,clear,paint = np.array(sections).T[:,:,None]
    u = x*radius
    u += _smooth((1.33-radius)/.32)*x**7*(.074 if deer else .008)
    top = (z>0).astype(float)
    opening = z*shape*(1.-(.25 if deer else .09)*x*x)
    if owl:
        opening *= 1.-.184*top+.047*s*x*top
    elif deer:
        opening *= .90+.14*top+.095*s*x
    slope = (.115 if deer else .054)*s*x
    margin = opening+slope
    shut = slope+(-.216 if deer else -.107 if owl else .152)*(1.-x*x)+.010*z
    def eyelids(blink):
        h = radius*(margin+(z-margin)*_smooth((radius-1.)/.52))
        h += travel*blink*(shut-margin)
        # A rounded brow arch catches light over a recessed upper fold.
        d = np.maximum(dome(u*u+h*h)+.047,.026) + clear
        d += (.056 if deer else .051)*_smooth(z/.41)*_smooth((radius-1.)/.15)
        return xyz(u,h,d)
    # Weld the rear seam of the orbital annulus, leaving the aperture open.
    bind = eyelids(0.)
    rows = len(bind)
    flat = bind.reshape(-1,3)
    index = np.arange(m.total,m.total+len(flat),dtype=np.int32)
    faces = _sewn(rows+1,n)[:2*rows*n]%len(flat)
    m.vertices.append(flat)
    m.faces.append(faces+m.total)
    m.groups[m.part].append(index)
    m.total += len(flat)
    slots = np.broadcast_to(paint,(rows,n)).astype(np.int32)
    m.slots.append(slots.ravel().repeat(2))
    # Sample the path along the curved cornea. Retain tangent continuity
    # without evaluating trigonometric profiles on every rendered frame.
    poses = np.stack([eyelids(b).reshape(-1,3) for b in np.linspace(0,1,13)])
    if not m.draft and deer:
        # Fine upper lashes are rooted in the moving margin, not the skull.
        rng = Random(191+s)
        lash = m.mat('32251e','quill')
        anchor = 8*n
        for j in range(2,n//2-1):
            p = poses[0,anchor+j]
            length = rng.uniform(.19,.38)*r*max(.39,z[j])
            direction = frame@np.array((.27*x[j]+s*.23,-.83,.36*z[j]))
            tip = direction+frame[:,2]*.46
            m.wire([(*p,.32),(*(p+direction*length*.6),.215),
                    (*(p+tip*length),.041)],lash,4)
            ix = m.groups[m.part][-1]
            base = m.vertices[-1]
            root = poses[:,anchor+j,None,:]
            delta = base[None]-p
            shift = (np.linspace(0,1,len(poses))[:,None,None]
                     *z[j]*np.linalg.norm(delta,axis=-1,keepdims=True))
            lifted = root+delta-shift*(frame[:,2]*.77+frame[:,1]*.16)
            index = np.r_[index,ix]
            poses = np.concatenate((poses,lifted),axis=1)
    m.optics.append((s,c,frame,r,np.arange(first,last),glance,index,poses))
    m.part = 'head'


def _refine_orbits(v,f,slots,g,optics,draft):
    """Split only the edges that will carry the relief around the eye.

    Split every incident face (including the transition triangles) so the
    outer boundary stays exactly welded to the low-density mantle.
    """
    deer = 'back' in g
    name = 'back' if deer else 'mantle' if 'mantle' in g else 'throat'
    for _ in range(2):
        rows = g[name]
        near = np.zeros(len(v),bool)
        for s,c,frame,r,*_ in optics:
            center = c+(0,-803,756) if deer else c
            near[rows] |= np.sum((v[rows]-center)**2,axis=1)<(2.13*r)**2
        inside = near[f]
        marked = inside & np.roll(inside,-1,axis=1)
        active = np.flatnonzero(marked.any(axis=1))
        triangles = f[active]
        pairs = np.stack((triangles,np.roll(triangles,-1,axis=1)),-1)
        a,b = v[pairs].transpose(2,0,1,3)
        split = marked[active] & (np.sum((a-b)**2,axis=-1)>(r*(.52 if draft else .24))**2)
        if not split.any():
            break
        edges,index = np.unique(np.sort(pairs[split],axis=1),axis=0,return_inverse=True)
        mid = np.full_like(triangles,-1)
        mid[split] = len(v)+index
        retained = np.ones(len(f),bool)
        retained[active[split.any(axis=1)]] = False
        pieces = [f[retained]]
        paint = [slots[retained]]
        count = split.sum(axis=1)
        for k,pattern in ((1,[[0,3,2],[3,1,2]]),
                          (2,[[0,3,2],[3,4,2],[3,1,4]]),
                          (3,[[0,3,5],[3,1,4],[5,4,2],[3,4,5]])):
            rows = np.flatnonzero(count==k)
            if not len(rows):
                continue
            off = (np.argmax(split[rows],axis=1) if k==1 else
                   (np.argmin(split[rows],axis=1)+1)%3 if k==2 else np.zeros(len(rows),int))
            j = (off[:,None]+np.arange(3))%3
            indices = np.c_[triangles[rows[:,None],j],mid[rows[:,None],j]]
            pieces.append(indices[:,pattern].reshape(-1,3))
            paint.append(np.repeat(slots[active[rows]],len(pattern)))
        f,slots = np.vstack(pieces),np.concatenate(paint)
        g[name] = np.r_[g[name],np.arange(len(v),len(v)+len(edges),dtype=np.int32)]
        v = np.vstack((v,v[edges].mean(axis=1)))
    return v,f,slots


def _sockets(v,groups,optics):
    """Sculpt the continuous underlying skin into the orbit and brow bone."""
    deer = 'back' in groups
    i = groups['back' if deer else 'mantle' if 'mantle' in groups else 'throat']
    uv = np.zeros((len(v),2),np.float32)
    for s,c,frame,r,_,glance,*_ in optics:
        uv[glance] = ((v[glance]-c)@frame)[:,[0,2]]/r
        center = c+(0,-803,756) if deer else c
        u,d,z = ((v[i]-center)@frame/r).T
        rho = np.hypot(u,z)
        mask = _smooth((1.86-rho)/.61)*_smooth((1.35-abs(d))/.73)
        if deer:
            depth = .31-.365*_smooth((rho-.74)/.58)
        else:
            depth = .31-.381*_smooth((rho-.67)/.55)
        depth -= .125*_smooth(z/.83)*np.exp(-((rho-1.41)/.235)**2)
        v[i] += (r*mask*(depth-d))[:,None]*frame[:,1]
    groups['_uv'] = uv
    groups['_optics'] = optics


def _blink(v,g,centers,t):
    deer = 'back' in g
    owl = centers>300
    if deer:
        blink = _hold(t,.729,.818,.856,.998)+_hold(t,4.51,4.59,4.63,4.81)
    elif owl:
        blink = _hold(t,1.66,1.79,1.87,2.08)+_hold(t,4.19,4.28,4.30,4.45)
    else:
        blink = _hold(t,1.476,1.52,1.54,1.61)+_hold(t,3.95,4.003,4.034,4.12)
    for s,c,frame,r,_,glance,index,poses in g['_optics']:
        if blink:
            b = blink*(len(poses)-1)
            k = min(int(b),len(poses)-2)
            v[index] = poses[k]+(poses[k+1]-poses[k])*(b-k)
        # Small nonperiodic fixations. Owls track by turning the entire head.
        if not owl:
            focus = (.036*_hold(t,.36,.426,.82,.92)-.029*_hold(t,1.44,1.53,2.64,2.77)
                     +.042*_hold(t,3.28,3.36,4.52,4.59)-.014*_pulse(t,5.,5.57))
            rot = frame@_rz(focus)@_rx(s*focus*.33)@frame.T
            pivot = c+frame[:,1]*r*1.06
            v[glance] = (v[glance]-pivot)@rot.T+pivot


def eye_coords(kind,color,draft):
    """Unit-radius, eye-local coordinates across the iris and pupil."""
    return _sculpt(kind,color,draft)[-1]['_uv']


@lru_cache(maxsize=16)
def groom_regions(kind,color,draft):
    """Disjoint anatomical regions, shared by all poses of a sculpt."""
    v,_,_,_,g = _sculpt(kind,color,draft)
    regions = {}
    def merge(*parts):
        return np.concatenate([np.empty(0,np.int32)]+[g[p] for p in parts if p in g]).astype(np.int32)
    regions['ear'] = merge('ear1','ear-1','crest')
    regions['wing'] = merge('wing1','wing-1')
    regions['tail'] = merge('tail')
    head = merge('head','bill','jaw','eye1','eye-1')
    legs = merge('legs','body')
    if 'back' in g:
        skin = g['back']
        upper = v[skin,1]<-769.
        legs = np.r_[legs,skin[v[skin,2]<520.]]
    elif 'throat' in g:
        skin = g['throat']
        upper = v[skin,2]>220.
    else:
        skin = g['mantle']
        upper = v[skin,2]>(266. if kind in ('wildlife-owl','wildlife-snowy') else 65.)
    regions['legs'] = legs.astype(np.int32)
    regions['head'] = np.r_[head,skin[upper]].astype(np.int32)
    body = np.ones(len(v),bool)
    body[np.concatenate(list(regions.values()))] = False
    regions['body'] = np.flatnonzero(body).astype(np.int32)
    return regions


# White-tailed doe. The hock and the high rear dewclaw distinguish the hind leg.
def _deer_leg(m,s,rear,ochre):
    base = (388 if rear else -232) + (65*s if rear else -39*s)
    x = (94 if rear else 91)*s
    y = base + (37 if rear else -45)
    horn = m.mat('392d29','matte')
    hoof = m.mat('514138','matte')
    for q in (-1,1):
        u = x+q*14
        m.loft([(u,y-14,0,13,38),(u,y-14,6,14,39),(u,y-9,17,14,36),
                (u,y,34,13,28),(u,y+4,42,10,21)],lambda X,Y,Z:np.where(Z<9,horn,hoof),9)
        m.egg((u,y+31,68),(6.3,6.2,13.5),hoof,7,_rx(-.38))
    if rear:
        # Tendon behind the cannon bone, rising into the point of the hock.
        profile = [(x,y+16,97,21,21),(x,y+10,150,18,19),(x,y+42,299,20,23),
                   (x,y+56,350,25,29),(x,y+61,377,27,38),(x,y+51,398,30,43),
                   (x,y+21,433,36,49),(x,y-35,494,48,65),(x,y-69,534,55,79),
                   (x,y-92,580,67,102),(x,y-68,646,79,128),
                   (x-.9*s,y-38,731,83,142),(x-9*s,y-43,792,76,134),
                   (x-18*s,y-49,849,55,91),(x-29*s,y-54,880,33,53),(x-48*s,y-65,893,9,15)]
        m.wire([(x,y+31,143,6),(x,y+59,290,6),(x,y+88,374,9),(x,y+78,390,8)],ochre,6)
    else:
        profile = [(x,y+16,96,21,21),(x,y+10,149,18,19),(x,y+6,252,18,21),
                   (x,y+4,309,20,22),(x,y+1,345,25,26),(x,y+7,365,25,29),
                   (x,y+12,385,22,27),(x,y+14,408,23,27),(x,y+30,488,32,38),
                   (x,y+45,534,43,58),(x,y+48,590,49,76),(x,y+33,642,56,84),
                   (x-4*s,y+19,716,53,84),(x-21*s,y+29,791,50,94),
                   (x-32*s,y+43,845,44,62),(x-39*s,y+48,868,19,40)]
    return [(x,y,27,20,19),(x,y+3,40,25,24),(x,y+10,60,25,26),
            (x,y+16,75,24,25)]+profile


def _skin(m,field,axes,color):
    """Extract a watertight dual mesh from an anatomical distance field.

    Each crossed grid edge contributes one interpolated surface sample to its
    four neighbouring cells. Tangential relaxation softens the grid imprint.
    """
    # Resolve saddle ambiguities before stitching. A checkerboard of signs
    # on one cell face would otherwise join four polygons to the same edge.
    inside = field < 0.
    for _ in range(6):
        changed = False
        for axis in range(3):
            a = np.moveaxis(inside,axis,0)
            same = (a[:,:-1,:-1] == a[:,1:,1:]) & (a[:,:-1,1:] == a[:,1:,:-1])
            corners = np.array(np.nonzero(same & (a[:,:-1,:-1] != a[:,:-1,1:]))).T
            if not len(corners):
                continue
            changed = True
            candidates = corners[:,None,:] + ((0,0,0),(0,1,0),(0,0,1),(0,1,1))
            grid = np.moveaxis(field,axis,0)
            samples = grid[tuple(candidates.transpose(2,0,1))]
            choice = np.where(samples<0.,np.inf,samples).argmin(axis=1)
            chosen = tuple(candidates[np.arange(len(candidates)),choice].T)
            grid[chosen] = -.25*grid[chosen]-.001
            a[chosen] = True
        if not changed:
            break
    shape = np.array(field.shape)
    stride = field.strides[0]//field.itemsize,shape[2],1
    edges,locations = [],[]
    for d in range(3):
        here = np.array(np.nonzero(np.diff(inside,axis=d))).T
        first = here@stride
        a = field.ravel()[first]
        b = field.ravel()[first+stride[d]]
        t = a/(a-b)
        at = np.stack([axis[indices] for axis,indices in zip(axes,here.T)],axis=1)
        at[:,d] += t*(axes[d][here[:,d]+1]-at[:,d])
        locations.append(at)
        e,f = stride[(d+1)%3],stride[(d+2)%3]
        cells = first[:,None] - [0,e,e+f,f]
        cells[a>0] = cells[a>0,::-1]
        edges.append(cells)
    _, index = np.unique(np.vstack(edges).ravel(),return_inverse=True)
    quads = index.reshape(-1,4)
    count = np.bincount(index)
    def average(points):
        return np.column_stack([np.bincount(index,axis)/count for axis in points.T])
    v = average(np.vstack(locations).repeat(4,axis=0))
    next_index = np.roll(quads,1,axis=1).ravel()
    for factor in (.46,.32,-.23):
        v += factor*(average(v[next_index])-v)
    f = quads[:,[0,1,2,0,2,3]].reshape(-1,3).astype(np.int32)
    m.groups.setdefault(m.part,[]).append(np.arange(m.total,m.total+len(v)))
    m.vertices.append(v)
    m.slots.append(color(*v[f].mean(axis=1).T).astype(np.int32))
    m.faces.append(f+m.total)
    m.total += len(v)


def _section(field_coord,x,z,rows):
    rows = _curve(rows,4)
    cx,cz,r,h = (np.interp(field_coord,rows[:,0],axis) for axis in rows[:,1:].T)
    lateral = np.hypot((x-cx)/r,(z-cz)/h)-1.
    end = np.maximum(rows[0,0]-field_coord,field_coord-rows[-1,0])
    return np.maximum(lateral*np.minimum(r,h),end)


def _union(a,b,r):
    return np.minimum(a,b)-.25/r*np.maximum(0.,r-abs(a-b))**2


def _trunk(m,throat,legs):
    """A single surface through four limbs, muscular girdles, neck and skull.

    The straight bind pose allows the head to reach the ground without making
    the poll compress into the shoulder when the doe turns to look around.
    """
    step = 26. if m.draft else 9.7
    # Bias samples toward the slender muzzle and lower legs.
    ahead = np.arange(-1100,-740,step*.64)
    axes = (np.arange(-216,217,step*.84),
            np.r_[ahead,np.arange(-740,685,step)],np.arange(-12,970,step))
    x,y,z = np.ix_(*axes)
    muzzle = [(-264,-25,21,17),(-249,-23,40,30),(-222,-22,43,35),
              (-192,-18,40,38),(-173,-14,41,41),(-151,-9,46,48),
              (-130,-3,56,55),(-104,0,67,65),(-76,-1,75,75),
              (-45,-1,77,84),(-14,2,73,78),(14,6,60,67),(40,8,56,61)]
    throatline = [(-803+y,0,756+z,r,h) for y,z,r,h in muzzle]
    trunk = [(-730,0,768,58,67),(-653,0,770,65,77),(-574,0,768,77,91),
             (-507,0,762,89,107),(-424,0,749,103,132),(-360,0,728,116,155),
             (-290,0,703,130,174),(-238,0,703,137,182),(-175,0,712,144,195),
             (-108,0,703,151,199),(-25,0,694,159,191),(78,0,690,160,183),
             (170,0,697,150,173),(241,0,720,137,159),(317,0,739,143,158),
             (391,0,743,153,158),(468,0,743,145,143),(516,0,749,119,112),
             (540,0,749,66,66),(551,0,755,10,15)]
    f = _section(y,x,z,throatline+trunk)
    for profile in legs:
        slices = [(h,x,y,w,d) for x,y,h,w,d in profile]
        limb = _section(z,x,y,slices)
        f = _union(f,limb,42.)
    # A long sloping scapular ridge and a rounder semitendinosus behind
    # the femur. Both pass under the same continuous coat.
    for s in (-1,1):
        shoulder = np.sqrt(((x-s*107)/43)**2+((y+233-.24*(z-680))/76)**2+((z-696)/146)**2)
        f = _union(f,(shoulder-1)*43,24.)
        hind = np.sqrt(((x-s*114)/55)**2+((y-418-.37*(z-714)-s*30)/91)**2+((z-721)/146)**2)
        f = _union(f,(hind-1)*55,27.)
    palette = np.array([m.tone('412b20',.043*i) for i in range(8)])
    pale = np.array([m.tone('eddbb3',.14*i) for i in range(8)])
    def color(x,y,z):
        t = np.clip((z-775)/125,0.,1.)
        shade = palette[np.rint(6*t*t).astype(int)]
        head = (y<-829)&(abs(x)<40)&(z>770)
        shade[head] = palette[4]
        light = np.clip((604-z)/70,0.,1.)*np.clip(1.4-abs(x)/85,0.,1.)
        shade = np.where(light>.02,pale[np.rint(7*light).astype(int)],shade)
        shade[(y<-1004)&(z<734)] = pale[4]
        shade[(z<93)&(abs(x)>80)] = palette[6]
        # Short buff streaks above and below each eye, fading toward the muzzle.
        brow = np.hypot((y+918)/36,(z-775)/22)
        shade[(brow<1.3)&(abs(x)>41)] = pale[2]
        shade[(brow<.96)&(abs(x)>41)] = pale[4]
        shade[(y<-682)&(y>-888)&(z<728)&(abs(x)<50)] = throat
        # Broken pale lower eye stripe, darker temporal plane and soft
        # charcoal muzzle. No continuous white circle around either eye.
        cheek = ((y+926)/59.)**2+((z-744-.11*(y+918))/10.)**2
        shade[(cheek<1.)&(abs(x)>43)] = pale[3]
        shade[(cheek<.41)&(abs(x)>44)] = pale[5]
        shade[(abs(x)<29)&(y<-964)&(z>752)] = palette[6]
        shade[(y<-1052)&(abs(abs(x)-23)<11)&(z>733)&(z<754)] = m.mat('181416','skin')
        return shade
    m.part='back'
    # The rear of each nasal passage must remain dark even when viewed
    # directly down the nares. Recess the upper muzzle into the nasal pad.
    opening = np.sqrt(((abs(x)-21)/9.)**2+((z-743)/11.)**2+((y+1062)/16.)**2)
    f = -_union(-f,8*(opening-1),2.1)
    _skin(m,f,axes,color)
    m.part='body'


def _bend(v,g,swing,face,head,root):
    """Two pivot joints joined by a Hermite arc along the cervical spine."""
    indices = g['back']
    p = v[indices]
    t = root[1]-p[:,1]
    z = p[:,2]-root[2]
    rest = np.column_stack((p[:,0],z,t))
    reach = head - (root+swing[:,2]*533)
    base = np.clip(t/237,0,1)[:,None]
    neck = root+rest@swing.T+base*reach
    jaw = head+np.column_stack((p[:,0],533-t,z))@face.T
    def ease(x):
        x = np.clip(x,0.,1.)
        return (x*x*(3.-2.*x))[:,None]
    poll = ease((t-431)/96.)
    posed = neck+poll*(jaw-neck)
    use = (t>-42)&(t<237)
    # Fold the ventral and dorsal lines separately, away from the shoulder.
    q = ((t[use]+42)/279)[:,None]
    start = p[use].copy()
    start[:,1] = root[1]+42
    end = rest[use].copy()
    end[:,2] = 237
    end = root+end@swing.T+reach
    span = np.linalg.norm(end-start,axis=1)[:,None]
    tangent = (1-q)*(0.,-1.,0.) - q*swing[:,2]
    posed[use] = start+(end-start)*(3-2*q)*q*q+1.2*span*q*(1-q)*tangent
    leg = ease((z+230)/146.) + ease((t-75)/129.)
    weight = (t>=-42)[:,None]*np.minimum(1.,leg)
    v[indices] = p+weight*(posed-p)


def _rhinarium(m):
    """Soft triangular nose with open paired nares and recessed dark mucosa."""
    step = 4.2 if m.draft else 1.7
    axes = tuple(np.arange(a,b,step) for a,b in ((-49,49),(-290,-210),(-54,14)))
    x,y,z = np.ix_(*axes)
    end = np.sqrt((x/30)**2+((y+258)/17)**2+((z+17)/17)**2)
    f = (end-1)*17
    for s in (-1,1):
        wing = np.sqrt(((x-22*s)/16)**2+((y+253)/14)**2+((z+13)/15)**2)
        f = _union(f,(wing-1)*14,7.)
    mid = np.sqrt((x/12)**2+((y+260)/12)**2+((z+29)/12)**2)
    f = _union(f,(mid-1)*11,9.)
    def nares(x,y,z):
        dx,dy,dz = abs(x)-24,y+261,z+13
        along = .59*dx-.81*dy
        across = .81*dx+.59*dy
        return (np.sqrt((along/13)**2+((across-.47*dz)/5.1)**2+(dz/8.1)**2)-1)*5
    cut = nares(x,y,z)
    f = -_union(-f,cut,2.4)
    nose = m.mat('332724','nose')
    cavity = m.mat('130f10','matte')
    def color(x,y,z):
        return np.where((nares(x,y,z)<.87)&(.59*abs(x)-.81*(y+261)<18),cavity,nose)
    _skin(m,f,axes,color)
    for s in (-1,1):
        m.egg((s*21,-257,-13),(6.,5.,8.8),m.mat('100c0d','skin'),10,_ry(s*.4))


def _antlers(m):
    """Four-tined beams with a knurled burr and paler, polished tips."""
    m.part = 'head'
    tones = np.array([m.mat(c,'matte') for c in ('624a34','81664c','997857','b09370','c4ab85','dac29e','e3ceab')])
    for s in (-1,1):
        def tine(path,n=7):
            x,y,z,r = path[-1]
            def bone(X,Y,Z):
                shade = np.clip((Z-82)/90.,0.,3.)+2.6*np.clip((Z-z+75)/74.,0.,1.)
                shade += .44*np.cos(.67*X+.68*Y+.13*Z)
                return tones[np.clip(np.rint(shade).astype(int),0,len(tones)-1)]
            m.wire([(x*s,y,z,r) for x,y,z,r in path],bone,n)
        tine([(37,-53,51,23),(48,-49,91,18),(68,-42,127,18),(99,-24,163,18),
              (151,-8,205,18),(192,-17,236,15),(222,-48,261,14),(235,-97,275,13),
              (233,-141,282,12),(217,-189,285,10),(195,-231,290,8),
              (163,-263,298,5),(141,-279,310,1.2)],11)
        tine([(76,-38,140,12),(78,-45,161,13),(75,-55,198,10),
              (60,-71,235,6),(54,-91,270,1.)])
        tine([(147,-11,200,14),(165,-5,222,16),(177,5,259,13),(186,12,315,11),
              (179,20,357,8),(161,24,393,5),(146,20,431+8*s,1.3)])
        tine([(207,-34,252,12),(218,-41,278,13),(222,-44,317,11),
              (221,-38,360,8),(208,-38,401,5),(193,-48,431-12*s,1.2)])
        tine([(234,-105,272,11),(236,-113,295,11),(235,-109,327,8),
              (229,-115,360,6),(216,-127,397,1.)])
        # Bony collar and the fluting left by vessels in the growing velvet.
        m.egg((51*s,-46,94),(24,23,10),int(tones[1]),10,_ry(s*.46))
        if not m.draft:
            for i in range(16):
                a = tau*i/16
                dx,dy = cos(a),sin(a)
                m.egg((s*(52+20*dx),-46+21*dy,96-8*dx),(5.4,4.6,5.4),int(tones[i%3]),6)
            for q in (-1,1):
                m.wire([(s*(57+q*10),-59,110,2.8),(s*(90+q*10),-47,152,1.9),
                        (s*(127+q*6),-28,182,1.39),(s*152,-24,207,.56)],int(tones[2]))


def _doe(m):
    dusk,ochre = m.tone('482c22',.27),m.tone('cc9b65',.26)
    umber = m.tone('392a24',.73)
    cream = m.mat('e8d5b5')
    throat = m.mat('efdfc4')
    legs = [_deer_leg(m,s,rear,ochre) for s in (-1,1) for rear in (False,True)]
    _trunk(m,throat,legs)
    m.part = 'tail'
    m.loft([(0,583,667,7,7),(0,568,683,26,17),(0,558,719,46,31),
            (0,549,761,49,39),(0,529,807,42,43),(0,494,834,34,32),
            (0,477,850,18,17)], lambda x,y,z:np.where((y>554)&(abs(x)<30)&(z>695),dusk,throat),14)
    for s in (-1,1):
        for i in range(4):
            m.plume((s*(16+6*i),552,756),(s*(7+9*i),582,650+9*i),11,6,(0,1,0),
                    throat if i>1 else cream,3,True)
    # Jaw drops as a single bone when chewing.
    m.part = 'jaw'
    m.loft([(0,-254,-53,14,6),(0,-246,-56,30,12),(0,-211,-55,34,15),
            (0,-172,-53,34,16),(0,-113,-53,44,18),(0,-69,-49,55,26),
            (0,-33,-32,40,20)],lambda x,y,z:np.where(y<-145,throat,ochre),14,'y')
    m.part = 'head'
    _rhinarium(m)
    lip = m.mat('422722','lip')
    for s in (-1,1):
        m.wire([(0,-260,-44,1.2),(s*19,-254,-44,1.2),(s*33,-237,-44,1.35),
                (s*34,-214,-45,.8),(s*32,-199,-46,.23)],lip)
        _eye(m,s,(s*54,-117,15),(s*.89,-.403,.26),17.2,'663e24',.694,'48342a',.787)
        if not m.draft:
            rng = Random(701+s)
            for j in range(10):
                y = rng.uniform(-242,-202)
                z = rng.uniform(-39,-27)
                length = rng.uniform(14,26)
                drop = rng.uniform(-10,1)
                m.wire([(s*34,y,z,.25),(s*(39+length*.37),y-4,z+drop*.3+1,.17),
                        (s*(39+length),y-rng.uniform(11,22),z+drop,.031)],
                        m.mat('ac967e' if j%3 else '604a39','quill'),4)
        _pinna(m,s,dusk,umber,cream,throat)


def _pinna(m,s,dusk,umber,cream,throat):
    """Spoon-shaped outer ear, rolled helix, inner ridge and downy base."""
    m.part = 'ear'+str(s)
    n = 16 if m.draft else 40
    rows = [(0,0,-17,17,15),(.7,0,9,23,20),(-2,1,28,29,17),
            (-3,1,51,38,13),(-4,3,77,42,10),(-1,5,100,39,8.6),
            (3,7,120,30,7.2),(5,8,139,19,5.4),(8,10,155,8,3.5),(9,11,162,2,1.8)]
    cx,cy,height,w,thick = _curve(rows,1 if m.draft else 4).T[:,:,None]
    a = np.arange(n)*tau/n
    u = np.cos(a)
    x = s*cx+w*u
    z = np.broadcast_to(height,x.shape)
    bowl = _smooth((z-13)/39)*_smooth((158-z)/44)
    # Both faces of the cartilage bend out at the edges. The pink skin
    # lies inside the acoustic cup rather than on a second intersecting shell.
    y = cy+thick*np.sin(a)+bowl*(8-24*u*u+4.3*u*s)
    inner = m.mat('724636','skin')
    fold = m.mat('704231','skin')
    def color(x,y,z):
        q = np.interp(z,height[:,0],w[:,0])
        d = np.interp(z,height[:,0],cy[:,0])
        u = (x-s*np.interp(z,height[:,0],cx[:,0]))/q
        cup = d+_smooth((z-13)/39)*_smooth((158-z)/44)*(8-24*u*u+4.3*u*s)
        pink = np.where((abs(u)<.59)&(z>58)&(z<137),inner,cream)
        return np.where((abs(u)>.88)|(z>149),umber,np.where((y<cup)&(z>18),pink,dusk))
    m.sew(np.stack((x,y,z),-1),color)
    m.wire([(s*-8,-15,19,5),(s*-19,-13,32,6),(s*-22,-12,48,5.2),
            (s*-20,-10,65,3.5),(s*-15,-6,88,2),(s*-10,-2,106,.39)],fold,7)
    rng = Random(297+s)
    # Fine tapering hairs emerge from the inner fold at different depths.
    for j in range(16 if m.draft else 194):
        x = rng.uniform(-18,18)
        z = rng.uniform(18,54)
        drift = rng.uniform(-10,10)
        length = rng.uniform(14,57)
        thick = rng.uniform(.23,.47) if m.draft else rng.uniform(.10,.23)
        tint = m.mat(rng.choice(('cab295','ac8d70','93765e','e2cda9','eedcc0')),'hair')
        m.wire([(x,-10,z,thick),(x*1.06+drift*.24,-17,z+.34*length,thick*.8),
                (x+drift*.53,-16-abs(x)*.39,z+.7*length,thick*.56),
                (x+drift,-10-abs(x)*.48,z+length,thick*.14)],tint,3)
    m.part='head'


def _doe_pose(v,g,a,t):
    active = a!='still'
    phase = tau*t/6
    breath = (.84*sin(phase*2)+.16*sin(phase*3)) if active else 0.
    turn = .055*sin(phase) if active else 0.
    nod = .024*sin(phase*2) if active else 0.
    low = 0.
    if a=='graze':
        low = _hold(t,.04,1.60,4.46,5.98)
        turn += .13*low*sin(phase*2)
        nod += .047*low*(1+sin(phase*5))
    elif a=='lift':
        low = .39*_pulse(t,0,2.4)-.11*_hold(t,1.95,2.89,4.62,5.79)
        turn += .63*_hold(t,2.31,3.31,4.41,5.73)
    elif a=='ear-flick':
        turn += .44*_hold(t,1.25,1.76,2.92,4.37)-.18*_pulse(t,4.38,5.87)
    if active:
        _blink(v,g,15,t)
        # Brief fixations lead the neck and break up the slower scan.
        turn += .043*_hold(t,.45,.59,1.04,1.34)-.071*_hold(t,3.11,3.27,4.01,4.30)
        nod += (1.-low)*(.023*_pulse(t,1.92,2.48)-.017*_pulse(t,4.08,4.98))
        q = g['head']
        nose = _smooth((-v[q,1]-231.)/23.)*_smooth((v[q,2]+43.)/21.)
        sniff = .78*_pulse(t,1.23,1.68)+_pulse(t,1.65,2.09)+_pulse(t,3.15,3.67)
        v[q,0] *= 1.+.041*nose*sniff
        v[q,2] += 1.27*nose*sniff
    i = g['back']
    v[i,0] *= 1+.017*breath*np.exp(-((v[i,1]-44)/175)**2)
    _move(v,g,['tail'],(0,492,807),_rx(.33*_pulse(t,3.06,3.65) if active else 0.))
    # Separate joint at the poll allows the ears to stay clear while grazing.
    pitch = radians(54-118*low) + nod
    swing = _rz(.4*turn)@_rx(pi/2-pitch)
    root = np.array((0.,-270.,756.))
    head = root+swing[:,2]*533+np.array((0.,-91.*low,0.))
    for s in (-1,1):
        flick = (_hold(t,.47+.2*s,.595+.2*s,.706+.2*s,1.21+.2*s)
                 +_hold(t,3.08+.43*s,3.235+.43*s,3.33+.43*s,3.79+.43*s)
                 -.14*_pulse(t,3.67+.43*s,4.05+.43*s)) if active else 0.
        speed = .68 if a=='ear-flick' else .27
        listen = .07*sin(phase*2+.54*s) if active else 0.
        cup = _rz(s*(.34+.053*s+speed*flick+listen)-.31*turn)@_ry(
               s*(.85+.026*s+.42*low+.18*flick))@_rx(-.31-.92*low+listen)
        _move(v,g,['ear'+str(s)],(0,0,0),cup,(s*43,-13,46))
    chew = low*.04*(.5+.5*sin(phase*9)) if a=='graze' else 0.
    _move(v,g,['jaw'],(0,-54,-47),_rx(chew)@_rz(.013*low*sin(phase*9)))
    # Carry the skin of the lower lip along with the mandible.
    q = g['back']
    flesh = _smooth((-v[q,1]-923.)/75.)*_smooth((714.-v[q,2])/18.)
    v[q,2] -= flesh*chew*(-v[q,1]-857.)
    bank = .033*sin(phase*2)+.038*_pulse(t,2.99,4.7) if active else 0.
    face = _rz(turn)@_ry(bank)@_rx(radians(19+49*low)-nod)
    _bend(v,g,swing,face,head,root)
    _move(v,g,['head','jaw','eye-1','eye1','ear-1','ear1'],(0,0,0),face,head)


@lru_cache(maxsize=16)
def _sculpt(kind,color,draft):
    if kind not in MODELS:
        raise KeyError(kind)
    deer = kind in ('wildlife-deer','wildlife-stag')
    m = _Mesh(draft,color,'fur' if deer else 'feather')
    if deer:
        _doe(m)
        if kind=='wildlife-stag':
            _antlers(m)
    else:
        _bird(m,kind)
    return m.finish()


def mesh(kind,color,action,season,seconds,draft=True):
    """Return metre vertices, indexed triangles, per-face slots and materials."""
    source,faces,slots,materials,groups = _sculpt(kind,color,draft)
    vertices = source.copy()
    t = seconds%6.
    if kind in ('wildlife-deer','wildlife-stag'):
        if kind=='wildlife-stag':
            i = groups['back']
            x,y,z = vertices[i].T
            # A rutting buck carries much more mass in the neck and brisket.
            ruff = _smooth((-y-130.)/183.)*_smooth((y+801.)/240.)*_smooth((z-450.)/140.)
            frame = _smooth((y+740.)/210.)*_smooth((z-200.)/225.)
            vertices[i,0] *= 1.+.23*ruff+.085*frame
            vertices[i,2] -= 38.*ruff*_smooth((754.-z)/100.)
        _doe_pose(vertices,groups,action,t)
        vertices[:,1] += 178. if kind=='wildlife-stag' else 124.
        if kind=='wildlife-stag':
            vertices *= (1.16,1.14,1.09)
    else:
        _bird_pose(vertices,groups,kind,action,t)
        vertices[:,1] -= {'wildlife-robin':19.,'wildlife-cardinal':26.,'wildlife-jay':25.,
                          'wildlife-owl':5.,'wildlife-snowy':5.,'wildlife-hen':-4.,
                          'wildlife-mallard':-4.}[kind]
        vertices *= {'wildlife-snowy':(1.32,1.24,1.24),'wildlife-hen':(.96,.95,.94),
                     'wildlife-cardinal':(1.39,1.455,1.43),'wildlife-jay':(1.63,1.72,1.66)}.get(kind,1.)
    vertices[:,2] -= vertices[:,2].min()
    return vertices*.001,faces,slots,materials


def _folded(m,s,profile,palette,owl=False,duck=False,jay=False):
    """A folded wing with overlapping primaries, secondaries and covert rows.

    Feathers follow the convex hull of each wing. The outer vane rides over
    its neighbour and the shaft follows that same surface to the rounded tip.
    """
    m.part = 'wing'+str(s)
    under,flight,quill,edge,breast = palette
    data = _curve(profile,4)
    length = data[-1,0]-data[0,0]
    def coord(u,v,bias=0):
        t = data[0,0]+length*u
        x,b,r,h = (np.interp(t,data[:,0],col) for col in data.T[1:])
        a = v*1.54
        lateral = s*(x+(r+bias)*np.cos(a))
        other = b+(h+bias)*np.sin(a)
        return np.stack(np.broadcast_arrays(lateral,other,-t) if owl else np.broadcast_arrays(lateral,t,other),-1)
    n = 12 if m.draft else 24
    base = np.arange(n)*tau/n
    axis,x,b,r,h = _curve(profile,1 if m.draft else 3).T
    local = s*x[:,None]+r[:,None]*np.cos(base)
    across = b[:,None]-h[:,None]*np.sin(base)
    xyz = np.stack(np.broadcast_arrays(local,across,-axis[:,None]) if owl else
                   np.broadcast_arrays(local,axis[:,None],across),-1)
    m.sew(xyz,under)
    rng = Random(318+s)
    scale = length*.01
    # The longer primaries cross at the back. Shorter contour feathers
    # alternate between the rows, with pale rachides and shallow dark margins.
    for j,(a,bend,end,number) in enumerate(((.42,.69,.986,7),(.25,.45,.725,9),
                                            (.10,.25,.494,10),(.015,.16,.308,8))):
        if m.draft:
            t = np.array((.035,.39,.77,.975))[:,None]
            phi = np.arange(4)*tau/4
        else:
            t = np.array((.018,.16,.31,.45,.59,.72,.84,.925,.98))[:,None]
            phi = np.arange(8)*tau/8
        radius = np.sqrt(np.maximum(.01,1-((t-.54)/.55)**2))*(1-.14*t)
        for i in range(number):
            v = -1+(2*i+1)/number
            start = a+.035*v+rng.uniform(-.018,.016)
            finish = end-(.09 if j==0 else .043)*abs(v)+.027*v+rng.uniform(-.02,.018)
            u = (1-t)**2*start+2*t*(1-t)*bend+t*t*finish
            side = v*(.79+.17*t)+(.07-.13*t)+(.032 if j%2 else 0)
            side += rng.uniform(-.021,.023)*np.sin(t*pi)+rng.uniform(-.009,.014)*t
            band = side+(1.23/number)*np.cos(phi)*radius
            bias = scale*(.17+.27*j+.51*t+.41*radius*s*np.sin(phi))
            xyz = coord(u,band,bias)
            shade = flight if j==0 else (under if j==1 else breast)
            if j==2 and i%3==0:
                shade = quill
            # Gradual differences in wear across the folded primaries.
            hue = m.materials[shade][0]
            shade = m.mat(_mix(hue,'d2cbb9' if i%2 else '1d1616',rng.uniform(.022,.097)))
            if duck and j==1 and 1<=i<=6:
                # The iridescent blue speculum is edged in white and black.
                shade = m.mat('3850a5' if i%2 else '32478c')
                dark = m.mat('22262b')
                white = m.mat('f1eee0')
                pattern = np.where(t[:-1]<.19,white,np.where(t[:-1]>.79,white,
                          np.where((t[:-1]<.32)|(t[:-1]>.69),dark,shade)))
            elif jay and j<3:
                pattern = np.where(np.sin(12*t[:-1]+.19*i)>.48,quill,breast)
                if j==1 or j==2:
                    pattern[-1] = edge
            elif owl:
                pale = edge if (i+j)%3 else breast
                pattern = np.where(((np.floor((t[:-1]+i*.028)*5).astype(int)%2)==0)&(j<2),pale,shade)
                pattern[-1] = edge if i%3 else quill
            else:
                pattern = np.full((len(t)-1,1),shade)
                if j and (i%3!=1):
                    pattern[-1] = edge
            paint = np.broadcast_to(pattern,(len(t)-1,len(phi))).copy()
            if not (duck and j==1 or jay and j<3):
                paint[:,0] = quill
            m.sew(xyz,paint)
            if not m.draft:
                path = coord(u[:,0],side[:,0],scale*(.17+.27*j+.51*t[:,0]+.46*radius[:,0]))
                m.wire([(*pt,scale*(.083-.057*q/(len(path)-1))) for q,pt in enumerate(path)],
                       m.mat(m.materials[quill][0],'quill'),4)
    m.part = 'body'


def _talons(m,s,owl=False,snow=False):
    """Four weight-bearing toes with a separate hooked nail at each tip."""
    if owl:
        foot = np.array((s*38.,-30.,0.))
        shank = 8.2
        length = 46.
        skin = m.mat('b99b6e','skin')
        nail = m.mat('403730','quill')
        m.loft([(38*s,-27,6,12,16),(37*s,-24,15,17,20),(36*s,-17,29,22,24),
                (37*s,-10,46,27,27),(36*s,-8,70,31,34),(35*s,-3,82,27,32)],'ebe7df' if snow else 'c4ad88',12)
        for i in range(7):
            q = i*tau/7
            dx,dy = 19*cos(q),20*sin(q)
            m.plume((s*37+dx*.87,-11+dy*.82,52),(s*37+dx,-21+dy,11+3*(i%2)),
                    6.,2.9,(dx,dy,0.),'efefea' if snow else ('e0caa0' if i%2 else 'ad9170'),3,True)
    else:
        foot = np.array((s*10.,-4.-2*s,0.))
        shank = 1.02
        length = 17.2
        skin = m.mat('664438','skin')
        nail = m.mat('372b26','quill')
        m.wire([(*foot[:2],1.12,1.23),(s*10,-1.-2*s,7,.94),
                (s*10.8,6,18,1.),(s*10,8.8,22,1.42),(s*9,7,25,1.33),
                (s*9,1,32,1.84)],skin,8)
        m.plume((s*11,1,41),(s*10,8,21),4.,3.55,(s,0.,0.),'b69877',.8)
        if not m.draft:
            for j in range(8):
                t = j/8
                m.egg((s*(10+t*.8),(-1.-2*s)*(1-t)+6*t,7+11*t),
                      (1.07,1.1,.35),m.mat('806251','skin'),7,_rx(-.5))
    for dx,dy in ((-.52,-.74),(.05,-1.),(.59,-.63),(-.31,.62)):
        d = np.array((s*dx,dy,0.))*length
        def toe(t,z,r):
            x,y,_ = foot+d*t
            return x,y,z*shank,r*shank
        m.wire([toe(.015,1.43,1.05),toe(.23,1.44,.94),toe(.41,.86,.835),toe(.61,1.09,.78),
                toe(.81,.74,.735),toe(.93,.94,.54)],skin,6)
        m.wire([toe(.83,.92,.57),toe(.94,1.04,.49),toe(1.04,.84,.33),
                toe(1.09,.51,.19),toe(1.12,.086,.069)],nail,6)
        if not m.draft:
            for j in range(5):
                x,y,z,_ = toe(.34+j*.11,.89+.2*sin(j*pi/4),.65)
                m.egg((x,y,z+.61*shank),np.array((.7,.32,.22))*shank,
                      m.mat('d7bb8b' if owl else '876956','skin'),6,_rz(-dx/dy))


def _fan(m,root,tip,span,depth,colors,jay=False):
    m.part = 'tail'
    start,stop = np.array(root),np.array(tip)
    for j in range(9):
        u = (j-4)/4
        a = start+(u*.46*span,0.,0.)
        # Broad inner rectrices are laid over the narrower outside pair.
        b = stop+(u*span, (-.39*u*u+.046*sin(5*j))*span,(-.18*abs(u)+.018*cos(j))*span)
        color = colors[j%len(colors)]
        if jay:
            white = m.mat('ebeae4')
            stripe = m.mat('192130')
            def marks(x,y,z):
                return np.where(y>99.,white,np.where(np.cos(.47*y+.035*x)>.38,stripe,color))
            m.plume(a,b,.28*span,depth,(0.,0.,1.),marks,depth*.4)
        else:
            m.plume(a,b,.28*span,depth,(0.,0.,1.),color,depth*.4)
    m.part = 'body'



def _crest(m,jay):
    """A brush of loose feathers follows the swept-back crown."""
    m.part = 'crest'
    length = 31 if jay else 21
    tones = [m.mat(m.coat),m.tone('302633',.17),m.tone('efdcbd',.12)]
    for j in range(19):
        x = j-9
        drop = abs(x)**1.22
        tip = (.89*x+.6*sin(j),length*.68-.52*drop+1.6*cos(5*j),114.-.69*drop+1.7*sin(j))
        m.plume((1.53*x,-8.+1.2*cos(j),92),tip,
                2.2,.67,(0.,-1.,.34),tones[j%3],-1.3,m.draft)
        if not m.draft:
            m.plume((1.43*x,-7.,93),np.array(tip)+(.63,1.,.9),
                    .61,.26,(0.,-1.,.34),tones[(j+1)%3],-1.41,True)


def _songbill(m,cardinal,jay):
    m.part='head'
    if cardinal:
        upper = [(-49,77.3,.47,.48),(-46,78.4,2.59,1.47),(-41,80.1,5.7,3.4),
                 (-35,81.7,8.21,5.28),(-31,81.7,8.71,6.68)]
        lower = [(-48,77,.29,.22),(-42,75.87,4.82,1.73),(-35,74.66,7.6,3.62),
                 (-31,74.52,8.22,4.27)]
        pigment = ('df5426','c7441b')
    elif jay:
        upper = [(-59,78.2,.23,.42),(-54,79.1,1.86,.98),(-45,79.8,3.43,1.74),
                 (-37,80.2,5.21,2.88),(-31,80.7,6.15,3.67)]
        lower = [(-58.,78.1,.3,.27),(-49.,77.54,2.42,.75),(-37.,76.94,4.97,1.52),
                 (-31.,77.04,5.94,2.13)]
        pigment = ('232326','2d2f30')
    else:
        upper = [(-50.,77.4,.29,.29),(-48.7,78.2,1.03,.68),(-43,79,2.56,1.45),
                 (-37,79.4,4.4,2.11),(-34,79.7,4.7,2.5)]
        lower = [(-49,77.4,.28,.24),(-44,77.35,1.91,.66),(-39,77.22,3.56,1.2),(-34,77.12,4.17,1.59)]
        pigment = ('312725','43352d')
    # The upper culmen arches over a nearly flat cutting edge. Only the
    # mandible hinges, carrying the tongue and lining of the mouth with it.
    for j,rows in enumerate((upper,lower)):
        m.part = 'bill' if j else 'head'
        n = 14 if m.draft else 34
        a = np.arange(n)*tau/n
        y,cz,width,thick = _curve(rows,2 if m.draft else 5).T[:,:,None]
        q = -np.sin(a)
        shape = np.where(q>0 if j else q<0,q*(1.18-.18*abs(q)),q)
        x = width*np.cos(a)
        z = cz+thick*shape
        xyz = np.stack(np.broadcast_arrays(x,y,z),-1)
        keratin = m.mat(pigment[j],'beak')
        margin = m.mat(_mix(pigment[j],'17171a',.46),'beak')
        lining = m.mat('502a24' if cardinal else '291d1b','lip')
        band = (q+np.roll(q,-1))*.5*(-1 if j else 1)
        pigment_rows = np.where(band<-.71,lining,np.where(band<-.47,margin,keratin))
        m.sew(xyz,np.broadcast_to(pigment_rows,(len(y)-1,n)))
    m.egg((0,-39.,77.26),(1.81,5.,.43),m.mat('733d36','lip'),7)
    m.part='head'
    for s in (-1,1):
        if cardinal:
            c = (s*5.75,-37.8,83.4)
        elif jay:
            c = (s*3.41,-40.4,81.)
        else:
            c = (s*2.64,-39.1,80.7)
        m.egg(c,(.5,.72,.36),m.mat('452c23' if cardinal else '161618','skin'),7)


def _songbird(m,kind):
    """Species-specific mantle, mask, flight feathers, crest, bill and tail."""
    jay = kind=='wildlife-jay'
    red = kind=='wildlife-cardinal'
    saddle = m.mat(m.coat)
    dark = m.mat('202024')
    grey = m.mat('756f66')
    white = m.mat('e6e5e1')
    if red:
        breast = m.tone('f53824',.34)
        flank = m.tone('63301d',.41)
        wing_colors = (flank,m.tone('392c2a',.69),m.tone('673732',.51),saddle,flank)
        tail = (flank,saddle,wing_colors[2])
    elif jay:
        flank = m.mat('9598a2')
        wing_colors = (m.tone('1a2e50',.5),m.mat('1b2c49'),dark,white,saddle)
        tail = (saddle,m.tone('263354',.31),saddle)
    else:
        brown = m.tone('432e26',.46)
        lower = m.mat('e2d8c4')
        chest = [m.mat(c) for c in ('ad4b18','be531b','d0601d','d9782e','e59a53')]
        wing_colors = (brown,m.tone('2b2523',.6),m.tone('b68e68',.35),m.mat('b29874'),saddle)
        tail = (brown,m.tone('151b23',.48),saddle)
    def paint(x,y,z):
        # Broken boundary at the bib, lores and auriculars.
        variance = .64*np.sin(x*1.18+y*.31)+.71*np.sin(z*.85+x*.6)
        y = y+variance
        z = z+.45*variance
        if red:
            mask = ((z<89.)&(z>55.+abs(x)*.45)&(y<-18.-.056*(z-80.)**2))
            return np.where(mask,dark,np.where(y<-4.,breast,np.where(z<39,flank,saddle)))
        if jay:
            collar = (abs(z-(71.+.37*y))<3.7)&(y<3.)
            stripe = (abs(z-82-.12*(y+23))<1.76)&(y<-16)
            crescent = (y>-.28*(z-82.)-8.)&(y<-.26*(z-82.))&(z<92)&(z>69)
            face = (y<-2)&(z<91.)
            darks = collar | stripe | crescent
            return np.where(darks,dark,np.where(face|((z<51)&(y<22)),white,
                            np.where(z>86,saddle,np.where(y>10,saddle,flank))))
        rim = y+8.+.14*abs(x)+.012*(z-67.)**2
        bib = np.where(z>73,chest[1],np.where(z>55,chest[2],chest[3]))
        bib = np.where(z<48,chest[4],bib)
        bib = np.where((z>78)&(abs(x)<18),chest[0],bib)
        bib = np.where((z>70)&(z<77)&(abs(x)>15)&(variance>.28),chest[2],bib)
        return np.where((rim<0)&(z>43+.18*abs(x))&(z<96),bib,
               np.where((rim<4)&(z>43)&(z<96),grey,
               np.where(z<46+.06*y,lower,np.where(y>17,brown,saddle))))
    m.part = 'mantle'
    shape = [(0,2,23,4,6),(0,2,24.6,12,16),(0,3,27,16,22),(0,4,31,21,28),
             (0,6,37,26,34.5),(0,6,46,28.8,39.8),(0,4,54,29.2,39.7),
             (0,1,61,28.,36.8),(0,-4,67,25.,31.5),(0,-10,73,23.4,25.8),
             (0,-13,79,23.2,23.7),(0,-14,84,22.5,22.7),(0,-14,90,20.7,20.),
             (0,-13,95,17.,16.),(0,-12,99,11.,10.),(0,-12,101.,4.,4.)]
    if jay or red:
        # Leaner ribcage and a little more daylight under these longer birds.
        shape = [(x,y,z+4.*(max(0,68-z)/45)**2,w*(.93 if z<70 else 1.),
                  h*(.94 if z<70 else 1.)) for x,y,z,w,h in shape]
        shape[-3:] = [(0,-11,95,17.,18.),(0,-6.8,99.,13.7,14.),
                     (0,-1,103.,10.8,10.2),(0,6.3 if jay else 4.1,107.,6.4,6.3),
                     (0,14.4 if jay else 9.3,111.,1.6,1.45)]
    m.loft(_curve(shape,2 if m.draft else 6),paint,38 if m.draft else 49,steps=1)
    for s in (-1,1):
        m.part = 'legs'
        _talons(m,s)
        m.part = 'head'
        _eye(m,s,(s*17.86,-24.68,82.3),(s*.88,-.47,.07),3.77,
             '5c3721',.937,'25242a' if jay or red else '45352b',.795)
        wing = [(-13,21.,56,2.3,4),(-9,22.,54,5.5,11),(1,22.,52,8.15,17.6),
                (11,21.,51,8.2,15.8),(24,18.,51,7.2,14.5),(35,13.7,50,5.8,11.),
                (45,9.9,49,4.5,7.9),(54,6.4,47,3.3,4.8),(59,5.,47,1.5,1.8)]
        if jay or red:
            wing = [(1.12*t,.94*x,z+1.5,r,h) for t,x,z,r,h in wing]
        _folded(m,s,wing,wing_colors,jay=jay)
    _songbill(m,red,jay)
    if jay or red:
        _crest(m,jay)
    end = (0,107,48) if jay else (0,103,43) if red else (0,87,59)
    _fan(m,(0,24,49),end,11.8 if jay else 11.1,1.36,tail,jay)


def _smooth(t):
    q = np.clip(t,0.,1.)
    return q*q*(3.-2.*q)


def _look(v,g,pivot,rotation,bottom,top,extra=0.):
    """Flexible feather collar transitioning to a rigid skull."""
    i = g['mantle']
    p = v[i]
    f = _smooth((p[:,2]-bottom)/(top-bottom))[:,None]
    v[i] += f*((p-pivot)@(rotation-np.eye(3)).T+extra)
    _move(v,g,['head','bill','eye1','eye-1'],pivot,rotation,extra)


def _robin_pose(v,g,a,t):
    phase = tau*t/6
    _blink(v,g,82.3,t)
    gaze = .49*_hold(t,.38,.58,1.39,1.59)-.63*_hold(t,2.38,2.57,4.03,4.27)
    gaze += .074*_hold(t,.84,.947,1.23,1.41)+.16*_hold(t,4.89,5.03,5.41,5.62)
    lift = .13*_pulse(t,1.,1.65)+.17*_pulse(t,3.2,4.)-.116*_pulse(t,4.71,5.30)
    lift += .054*_pulse(t,.41,.67)-.052*_pulse(t,2.45,2.7)
    song = 0.
    if a=='sing':
        song = _hold(t,.32,.68,2.03,2.42)+_hold(t,3.2,3.57,4.95,5.39)
        trill = phase*28+.71*sin(phase*6)
        gape = song*(.58+.31*sin(trill)+.11*sin(phase*13))*(1-.55*_pulse(t,1.21,1.43))
        _move(v,g,['bill'],(0,-34,77),_rx(.41*gape))
        lift += .36*song
        gaze *= .48
        i = g['mantle']
        v[i,1] -= 2.6*gape*np.exp(-((v[i,2]-69)/6.)**2)*_smooth(-v[i,1]/26.)
    bank = .044*sin(2*phase)+.185*_hold(t,.92,1.14,1.27,1.58)-.13*_pulse(t,3.,3.66)
    turn = _rz(gaze)@_ry(bank)@_rx(-lift)
    if 'crest' in g:
        up = .11*song+.04*sin(phase*2)
        if a=='crest':
            up += .42*_hold(t,.58,1.18,2.1,2.78)+.27*_pulse(t,3.78,5.46)
        i = g['mantle']
        # The anterior edge lifts gradually out of the crown.
        blend = _smooth((v[i,2]-92.)/12.)[:,None]
        v[i] += blend*((v[i]-(0,-12,94))@(_rx(up)-np.eye(3)).T)
        _move(v,g,['crest'],(0,-12,94),_rx(up))
        _move(v,g,['crest'],(0,-12,70),turn)
    stretch = 1.31*song+.87*_pulse(t,.38,.65)+.95*_pulse(t,2.28,2.69)
    _look(v,g,(0,-12,70),turn,55.,74.,(0.,-.74*stretch,stretch))
    if 'crest' in g:
        v[g['crest']] += (0.,-.74*stretch,stretch)
    angle = .032*sin(phase*3)+.037*sin(phase*2)
    for s in (-1,1):
        settle = .04*_pulse(t,1.68+.036*s,1.99+.036*s)+.017*_pulse(t,4.21,4.52)
        _move(v,g,['wing'+str(s)],(s*21.,-8.,54.),_rx(settle)@_rz(-s*settle*.36))
    if a=='tail':
        angle += .35*_pulse(t,.42,.77)+.44*_pulse(t,2.,2.4)+.29*_pulse(t,4.77,5.24)
    tail = g['tail']
    v[tail,0] *= 1.+.27*angle*_smooth((v[tail,1]-23.)/52.)
    _move(v,g,['tail'],(0,24,49),_rx(angle)@_rz(.043*gaze))
    i = g['mantle']
    v[i,0] *= 1+.014*sin(phase*4)*np.exp(-((v[i,2]-48)/15.)**2)


def _bird(m,kind):
    if kind in ('wildlife-robin','wildlife-cardinal','wildlife-jay'):
        _songbird(m,kind)
    elif kind in ('wildlife-owl','wildlife-snowy'):
        _owl(m,kind=='wildlife-snowy')
    else:
        _mallard(m,kind=='wildlife-hen')


def _bird_pose(v,g,kind,action,t):
    if action=='still':
        return
    if kind in ('wildlife-robin','wildlife-cardinal','wildlife-jay'):
        _robin_pose(v,g,action,t)
    elif kind in ('wildlife-owl','wildlife-snowy'):
        _owl_pose(v,g,action,t)
    else:
        _mallard_pose(v,g,action,t)


def _owl(m,snow=False):
    # Round crown, a narrow throat under the facial discs and a deep,
    # downy breast. The paired wings sit over the sides of the barrel.
    base = m.mat(m.coat)
    breast = m.tone('fff3da',.40 if snow else .66)
    cream = m.mat('f6f6f2' if snow else 'ead6b8')
    side = m.tone('423b38',.14 if snow else .38)
    dark = m.mat('53504c' if snow else '4b3225')
    brown = m.tone('51443b',.35)
    shaft = m.mat('9b8770' if snow else '71503a')
    shade = m.mat('32281f')
    m.part='mantle'
    profile = [(0,24,29,25,25),(0,25,38,45,48),(0,26,55,64,63),
               (0,23,75,74,76),(0,19,105,80,89),(0,12,139,86,99),
               (0,6,180,90,104),(0,0,221,94,102),(0,-3,252,92,96),
               (0,-10,269,92,89),(0,-14,288,99,88),(0,-15,311,105,90),
               (0,-13,335,107,91),(0,-9,359,98,85),(0,-5,377,85,75),
               (0,-2,391,64,58),(0,-1,399,40,36),(0,0,402,12,12)]
    section = _curve(profile,2 if m.draft else 6)
    n = 64 if m.draft else 128
    angle = np.arange(n)*tau/n
    x = section[:,3,None]*np.sin(angle)
    y = section[:,1,None]-section[:,4,None]*np.cos(angle)
    z = np.broadcast_to(section[:,2,None],x.shape)
    # Flatten each cheek into a continuous, feathered sound collector.
    # A recess in the inner disc receives the eye, with no separate face mask.
    edge = np.hypot((abs(x)-41)/54,(z-318)/67)
    patch = _smooth((-y-7)/53)*_smooth((z-241)/39)
    y += (4.*np.exp(-edge**2*10)-23*(x/93)**2-4)*patch
    y += 1.25*np.sin(x*.26+z*.08)*np.cos(z*.23)*_smooth((z-65)/40)*_smooth((296-z)/55)
    def plumage(x,y,z):
        sideview = (y>-36)|(z<58)
        streak = np.sin(x*.31+np.sin(z*.053)*.78+np.sin(y*.22))
        bars = np.cos(z*.32+np.sin(x*.17)+np.sin(y*.11))
        flank = np.sin(y*.44+x*.20)*np.cos(z*.28+y*.06)
        bib = np.where(streak<-.07,breast,cream)
        if snow:
            marked = (bars>.63)&(abs(x)>28)&(streak<.71)
            bib = np.where(marked,dark,cream)
        else:
            darkline = np.where((bars>.69)|(streak<.90),shaft,dark)
            bib = np.where((streak>.73)|(bars-.8*streak>1.29),darkline,bib)
        plumage = np.where(sideview,np.where(flank>.66,side,base),bib)
        # Frontal ruff: broken concentric arcs rather than regular rings.
        span = np.hypot((abs(x)-41)/53,(z-318)/61)
        r = span+.034*np.sin(z*.42+x*.13)+.035*flank
        dish = np.where(r<.92,breast,side)
        dish = np.where((r<.87)&(r>.48)&(flank>.3),cream,dish)
        dish = np.where((r<.52)|(r>.96),brown,dish)
        dish = np.where(r<.41,dark,dish)
        dish = np.where(r<.32,shade,dish)
        dish = np.where((abs(x)<.35*(z-294))&(z<359),cream,dish)
        if snow:
            dish = np.where(r<.40,brown,cream)
        result = np.where((z>254)&(y<-48)&(r<1.11),dish,plumage)
        return np.where((z>362)&(r>1.)&(flank>.68),cream,result)
    m.sew(np.stack((x,y,z),-1),plumage)
    rng = Random(801)
    # Fine, slender shaft streaks run down the breast into short crossbars.
    if not snow:
        for j in range(35 if m.draft else 90):
            q = rng.uniform(-1.05,1.05)
            level = rng.uniform(88,226)
            def point(z):
                cy,w,d = (np.interp(z,section[:,2],a) for a in section.T[[1,3,4]])
                return np.array((sin(q)*w,cy-cos(q)*d,z))
            top = point(level+8)
            bottom = point(level-rng.uniform(6.,17.))
            m.plume(top,bottom,rng.uniform(1.7,3.2),1.46,(sin(q),-cos(q),0),
                    rng.choice((shaft,brown,side)),.95,True)
    _fan(m,(0,41,117),(0,141,18),38,5,(side,base,brown))
    for s in (-1,1):
        m.part = 'legs'
        _talons(m,s,True,snow)
        folded = [(-267,72,25,6,16),(-252,78,26,17,42),(-220,81,33,25,52),
                  (-185,80,40,28,63),(-142,74,50,30,62),(-97,68,62,24,56),
                  (-64,58,75,22,48),(-32,46,89,17,32),(-17,39,97,6,13)]
        colors = (side,brown,dark if snow else shaft,cream,base)
        _folded(m,s,folded,colors,owl=True)
        m.part = 'head'
        _eye(m,s,(s*39.,-101.,322.),(s*.16,-1.,.06),16.5,
             'cea131' if snow else '563921',.936,'443b35' if snow else '352823',.534 if snow else .81)
    m.part='bill'
    horn = m.mat('352e2b' if snow else 'ac854e','beak')
    m.loft([(0,-113,277,3,4),(0,-112,283,7,8),(0,-108,298,12,13),
            (0,-105,304,13,15)],horn,11)
    m.part='head'
    m.loft([(0,-126,274,1.1,1.2),(0,-125,282,4.1,4.3),(0,-122,294,9,8),
            (0,-115,303,12,12),(0,-107,311,15,14),(0,-101,322,14,10),
            (0,-97,330,8,6)],m.mat('241f1e' if snow else 'cbaa74','beak'),13)
    for s in (-1,1):
        # Rictal bristles flare irregularly beside the hooked beak.
        for j in range(8 if m.draft else 31):
            x = rng.uniform(3,15)
            h = rng.uniform(331,346)
            m.plume((s*x,-102.,h),
                    (s*(x+6+rng.uniform(-1,5)),-121+x*.43,318-x-rng.uniform(4,21)),
                    rng.uniform(.74,1.82),.67,(0,-1,0),
                    cream if snow or j%4 else breast,rng.uniform(1.74,4.03),True)


def _owl_pose(v,g,a,t):
    phase = tau*t/6
    _blink(v,g,323,t)
    pan = .83*_hold(t,.37,.79,1.88,2.58)-1.06*_hold(t,2.51,3.12,4.64,5.39)
    pan += .068*_hold(t,1.12,1.26,1.59,1.89)-.126*_pulse(t,3.61,4.04)
    roll = .037*sin(phase*2)
    dip = .057*sin(phase)
    if a=='tilt':
        pan *= .43
        roll += .54*_hold(t,.61,1.25,1.89,2.97)-.47*_hold(t,3.27,3.89,4.47,5.08)
    if a=='hoot':
        pan *= .21
        cry = _pulse(t,.61,1.34)+.64*_pulse(t,2.,2.38)+_pulse(t,2.38,4.25)
        _move(v,g,['bill'],(0,-97,307),_rx(.36*cry))
        dip -= .21*cry
        i = g['mantle']
        v[i,1] -= 8.*cry*np.exp(-((v[i,2]-241.)/24.)**2)*_smooth(-v[i,1]/66.)
    pivot = (0,-10,292)
    # Interpolate angles along the collar to preserve the circular section
    # through the owl's unusually large head turns.
    peer = _pulse(t,.38,1.56)+.65*_pulse(t,3.28,4.61)
    _look(v,g,pivot,_ry(roll)@_rx(dip),211.,278.,(1.27*peer,-5.2*peer,2.8*peer))
    i = g['mantle']
    yaw = pan*_smooth((v[i,2]-191.)/83.)
    x,y = v[i,0],v[i,1]+10
    v[i,0],v[i,1] = x*np.cos(yaw)-y*np.sin(yaw),x*np.sin(yaw)+y*np.cos(yaw)-10.
    _move(v,g,['head','bill','eye1','eye-1'],pivot,_rz(pan))
    i = g['mantle']
    v[i,0] *= 1+.013*sin(phase*2)*np.exp(-((v[i,2]-172.)/45.)**2)


def _webfeet(m,s):
    m.part = 'legs'
    amber = m.mat('c16a28','skin')
    foot = m.mat('d57b31','skin')
    toe = m.mat('b25921','skin')
    nail = m.mat('534334','matte')
    x = s*52.
    m.wire([(s*48,40,45,11),(s*52,44,23,10),(x,26,8,8)],amber,9)
    for j in range(3):
        dx = s*(-15,10,31)[j]
        length = (52,72,52)[j]
        m.wire([(x,27,6,5.8),(x+dx*.4,27-length*.4,4.5,4.1),
                (x+dx*.9,27-length*.9,3.5,3.52),(x+dx,27-length,3.7,2.7)],toe,7)
        m.wire([(x+dx*.97,28-length,3.6,2.67),(x+dx,23-length,3,2.2),
                (x+dx*1.07,21-length,1.3,.8)],nail,6)
    m.loft([(x+s*10,-40,3,2,1.3),(x+s*9,-33,3,12,1.7),(x+s*8,-24,3.1,22,2.2),
            (x+s*5,-2,3,16,1.9),(x,28,4,4,2.8)],foot,9,'y')


def _mallard(m,hen=False):
    body = m.mat(m.coat)
    black = m.mat('27242a')
    rump = m.mat('303337')
    wing = m.mat('654c36' if hen else '79695b')
    white = m.mat('f0e8d9')
    rust = m.mat('734132')
    neck = m.mat('153d31')
    green = m.mat('18543f')
    darkgreen = m.mat('102f2a')
    chestnut = m.mat('894837')
    mantle = m.tone('524238',.56)
    fine = m.tone('313238',.17)
    buff = m.tone('ffe0ac',.54)
    soot = m.mat('413026')
    def paint(x,y,z):
        if hen:
            scale = np.sin((z-.18*y)*.205+np.cos(x*.09))*np.sin(.12*y+.07*x)
            contour = np.where(scale>.32,mantle,np.where(scale<-.34,buff,body))
            return np.where(y<-142,buff,np.where(y>175,wing,contour))
        breast = np.where(z<63,rust,chestnut)
        gray = np.where(z>133,mantle,np.where(np.sin(z*1.5+.3*y)>.5,fine,body))
        return np.where(y>142+(z-85)*.29,rump,
                  np.where(y<(-75+.45*(z-100)-.014*abs(x)),breast,gray))
    # The keel is flattened just above the folded feet. The upper contour
    # climbs toward the tail, while the crop rounds into a smooth breast.
    keel = [(0,-189,97,15,17),(0,-182,97,34,38),(0,-162,99,61,62),
            (0,-129,99,76,78),(0,-89,93,88,87),(0,-45,91,95,89),
            (0,10,89,98,87),(0,54,88,96,85),(0,97,90,86,76),
            (0,141,94,68,56),(0,180,105,47,42),(0,217,119,27,26),
            (0,238,130,6,9)]
    _fan(m,(0,135,116),(0,264,146),44.,5.5,(white if not hen else buff,wing,rump))
    if not hen:
        for j in range(3):
            x = (j-1)*6.
            k = (j-1)*2.5
            m.part='tail'
            m.wire([(x,162,138,5.),(x,197,151,4.3),(x+1,215,165-k,3.1),
                    (x+3,219,175-k,2.9),(x+4,216,182-k,2.45),
                    (x+5,207,185-k,1.71),(x+6,196,180-k,.4)],black,7)
    for s in (-1,1):
        _webfeet(m,s)
        outline = [(-97,54,111,5,15),(-79,64,112,13,26),(-43,69,115,23,38),
                   (-4,69,116,30,45),(41,66,119,31,44),(94,60,123,26,38),
                   (141,50,126,19,31),(186,37,130,14,21),(222,23,134,9,13),
                   (245,16,137,4,5)]
        _folded(m,s,outline,(wing,soot if hen else black,mantle,
                            buff if hen else m.tone('f9f9eb',.24),body if hen else fine),duck=True)
    m.part='throat'
    # Rising neck, rounded cheeks, emerald crown and the white gorget.
    def headpaint(x,y,z):
        if hen:
            band = z-271.-(y+142)*.19
            return np.where((abs(band)<4.8)|(z>296),soot,
                            np.where((band>5)|(y<-155),buff,body))
        crown = np.where(z>292,darkgreen,np.where((abs(x)>23)&(z>246),green,neck))
        band = z-.075*(y+111)
        return np.where(band<186,rust,np.where((band<196)&(y<-67),white,crown))
    throat = [(0,-110,112,51,60),(0,-109,134,59,63),(0,-109,159,53,54),
            (0,-109,177,44,46),(0,-109,187,40,42),(0,-109,196,39,40),
            (0,-111,211,36,38),(0,-116,226,37,42),(0,-124,238,42,48),
            (0,-132,249,46,55),(0,-137,264,48,57),(0,-137,279,47,53),
            (0,-135,290,43,48),(0,-132,302,35,38),(0,-129,311,23,25),
            (0,-128,315,10,11)]
    step = 12.7 if m.draft else 5.2
    axes = (np.arange(-140,142,step),np.arange(-231,271,step),np.arange(-28,353,step))
    x,y,z = np.ix_(*axes)
    field = _section(y,x,z,[(b,a,c,d,e) for a,b,c,d,e in keel])
    collars = _section(z,x,y,[(c,a,b,d,e) for a,b,c,d,e in throat])
    def plumage(x,y,z):
        return np.where((z>172)&(y<-60),headpaint(x,y,z),paint(x,y,z))
    _skin(m,_union(field,collars,28.),axes,plumage)
    m.part='head'
    for s in (-1,1):
        _eye(m,s,(s*42.0,-152,273),(s*.94,-.32,.04),7.35,
             '674627',.98,'725231' if hen else '343124',.82)
    bill = m.mat('c47238' if hen else 'dcb142','beak')
    nail = m.mat('403830','beak')
    dark = m.mat('443b32' if hen else '73552d','beak')
    upper = [(0,-269,238,9,1.75),(0,-266,239,17,3.6),(0,-260,240,21,4.2),
             (0,-246,241,22,4.7),(0,-228,243,20,5.8),(0,-207,247,18,8.9),
             (0,-192,252,19.,12.),(0,-177,253,25.,15.),(0,-168,252,26.,13.)]
    def billpaint(x,y,z):
        patch = hen & ((z>248)|(y<-237)&(z>244))
        return np.where((z<237)|patch,dark,bill)
    m.loft(upper,billpaint,17,'y',3)
    m.egg((0,-266,238.),(7.6,5.,2.8),nail,10)
    for s in (-1,1):
        m.egg((s*12.3,-205,254.),(1.47,5.2,.93),m.mat('2d2119','skin'),10,_rx(.21)@_ry(s*.22))
        m.wire([(s*7,-267,236.,.32),(s*19,-258,236.,.66),(s*21,-246,236.6,.78),
                (s*19,-226,237.5,.69),(s*17,-203,238.,.96),
                (s*20,-184,238.,1.1),(s*21,-177,238.,.27)],dark,6)
        if not m.draft:
            for j in range(22):
                y = -253+2.17*j
                x = np.interp(y,[-253,-246,-228,-207],[19.,20.4,18.8,16.3])
                h = 236.+(y+253)*.041
                m.wire([(s*x,y,h+1,.27),(s*x,y+.53,h,.25),
                        (s*(x-.47),y+.68,h-.8,.07)],dark,4)
    m.part='bill'
    m.loft([(0,-266,235,11,1.),(0,-258,234,19,2.6),(0,-234,234,19,3.6),
            (0,-210,233,17,4.3),(0,-189,233,21,6.5),(0,-173,239,24,9.)],
           m.mat('b77130','beak'),13,'y',3)


def _mallard_pose(v,g,a,t):
    phase = tau*t/6
    _blink(v,g,273,t)
    sip = _hold(t,.8,2.43,3.07,4.81) if a=='drink' else 0.
    turn = (.34*_hold(t,.18,1.07,1.72,2.1)-.46*_hold(t,3.28,4.36,4.89,5.67))*(1.-sip)
    if a=='drink':
        turn *= .43
    bend = sip*1.14
    nod = .036*sin(phase*3)+.075*_pulse(t,1.23,2.5)
    nod += sip*(.058*_pulse(t,2.46,2.79)+.051*_pulse(t,2.88,3.16))
    turn += .064*_hold(t,1.16,1.38,1.61,1.89)*(1.-sip)
    if a=='drink':
        nod -= .32*_pulse(t,4.15,5.73)
    # Two pivots allow the neck to extend ahead of the breast, then the
    # bill dips independently. Folded feet stay in contact with the ground.
    joint = np.array((0.,-111.,143.))
    skull = np.array((0.,-130.,229.))
    neck = _rx(bend)
    swing = _rz(turn)@_ry(.039*sin(phase*2)*(1.-sip))@_rx(sip*.12+nod)
    offset = np.array((0.,-53*sip,-21*sip))
    i = g['throat']
    p = v[i]
    w = _smooth((p[:,2]-194.)/49.)[:,None]
    neckweight = (_smooth((p[:,2]-122.)/84.)*_smooth((-p[:,1]-19.)/54.))[:,None]
    v[i] += w*((p-skull)@(swing-np.eye(3)).T)
    v[i] += neckweight*((v[i]-joint)@(neck-np.eye(3)).T+offset)
    _move(v,g,['bill'],(0,-178,237),_rx(sip*(.047+.034*sin(phase*11))))
    _move(v,g,['head','bill','eye1','eye-1'],skull,swing)
    _move(v,g,['head','bill','eye1','eye-1'],joint,neck,offset)
    ruffle = 0.
    if a=='ruffle':
        ruffle = _hold(t,1.,1.86,3.24,4.35)*(.74+.26*sin(phase*9))
    for s in (-1,1):
        flex = ruffle*(1.+.112*s*sin(phase*9))+.028*_pulse(t,4.12+.07*s,4.84)
        _move(v,g,['wing'+str(s)],(s*56,-73,110),_rx(.15*flex)@_rz(-s*.116*flex))
    _move(v,g,['tail'],(0,148,117),_rx(.055*sin(phase*3)+ruffle*.13))
    for part in ('tail','throat','head','bill','eye-1','eye1','wing-1','wing1'):
        i = g[part]
        v[i,2] += 2.3*sin(phase*2)*_smooth((v[i,2]-14)/52.)
