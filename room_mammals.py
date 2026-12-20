"""Anatomical mammal meshes for the room builder and offline renderer.

An animal's relaxed pose is modeled once. A surface net joins the muscle
volumes into a continuous coat, and indexed lofts describe features such as
pinnae, guard hairs, eyelids and toes. Every pose uses that same bind mesh.
Coordinates below are in studio units, converted to metres on output.
"""
from functools import lru_cache
from math import sin, cos, pi
import numpy as np

MODELS = {
    'wildlife-cat': ('Sleeping tabby', 'Animals', .303, .509, .207, '#cf8248'),
    'wildlife-siamese': ('Seal-point Siamese', 'Animals', .254, .492, .312, '#d7bf9e'),
    'wildlife-tuxedo': ('Tuxedo shorthair', 'Animals', .284, .498, .216, '#262429'),
    'wildlife-persian': ('White Persian', 'Animals', .358, .471, .221, '#eee7de'),
    'wildlife-mainecoon': ('Silver Maine Coon', 'Animals', .376, .687, .302, '#8a8177'),
    'wildlife-dog': ('Sleeping golden retriever', 'Animals', .556, 1.08, .341, '#d59756'),
    'wildlife-labrador': ('Black Labrador', 'Animals', .558, 1.05, .324, '#252426'),
    'wildlife-beagle': ('Tricolour beagle', 'Animals', .364, .764, .238, '#ad622f'),
    'wildlife-corgi': ('Pembroke Welsh corgi', 'Animals', .331, .738, .384, '#cd813b'),
    'wildlife-dachshund': ('Black and tan dachshund', 'Animals', .228, .708, .164, '#282327'),
    'wildlife-fox': ('Red fox', 'Animals', .376, .749, .413, '#bd5727'),
    'wildlife-rabbit': ('Cottontail rabbit', 'Animals', .179, .322, .338, '#92725d'),
    'wildlife-squirrel': ('Red squirrel', 'Animals', .110, .257, .264, '#ad572b'),
}
ACTIONS = {
    'wildlife-cat': {'breathing':'Sleep', 'ear-flick':'Twitch ears', 'tail-flick':'Flick tail', 'nestle':'Nestle'},
    'wildlife-dog': {'breathe':'Sleep', 'dream':'Dream', 'tail':'Tail thump'},
    'wildlife-fox': {'rest':'Rest', 'listen':'Prick ears', 'sniff':'Scent the air'},
    'wildlife-rabbit': {'sniff':'Twitch nose', 'listen':'Turn ears', 'forage':'Forage'},
    'wildlife-squirrel': {'nibble':'Nibble', 'tail':'Flick tail', 'listen':'Look up'},
}
_CATS = ('cat','siamese','tuxedo','persian','mainecoon')
_DOGS = ('dog','labrador','beagle','corgi','dachshund')
_ALERT = ('siamese','corgi')
for _breed in _CATS[1:]+_DOGS[1:]:
    _kind = 'cat' if _breed in _CATS else 'dog'
    ACTIONS['wildlife-'+_breed] = dict(ACTIONS['wildlife-'+_kind])
for _breed in _ALERT:
    ACTIONS['wildlife-'+_breed] = dict(watch='Keep watch',listen='Turn ears',look='Look up',tail='Flick tail')
for _choices in ACTIONS.values():
    _choices['still'] = 'Hold still'


def _unit(p):
    return p / np.maximum(np.linalg.norm(p, axis=-1, keepdims=True), 1.e-9)


def _smooth(x):
    t = np.clip(x, 0., 1.)
    return t*t*(3.-2.*t)


def _rotation(rx=0., ry=0., rz=0.):
    a,b,c = np.radians([rx,ry,rz])
    u,v,w = cos(a),cos(b),cos(c)
    x,y,z = sin(a),sin(b),sin(c)
    return np.array([[v*w, x*y*w-u*z, u*y*w+x*z],
                     [v*z, x*y*z+u*w, u*y*z-x*w], [-y, x*v, u*v]])


def _tone(hex_code, ratio=1., light=0.):
    col = [int(hex_code[i:i+2],16) for i in (1,3,5)]
    return '#' + ''.join(f'{min(255,max(0,round(c*ratio+light))):02x}' for c in col)


def _field(axes, solids):
    """Soft union of oriented volumes. Positive distances are outside."""
    result = np.full(tuple(a.size for a in axes), 1.e4)
    for center, size, angles, radius in solids:
        xyz = [a-c for a,c in zip(axes,center)]
        rot = _rotation(*angles)
        sq = 0.
        for row,r in zip(rot.T,size):
            local = sum(v*scale for v,scale in zip(xyz,row) if abs(scale)>1.e-7)
            sq = sq + (local/r)**2
        d = (np.sqrt(sq)-1.)*min(size)
        result = np.minimum(result,d) - .25/radius*np.maximum(radius-np.abs(result-d),0.)**2
    return result


def _separate_diagonals(field):
    """Resolve the face ambiguity of a surface net between touching volumes.

    If four corners alternate in sign, two quads on each side would share
    the same edge. Extend the coat through the nearest outside sample.
    """
    for _ in range(5):
        changed = False
        for axis in range(3):
            plane = np.moveaxis(field,axis,0)
            mask = plane < 0.
            a,b = mask[:,:-1,:-1],mask[:,1:,:-1]
            c,d = mask[:,:-1,1:],mask[:,1:,1:]
            hits = np.argwhere((a==d)&(b==c)&(a!=b))
            if hits.size:
                changed = True
                for i,j,k in hits:
                    face = plane[i,j:j+2,k:k+2]
                    outside = np.where(face>=0.,face,np.inf)
                    index = np.argmin(outside)
                    if np.isfinite(outside.flat[index]):
                        face.flat[index] = -.12*face.flat[index]-1.e-8
        if not changed:
            break


def _shell(body, skull, step, join, flat):
    """One vertex per intersected cell, one oriented quad per crossed edge."""
    extents = []
    for center, size, rot, _ in body+skull:
        span = np.linalg.norm(_rotation(*rot)*size, axis=1)
        extents.extend((center-span, center+span))
    origin = np.min(extents,axis=0) - step*2.2 - join
    high = np.max(extents,axis=0) + step*2.2 + join
    samples = [np.arange(a,b,step) for a,b in zip(origin,high)]
    axes = np.ix_(*samples)
    f = _field(axes,body)
    if skull:
        head = _field(axes,skull)
        weight = np.clip(.5+.5*(f-head)/join,0.,1.)
        f = np.minimum(f,head) - .25/join*np.maximum(join-np.abs(f-head),0.)**2
    if flat:
        # Supported weight flattens the underside and paw pads against the floor.
        f = np.maximum(f,-axes[2])
    _separate_diagonals(f)
    shape = np.array(f.shape)
    stride = np.array([shape[1]*shape[2],shape[2],1])
    inside = f < 0.
    blocks = []
    hits = []
    for axis in range(3):
        point = np.array(np.nonzero(np.diff(inside,axis=axis))).T
        index = point @ stride
        lo = f.ravel()[index]
        hi = f.ravel()[index+stride[axis]]
        pos = point.astype(float)
        pos[:,axis] += lo/(lo-hi)
        ax,ay = stride[(axis+1)%3], stride[(axis+2)%3]
        corners = index[:,None] - [0,ax,ax+ay,ay]
        corners[lo>0.] = corners[lo>0.,::-1]
        blocks.append(corners)
        hits.append(pos)
    grid = np.concatenate(blocks)
    ids, inv = np.unique(grid.ravel(),return_inverse=True)
    quads = inv.reshape(-1,4)
    count = np.bincount(inv)
    positions = np.concatenate(hits)
    v = np.stack([np.bincount(inv,p.repeat(4))/count for p in positions.T],axis=-1)
    if skull:
        # Sample bind weights at cell centres, prior to relaxation.
        weight = np.mean([weight.ravel()[ids+i*stride[0]+j*stride[1]+k]
                          for i in (0,1) for j in (0,1) for k in (0,1)],axis=0)
    else:
        weight = np.zeros(len(ids))
    # Relax once, using only edge neighbours, to remove grid bias on thin limbs.
    nb = np.roll(quads,1,axis=1).ravel()
    v = .73*v + .27*np.stack([np.bincount(inv,p[nb])/count for p in v.T],axis=-1)
    triangles = quads[:,[0,1,2,0,2,3]].reshape(-1,3)
    return origin + v*step, triangles, weight


def _curve(rows, resolution):
    """Interpolating cubic spline, with tangent extension at the ends."""
    a = np.array(rows, dtype=float)
    if resolution == 1:
        return a
    ext = np.concatenate(([2*a[0]-a[1]],a,[2*a[-1]-a[-2]]))
    s = np.linspace(0.,len(a)-1,(len(a)-1)*resolution+1)
    i = np.minimum(s.astype(int),len(a)-2)
    t = (s-i)[:,None]
    b,c,d,e = (ext[i+j] for j in range(4))
    return c + .5*t*((d-b) + t*((2*b-5*c+4*d-e) + t*(-b+3*c-3*d+e)))


@lru_cache(maxsize=96)
def _rings(n,m):
    # Rings progress along their positive normal. End caps use the boundary
    # vertices themselves, avoiding collapsed triangles at a point.
    k = np.arange(m*(n-1))
    j = k - k%m + (k+1)%m
    tube = np.column_stack([k,j,j+m,k,j+m,k+m]).reshape(-1,3)
    t = np.arange(1,m-1)
    caps = np.column_stack([t*0,t+1,t]).astype(int)
    return np.vstack((tube,caps,caps[:,::-1]+(n-1)*m))


class _Sculpt:
    def __init__(self, animal, coat, draft):
        self.breed, self.draft = animal, draft
        self.animal = 'cat' if animal in _CATS else 'dog' if animal in _DOGS else animal
        self.lift = np.array({'siamese':(0.,.8,10.73),'corgi':(0.,3.61,17.44)}.get(animal,(0.,0.,0.)))
        self.alert = animal in _ALERT
        self.mats = []
        self.uv, self.lids = [], []
        self.rim = self.paint('#291815','lid')
        self.lid = self.paint('#37231f','lid')
        self.pupil = self.paint('#070608','pupil')
        self.cornea = self.paint('#e5f0ef','cornea')
        self.point_shades = self._palette(['#211b1c','#543d35','#ad8b70',coat],4) if animal=='siamese' else None
        self.v, self.f, self.s, self.groups, self.weights = [],[],[],[],[]
        self.total = 0
        self.joints = {}
        self.rng = np.random.default_rng(241)
        self.coat = self.paint(coat)
        self.deep = self.paint(_tone(coat,.73))
        self.shadow = self.paint(_tone(coat,.53))
        self.coat_shades = self._palette([_tone(coat,.34),_tone(coat,.68),coat,'#e6c39b','#f3e7d5'])
        self.ear_shades = self._palette(['#623633','#ad675b','#c38c76','#e6bf9e'],3)
        self.light = self.paint(_tone(coat,.91,34))
        self.cream = self.paint('#f5e4c8' if animal!='rabbit' else '#eee3da')
        self.rust = self.paint(_tone(coat,.82,8))
        self.black = self.paint('#352726')
        self.pink = self.paint('#c57d71','matte')
        self.lip = self.paint('#351e1b','lip')
        self.whisker = self.paint('#ebd8bf','hair')
        self.eye = self.paint('#191311','eye')
        self.iris = self.paint(dict(fox='#704a31',rabbit='#58402a',squirrel='#593619').get(animal,'#603822'),'iris')
        self.glint = self.paint('#e9ece4','glint')
        self.nose = self.paint('#211b1b' if animal in ('siamese','labrador','dachshund') else '#342526','nose')
        if animal=='siamese':
            self.iris = self.paint('#3f5a67','iris')
        if animal=='dachshund':
            self.tan = self.paint('#a85c31')
        if animal=='beagle':
            self.tricolor = self._palette(['#262020','#493225',coat,'#e8ad6d','#f4e7d0'])
        if animal in ('labrador','dachshund'):
            self.whisker = self.paint('#67544b','hair')
        self.nail = self.paint('#574039','matte')
        self.neck = (0.,0.,0.)
        self.torso = (0.,0.,0.)

    def paint(self, color, finish='fur'):
        self.mats.append((color,finish))
        return len(self.mats)-1

    def _palette(self, colors, steps=5):
        bank = []
        rgb = [[int(h[i:i+2],16) for i in (1,3,5)] for h in colors]
        for start,end in zip(rgb,rgb[1:]):
            for t in np.arange(steps)/steps:
                col = np.rint((1.-t)*np.array(start)+t*np.array(end)).astype(int)
                bank.append(self.paint('#%02x%02x%02x' % tuple(col)))
        return np.array(bank+[self.paint(colors[-1])])

    def tone(self, intensity):
        """-1 for guard-hair roots, 0 for base coat, +1 for the white bib."""
        index = np.clip(np.rint((1.+intensity)*10.),0,20).astype(int)
        return self.coat_shades[index]

    def add(self,v,f,mat,group='head',weight=None):
        v = np.asarray(v).reshape(-1,3)
        self.v.append(v)
        self.f.append(f + self.total)
        self.s.append(np.broadcast_to(mat,len(f)))
        self.total += len(v)
        self.groups.append((group,len(v)))
        if weight is None:
            weight = 0. if group in ('body','tail','arms') else 1.
        self.weights.append(np.broadcast_to(weight,len(v)))

    def surface(self, body, head, spacing, join, classify, group='body', flat=True):
        if head and self.alert:
            head = [(np.asarray(pos)+self.lift,r,rotation,k) for pos,r,rotation,k in head]
        v,f,w = _shell(body,head,spacing*(.927 if self.draft else .39),join,flat)
        p = np.mean(v[f],axis=1)
        if self.alert and head:
            p -= self.lift*w[f].mean(axis=1)[:,None]
        mats = classify(*p.T) if callable(classify) else classify
        if group=='head':
            w[:] = 1.
        if group == 'body':
            # Subtle changes in the lie of the coat over each muscle group.
            # Keep the muzzle, paws and eye sockets aligned to their landmarks.
            scale = spacing*2.6
            x,y,z = v.T/scale
            ripple = np.sin(x*3.2+y*1.49)*np.cos(z*2.4+y)*np.sin(z*2.+x*.84)
            q = v[f]
            normal = np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
            normals = _unit(np.stack([np.bincount(f.ravel(),n.repeat(3)) for n in normal.T],axis=1))
            v += normals*(ripple*.059*scale*(1.-w)*_smooth(z*.86))[:,None]
            if self.animal=='rabbit':
                # Spread the forward reach through the upper spine.
                w = np.maximum(w,_smooth((-v[:,1]+.44*v[:,2]-.92)*.089)*_smooth((v[:,2]-5.)*.15))
        self.shell_count = len(v)
        self.add(v,f,mats,group,w)

    def loft(self, rings, color, group='head', weights=None):
        n,m,_ = rings.shape
        f = _rings(n,m)
        if callable(color):
            centers = rings.reshape(-1,3)[f].mean(axis=1)
            color = color(*centers.T)
        self.add(rings,f,color,group,weights)

    def tube(self, path, color, group='head', sides=5, res=1, up=(1,0,0)):
        # Parallel transport around the curve, avoiding a twist where an ear
        # or tail changes direction. A fifth column gives an oval section.
        coords = _curve(path,res if self.draft else res*2)
        p = coords[:,:3]
        d = _unit(np.gradient(p,axis=0))
        normal = []
        a = np.array(up,dtype=float)
        if abs(d[0]@a)>.98:
            a = np.eye(3)[np.argmin(abs(d[0]))]
        for direction in d:
            a = a-direction*(a@direction)
            a /= max(float(np.linalg.norm(a)),1.e-8)
            normal.append(a)
        a = np.asarray(normal)
        b = np.cross(d,a)
        m = sides if self.draft else sides*2
        theta = np.arange(m)*(2*pi/m)
        x = np.maximum(coords[:,3],.007)[:,None]*np.cos(theta)
        y = np.maximum(coords[:,-1],.007)[:,None]*np.sin(theta)
        rings = p[:,None]+x[:,:,None]*a[:,None]+y[:,:,None]*b[:,None]
        if group=='tail':
            length = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
            self.tail_bind = (p, length/length[-1])
        self.loft(rings,color,group)

    def oval(self, center, radius, color, group='head', angles=(), sides=7, steps=5):
        n,m = (steps,sides) if self.draft else (steps*2,sides*2)
        phi = np.linspace(-1.49,1.49,n)[:,None]
        theta = np.arange(m)*(2*pi/m)
        v = np.stack((np.cos(phi)*np.cos(theta),np.cos(phi)*np.sin(theta),
                      np.broadcast_to(np.sin(phi),(n,m))),axis=-1)*radius
        self.loft(v @ _rotation(*angles).T + center,color,group)

    def orbit(self):
        head = self.v[:self.shell_count]
        for side in (-1,1):
            point,axes,tilt,open_eye = self.joints.pop('orbit'+str(side))
            radius = np.linalg.norm(axes[0])
            u,v,w = ((head-point-self.lift)@axes.T/(radius*radius)).T
            delta = _orbit_shift(u,v,w,side,tilt,open_eye)
            head += delta[:,None]*axes[0]

    def landmarks(self):
        self.coords = np.zeros((len(self.v),2),np.float32)
        for offset,uv in self.uv:
            self.coords[offset:offset+len(uv)] = uv
        self.uv.clear()
        # Recover the local bind basis after each breed's skull fit and
        # resting head rotation. Only eyelid vertices move on a blink.
        self.blinks = []
        for side,offset,bind,middle,shut in self.lids:
            idx = slice(offset,offset+len(bind))
            moved = self.v[idx]
            basis = np.linalg.lstsq(bind-bind.mean(axis=0),moved-moved.mean(axis=0),rcond=None)[0]
            self.blinks.append((side,idx,(middle-bind)@basis,(shut-bind)@basis))
        self.lids.clear()
        labels = np.full(len(self.v),'body',dtype='U6')
        labels[self.weights>.51] = 'head'
        for group,idx in self.groups.items():
            if group.startswith(('eye','lid')):
                labels[idx] = 'eye'
            elif group.startswith('ear'):
                labels[idx] = 'ear'
            elif group in ('snout','tail'):
                labels[idx] = group
            elif group=='arms':
                labels[idx] = 'paw'
            elif group=='body':
                labels[idx[idx>=self.shell_count]] = 'paw'
        if self.animal in ('rabbit','squirrel'):
            labels[(self.v[:,2]<self.torso[2]*.33)&(labels=='body')] = 'paw'
        self.regions = {name:np.flatnonzero(labels==name) for name in
                        ('head','snout','ear','eye','paw','tail','body')}

    def finish(self):
        self.v = np.vstack(self.v)
        self.f = np.vstack(self.f).astype(np.int32)
        self.s = np.concatenate(self.s).astype(np.int32)
        self.weights = np.concatenate(self.weights)
        by_group = {}
        i = 0
        for name,n in self.groups:
            by_group.setdefault(name,[]).append(np.arange(i,i+n))
            i += n
        self.groups = {k:np.concatenate(v) for k,v in by_group.items()}
        if 'tail' in self.groups:
            pts,t = self.tail_bind
            # Apply one blend factor to a whole tail section. Closest-point
            # weights would distort the outer arc of a tightly curled tail.
            self.tail_blend = np.repeat(t,len(self.groups['tail'])//len(pts))[:,None]
        if self.animal in ('cat','dog'):
            if self.alert:
                for key, indices in self.groups.items():
                    if key not in ('body','tail'):
                        self.v[indices] += self.lift
        self.orbit()
        if self.animal in ('cat','dog'):
            _breed_build(self)
        # Rest asymmetry. The cheek sinks into the forward paw while the
        # pelvis rolls and the tail wraps the outer haunch.
        if self.animal in ('cat','dog','fox','rabbit','squirrel'):
            if self.animal=='rabbit':
                shape = _rotation(1.8,-4.1,8.4)
                offset = (0.,-.26,-.21)
            elif self.animal=='squirrel':
                shape = _rotation(.65,3.7,-2.1)
                offset = (0.,.02,.0)
            elif self.animal in ('cat','dog'):
                angles,offset = _CARRIAGE[self.breed]
                shape = _rotation(*angles)
            else:
                shape = _rotation(-1.,-3.6,-14.)
                offset = (-.95,.91,.28)
            self.v += self.weights[:,None]*((self.v-self.neck)@shape.T+self.neck+offset-self.v)
            for key, joint in self.joints.items():
                if key.startswith('eye'):
                    p,up,front,width = joint
                    self.joints[key] = ((p-self.neck)@shape.T+self.neck+offset,
                                        up@shape.T,front@shape.T,width)
                else:
                    self.joints[key] = (joint-self.neck)@shape.T+self.neck+offset
        # Spread the pose of the skull gradually through the neck. Muscle
        # blending alone is too local for a large grazing or turning motion.
        _,y,z = self.v[:self.shell_count].T
        neck = self.weights[:self.shell_count]
        if self.animal=='rabbit':
            neck[:] = _smooth((-y+.61*z-1.23)/11.)*_smooth(z/13.)
        elif self.animal=='cat':
            neck[:] = _smooth((-y-6.)/10.)*_smooth(z/6.)
        elif self.animal=='fox':
            neck[:] = _smooth((z-11.7-y*.079)/10.)
        elif self.animal=='squirrel':
            neck[:] = _smooth((z-9.82-y*.19)/4.79)
        self.v[:,2] = np.where(self.v[:,2]<.16,self.v[:,2]*.35,self.v[:,2]-.104)
        # Set the lowest supported surface exactly on the ground plane.
        self.v[:,2] = np.maximum(self.v[:,2]-max(0.,self.v[:,2].min()),0.)
        lo,hi = self.v.min(axis=0),self.v.max(axis=0)
        self.center = (lo+hi)*.5
        self.center[2] = 0.
        lo[2] = 0.
        self.scale = np.array(MODELS['wildlife-'+self.breed][2:5])/(hi-lo)
        self.landmarks()
        return self


def _surface_distance(points, solids):
    out = 10000.
    for center,size,angle,r in solids:
        d = (np.linalg.norm((points-center) @ _rotation(*angle)/size,axis=-1)-1.)*min(size)
        out = np.minimum(out,d) - .25/r*np.maximum(r-np.abs(out-d),0.)**2
    return out


def _project(points, normal, skull, depth=2.):
    lo = np.full(points.shape[:-1],-depth)
    hi = -lo
    for _ in range(11):
        mid = (lo+hi)*.5
        inside = _surface_distance(points+mid[...,None]*normal,skull)<0.
        lo = np.where(inside,mid,lo)
        hi = np.where(inside,hi,mid)
    return points+mid[...,None]*normal


def _orbit_shift(depth, x, y, side, tilt, open_eye):
    """Orbital fossa, bony brow and upper lid crease in tangent coordinates."""
    r = np.sqrt(x*x+y*y)
    visible = _smooth((depth+1.28)*1.61)
    q = y - side*tilt*x + .155*(1.-x*x)
    brow = .131*np.exp(-(q-1.04)**2*4.17-x*x*.68)
    if open_eye:
        # Match the orbital hollow to the almond-shaped fissure, with
        # the skin resting on the globe below the lid and along the brow.
        aperture = np.hypot(x,(y-side*tilt*x+.04)/.65)
        support = _apex(x,y)+.105
        crease = .029*np.exp(-((aperture-1.17)*5.)**2)
        contact = (support-depth-crease)*_smooth((1.58-r)*2.26)
        socket = _smooth((1.217-aperture)*3.32)*np.maximum(.16,depth+contact+.07+.31*r*r)
        return (brow+contact-socket)*visible
    lobes = .103*np.exp(-8.14*(q-.32)**2)+.041*np.exp(-8.1*(q+.29)**2)
    fold = .104*np.exp(-24.*q*q)
    return (brow - .126*np.exp(-r*r*.69) + (lobes-fold)*_smooth((1.19-abs(x))*2.56))*visible


def _apex(u, v):
    """Surface of the globe in units of the orbital half-width."""
    return .132-.353*(u*u+v*v)


def _iris(a, p, axes, side):
    forward, along, up = axes
    group = 'eye'+str(side)
    profile = {'fox':(.916,.428,.671), 'cat':(.984,.455,.696),
               'rabbit':(.94,.78,.79),'squirrel':(.91,.77,.78)}
    radius, px, py = profile.get(a.animal,(.94,.652,.666))
    n = 16 if a.draft else 40
    ang = np.arange(n)*(2.*pi/n)
    # A pigment disc with a dark limbal ring, true pupil and species-specific
    # aperture. The iris shader samples these same coordinates from every view.
    outer = 1.084/radius
    r = np.array([outer,1.,.953,.885])
    rx = np.r_[r,px+.044,px,px*.57,.047]
    ry = np.r_[r,py+.044,py,py*.57,.047]
    u,v = np.cos(ang)*rx[:,None],np.sin(ang)*ry[:,None]
    z = _apex(radius*u,radius*v)
    z[5:] -= .007
    point = p+radius*(u[...,None]*along+v[...,None]*up)+z[...,None]*forward
    face = _rings(len(rx),n)
    bands = [a.rim, a.iris, a.iris, a.iris, a.iris, a.pupil, a.pupil]
    colors = np.r_[np.repeat(bands,n*2),np.full(n-2,a.rim),np.full(n-2,a.pupil)]
    a.uv.append((a.total,np.column_stack([u.ravel(),v.ravel()])))
    a.add(point,face,colors,group)
    if a.draft:
        # The live renderer does not trace a sky reflection.
        highlight = p + _apex(-.221,.176)*forward+.176*up-.221*along
        a.oval(highlight,[.066*np.linalg.norm(up)]*3,a.glint,group,sides=6,steps=4)
    else:
        r = np.linspace(1.068,.016,12)[:,None]
        u,v = np.cos(ang)*r,np.sin(ang)*r
        z = _apex(u,v)+.008+.051*_smooth(1.-r)
        cap = p+u[...,None]*along+v[...,None]*up+z[...,None]*forward
        # Convex corneal shell. Its rear surface sits behind the pigment.
        a.uv.append((a.total,np.column_stack([u.ravel(),v.ravel()])/radius))
        a.add(cap,_rings(len(r),n),a.cornea,group)


def _lid(a, point, axes, side, sign, skull, tilt):
    """Carve a pair of lids wrapping the same sphere, including a wet margin.

    The upper and lower lashes trace different arcs. Sample the midpoint too
    so the leading edge sweeps around the globe instead of passing through it.
    """
    forward, along, up = axes
    radius = np.linalg.norm(forward)
    family = a.animal
    half = {'cat':.531,'dog':.619,'fox':.526,'rabbit':.705,'squirrel':.72}[family]
    n = 11 if a.draft else 31
    t = np.sin(np.linspace(-pi*.5,pi*.5,n))
    arc = (1.-t*t)**(.68 if family in ('cat','fox') else .55)
    base = t*side*tilt
    close = base - .139*arc
    if sign>0:
        opening = base + half*arc*(1.-.096*side*t)
    else:
        opening = base - half*arc*(.82+.164*side*t)
    # Face attachment points are derived from the individual cranium.
    end_u = t*1.43
    end_v = base + sign*(1.04*arc+.092)
    outer = np.array([0.,.027,.079,.166,.26,.37,.48,.62,.78,.91,1.])[:,None]
    if a.draft:
        outer = outer[[0,2,4,6,8,10]]
    # Ease the skin back over a narrow lash rim, orbital pad and brow.
    def profile(blink):
        edge = opening+(close-opening)*blink
        u = t+(end_u-t)*outer
        v = edge+(end_v-edge)*outer
        # The leading margin crosses the limbus on closing. The rear of
        # each lid is buried inside the orbit, not visible on a profile.
        v -= sign*(.028+.033*blink)*(.22+.78*arc)*(1.-outer)
        r = np.sqrt(u*u+v*v)
        plane = point+u[...,None]*along+v[...,None]*up
        actual = _project(plane,forward/radius,skull,radius*2.25)
        depth = ((actual-point)@forward)/(radius*radius)
        base_h = depth+_orbit_shift(depth,u,v,side,tilt,True)
        lid = _apex(u,v) + .087 + .013*sign + .017*np.sin(pi*outer*4.)
        # Blend into the cranium before the brow. Taper the attachment
        # progressively to the face instead of a circular raised patch.
        contact = base_h-.079*_smooth((r-1.)*3.)
        h = np.maximum(lid,contact)
        h += _smooth((r-.932)*4.14)*(contact-h)
        h -= .117*_smooth((outer-.43)*2.05)
        h[0] -= .039
        # Return inside the skin and along the same section in reverse.
        height = h.copy()
        height[0] -= .125
        height[1:] -= .199
        height[-1] -= .041
        skin = point + u[...,None]*along + v[...,None]*up
        front = skin+h[...,None]*forward
        back = skin+height[...,None]*forward
        return np.concatenate([front,back[::-1]]).transpose(1,0,2).reshape(-1,3)
    bind = profile(0.)
    m = len(outer)*2
    # Each station runs from the wet edge to the orbital ridge, then
    # back under the fur. Caps at the canthi keep the strip watertight.
    face = _rings(n,m)
    if sign>0:
        face = face[:,::-1]
    fur = a.coat
    if a.breed=='siamese':
        fur = a.point_shades[1]
    elif family=='fox':
        fur = a.tone(-.64 if sign>0 else -.42)
    elif a.breed=='corgi':
        fur = a.tone(-.48 if sign>0 else .56)
    elif a.breed=='persian':
        fur = a.tone(-.254)
    root = a.shadow if a.breed not in ('siamese','persian') else a.rim
    colors = np.full(m,fur,dtype=int)
    colors[0] = colors[-1] = a.lid
    if a.draft:
        colors[1] = root
    else:
        colors[1] = a.lid
        colors[2] = root
        colors[3] = a.deep if a.breed!='siamese' else fur
        if family=='fox': colors[2:5] = a.tone(-.94)
    a.lids.append((side,a.total,bind,profile(.5),profile(1.)))
    slots = np.r_[np.tile(np.repeat(colors,2),n-1),np.full((m-2)*2,fur)]
    a.add(bind,face,slots,'lid'+str(side))


def _eyes(a, skull, anchor, yaw, width, open_eye=True, tilt=.12):
    family = a.animal
    for side in (-1,1):
        ang = np.radians(yaw)*side
        front = _unit(np.array([sin(ang),-cos(ang),.071]))
        point = _project(np.array(anchor)*[side,1.,1.],front,skull,width*1.83)
        along = np.array([cos(ang),sin(ang),0.])
        up = np.cross(front,along)
        axes = np.array([front,along,up])*width
        a.joints['orbit'+str(side)] = (point.copy(),axes,tilt,open_eye)
        if open_eye:
            a.joints['eye'+str(side)] = (point,up,front,width)
            _iris(a,point,axes,side)
            for sign in (-1,1):
                _lid(a,point,axes,side,sign,skull,tilt)
        if not open_eye:
            # A sleeping animal carries the whole eyelid in its skin.
            # Only the narrow lash line stands proud of the coat.
            t = np.linspace(-1.,1.,9 if a.draft else 21)
            y = side*tilt*t-.155*(1.-t*t)
            line = point+width*(t[:,None]*along + y[:,None]*up)
            line = _project(line,front,skull,width*1.52)
            depth = ((line-point)@front)/width
            long = a.breed in ('persian','mainecoon')
            pad = .131 if long else .066
            shift = _orbit_shift(depth,t,y,side,tilt,False) + pad*(1.-t*t)-.041*t*t
            line += shift[:,None]*width*front
            lash = .091 if long else .062 if a.animal=='dog' else .053
            sizes = width*lash*(.075+.925*(1.-t*t))*(1.+.23*t*side)
            if not a.draft:
                # A soft lash fringe, longest at the outer canthus.
                for j in range(2,len(t)-2):
                    q = line[j]-front*.026*width
                    sweep = side*(.14+.062*t[j]*side+.049*cos(j*5.66))
                    tip = q+width*(sweep*along+.067*front-(.035+.083*cos(j*3.2)**2)*up)
                    middle = (tip+q)*.5+.047*width*front
                    a.tube([(*q,.021),(*middle,.014),(*tip,.007)],a.lid,'lid'+str(side),sides=3,up=up)
            a.tube(np.column_stack((line,sizes)),a.lid,'lid'+str(side),sides=5,up=up)


def _face(a, center, radius, cheeks, whisker_length, count=4):
    """Nose pad, inset nostrils, philtrum and diverging whisker follicles."""
    x,y,z = center
    rx,ry,rz = radius
    g = a.animal
    pigmented = g in ('cat','rabbit') and a.breed!='siamese'
    nose = a.paint('#ab6460','nose') if pigmented else a.nose
    a.joints['snout'] = center
    # Broad dorsal plane, a cleft in the philtrum and a recessed nostril
    # on each side with a lateral alar slit carved into the same surface.
    canine = g in ('dog','fox')
    n = 36 if a.draft else 96
    phi = np.linspace(-1.54,1.54,19 if a.draft else 45)[:,None]
    theta = np.arange(n)*(2*pi/n)
    u = np.cos(theta)*np.cos(phi)**.74*(.98+.22*np.sin(phi))
    v = np.sign(np.sin(theta))*np.abs(np.sin(theta))**.76*np.cos(phi)
    w = np.broadcast_to(np.sin(phi),u.shape)
    def nares(u,w):
        side = abs(u)
        shift = .56 if canine else .62
        slit = w-.043+.54*(side-shift)
        h = .268 if canine else .204
        wing = np.hypot((side-shift)/.239,slit/h)
        edge,extent = (.746,.207) if g=='fox' else (.776,.266)
        tip = np.hypot((side-edge)/extent,(slit+.092)/.091)
        return np.minimum(wing,tip)
    front = _smooth(-v*2.25)
    hole = nares(u,w)
    groove = np.exp(-u*u*242.)*_smooth((.72-w)*1.39)
    depth = .381 if g=='fox' else .44
    v += front*(.124*groove+depth*_smooth((1.11-hole)*1.47)-.089*np.exp(-19*(hole-1.17)**2))
    w = w-.064*np.exp(-u*u*97)*np.maximum(0.,w)
    skin = np.stack([u,v,w],axis=-1)*radius + center
    nostril = a.paint('#100c0b','matte')
    def color(X,Y,Z):
        d = nares((X-x)/rx,(Z-z)/rz)
        return np.where((Y<y)&(d<.986),nostril,nose)
    a.loft(skin,color,'snout')
    if g!='dog':
        a.tube([(x,y-ry*.85,z-rz*.42,rx*.023),(x,y-ry*.28,z-rz*1.04,rx*.033),
                (x,y-.05*ry,z-rz*1.56,rx*.023)],a.lip,'snout',sides=4)
    rng = np.random.default_rng(846)
    for side in (-1,1):
        if g=='cat':
            mouth = [(0.,-.11,1.49,.039),(.41,-.31,1.91,.036),
                     (1.06,-.34,2.33,.026),(1.9,.06,2.49,.011)]
        else:
            mouth = [(0.,-.05,1.51,.032),(.84,.055,1.74,.043),(1.53,1.48,1.67,.012)]
        if g!='dog':
            a.tube([(x+side*rx*u,y+ry*v,z-rz*w,rx*r) for u,v,w,r in mouth],a.lip,sides=4,res=2)
        if g=='cat':
            # Short rows of dark follicle pits follow the bulging pads.
            for i in range(15):
                dx = .76+i%5*.41+rng.uniform(-.12,.12)
                dz = 1.44+i//5*.42-.094*(i%5)+rng.uniform(-.12,.12)
                depth = .386-.207*(dx-1.56)**2-.143*(dz-1.78)**2
                p = (x+side*rx*dx,y-ry*depth,z-rz*dz)
                a.oval(p,[rx*.036,ry*.045,rx*.034],a.lip,'snout',sides=4,steps=3)
        for i in range(count+3):
            t = i/max(1,count+2)
            root = np.array(cheeks)*[side,1.,1.] + [side*rx*rng.uniform(-.28,.16),
                    rx*(1.23*t-.62)+ry*rng.normal(0,.17),rz*(.56-1.12*t+rng.normal(0,.23))]
            if g=='cat':
                root += [-side*rx*rng.uniform(.64,1.65),-ry*rng.uniform(1.61,2.23),-.11]
            length = whisker_length*rng.uniform(.59,1.13)*(1.-.22*t)
            spread = .34-.51*t+rng.normal(0,.156)
            drift = rng.uniform(-.22,.13) if g=='cat' else rng.uniform(-.49,.04)
            arch = rng.uniform(.255,.491)
            sweep = rng.uniform(.26,.58)
            points = []
            for f in (0.,.24,.51,.79,1.):
                zoff = length*f*(spread+.11-arch*f)
                q = root + [side*length*f, length*f*(sweep*f+drift+t*.18),zoff]
                q[2] = max(.15,q[2])
                points.append((*q,(.016 if canine else .010)*(1.-.81*f)))
            a.tube(points,a.whisker,'snout',sides=3)


def _flews(a,skull):
    # At the lip, the loose skin rolls inward to meet the lower mandible.
    dog = a.animal=='dog'
    if dog:
        profile = [(-49.46,7.53,.075),(-48.87,6.97,.17),(-47.71,6.63,.218),
                   (-45.63,6.41,.263),(-43.92,6.37,.28),(-42.09,6.83,.286),
                   (-40.51,7.42,.252),(-38.91,8.1,.148),(-37.39,8.27,.043)]
    else:
        profile = [(-32.53,21.42,.043),(-31.84,21.35,.096),(-30.99,21.24,.084),
                   (-30.38,21.18,.062),(-29.81,21.13,.008)]
    if dog:
        front = np.array([0.,-1.,0.])
        center = np.array([[0.,-50.13,z] for z in (10.12,9.58,8.91,8.35,8.02)])
        line = _project(center,front,skull,4.)
        a.tube(np.column_stack((line+.082*front,[.046,.065,.066,.078,.094])),a.lip,sides=4)
    for side in (-1,1):
        normal = np.array([side,0,0])
        curve = np.array([[side*(5 if dog else 3),y,z] for y,z,_ in profile])
        curve = _project(curve,normal,skull,5.)
        widths = np.array([r for _,_,r in profile])
        curve += normal*.066
        if dog:
            # Follow the two soft whisker pads all the way into the central
            # groove. The jawline continues behind the front-facing lip.
            x = abs(curve[0,0])
            arc = np.linspace(0.,.84,8)
            points = np.column_stack((side*x*arc,np.full_like(arc,-50.),8.02-.56*arc-.44*np.sin(arc*pi)))
            points = _project(points,front,skull,5.)+.105*front
            curve = np.vstack((points,curve))
            widths = np.r_[.102+.031*arc,widths]
        a.tube(np.column_stack([curve,widths]),a.lip,sides=5,up=(0,0,1))
        spots = 5 if a.draft else 12
        for i in range(spots):
            t = i/spots
            if dog:
                y,z = -48.61+5.63*t, 8.23+1.18*(i%3)+.51*t
            else:
                y,z = -32.21+3.41*t, 22.14+.61*(i%3)+.41*t
            pivot = _project(np.array([side*(5. if dog else 3.),y,z]),normal,skull,4.)
            r = (.156 if dog else .081)*(.91+.22*sin(i))
            a.oval(pivot,[r,r*1.07,r*.81],a.deep,sides=4,steps=3)


def _pinna(a, side, path, lean, tone=None):
    """Concave auricle with a folded outer rim and contrasting ear lining."""
    profile = _curve(path,1 if a.draft else 3)
    centers = profile[:,:3]*[side,1.,1.]
    group = 'ear'+str(side)
    a.joints[group] = centers[0]
    n = 14 if a.draft else 28
    theta = np.arange(n)*(2*pi/n)
    c,d = np.cos(theta),np.sin(theta)
    u = c*profile[:,3,None]
    v = (d+.97*(1.-c*c))*profile[:,4,None]
    tilt = lean*side*pi/180.
    horizontal = np.array([cos(tilt),sin(tilt),0.])
    back = np.array([-sin(tilt),cos(tilt),0.])
    rings = centers[:,None] + u[:,:,None]*horizontal + v[:,:,None]*back
    edge = a.black if a.animal=='fox' else a.deep
    t = (np.arange(len(centers)-1)+.5)[:,None]/(len(centers)-1)
    channel = -np.sin(theta+pi/n)
    margin = _smooth((channel-.48)*3.)*_smooth((t-.05)*6.)*_smooth((1.03-t)*5.)
    inside = np.clip(.21+.71*t+.68*(1.-channel)-.39*margin*(1.-t),0.,1.)
    if a.animal in ('cat','rabbit') or a.breed=='corgi':
        pink = a.ear_shades[np.rint(inside*9).astype(int)]
    else:
        pink = a.tone(-1.+1.4*inside)
    edge_shade = (.39+.59*_smooth(t*3.-1.))*_smooth(t*3.6-1.8)
    shadow = -1.4*edge_shade if a.animal=='fox' else -.56*edge_shade
    rim = _smooth((channel-.15)*3.)*_smooth((.75-channel)*4.)
    outer = a.tone(shadow + rim*.67)
    if a.breed=='siamese':
        outer = a.point_shades[np.rint(.5+2.*rim).astype(int)]
        pink = a.ear_shades[np.rint(inside*4).astype(int)]
    if a.breed=='persian':
        outer = a.tone(-.052*edge_shade+.09*rim)
        pink = a.ear_shades[np.rint(4.+inside*5).astype(int)]
    slot = np.where(margin>.4,pink,outer)
    colors = np.r_[slot.flatten().repeat(2),np.full((n-2)*2,edge)]
    a.loft(rings,colors,group)
    if a.animal in ('squirrel','fox','cat'):
        for i in range(4 if a.draft else 14):
            t = a.rng.uniform(.0,1.)
            length = a.rng.uniform(.66,1.59) if a.animal=='squirrel' else a.rng.uniform(.07,.34)
            if a.breed=='mainecoon':
                length = 1.24+1.71*t
            tip = centers[-1]
            x,y,z = tip
            root = centers[-2] + horizontal*profile[-2,3]*(t-.5)*.9
            a.tube([(*root,.115), (x+side*(t-.5)*.42,y,z,.076),
                    (x+side*.57*t,y+.25,z+length,.008)],outer[-1,-1] if a.breed=='persian' else edge,group,sides=3)


def _toes(a,center,size,group='body',color=None, spread=0.,claws=True,n=4):
    x,y,z = center
    w,d,h = size
    color = a.cream if color is None else color
    if a.animal=='dog':
        spread += np.sign(x)*8.3
    if a.animal in ('dog','fox','cat'):
        a.oval((x,y+d*.22,z+h*.156),(w*1.032,d*.944,h*1.118),color,
               group,(0,0,spread),sides=9,steps=5)
    for j in range(n):
        t = (j-(n-1)*.5)*2/n
        outer = t*np.sign(x)
        depth = d*(1.-.21*t*t-.06*outer)
        mid = (x+t*w, y+d*(.39*t*t+.15*outer-.034), z*(1.-.09*t*t))
        ang = spread+t*10
        a.oval(mid,(1.47*w/n,depth,h*(1.-.094*abs(t))),color,
               group,(0,0,ang),sides=6,steps=5)
        if claws:
            dx = sin(np.radians(ang))*depth
            a.tube([(mid[0]+dx*.56,mid[1]-depth*.75,z-h*.12,.143*h),
                    (mid[0]+dx*.9,mid[1]-.94*depth,z-h*.23,.116*h),
                    (mid[0]+dx,mid[1]-1.043*depth,z-h*.45,.038*h)],a.nail,group,sides=4)


def _cat(a):
    a.neck = np.array((0.,-11.,10.))
    a.torso = (1.,3.,10.)
    trunk = [
        ((-.7,5,9.1),(10.9,14.,9.49),(0,0,-13),1.),
        ((-1.8,-5,9.45),(10.7,10.6,9.84),(12,0,-11),2.38),
        ((-1.1,-11,10.8),(8.1,7.6,8.39),(-4,0,0),2.67),
        ((1.7,13.4,9.42),(11.1,10.7,10.35),(0,0,-5),2.37),
    ]
    skull = [
        ((0,-18,10.4),(8.08,7.18,7.59),(7,0,0),1.),
        ((0,-22.86,6.48),(3.24,4.46,2.9),(14,0,0),.49),
        ((0,-24,9.11),(1.79,3.39,2.48),(34,0,0),.74),
    ]
    if a.alert:
        trunk.append(((0.,-11.95,16.8),(6.93,7.03,9.92),(29.,0.,0.),2.15))
        a.neck = np.array((0.,-13.1,16.3))
    for s in (-1,1):
        trunk.extend([
            ((s*6.3,-9.4,6.9),(4.,6.,7.),(-22,0,0),2.1),
            ((.4+s*8.3,9.42,7.92),(5.78,10.25,8.34),(14,0,-7),.89),
            ((.5+s*8.24,1.6,2.9),(4.76,8.5,3.4),(-3,0,-10),.86),
        ])
        skull.extend([
            ((s*4.34,-20.22,9.15),(3.71 if a.alert else 4.1,4.73,3.96),(0,-14*s,0),1.09),
            ((s*1.64,-24.4,7.3),(2.01,3.51,1.87),(0,8*s,-6*s),.27),
            ((s*3.74,-21.67,12.38),(2.88,3.19,2.17),(-8,0,21*s),.94),
        ])
    def pattern(x,y,z):
        # Mackerel markings follow the haunches and break into the typical
        # forehead M at the bridge of the nose.
        u = np.abs(x)
        ripple = .1*np.sin(x*1.3+y*1.1)+.14*np.cos(y*.72+z*1.4)
        phase = 1.32*y+.24*z + 1.52*np.sin(x*.43+z*.33) + .6*np.cos(y*.85)
        flanks = _smooth((np.cos(phase)+ripple-.02)*1.28)*_smooth((z-5.)*.39)
        flanks *= .49+.5*_smooth(.72*np.sin(x*.88+z*.33)+.39)
        temple = np.cos(2.91*u+.49*y+.81*np.sin(z*.75)+.42*np.sin(u*.81))
        brow = _smooth(1.26*temple)*_smooth((z-11.)*.5)
        cheek = _smooth((u-4.3)*.69)*_smooth(1.3*np.sin(2.48*z-.67*y))*_smooth((14.-z)*.64)
        face = np.maximum(brow,cheek)
        marking = flanks+(face-flanks)*_smooth((-y-10.)*.35)
        if a.breed=='siamese':
            mask = ((u/10.62)**2+((z-10.38)/8.4)**2 + ((y+25.61)/10.91)**2)
            limb = _smooth((3.8-z)*.28)*_smooth((6.-y)*.14)
            point = _smooth((1.17-mask)*1.28)*_smooth((-y-17.01)*.26)
            muzzle = np.exp(-((u-2.42)**2 + (z-7.16)**2 + (y+26.67)**2)/7.8)
            brow = np.exp(-((u-4.11)**2 + (z-12.68)**2 + (y+23.43)**2)/7.1)
            eye = np.exp(-((u-4.03)**2 + (z-10.53)**2 + (y+24.32)**2)/3.34)
            idx = 12.-12.45*point-3.65*limb-1.19*_smooth((z-9.)*.12)
            idx += 4.12*muzzle+3.91*brow-3.9*eye+.24*np.sin(2.22*z+1.21*x+.6*y)
            return a.point_shades[np.clip(np.rint(idx),0,12).astype(int)]
        if a.breed=='persian':
            # A dusting of silver in the tear lines and below the brow
            # keeps the closed lids legible even through the long cheek fur.
            orbit = ((u-4.08)/2.16)**2 + ((z-10.32)/1.02)**2 + ((y+24.51)/2.3)**2
            tear = ((u-2.69)/1.16)**2 + ((z-9.69)/.97)**2 + ((y+25.31)/1.54)**2
            shade = -.049-.032*np.sin(y*.56)+.065*ripple
            return a.tone(shade-.76*np.exp(-orbit)-.41*np.exp(-tear))
        if a.breed=='tuxedo':
            blaze = _smooth((1.09-.31*(z-10.)-abs(x-.67))*.78)
            bib = _smooth((6.1-u)*.63)*_smooth((9.89-z)*.78)
            return a.tone(.99*np.maximum(blaze,bib)*_smooth((-y-14.63)*.22)-.082+.032*np.sin(x))
        if a.breed=='mainecoon':
            marking = .32*marking+.83*_smooth(.5+np.cos(.72*y+.51*z+.64*np.cos(.86*x)))
        liner = np.exp(-((u-3.73)**2*.48+(z-10.67-.16*(u-3.5))**2*1.4+(y+24.47)**2*.26))
        m = -.84*marking + ripple*.36 + .06*np.sin(x*1.2+y*.86)-.78*liner
        cream = np.maximum(_smooth((9.72-z-.34*u)*.57),_smooth((.55-u+(11.42-z)*.49)*.78))
        if a.breed=='mainecoon':
            m -= .19*_smooth((z-11.)*.32)
            cream = np.maximum(cream,_smooth((7.-u)*.38)*_smooth((11.86-z)*.4))
        return a.tone(m+(1.-m)*_smooth((-y-18.)*.29)*cream)
    a.surface(trunk,skull,1.04 if a.alert else 1.01,1.52,pattern)
    point = a.breed=='siamese'
    def leg(x,y,z):
        if point:
            return a.point_shades[np.rint(12.*_smooth((y+24.)*.115)).astype(int)]
        if a.breed=='persian':
            return a.tone(0.*z)
        return a.tone(_smooth((-y-17.5)*.28))
    for s in (-1,1):
        a.tube([(s*6.5,-8.5,4.1,3.47,3.37),(s*6.45,-14.7,3.04,2.8,2.8),
                (s*5.1,-19.,2.77,2.48,2.32),(s*3.7+1.,-23.+s*.69,2.18,2.75,2.12),
                (s*3.4+1.,-24.9+s*.69,1.95,2.42,1.65)],
               leg,'body',sides=9,res=2)
        _toes(a,(s*3.41+1.,-24.7+s*.69,1.61),(2.94,2.35,1.6),color=a.point_shades[1] if point else None,claws=False)
        if a.breed=='persian':
            _pinna(a,s,[(5.49,-17.44,13.1,3.33,2.26),(5.99,-17.53,15.53,3.08,1.59),
                        (6.68,-17.97,17.73,2.34,1.31),(7.24,-17.7,19.12,1.58,.96),
                        (7.61,-17.41,19.84,.98,.64),(7.8,-17.29,20.17,.15,.13)],37)
        elif point:
            _pinna(a,s,[(4.36,-17.91,13.04,4.36,2.62),(5.17,-18.21,15.78,4.39,2.16),
                        (6.22,-18.04,18.23,3.76,1.81),(7.52,-17.83,20.41,2.65,1.28),
                        (8.31,-17.64,21.91,1.48,.83),(8.91,-17.57,22.89,.66,.45),
                        (9.17,-17.53,23.14,.16,.13)],25)
        else:
            _pinna(a,s,[(4.55,-18.45,14.1,3.72,2.41),(4.91,-18.53,16.26,3.63,1.59),
                    (5.75,-18.25,18.4,2.87,1.43),(6.68,-17.6,20.7,1.83,1.03),
                    (7.44,-17.23,22.4,.82,.49),(7.83,-17.,23.2,.096,.13)],29)
    _eyes(a,skull,(3.42,-24.35,10.98),14 if point else 22,1.47 if point else 1.83,point,.234 if point else .123)
    if not a.draft:
        # Supraorbital vibrissae spring from the brow at different angles.
        for side in (-1,1):
            for j in range(4):
                direction = _unit(np.array((side*.31,-1.,.46)))
                root = _project(np.array((side*(3.76+.26*j),-23.,12.81-.12*j)),direction,skull,3.)
                length = (4.3+.9*cos(side*3.1+j))*(1.-j*.11)
                path = []
                for t in (0.,.3,.68,1.):
                    q = root+length*t*np.array((side*(.37+.14*j),-.71+.66*t,.98-.11*j-.22*t))
                    path.append((*q,.012-.006*t))
                a.tube(path,a.whisker,'head',sides=3)
    _face(a,(0,-27.64,8.61),(1.01,.65,.68),(3.28,-26.13,7.49),9.39,7)
    def stripe(x,y,z):
        if point:
            return a.point_shades[np.rint(.55+5.*_smooth((y-6.)*.14)).astype(int)]
        if a.breed=='tuxedo':
            return a.tone(-.1+.076*np.cos(y))
        if a.breed=='persian':
            return a.tone(-.046+.045*np.sin(y))
        return a.tone(-.61*_smooth(.41+.91*np.sin(.68*y+.307*x))-.12*_smooth((10.-x)*.46))
    a.tube([(5.,17.,6.,3.3),(11.,18.,5.,3.2),(15.,14.,3.8,3.0),(16.65,6.,3.,2.88),
            (15.6,-4.,2.8,2.67),(13.35,-13.,2.75,2.59),(11.,-20.,2.58,2.56),
            (8.42,-25.4,2.36,2.24),(6.,-27.1,2.53,1.52),(4.87,-27.12,2.79,.15)],
           stripe,'tail',sides=12,res=3,up=(0,0,1))


def _dog(a):
    a.neck = np.array((0.,-18.,13.))
    a.torso = (0.,6.,15.)
    trunk = [
        ((-.8,5.,15.1),(14.68,28.,15.9),(-4,0,-5),1.2),
        ((-.3,-6.,16.3),(15.23,18.1,17.3),(-4,0,0),3.28),
        ((.0,-13.,16.4),(13.6,15.4,14.1),(27,0,0),3.4),
        ((1.,26.,14.3),(15.8,18.4,15.7),(-7,0,0),4.1),
    ]
    skull = [
        ((0,-29.04,15.56),(11.28,12.16,11.61),(6,0,0),1.),
        ((0,-35.56,11.16),(8.67,8.67,6.41),(8,0,0),1.49),
        ((0,-41.8,11.01),(6.14,9.34,4.86),(5,0,0),1.48),
        ((0,-41.,7.6),(5.5,7.34,2.7),(2,0,0),1.),
    ]
    if a.alert:
        trunk.append(((0.,-18.8,24.37),(12.87,12.58,16.9),(24.,0.,0.),2.96))
        a.neck = np.array((0.,-19.1,25.4))
    for s in (-1,1):
        trunk.extend([
            ((s*11.9,-11.18,11.66),(6.48,11.48,12.52),(-21,0,-6*s),1.58),
            ((1+s*13.,18.71,12.7),(8.64,14.44,13.01),(18,0,-5*s),1.71),
            ((1+s*14.05,15.34,4.41),(5.74,13.3,4.95),(1,0,5*s),1.36),
        ])
        skull.extend([
            ((s*5.21,-36.11,17.68),(4.09,5.17,4.07),(7,0,0),1.24),
            ((s*3.17,-44.,9.51),(3.89,6.23,4.16),(6,0,0),1.14),
        ])
    def pattern(x,y,z):
        u = np.abs(x)
        under = _smooth((13.-z)*.105)
        chin = _smooth((-y-37.)*.11)*_smooth((16.7-z)*.15)
        brows = np.exp(-((u-5.5)**2+(z-16.)**2+(y+40.)**2)/9.)
        base = -.16*_smooth((u-4.)*.086) + .083*np.sin(x*.64+z*.37+y*.22)
        if a.breed=='labrador':
            return a.tone(-.06+.089*base+.056*under)
        if a.breed=='beagle':
            saddle = _smooth((y+14.+1.37*np.sin(x*.86))*.189)*_smooth((z-7.52-.21*u)*.163)
            blaze = _smooth((3.23-.089*(z-11.)-u)*.5)*_smooth((-y-25.)*.13)
            muzzle = _smooth((-y-39.)*.21)*_smooth((18.77-z)*.26)
            collar = _smooth((6.48-abs(y+18.+.32*(z-21.)))*.36)
            white = np.maximum(np.maximum(blaze,muzzle),np.maximum(collar,_smooth((8.9-z)*.19)))
            idx = 9.7 + 2.*base-8.41*saddle
            return a.tricolor[np.clip(np.rint(idx+(19.6-idx)*white),0,20).astype(int)]
        if a.breed=='dachshund':
            brow = np.exp(-((u-5.8)**2+(z-19.24)**2+(y+38.33)**2)/8.)
            stripe = _smooth((-y-35.)*.126)*_smooth((14.1-z)*.34)
            return a.tone(-.07+.43*np.maximum(np.maximum(stripe,brow),_smooth((7.8-z)*.19)))
        if a.alert:
            blaze = _smooth((3.65-.095*(z-9.)-u)*.73)*_smooth((-y-22.)*.124)
            scarf = _smooth((11.-u)*.36)*_smooth((13.34-z)*.21)*_smooth((-y-11.)*.19)
            muzzle = _smooth((-y-35.92)*.184)*_smooth((17.82-z)*.37)
            return a.tone(base+.94*np.maximum(np.maximum(scarf,blaze),muzzle)-.4*brows-.043)
        return a.tone(base+.19*under+.265*chin-.97*brows-.24*_smooth((-y-44.)*.21)*_smooth((10.-z)*.4))
    a.surface(trunk,skull,1.84 if a.alert else 1.79,2.84,pattern)
    paws = {'labrador':a.coat,'beagle':a.cream,'corgi':a.cream,
            'dachshund':getattr(a,'tan',None)}.get(a.breed,a.light)
    def leg(x,y,z):
        if a.breed=='labrador':
            return a.tone(-.08+.053*np.sin(x))
        cuff = _smooth((-y-28.)*.089)
        return a.tone(cuff*dict(beagle=1.,corgi=.99,dachshund=.44).get(a.breed,.47))
    for s in (-1,1):
        # Folded hock and hind foot beneath the haunch.
        a.tube([(1.+s*17.,18.8,5.3,4.21,4.74),
                (1.+s*17.11,11.14,3.91,4.23,3.87),
                (1.+s*16.36,3.26,3.33,4.08,3.34),
                (1.+s*15.97,.19,2.83,3.07,2.62)],paws,'body',sides=8,res=2)
        _toes(a,(1.+s*16.1,.12,2.16),(3.92,3.6,2.11),color=paws,claws=False)
        # Elbow anchored just behind the shoulder. One foreleg travels a
        # little farther forward, supporting the weight of the tilted muzzle.
        a.tube([(s*12.68,-8.12,8.31,5.62,6.),(s*13.7,-15.84,5.66,5.48,5.54),
                (s*9.37,-26.7,4.51,4.59,4.31),(s*7.53+1.,-35.12,3.67,4.05,3.55),
                (s*6.78+1.56,-40.4-s*1.86,3.36,4.66,3.34),
                (s*6.63+1.56,-43.26-s*1.86,2.86,4.19,2.79)],
               leg,'body',sides=10,res=2)
        _toes(a,(s*6.61+1.56,-43.39-s*1.86,2.56),(4.8,4.91,2.54),color=paws)
        if a.alert:
            _pinna(a,s,[(5.47,-29.41,19.68,6.49,3.88),(7.49,-29.91,23.02,6.76,3.07),
                        (9.34,-29.67,27.77,5.92,2.62),(11.19,-29.31,32.58,4.64,1.96),
                        (12.57,-29.04,35.41,3.17,1.49),(13.37,-28.92,37.16,1.76,1.02),
                        (13.61,-28.9,37.69,.27,.22)],31)
            continue
        group = 'ear'+str(s)
        a.joints[group] = np.array((s*9.,-28.,20.))
        # The ear folds back over the cheek. The scalloped edge is part
        # of the pinna, with the shorter inner coat shaded into the fold.
        a.tube([(s*7.92,-27.,20.71,2.42,1.78),(s*10.47,-28.,21.19,4.12,1.94),
                (s*12.17,-29.52,18.27,5.47,2.47),(s*13.17,-30.1,13.46,6.11,2.47),
                (s*14.11,-31.6,9.34,6.68,2.26),(s*14.56,-32.8,5.67,5.84,1.86),
                (s*14.77,-34.18,3.91,4.04,1.49),(s*14.81,-34.29,2.82,1.94,.87),
                (s*14.74,-34.46,2.6,.14,.16)],
               lambda x,y,z:a.tone(-.31 + .19*_smooth((z-9.)*.075) +
                                     .12*np.sin(.85*y+.28*z)),group,
               sides=13,res=2,up=(0.,1.,0.))
        ear = a.v[-1]
        u = _smooth((19.-ear[:,2])*.09)
        ear[:,0] += s*.47*u*np.cos(1.18*ear[:,1]+.48*ear[:,2])
        ear[:,2] += .39*u*np.sin(ear[:,1]*1.27)
        if a.breed=='dog':
            ear[:,0] += s*u*.29*np.sin(1.94*ear[:,1]+.62*ear[:,2]+np.cos(ear[:,2]*.74))
            ear[:,1] += .24*u*np.cos(ear[:,2]*1.4)
    _eyes(a,skull,(5.97,-40.15,15.82),22,2.02 if a.alert else 2.58,a.alert,.085 if a.alert else .044)
    _face(a,(0,-50.2,11.87),(3.14,2.33,2.04),(5.54,-47.32,9.56),5.8)
    _flews(a,skull)
    if a.alert:
        a.tube([(3.,37.,13.,3.76),(5.27,43.,12.78,4.48),(6.1,47.46,12.9,3.67),
                (6.1,49.07,13.79,2.17),(6.13,50.43,14.38,.15)],a.light,'tail',sides=10,res=2)
        return
    def plume(x,y,z):
        if a.breed=='labrador':
            return a.tone(-.081+.061*np.sin(1.23*y))
        if a.breed=='beagle':
            t = _smooth((12.73-y)*.16)
            return a.tricolor[np.rint(2.1+t*17.49).astype(int)]
        if a.breed=='dachshund':
            return a.tone(-.06+.43*_smooth((7.-y)*.24))
        return a.tone(.34+.17*np.sin(.38*y+.54*x))
    a.tube([(3.,37.,11.1,3.76),(14.,39.,10.12,4.98),(22.17,33.84,7.94,5.84),
            (25.16,26.32,6.11,5.96),(26.36,19.72,5.93,5.89),(26.08,12.94,5.11,5.22),
            (24.53,7.53,4.69,4.68),(22.45,3.92,3.79,3.78),(21.,.89,2.81,2.27),
            (20.22,-1.52,2.24,.18)],
           plume,'tail',
           sides=12,res=3,up=(0,0,1))


def _fox(a):
    a.neck = np.array((0.,-13.,18.))
    a.torso = (0.,5.,11.)
    trunk = [
        ((0.,7.,10.3),(11.57,23.86,10.9),(-2,0,-4),1.),
        ((0.,-5.,11.3),(11.4,11.,11.95),(0,0,0),2.7),
        ((0.,-12.,16.45),(8.96,8.58,13.9),(26,0,0),2.41),
        ((1.,22.,9.67),(11.96,13.63,10.74),(),2.16),
    ]
    skull = [
        ((0.,-18.5,25.7),(8.32,9.24,7.88),(4,0,0),1.),
        ((0.,-24.24,24.7),(4.96,6.24,4.17),(13,0,0),1.56),
        ((0.,-28.13,23.75),(3.49,5.82,2.94),(10,0,0),1.24),
        ((0.,-26.58,21.9),(3.2,5.77,2.16),(6,0,0),1.0),
    ]
    for s in (-1,1):
        trunk.extend([
            ((s*8.15,-7.,9.32),(4.11,7.,9.29),(-24,0,0),1.24),
            ((1.+s*8.68,15.,8.97),(6.36,12.,9.17),(17,0,-10),1.43),
            ((1.+s*8.04,8.26,3.),(4.68,12.17,3.5),(6,0,7),1.13),
        ])
        skull.extend([
            ((s*4.68,-18.8,23.37),(5.3,6.3,4.42),(),1.37),
            ((s*1.55,-29.42,23.22),(2.08,4.45,2.48),(),1.07),
            ((s*4.32,-23.88,26.98),(2.77,3.16,2.41),(-16,0,13*s),.91),
        ])
    def pattern(x,y,z):
        u = abs(x)
        bib = _smooth((7.56-u+.42*np.sin(z*.9))*.48)*_smooth((-y-9.)*.32)*_smooth((24.-z)*.43)
        edge = 23.37+.23*u+.18*(y+25.)+.44*np.sin(x*1.65)
        chin = _smooth((-y-14.)*.38)*_smooth((edge-z)*.48)
        mask = np.exp(-((u-4.1)**2+(z-26.46-.055*u)**2+(y+25.8)**2)*.304)
        shade = .084*np.sin(.86*x+.52*y+.82*z)-.21*_smooth((13.-y)*-.07)
        tear = np.exp(-((u-3.72+.48*(25.9-z))**2/.79+(z-25.6)**2/2.46+(y+26.72)**2/3.74))
        brow = np.exp(-((u-4.5)**2/4.24+(z-28.38)**2/1.38+(y+25.)**2/4.96))
        return a.tone(shade+.87*np.maximum(bib,chin)-.86*mask-.13-.91*tear+.47*brow)
    a.surface(trunk,skull,1.28,2.04,pattern)
    for s in (-1,1):
        a.tube([(s*8.,-7.,6.3,3.32,4.54),(s*7.,-12.,3.87,3.37,3.55),
                (s*5.,-18.,2.82,2.49,2.44),(s*3.9,-24.,2.4,2.5,2.25),
                (s*4.26,-27.+3.92*s,2.1,2.69,1.9)],
               lambda x,y,z:np.where(y<-15.,a.black,a.coat),'body',sides=9,res=2)
        _toes(a,(s*4.22,-27.+3.92*s,1.75),(2.83,3.38,1.7),color=a.black)
        _pinna(a,s,[(4.1,-19.1,29.38,4.56,2.79),(5.17,-19.2,31.7,4.33,2.12),
                    (6.04,-18.94,34.41,3.97,1.94),(7.11,-18.57,37.33,3.09,1.39),
                    (7.89,-18.2,39.68,1.91,.89),(8.5,-17.9,41.21,.96,.65),
                    (8.86,-17.62,41.88,.18,.12)],27,a.rust)
    _eyes(a,skull,(4.11,-25.51,26.38),29,1.27,True,.144)
    _face(a,(0.,-33.77,23.64),(1.96,1.62,1.38),(3.,-31.26,22.72),6.12)
    _flews(a,skull)
    a.tube([(5.,26.,8.,3.96),(14.,25.,6.53,4.91),(17.46,17.,5.86,5.12),
            (18.23,8.32,6.32,6.18),(16.84,-1.,6.84,6.34),(14.43,-10.,6.92,6.65),
            (12.04,-17.92,6.91,6.73),(8.49,-23.93,6.68,5.84),(3.65,-27.75,5.38,4.87),
            (-1.,-29.8,4.21,3.61),(-6.22,-30.,3.7,1.64),(-9.36,-29.9,3.77,.23)],
           lambda x,y,z:a.tone(.89*_smooth((9.-x+.71*np.sin(z*1.8))*.21)*_smooth((-y-16.)*.15)+.12*np.cos(z*.94+y*.28)),
           'tail',sides=14,res=3,up=(0,0,1))


def _pulse(t, start, end):
    return sin(pi*(t-start)/(end-start))**2 if start<t<end else 0.


def _pose(a, action, t):
    v = a.v.copy()
    name = a.animal
    t = 0. if action=='still' else t%6.
    breath = .5-.5*cos(pi*t*(2 if name in ('dog','cat','fox') else 4)/3.)
    # The chest pauses at the bottom of each exhale. The slower modulation
    # avoids exactly equal breaths whilst preserving the six second loop.
    breath = breath**1.18*(.927+.073*sin(pi*t/3.))
    x,y,z = a.torso
    # Expand the rib cage above the grounded haunches. The head uses a
    # separately weighted transform to keep the point of contact at the chin.
    torso = (1.-a.weights)*_smooth((v[:,2]-z*.26)/z)*breath
    v[:,0] += (v[:,0]-x)*torso*.022
    v[:,2] += z*torso*.031
    yaw = pitch = tilt = 0.
    raise_by = np.zeros(3)
    flick = _pulse(t,.41,1.12)+.72*_pulse(t,1.32,1.86)+_pulse(t,3.21,4.05)
    eat = (1.-cos(6*pi*t))*.5*(_pulse(t,.07,2.71)+_pulse(t,3.1,5.78))
    if a.alert:
        scan = _pulse(t,.19,3.14)-.78*_pulse(t,3.32,5.89)
        pitch = -1.37*breath-(14.*_pulse(t,.48,5.43) if action=='look' else 0.)
        yaw = scan*(9.8 if action=='listen' else 4.2)
        tilt = (7.4 if action=='listen' else 1.8)*scan
    elif name=='cat':
        settle = _pulse(t,.36,5.28) if action=='nestle' else 0.
        yaw = -13*settle
        tilt = -4.6*settle
        raise_by[2] = .62*settle
    elif name=='fox':
        sniff = _pulse(t,.32,2.99)+.52*_pulse(t,3.28,5.65)
        yaw = (-11 if action=='listen' else -2.6)*sniff
        pitch = -1.49*breath
        if action=='sniff':
            pitch -= 12*sniff+1.37*eat
    elif name=='rabbit':
        graze = _pulse(t,.18,5.42) if action=='forage' else 0.
        pitch = 28.*graze + (2.1*eat if action=='sniff' else 0.)
        yaw = -9.*_pulse(t,.56,3.17) if action=='listen' else 0.
        raise_by[2] = -4.34*graze
        raise_by[1] = -2.17*graze
    elif name=='squirrel':
        look = _pulse(t,.24,4.78) if action=='listen' else 0.
        pitch = -16.*look + (4.71 if action=='nibble' else .9)*eat
        yaw = 16.*look
    head_matrix = _rotation(pitch,tilt,yaw)
    for s in (-1,1):
        ear = 'ear'+str(s)
        idx = a.groups[ear]
        joint = a.joints[ear]
        beat = flick if s<0 else _pulse(t,.66,1.57)+_pulse(t,3.42,4.78)
        accent = beat if action in ('ear-flick','dream','listen') else .12*beat
        if name=='dog' and not a.alert:
            rot = _rotation(-6.*accent,-13.*s*accent,3.*accent*s)
        elif name=='rabbit':
            rot = _rotation(-19.*accent,15.*s*accent,-27.*s*accent)
        else:
            rot = _rotation(-8.*accent,13.*s*accent,-24.*s*accent)
        v[idx] = (v[idx]-joint) @ rot.T + joint
    # Small binocular saccades lead the head, followed by a relaxed return.
    # Rotate each globe about its centre inside the independent socket.
    if action!='still':
        glance = _pulse(t,.14,1.28)-.62*_pulse(t,2.39,4.47)+.33*_pulse(t,4.72,5.83)
        track = _pulse(t,.84,2.16)-.77*_pulse(t,3.83,5.72)
        for side in (-1,1):
            key = 'eye'+str(side)
            if key not in a.groups: continue
            point,up,front,width = a.joints[key]
            pivot = point-1.21*width*front
            rotate = _rotation(1.39*track,0.,3.11*glance)
            idx = a.groups[key]
            v[idx] = (v[idx]-pivot)@rotate.T+pivot
    for side,idx,half,closed in a.blinks:
        phase = t-.007*side
        blink = _pulse(phase,2.08,2.4) + .86*_pulse(phase,4.87,5.26)
        if blink:
            v[idx] += 4.*blink*(1.-blink)*half + blink*(2.*blink-1.)*closed
    nose = a.groups['snout']
    # Soft nasal and whisker-pad motion while taking a scent.
    if action=='sniff' and name=='fox':
        v[nose,2] += .095*eat
        v[nose,1] -= .12*eat
    if name=='rabbit':
        v[nose,2] += (.31 if action=='sniff' else .11)*eat
    if name=='squirrel' and action=='nibble':
        v[a.groups['arms'],2] += .21*eat
    if name=='dog' and action=='dream':
        v[nose,1] -= .32*beat
    w = a.weights[:,None]
    v += w*((v-a.neck)@head_matrix.T+a.neck+raise_by-v)
    if 'tail' in a.groups:
        idx = a.groups['tail']
        falloff = _smooth((a.tail_blend-.32)/.68)
        wag = _pulse(t,.42,1.52)+.81*_pulse(t,1.72,2.34)+_pulse(t,3.25,4.63)
        if a.breed=='corgi' and action=='tail':
            joint = a.tail_bind[0][0]
            turn = _rotation(14.*wag,0.,-21.*sin(10.*t)*wag)
            v[idx] = (v[idx]-joint)@turn.T+joint
        elif name=='cat' and action in ('tail-flick','tail'):
            v[idx] += falloff**1.8*wag*[-1.7,-1.97,2.81]
        elif name=='dog' and action=='tail':
            v[idx] += falloff**2*wag*[1.46,.71,4.7]
        elif name=='fox':
            v[idx] += falloff**2*wag*[.0,.0,.53]
        elif name=='squirrel':
            root = a.tail_bind[0][0]
            turn = _rotation(-4.43*wag,10.*sin(t*pi)*wag) if action=='tail' else _rotation(-1.82*breath)
            v[idx] += falloff*((v[idx]-root)@turn.T+root-v[idx])
    v[:,2] = np.maximum(v[:,2],0.)
    return ((v-a.center)*a.scale).astype(np.float32)


def _rabbit(a):
    a.neck = np.array((0.,-2.9,12.))
    a.torso = (0.,1.,9.)
    trunk = [
        ((0.,3.87,9.06),(7.37,10.12,9.34),(15,0,0),1.),
        ((0.,-.86,9.91),(6.26,7.96,7.58),(-18,0,0),1.76),
        ((0.,-4.28,11.51),(5.03,4.71,6.58),(27,0,0),1.44),
    ]
    skull = [
        ((0.,-7.13,16.62),(5.21,6.4,5.36),(7,0,0),1.),
        ((0.,-10.31,15.64),(3.71,4.39,3.95),(22,0,0),1.36),
        ((0.,-12.49,14.74),(2.29,3.38,2.07),(11,0,0),1.06),
        ((0.,-11.11,13.19),(2.56,3.72,2.06),(16,0,0),.81),
    ]
    for s in (-1,1):
        trunk.extend([
            ((s*5.63,4.93,6.81),(3.28,6.24,6.88),(-17,0,0),.72),
            ((s*5.91,1.32,2.14),(2.06,5.62,2.38),(11,0,4*s),.42),
            ((s*5.91,-2.37,1.27),(2.08,4.29,1.55),(3,0,1*s),.48),
            ((s*3.34,-5.61,5.49),(1.61,2.57,5.47),(-2,0,0),.77),
            ((s*3.23,-7.99,1.38),(1.58,3.18,1.49),(2,0,0),.57),
        ])
        skull.extend([
            ((s*2.27,-9.41,14.57),(3.19,4.23,3.52),(22,0,0),.92),
            ((s*1.22,-13.35,13.94),(1.58,2.46,1.72),(12,0,0),.64),
        ])
    def pattern(x,y,z):
        u = abs(x)
        chin = _smooth((15.61-z-.18*u)*.55)*_smooth((-y-8.21)*.5)
        bib = _smooth((4.38-u)*.4)*_smooth((13.-z)*.5)*_smooth((-y-4.06)*.4)
        toes = _smooth((4.53-z)*.25)*_smooth((-y-1.81)*.22)
        eye = np.sqrt((u-4.26)**2 + (y+10.74)**2 + (z-17.12)**2)
        ring = np.exp(-((eye-1.14)*2.4)**2)
        shade = .15*np.sin(.9*x-.37*y+.42*z) + .07*np.sin(4.*x+2.*z)*np.cos(.94*y)
        return a.tone(.79*np.maximum(np.maximum(chin,bib),toes) + .58*ring + shade)
    a.surface(trunk,skull,.728,1.38,pattern)
    for s in (-1,1):
        _toes(a,(s*3.21,-10.31,.88),(1.47,1.24,.87),claws=False,n=3)
        _toes(a,(s*5.91,-5.83,.82),(1.82,1.73,.78),claws=False,n=3)
        shift = 1.03 if s==-1 else -.49
        _pinna(a,s,[(1.91,-6.58,19.15,1.82,1.19),
                    (2.42,-5.43,21.22,1.47,.91),
                    (2.95,-4.43,23.64,1.91,.76),
                    (3.48,-3.74+shift,27.18,2.31,.89),
                    (3.91,-3.22+2*shift,29.87,2.23,.79),
                    (4.04,-2.82+3*shift,32.26,1.58,.63),
                    (4.04,-2.56+3*shift,33.27,.96,.47),
                    (4.02,-2.47+3*shift,33.67,.08,.05)],38)
    _eyes(a,skull,(4.22,-10.96,17.36),51,1.187,True,.14)
    _face(a,(0.,-15.73,14.17),(.78,.45,.51),(2.05,-15.,13.65),5.79,6)
    a.oval((.52,13.25,5.71),(3.23,3.34,3.96),
           lambda x,y,z:a.tone(.83-.61*_smooth((z-5.62)*.34)),'body',(-24.,11.,8.),12,8)


def _squirrel(a):
    a.neck = np.array((0.,-1.26,13.12))
    a.torso = (0.,2.13,9.)
    trunk = [
        ((0.,2.47,7.68),(4.01,5.42,6.84),(13,0,0),1.),
        ((0.,-.17,11.46),(3.69,4.12,5.46),(22,0,0),1.22),
        ((0.,-1.27,14.36),(2.89,3.62,4.12),(22,0,0),1.08),
    ]
    skull = [
        ((0.,-3.28,17.3),(3.72,4.52,3.96),(8,0,0),1.),
        ((0.,-5.49,16.95),(2.93,3.06,2.74),(23,0,0),.92),
        ((0.,-7.33,16.15),(1.74,2.26,1.46),(16,0,0),.73),
        ((0.,-6.44,14.9),(1.79,2.34,1.26),(),.51),
    ]
    for s in (-1,1):
        trunk.extend([
            ((s*3.51,1.64,5.38),(2.73,4.28,4.97),(33,0,0),.54),
            ((s*3.17,3.48,1.94),(1.65,3.26,2.2),(),.59),
            ((s*3.21,-.29,.829),(1.26,4.16,.986),(6,0,-3*s),.41),
        ])
        skull.extend([
            ((s*1.53,-4.64,15.92),(2.06,2.83,2.31),(9,0,0),.76),
            ((s*.87,-7.74,15.51),(1.14,1.79,1.14),(14,0,0),.42),
        ])
    def pattern(x,y,z):
        u = abs(x)
        bib = _smooth((3.12-u+.27*np.cos(z*1.62))*.92)*_smooth((-y-1.)*.73)*_smooth((15.35-z)*.64)
        chin = _smooth((-y-3.6)*1.14)*_smooth((16.05-.26*u-z)*1.2)
        light = .19*_smooth((5.-z)*.18)+.12*np.sin(.74*x+1.24*y+.81*z)
        return a.tone(.85*np.maximum(chin,bib)+light)
    a.surface(trunk,skull,.549,1.06,pattern)
    for s in (-1,1):
        _toes(a,(s*3.35,-3.73,.44),(1.33,1.61,.44),color=a.rust,spread=7*s)
        _pinna(a,s,[(2.09,-3.,18.91,1.42,.85),(2.29,-2.81,20.26,1.31,.72),
                    (2.64,-2.57,21.55,1.12,.53),(2.78,-2.39,22.78,.75,.37),
                    (2.82,-2.29,23.17,.34,.21),(2.85,-2.11,23.34,.086,.07)],35,a.rust)
        a.tube([(s*2.42,-1.96,12.59,1.49),(s*3.36,-2.43,11.75,1.23),
                (s*3.62,-3.72,10.44,1.09),(s*3.31,-5.37,10.67,.94),
                (s*2.64,-6.58,11.49,.864),(s*1.59,-7.99,11.58,.71)],
               a.coat,'arms',sides=10,res=2)
        for i in range(4):
            z = 11.22 + .387*i
            a.tube([(s*1.9,-7.48,z,.31),(s*1.41,-8.46,z-.1+.048*i,.214),
                    (s*1.,-8.91,z+.07+.071*i,.192),(s*.52,-9.11,z+.36+.061*i,.13)],
                   a.light,'arms',sides=5)
            a.tube([(s*.57,-9.11,z+.27+.061*i,.102),(s*.33,-9.09,z+.48+.061*i,.081),
                    (s*.21,-9.,z+.68+.061*i,.014)],a.nail,'arms',sides=4)
    _eyes(a,skull,(2.92,-6.05,17.81),54,.936,True,.14)
    _face(a,(0.,-9.53,15.99),(.67,.424,.52),(1.44,-8.88,15.38),4.12,5)
    nut = a.paint('#885438','matte')
    a.oval((0.,-7.81,12.59),(1.51,1.48,1.72),nut,'arms',(),12,8)
    a.oval((0.,-7.63,13.72),(1.19,1.17,.72),a.paint('#be8b52','matte'),'arms',(),10,6)
    a.tube([(0.,5.,3.74,1.93,2.31),(.0,8.16,4.77,2.52,2.12),
            (1.09,10.49,8.51,2.81,2.86),(1.99,11.43,13.39,3.27,3.8),
            (2.84,11.03,18.66,4.08,4.87),(3.41,9.13,22.33,4.15,4.56),
            (3.68,6.76,24.11,3.73,3.74),(3.69,4.26,24.31,2.96,3.01),
            (3.33,2.26,23.67,1.93,1.97),(3.06,1.11,22.77,1.09,1.28),(2.94,.67,21.82,.15,.21)],
           lambda x,y,z:a.tone(.24*np.sin(1.1*x+.42*y-.15*z) + .13*np.cos(2.7*x-.23*y+.76*z)
                                  +.23*_smooth((z-19.)*.18) - .36*_smooth((12.-z)*.13)),
           'tail',sides=18,res=3)
    # A plume of long guard hairs splays around the curved tail. Undulate
    # the silhouette along the direction of growth below the fine strands.
    tail = a.v[-1]
    x,y,z = tail.T.copy()
    t = _smooth((z-3.)*.08)
    tail[:,0] += t*(.18*np.cos(z*1.61+.93*y)+.22*np.sin(3.68*x+z*.26))
    tail[:,1] += t*.26*np.cos(.32*z+x*2.1)
    tail[:,2] += t*.25*np.sin(1.37*y-.64*z)


_CARRIAGE = {
    'cat':((4.,-9.5,19.),(1.23,1.8,.12)),
    'siamese':((1.7,-2.9,7.8),(.26,-.31,.21)),
    'tuxedo':((3.,5.,-12.),(-.76,-.31,.27)),
    'persian':((2.5,-3.,4.),(.09,-.51,-.44)),
    'mainecoon':((2.,-4.,16.),(.2,.04,.22)),
    'dog':((.3,-5.8,9.75),(.54,.84,0.)),
    'labrador':((2.4,4.2,-8.3),(-.26,.27,.31)),
    'dachshund':((.6,-3.8,11.),(.28,-.76,.0)),
    'beagle':((.6,4.6,-2.1),(.44,-1.23,.52)),
    'corgi':((.9,7.5,10.7),(.2,.01,.06)),
}

# Skull width, facial length, cranial height, muzzle taper, rib cage,
# shoulder height, tail fullness. Anatomy varies independently of world size.
_CONFORMATION = {
    'cat': (1.,1.,1.,1.,1.,1.,1.),
    'siamese': (.957,1.16,.935,.87,.834,1.03,.63),
    'tuxedo': (.99,1.,1.,.98,.97,1.,.86),
    'persian': (1.11,.81,1.09,.88,1.14,1.09,1.34),
    'mainecoon': (1.07,1.08,1.02,1.14,1.07,1.13,1.33),
    'dog': (1.,1.,1.,1.,1.,1.,1.),
    'labrador': (1.11,.98,1.03,1.15,1.04,1.06,.77),
    'beagle': (.99,.94,1.14,1.,.94,1.,.47),
    'dachshund': (.84,1.19,.99,.83,.79,.87,.31),
    'corgi': (1.09,.97,1.04,.796,1.01,1.,.66),
}


def _breed_build(a):
    """Fit the skull and rib cage in bind coordinates, prior to posing."""
    width,depth,height,taper,ribs,shoulder,plume = _CONFORMATION[a.breed]
    if a.animal=='cat':
        pivot = np.array((0.,-18.,10.4))+a.lift
        length = 9.31
    else:
        pivot = np.array((0.,-29.,14.7))+a.lift
        length = 21.

    def skull(v):
        d = v-pivot
        front = _smooth((-d[...,1]/length-.29)*1.37)
        scaled = d*np.array([width,depth,height])
        scaled[...,0] *= 1.+(taper-1.)*front
        if a.breed=='siamese':
            # The shallow stop and angular whisker pads extend in front of
            # the cheekbones on a seal point, under the brow.
            pad = _smooth((-d[...,1]-5.55)*.37)*_smooth((.7-d[...,2])*.36)
            scaled[...,1] -= .72*pad
            scaled[...,2] -= .36*pad
        if a.breed=='persian':
            scaled[...,1] += front*.67
            scaled[...,2] += front*1.17
        if a.breed=='dachshund':
            scaled[...,2] += front*.77
        return scaled+pivot

    for key,joint in a.joints.items():
        if key.startswith('eye'):
            p,up,front,radius = joint
            a.joints[key] = (skull(p+a.lift),up,front,radius)
        else:
            a.joints[key] = skull(np.array(joint)+a.lift)
    # The ear attachment follows the skull. The leather, fringe and tip
    # have their own proportions below this anchor.
    v = a.v
    v += a.weights[:,None]*(skull(v)-v)
    idx = a.groups['body']
    change = (1.-a.weights[idx])
    v[idx,0] *= 1.+(ribs-1.)*change
    v[idx,2] *= 1.+(shoulder-1.)*_smooth((v[idx,2]-3.)/9.)*change
    if a.animal=='dog':
        # Slightly rolled hips and one foreleg bent beneath the muzzle.
        x,y,z = v[idx].T
        haunch = _smooth((y-1.)*.057)*_smooth((z-4.)*.069)
        v[idx,2] *= 1.-(.112 if a.breed=='dog' else .068)*haunch
        arm = _smooth((-y-14.)*.039)*_smooth((11.-z)*.122)*change
        side = _smooth((x+1.42)*.26)
        reach = dict(dog=(2.4,-1.42), labrador=(-3.81,1.47), corgi=(6.83,2.99),
                     beagle=(3.66,1.41), dachshund=(1.56,-.52))[a.breed]
        v[idx,1] += arm*(reach[0]+side*(reach[1]-reach[0]))
        v[idx,0] += arm*(.56+np.sin(y*.09))*(1.2*side-1.)
    else:
        # One side tucked, the other reaching forward. Keep the cheek
        # supported while giving each cat a distinct resting silhouette.
        x,y,z = v[idx].T
        paws = _smooth((-y-12.)*.09)*_smooth((6.46-z)*.389)*change
        side = _smooth((x+.41)*.42)
        reach = dict(cat=(.28,1.56), siamese=(-2.92,1.37), tuxedo=(2.46,-1.62),
                     persian=(1.11,2.44), mainecoon=(-2.35,1.31))[a.breed]
        v[idx,1] += paws*(reach[0]+side*(reach[1]-reach[0]))
        if a.breed=='siamese':
            v[idx,0] += paws*(side*1.98-1.36)
        if a.breed in ('persian','mainecoon'):
            ruff = _smooth((12.3-np.abs(y+11.3))*.133)*_smooth(z*.33)
            v[idx,0] *= 1.+ruff*(.116+.041*np.sin(y*1.34+z*.71))
            v[idx,2] += ruff*(.42+.18*np.sin(x*1.19+y*.92))*change
    if a.breed=='dog':
        # Long wavy locks run diagonally back over the shoulder, then
        # feather down the ribs. The close-haired muzzle remains smooth.
        x,y,z = v[idx].T
        long_coat = _smooth((y+22.)*.11)*_smooth((z-.8)*.21)*change
        wave = np.sin(1.72*x+.61*y+.52*z+.82*np.sin(z*.84+y*.31))
        flow = np.sin(x*.66+.56*y+1.19*z+.62*np.sin(.75*x-.73*y))
        v[idx,2] += long_coat*(.37*wave+.11*flow)*_smooth((z-9.)*.11)
        v[idx,0] += long_coat*(.29*flow+.093*wave)*_smooth((abs(x)-6.)*.15)
    for s in (-1,1):
        ear = 'ear'+str(s)
        j = a.joints[ear]
        i = a.groups[ear]
        before = v[i]-j
        if a.breed=='labrador':
            v[i] = before*[1.08,.94,.79]+j
        elif a.breed=='beagle':
            v[i] = before*[.92,1.24,1.11]+j
            v[i,1] += np.sin(v[i,2]*.23)*1.16
        elif a.breed=='dachshund':
            v[i] = before*[.91,1.25,1.07]+j
            v[i,1] -= 1.79*_smooth((j[2]-v[i,2])/10.)
        elif a.breed=='mainecoon':
            v[i] = before*[1.05,1.1,1.16]+j

    # Taper along the transported elliptical sections of the tail.
    idx = a.groups['tail']
    path,t = a.tail_bind
    n = len(t)
    ref = np.repeat(path,len(idx)//n,axis=0)
    q = np.repeat(t,len(idx)//n)
    diff = v[idx]-ref
    target = path.copy()
    target[:,0] *= 1.+(ribs-1.)*.77
    if not a.alert or a.animal=='cat':
        target[:,2] *= 1.+(plume-1.)*_smooth(t*3.4)
    if a.breed=='beagle':
        target[:,0] *= .96
        target[:,2] += 2.2*_smooth((t-.77)*4.)
    if a.breed=='dachshund':
        target[:,0] *= .86
    if a.breed=='persian':
        target[:,0] += 1.42*np.sin(t*pi)
    if a.breed=='siamese':
        target[:,0] *= .927
        target[:,1] -= 2.11*_smooth((t-.78)*5.)
    target = np.repeat(target,len(idx)//n,axis=0)
    v[idx] = target+diff*(1.+(plume-1.)*_smooth(q*4.))[:,None]
    if a.breed=='dog':
        x,y,z = v[idx].T
        feather = _smooth((z-2.)*.22)
        v[idx,2] += .23*feather*np.sin(1.96*x+.52*y+np.cos(.76*y))
        v[idx,0] += .25*feather*np.cos(1.8*z+.43*y+np.sin(.84*y))


@lru_cache(maxsize=32)
def _bind(kind, color, draft):
    a = _Sculpt(kind.removeprefix('wildlife-'),color,draft)
    {'dog':_dog,'cat':_cat,'rabbit':_rabbit,'fox':_fox,'squirrel':_squirrel}[a.animal](a)
    return a.finish()


def mesh(kind, color, action, season, seconds, draft=True):
    """Return posed vertices with stable outward triangles and material assignments."""
    a = _bind(kind,color or MODELS[kind][-1],draft)
    return _pose(a,action,seconds), a.f, a.s, a.mats



def eye_coords(kind, color, draft=True):
    """Normalized planar coordinates on the iris, pupil and cornea."""
    return _bind(kind,color or MODELS[kind][-1],draft).coords


def groom_regions(kind, color, draft=True):
    """Disjoint bind indices for tailoring the lay and length of fur."""
    return _bind(kind,color or MODELS[kind][-1],draft).regions


def tail_sides(kind, color, draft=True):
    a = _bind(kind,color or MODELS[kind][-1],draft)
    if 'tail' not in a.groups:
        return 0
    return len(a.groups['tail'])//len(a.tail_bind[0])
