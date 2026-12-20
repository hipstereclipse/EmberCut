"""Indexed botanical meshes shared by the room rasterizer and Cycles.

The plant is grown once in local space. Wind is a continuous field on the
branches, with additional movement along the midrib of each leaf. A cycle
starts and ends at the same pose. No Qt, display or external models required.
"""
from collections import defaultdict
from functools import lru_cache
from math import atan2, cos, pi, sin, tau
from random import Random

import numpy as np


# Nominal spread across the crown, depth, rest height, trunk or pot finish.
MODELS = {
    'botany-maple': ('Sugar maple', 'Trees', 3.66, 3.46, 4.50, '#674737'),
    'botany-cherry': ('Flowering cherry', 'Trees', 3.86, 3.61, 3.50, '#53332d'),
    'botany-birch': ('Silver birch', 'Trees', 2.81, 2.54, 5.20, '#dbcdb5'),
    'botany-willow': ('Weeping willow', 'Trees', 4.18, 4.02, 4.01, '#63503a'),
    'botany-spruce': ('Blue spruce', 'Trees', 2.85, 2.78, 5.15, '#6d4430'),
    'botany-lemon': ('Lemon in terracotta', 'Plants', .93, .93, 1.38, '#b56138'),
    'botany-fern': ('Boston fern', 'Plants', .88, .88, .64, '#28604f'),
    'botany-bonsai': ('Japanese maple bonsai', 'Plants', .59, .51, .48, '#2c4763'),
    'botany-lavender': ('Potted lavender', 'Plants', .50, .50, .56, '#c4a77d'),
}
ACTIONS = {
    key: {'calm':'Gentle air', 'gust':'Passing gust', 'rustle':'Rustling leaves',
          **({'shed':'Seasonal drift'} if row[1]=='Trees' else {}), 'still':'Hold still'}
    for key,row in MODELS.items()
}
_SEASONS = ('spring', 'summer', 'autumn', 'winter')
_Z = np.array([0.,0.,1.])
_GOLDEN = pi*(3-5**.5)


def _polar(angle, reach, z=0):
    return np.array([cos(angle)*reach, sin(angle)*reach, z])


def _unit(v):
    return v/np.maximum(1e-12,np.linalg.norm(v,axis=-1,keepdims=True))


def _bezier(a,b,c,count):
    t = np.linspace(0,1,count)[:,None]
    return (1-t)**2*a + (2*t*(1-t))*b + t**2*c


def _spline(path, steps):
    """Catmull-Rom interpolation through the trunk's growth nodes."""
    first, last = path[0], path[-1]
    padded = np.vstack([2*first-path[1],path,2*last-path[-2]])
    a,b,c,d = (padded[i:i+len(path)-1,None,:] for i in range(4))
    t = np.arange(steps)[None,:,None]/steps
    pts = b+.5*t*(c-a+t*((2*a-5*b+4*c-d)+t*(3*(b-c)+d-a)))
    return np.vstack([pts.reshape(-1,3),last])


def _shade(color, level):
    return '#' + bytes(min(255,round(c*level)) for c in bytes.fromhex(color[1:])).hex()


def _sample(path, position):
    t = (len(path)-1)*position
    i = min(len(path)-2,int(t))
    return path[i]*(i+1-t)+path[i+1]*(t-i)


@lru_cache(maxsize=128)
def _rings(n, count):
    """Join closed rings around an axis with outward winding and two caps."""
    ids = np.arange(count*n).reshape(count,n)
    a, b = ids[:-1], ids[1:]
    c, d = np.roll(a,-1,axis=1), np.roll(b,-1,axis=1)
    sides = np.stack((a,c,d,a,d,b),axis=2).reshape(-1,3)
    caps = []
    for row,center in ((ids[0],count*n),(ids[-1],count*n+1)):
        caps.append(np.stack((np.full(n,center),row,np.roll(row,-1)),axis=1))
    return np.vstack((sides,caps[0][:,::-1],caps[1]))


class _Plant:
    """Batch like components for the mesh builder. All randomness is local."""
    def __init__(self, kind, color, season, draft):
        self.kind = kind.removeprefix('botany-')
        self.color = color
        self.season = _SEASONS.index(season)
        self.draft = draft
        self.outdoors = MODELS[kind][1]=='Trees'
        self.soil = 0.
        self.n = 0
        self.vertices, self.faces, self.slots, self.flex = [], [], [], []
        self.index = {}
        self.branches = defaultdict(list)
        self.blades = defaultdict(list)
        self.seeds = defaultdict(list)
        self.drifters = []
        self.wood = color if self.outdoors else '#644833'
        self.bark = self.slot(self.wood,'bark')
        self.flute = self.slot(_shade(self.wood,.76),'bark')
        self.stem = self.slot('#66703a','leaf')
        self.snow = self.slot('#e0ebf0','matte')

    def slot(self, color, family='leaf'):
        name = (color,family)
        return self.index.setdefault(name,len(self.index))

    def palette(self, colorstring, family='leaf'):
        return tuple(self.slot('#'+v,family) for v in colorstring.split())

    def add(self, coords, topology, slots, flutter=None):
        xyz = np.asarray(coords)
        batch, size, _ = xyz.shape
        self.vertices.append(xyz.reshape(-1,3))
        self.faces.append((topology[None,:,:] + self.n +
                           np.arange(batch)[:,None,None]*size).reshape(-1,3))
        self.slots.append(np.broadcast_to(slots,(batch,len(topology))).ravel())
        self.flex.append(np.zeros(batch*size) if flutter is None else flutter.ravel())
        self.n += batch*size

    def tube(self, path, bottom, top, sides, material=None, ridge=0.):
        """An elliptical or round stem with optional longitudinal bark furrows."""
        path = np.asarray(path)
        radius = np.linspace(bottom,top,len(path)) if np.isscalar(bottom) else np.asarray(bottom)
        key = (sides,len(path),ridge)
        self.branches[key].append((path,radius,self.bark if material is None else material))

    def blade(self, point, vector, width, roll, material, shape='ovate', fold=.13):
        self.blades[shape].append((point,vector,width,roll,material,fold))

    def seed(self, point, radii, material, sides=6, rings=4):
        self.seeds[sides,rings].append((point, radii, material))

    def _wood(self):
        for (sides,rows,ridge),group in self.branches.items():
            paths, widths, inks = map(np.asarray,zip(*group))
            tangent = _unit(np.gradient(paths,axis=1))
            # The base of a leaning trunk still meets a level patch of soil.
            tangent[paths[:,0,2]==0.,0] = _Z
            # Transport each ring's frame along the branch instead of resetting
            # to a world axis. This avoids twists on near-vertical stems.
            u = np.empty_like(tangent)
            ref = np.eye(3)[np.argmin(abs(tangent[:,0]),axis=1)]
            u[:,0] = _unit(np.cross(tangent[:,0],ref))
            for j in range(1, rows):
                a,b = u[:,j-1], tangent[:,j]
                u[:,j] = _unit(a - b*(a*b).sum(axis=1,keepdims=True))
            v = np.cross(tangent,u)
            a = tau*np.arange(sides)/sides
            spokes = u[:,:,None,:]*np.cos(a)[:,None]+v[:,:,None,:]*np.sin(a)[:,None]
            r = widths[:,:,None]
            if ridge:
                # Long flutes in old wood follow the bole, splitting into
                # finer creases. The lobed buttress flares into exposed roots.
                u = np.linspace(0,1,rows)[:,None]
                wave = a*3. + 2.7*u
                relief = np.cos(wave)+.65*np.sin(7*a-.3*wave)
                if rows>15:
                    relief += .61*np.sin(8*a+.84*np.sin(3*a+13*u))
                    relief += .24*np.sin(19*a+.61*np.sin(6*a-19*u))
                    relief += .15*np.sin(16*a+22*u+2*np.cos(33*u-3*a))
                    relief += 1.32*np.cos(7*a-.47)*(1-u)**10
                r = r*(1+ridge*relief)
            pts = paths[:,:,None,:] + spokes*r[:,:,:,None]
            pts = np.concatenate((pts.reshape(len(group),-1,3),paths[:,[0,-1]]),axis=1)
            topology = _rings(sides,rows)
            colors = inks[:,None]
            if ridge:
                colors = np.broadcast_to(colors,(len(group),len(topology))).copy()
                groove = relief[:-1]<-.84
                sides_ink = colors[:,:-sides*2].reshape(-1,rows-1,sides,2)
                sides_ink[:,groove,:] = self.flute
            self.add(pts,topology,colors)

    def _fruit(self):
        for (n,rows),group in self.seeds.items():
            centers, radii, inks = map(np.asarray,zip(*group))
            a = tau*np.arange(n)/n
            b = np.linspace(-pi/2,pi/2,rows+2)[1:-1,None]
            rings = np.stack((np.cos(a)*np.cos(b),np.sin(a)*np.cos(b),
                              np.broadcast_to(np.sin(b),(rows,n))),axis=2)
            shape = np.vstack((rings.reshape(-1,3), -_Z, _Z))
            self.add(centers[:,None,:]+shape*radii[:,None,:],_rings(n,rows),inks[:,None])

    def _foliage(self):
        for shape,group in self.blades.items():
            self.leaf_batch(shape,*map(np.asarray,zip(*group)))

    def leaf_batch(self, shape, roots, axes, width, roll, inks, droop):
        axis = _unit(axes)
        up = np.broadcast_to(_Z,axis.shape).copy()
        up[abs(axis[:,2])>.998] = (0,1,0)
        side = _unit(np.cross(up, axis))
        side = side*np.cos(roll[:,None]) + np.cross(axis,side)*np.sin(roll[:,None])
        normal = np.cross(axis,side)
        form = 'pinna' if shape=='fertile' else shape.removeprefix('drift_')
        template, topology = _blade(form,self.draft)
        t,s = template.T
        length = np.linalg.norm(axes,axis=1)[:,None]
        # A concave blade, arched midrib and asymmetric drooping tip.
        relief = length*(droop[:,None]*(4*t*(1-t)) + .062*abs(s)*(1.08-t*.53))
        vertices = (roots[:,None,:]+axes[:,None,:]*t[:,None]+
                    (side*width[:,None])[:,None,:]*s[:,None]+normal[:,None,:]*relief[:,:,None])
        if shape.startswith('drift_'):
            self.drifters = self.n+np.arange(len(roots)*len(t)).reshape(len(roots),-1)
        colors = inks[:,None]
        if not self.draft and shape=='citrus':
            rib = abs(s[topology]).max(axis=1)<.069
            colors = np.where(rib[None,:],self.slot('#81904d'),colors)
        flex = length*t**1.4
        self.add(vertices,topology,colors,flex)
        if shape=='fertile':
            # Sori sit on the undersides of mature pinnae and share the
            # edge's exact flex weight as the leaf flutters.
            ix = np.array([3,6,9,11,17,20,23,25])
            pts = .72*vertices[:,ix]+.28*vertices[:,[-1]]
            flutter = .72*flex[:,ix]+.28*flex[:,[-1]]
            offset = np.stack((axis*.0024,side*.0018,-axis*.0024,-side*.0018,
                               -normal*.0015,normal*.00031),axis=1)
            spots = pts[:,:,None,:]+offset[:,None,:,:]
            ink = self.slot('#9e6127','matte')
            self.add(spots.reshape(-1,6,3),_rings(4,1),ink,np.repeat(flutter,6))

    def finish(self):
        self._wood()
        self._fruit()
        self._foliage()
        return (np.concatenate(self.vertices),np.concatenate(self.faces).astype(np.int32),
                np.concatenate(self.slots).astype(np.int32),tuple(self.index),np.concatenate(self.flex))


@lru_cache(maxsize=20)
def _blade(shape, draft):
    """Thin, two-sided leaf surfaces. The ridged fan is wound toward the sky."""
    if shape == 'needle':
        if draft:
            return np.array([[0,-1],[1,0],[0,1]]),np.array([[0,1,2]])
        return np.array([[0,0],[.24,-1],[1,0],[.24,1]]),np.array([[0,1,2],[0,2,3]])
    if shape == 'petal' and draft:
        return np.array([[0,0],[.77,-1],[1,0],[.77,1]]),np.array([[0,1,2],[0,2,3]])
    if shape=='citrus' and not draft:
        # Curving edges, raised midrib and gently tapered tip.
        pts = [(0.,0.)]
        faces = []
        for j,t in enumerate(np.linspace(.068,.947,12)):
            width = sin(pi*t)**.78*(1.27-.49*t)
            start = len(pts)
            pts.extend((t,width*x) for x in (-1,-.052,.052,1))
            for k in range(start,start+3):
                if j==0:
                    faces.append((0,k,k+1))
                else:
                    faces.extend(((k-4,k,k+1),(k-4,k+1,k-3)))
        for k in range(start,start+3):
            faces.append((k,len(pts),k+1))
        pts.append((1.,0.))
        return np.array(pts),np.array(faces)
    if draft and shape in ('ovate','maple','citrus','birch'):
        lower,upper = ((.24,.56) if shape in ('maple','birch') else (.33,.68))
        mid = .57 if shape in ('maple','birch') else .81
        return (np.array([[0,0],[lower,-1],[upper,-mid],[1,0],[upper,mid],[lower,1]]),
                np.array([[0,1,2],[0,2,3],[0,3,4],[0,4,5]]))
    if shape=='maple' and not draft:
        half = [(.08,.54),(.25,.38),(.31,.87),(.41,.65),(.61,.99),(.55,.37),
                (.79,.39),(.72,.18)]
    elif shape=='birch':
        half = [(.08,.68),(.18,.97),(.31,.84),(.38,.89),(.56,.62),(.64,.63),(.77,.32)]
    elif shape == 'petal':
        half = [(.32,.61),(.65,1),(.88,.76),(1.06,.29)]
    elif shape == 'pinna' and not draft:
        half = [(x*.85+.08, (.95 if j%2 else .79)*(1-x**2)**.5)
                for j,x in enumerate(np.linspace(.02,.96,13))]
    elif shape=='willow' and not draft:
        half = [(.15,.77),(.37,1),(.66,.66)]
    elif shape in ('strap','pinna') or draft:
        half = [(.35,1)]
    else:
        half = [(.09,.43),(.24,.77),(.41,1),(.58,.94),(.77,.72),(.91,.32)]
    outline = [(0,0)] + [(u,-v) for u,v in half] + [(1,0)] + half[::-1]
    center = (.39 if shape=='maple' else .49,0)
    n = len(outline)
    faces = np.array([(n,i,(i+1)%n) for i in range(n)])
    return np.array(outline+[center]), faces


def _pot(p, width, height, depth=1., flare=.81):
    """Wheel-thrown profile with recessed soil, rounded lip and contrasting bands."""
    p.soil = height
    clay = p.slot(p.color,'ceramic')
    shadow = p.slot(_shade(p.color,.64),'ceramic')
    rim = p.slot(_shade(p.color,1.24),'ceramic')
    band = p.slot('#ceb079' if p.kind in ('fern','bonsai') else '#e7cda2','ceramic')
    earth = p.slot('#3e3021','matte')
    profile = [
        (flare*.93,0,shadow),(flare*.93,.045,shadow),(flare,.077,clay),
        (flare,.115,clay),(flare+.03,.135,rim),(flare+.041,.16,clay),
        (.902,.57,clay),(.936,.745,clay),(.941,.765,band),(.949,.793,clay),
        (.952,.819,shadow),(.956,.841,shadow),(1,.865,rim),
        (1.018,.904,clay),(1.02,.997,clay),(1.01,1.034,rim),
        (.993,1.046,rim),(.927,1.046,rim),(.904,1.027,shadow),(.90,1.,shadow)]
    n = 22 if p.draft else 72
    a = tau*np.arange(n)/n
    shape = (.94 if p.kind=='bonsai' else 1.)
    u = np.sign(np.cos(a))*np.abs(np.cos(a))**shape
    v = np.sign(np.sin(a))*np.abs(np.sin(a))**shape
    rings = []
    for factor,z,_ in profile:
        r = factor*width*.5
        if not p.draft and p.kind in ('fern','lavender') and .12<z<.78:
            r *= 1+.016*np.cos(24*a)
        rings.append(np.column_stack((r*u,r*depth*v,np.full(n,z*height))))
    rings.extend(([[0,0,0]],[[0,0,height]]))
    slots = np.repeat([s for _,_,s in profile[:-1]],n*2)
    slots = np.concatenate((slots,np.full(n,shadow),np.full(n,earth)))
    p.add(np.vstack(rings)[None,:,:],_rings(n,len(profile)),slots)
    _substrate(p,width*.449,depth,height)


def _substrate(p, radius, depth, height):
    """A low, broken carpet of cushion moss, pebbles and exposed compost."""
    moss = p.kind=='bonsai'
    earth = p.palette('453225 412f22 513b29 32251f','matte')
    if moss:
        turf = p.palette('363d1c 40491f 4e5b22 5d6929 6e7732','matte')
        shoots = p.palette('48551e 657d2f 76862c 8e9c39 93a050')
    rng = np.random.default_rng(33282)
    steps,n = (6,30) if p.draft else (32,94) if moss else (16,64)
    ring = np.arange(1,steps+1)[:,None]
    r = (ring+rng.uniform(-.31,.31,(steps,n)))/steps
    r[-1] = 1.
    a = (np.arange(n)[None,:]+rng.uniform(-.35,.35,(steps,n)))*tau/n
    x,y = r*np.cos(a),r*np.sin(a)
    # Correlated patches with a dry, gravely edge.
    hills = np.exp(-8.4*((x-.42)**2+(y-.16)**2))
    hills += .72*np.exp(-16*((x+.44)**2+(y+.34)**2))
    hills += .36*np.exp(-26*((x+.53)**2+(y-.38)**2))
    rough = (.091*np.sin(14*x+13*y)+.056*np.sin(25*y-11*x)
             +.046*np.sin(37*x+14*y)+rng.uniform(-.089,.081,(steps,n)))
    q = .47+.74*hills-.6*r*r+rough
    rise = .049 if moss else .011
    z = height+rise*np.maximum(.026,q)+.0013*rng.random((steps,n))
    z[-1] = height-.001
    points = np.column_stack((radius*x.ravel(),radius*depth*y.ravel(),z.ravel()))
    points = np.vstack((points,[0,0,height+rise*.56]))
    faces = _rings(n,steps)[:-(2*n)][:,::-1]
    first = np.arange(n)
    faces = np.vstack((faces,np.stack((np.full(n,n*steps),first,np.roll(first,-1)),axis=1)))
    levels = np.append(q.ravel(),.56)[faces].mean(axis=1)
    colors = rng.choice(earth,len(faces))
    if moss:
        cover = levels>.203
        layer = np.clip(((levels-.2)*5.3+rng.uniform(-.48,.57,len(faces))).astype(int),0,4)
        colors[cover] = np.array(turf)[layer[cover]]
    p.add(points[None,:,:],faces,colors)
    if moss and not p.draft:
        # Choose uniformly distributed spots across the moss by area.
        on_moss = np.where(cover)[0]
        area = np.linalg.norm(np.cross(points[faces[:,1]]-points[faces[:,0]],
                                       points[faces[:,2]]-points[faces[:,0]]),axis=1)
        weights = area[on_moss]/area[on_moss].sum()
        face = rng.choice(on_moss,1500,p=weights)
        patches = points[faces[face]]
        roots = (patches*rng.dirichlet([1,1,1],len(patches))[:,:,None]).sum(axis=1)
        rand = Random(622)
        for pt in roots:
            for j in range(4):
                length = rand.uniform(.003,.011)
                direction = _polar(rand.random()*tau,.7*length,length)
                p.blade(pt,direction,.0023,rand.uniform(-1.55,1.55),
                        rand.choice(shoots),'needle',.03)
    rand = Random(36)
    dry = np.where(levels < (.24 if moss else .78))[0].tolist()
    for i in range(19 if p.draft else 73):
        if dry:
            tri = faces[rand.choice(dry)]
            pos = points[tri].mean(axis=0)
            size = radius*rand.uniform(.015,.055)
            p.seed(pos,(size,size*.73,size*rand.uniform(.38,.74)),rand.choice(earth),
                   4 if p.draft else 6,1 if p.draft else 2)


def _roots(p, origin, reach):
    for i in range(7):
        r = Random(75+i)
        a = i*_GOLDEN
        length = reach*r.uniform(.52,1)
        base = .00072 if p.outdoors else .002
        girth = .005 if p.kind=='lemon' else .024 if p.kind=='bonsai' else .019
        tip = _polar(a,length,p.soil+base)
        control = _polar(a+.5,length*.27,p.soil+base+.005)
        path = _bezier(origin,control,tip,5 if p.draft else 10)
        t = np.linspace(0,1,len(path))
        width = .00042+girth*(1-t)**.78
        width = np.minimum(width,(path[:,2]-p.soil)*.72)
        p.tube(path,width,None,5 if p.draft else 10,ridge=.08)
        if not p.draft:
            end = _polar(a+.44,length*.95,p.soil+.0006)
            p.tube(_bezier(path[5],path[6],end,5),girth*.34,.00023,5)


def _snowcap(p, path, size):
    """Streaks of powder settle on the upper contour of a limb."""
    t = np.linspace(0.,1.,len(path))
    slope = abs(_unit(np.gradient(path,axis=0))[:,2])
    patch = .93+.23*np.sin(path[:,0]*67)+.18*np.cos(path[:,1]*132)
    widths = size*(.16+.91*np.sin(t*pi)**.47)*patch*(1-.67*slope)
    top = path+_Z[None,:]*size*(.92-.73*t[:,None])
    p.tube(top,widths,None,4 if p.draft else 7,p.snow)
    if not p.draft:
        for pt,w in zip(top[1:-1:2],widths[1:-1:2]):
            p.seed(pt+_Z*w*.36,(1.19*w,1.02*w,.86*w),p.snow,6,2)


def _drift(p, tips, palette):
    """Keep a separate set of seed leaves for the optional shedding action."""
    r = Random(99)
    shape, ratio, length = {
        'maple': ('maple',.51,.034),
        'cherry': ('petal',.67,.019) if p.season==0 else ('ovate',.34,.032),
        'birch': ('ovate',.44,.024),
        'willow': ('strap',.105,.046),
        'spruce': ('needle',.087,.018),
    }[p.kind]
    if p.season==3:
        shape, ratio, length = 'petal',.67,.008
    for k in range(26 if p.season in (0,2) else 17):
        tip = r.choice(tips)
        size = r.uniform(.74,1.24)*length
        ink = p.snow if p.season==3 else r.choice(palette)
        p.blade(tip,_polar(k*_GOLDEN,size,-size*.42),size*ratio,
                r.random()*tau,ink,'drift_'+shape)


def _blossom(p, origin, radius, angle, petals, core, lemon=False):
    """Open five-petal corolla with stamens at the center."""
    tilt = (1.64 if not lemon else 1.08)*sin(angle*8.24)
    ct,st = cos(tilt),sin(tilt)
    ca,sa = cos(angle),sin(angle)
    for j in range(5):
        a = angle*.43+j*tau/5
        c,s = cos(a),sin(a)
        cup = .38+.154*cos(angle*3+j)
        x,y,z = c*ct+cup*st,s,-c*st+cup*ct
        # Local petal side axis projected onto the blade's tangent frame.
        roll = atan2(st*s*(1+cup**2)**.5,ct*s*y+x*c)
        stem = radius*np.array([x*ca-y*sa,x*sa+y*ca,z])
        p.blade(origin,stem,radius*.61,roll,petals[(j+int(7*angle))%len(petals)],
                'petal',-.04)
    if not p.draft or lemon:
        axis = np.array([st*ca,st*sa,ct])
        p.seed(origin+axis*radius*.13,(radius*.23,radius*.23,radius*.24),core,4,1)


def _broadleaf(p):
    """Whorled scaffold limbs support fans of secondary and terminal shoots."""
    kind = p.kind
    birch = kind=='birch'
    cherry = kind=='cherry'
    bonsai = kind=='bonsai'
    maple = kind in ('maple','bonsai')
    dormant = p.season==3
    bloom = cherry and p.season==0
    palette = {
        'maple': ('6d933c 8db344 a4c75b b4c954 658637', '325825 4a732a 659438 6b8c2e 3e6624',
                  '982810 cb3212 dc4919 ff8617 e05b15 f2a61c'),
        'cherry': ('ffe8ed f6c3cb f59baa f8b7bd f8d5d9', '31582a 628432 88a645 4c7326 5e862b',
                   '964518 bf561e d6731d ab4419 e5a23a'),
        'birch': ('80aa35 95bc44 b1c452 a5c15f 80a73b', '425f21 638333 789b32 81a541 6c8233',
                  'be7613 e69d18 eabb27 f8d557 d8af2b'),
        'bonsai': ('b56322 dc7a31 b38238 935129 995630', '455f19 657423 849637 748732 728439',
                   '87221c b42010 e83215 d93a10 f85018'),
    }[kind]
    leaves = p.palette(palette[min(p.season,2)],'petal' if bloom else 'leaf')
    buds = p.slot('#dda64a' if bloom else '#6d411c','petal')
    wood = p.slot('#56382a','bark')
    if bonsai:
        _pot(p,.69,.158,.69)
        trunks = [np.array([(0,0,.16),(-.04,.025,.235),(-.117,.007,.312),(-.111,-.03,.411),
                            (-.015,-.057,.485),(.085,-.014,.542),(.107,.032,.626),
                            (.078,.052,.704),(.022,.033,.746),(-.006,0,.815)])]
    elif birch:
        trunks = []
        for sign,height in ((1,.951),(-1,.84)):
            trunks.append(np.array([_polar(sign*.52+.24*sin(j),sign*.102*j/9,height*j/9)
                                     for j in range(10)]))
    else:
        crown = .82 if cherry else .90
        trunks = [np.array([_polar(j*1.21,.008*j**.69,crown*j/10) for j in range(11)])]
    trunks = [_spline(t,2 if p.draft else 7) for t in trunks]
    for i, trunk in enumerate(trunks):
        base = .017 if birch else .054 if bonsai else .034
        widths = (1-np.linspace(0,1,len(trunk))**1.12)*base +.004
        widths *= 1+.29*(1-np.linspace(0,1,len(trunk)))**17
        if bonsai:
            widths *= 1+.07*np.sin(np.linspace(0,3*pi,len(trunk)))
        p.tube(trunk,widths,None,11 if p.draft else 42,ridge=.048 if birch else .087)
        if birch:
            # Horizontal lenticels along the pale bark.
            scar = p.slot('#584b40','bark')
            r = Random(782+i)
            for j in range(29 if p.draft else 100):
                t = r.uniform(.04,.95)
                pos = _sample(trunk,t)
                radius = _sample(widths,t)
                a = j*_GOLDEN
                p.seed(pos+_polar(a,radius*.92),(radius*.47,radius*.44,.0027),scar,5,1)
    _roots(p,_sample(trunks[0],.137 if bonsai else .074),.18 if bonsai else .104)

    arms = 11 if bonsai else 15
    tips = []
    for i in range(arms):
        r = Random(4657+i)
        t = i/(arms-1)
        angle = i*_GOLDEN + r.uniform(-.24,.24)
        spread = (.80+.22*sin(t*pi)) * r.uniform(.85,1.09)
        trunk = trunks[i%len(trunks)]
        if bonsai:
            start = _sample(trunk,.31+.69*t)
            reach = (.34-.23*t**2)*spread
            end = _polar(angle,reach,.53+.33*t+r.uniform(-.073,.073))
        elif cherry:
            start = _sample(trunk,.27+.73*t**1.73)
            reach = (.345-.175*t**2)*spread
            end = _polar(angle,reach,.49+.356*t+r.uniform(-.07,.075))
        elif birch:
            start = _sample(trunk,.34+.66*t)
            reach = (.151-.091*t**2)*spread
            end = start+_polar(angle,reach,.044+r.uniform(-.047,.047))
        else:
            start = _sample(trunk,.29+.71*t)
            reach = (.298-.206*t**2)*spread
            end = _polar(angle,reach,.413+.505*t+r.uniform(-.058,.06))
        control = (start+end)*.5+_polar(angle+pi*.5,r.uniform(-.063,.051),-.032 if cherry else .026)
        limb = _bezier(start,control,end,5 if p.draft else 10)
        limb[1:-1,2] += np.sin(np.arange(1,len(limb)-1)*3.31)*.009
        thick = (.011 if birch else .019 if not bonsai else .022)*(1-.59*t)
        p.tube(limb,thick,.0023,5 if p.draft else 10,ridge=.041)
        if dormant and not bonsai:
            _snowcap(p,limb,thick*.8)
        forks = 4 if p.draft else 5
        for j in range(forks):
            r = Random(7089+i*91+j)
            a = angle+(-1)**j*r.uniform(.18,1.53)
            start = _sample(limb,.32+.68*j/(forks-1))
            reach = r.uniform(.049,.135)*(.71 if birch else 1.)
            tip = start+_polar(a,reach,r.uniform(.015,.107) if not birch else r.uniform(-.026,.055))
            fork = _bezier(start,(start+tip)*.5+_Z*r.uniform(-.036,.043),tip,3 if p.draft else 6)
            p.tube(fork,.005,.0016,4 if p.draft else 7,wood)
            if dormant and not bonsai and j%2:
                _snowcap(p,fork,.004)
            zone = Random(5437+i*97+j).randrange(len(leaves)-2)
            for k in range(4):
                # Growth nodes stay attached to the same parent in every season.
                r = Random(24001+i*317+j*13+k)
                axis = a+r.uniform(-2.46,2.46)
                base = _sample(fork,.25+k*.25)
                dz = r.uniform(-.088,.012) if birch else r.uniform(-.042,.067)
                end = base+_polar(axis,r.uniform(.034,.106),dz)
                control = .5*(base+end)+_Z*r.uniform(-.019,.025)
                path = _bezier(base,control,end,3 if p.draft else 5)
                tips.append(end)
                p.tube(path,.0021,.0006,3 if p.draft else 5,wood)
                if dormant:
                    for m in range(2 if p.draft else 4):
                        branch = _sample(path,.4+.59*m/(1 if p.draft else 3))
                        vector = _polar(axis+2.42*m,r.uniform(.017,.047),r.uniform(-.022,.044))
                        p.tube([branch,branch+vector],.00093,.00022,3 if p.draft else 5,wood)
                        if not p.draft:
                            p.seed(branch+vector,(.0016,.0016,.0024),buds,5,2)
                    continue
                samples = (4 if p.draft else 6) if bloom else (8 if p.draft else 13 if bonsai else 19)
                for m in range(samples):
                    pos = _sample(path,.18+.82*m/(samples-1))
                    angle2 = axis+_GOLDEN*m+r.uniform(-.35,.35)
                    if bloom:
                        size = r.uniform(.022,.041) if p.draft else r.uniform(.013,.029)
                        _blossom(p,pos,size,angle2,leaves,buds)
                        continue
                    length = r.uniform(.044,.082) if p.draft else r.uniform(.023,.053)
                    length *= 1.18 if bonsai else .68 if birch else .89 if cherry else 1.
                    width = length*r.uniform(.37,.56 if maple else .44)
                    axis2 = _polar(angle2,length,r.uniform(-.83,.58)*length)
                    ink = leaves[zone+r.randrange(3)]
                    p.blade(pos,axis2,width,r.uniform(-.97,.97),ink,
                            'maple' if maple else 'birch' if birch else 'ovate',r.uniform(.054,.171))
    if not bonsai:
        _drift(p,tips,leaves)


def _willow(p):
    """Pollarded bole, arched limbs and pendent, lance-leaved switches."""
    trunk = np.array([(0,0,0),(.001,.003,.065),(.011,.016,.148),(.01,.03,.25),
                      (-.018,.018,.327),(-.052,-.005,.419),(-.043,-.031,.498),
                      (-.038,-.018,.56),(.006,-.014,.64),(.052,.017,.737),(.059,.052,.834)])
    trunk = _spline(trunk,2 if p.draft else 6)
    width = np.interp(np.linspace(0,10,len(trunk)),np.arange(11),
                      [.089,.063,.052,.053,.046,.033,.024,.023,.017,.012,.004])
    p.tube(trunk,width,None,13 if p.draft else 44,ridge=.103)
    _roots(p,_sample(trunk,.18),.164)
    palette = p.palette(('719037 92af47 9faf4a c0be47 809035','486126 657937 778c32 7f972f 708636',
                         'a16819 c8871b d3ac27 e1ac38 e9c04e','9b8358 906b3d')[p.season])
    whip = p.slot('#766234' if p.season!=3 else '#65422d','bark')
    tips = []
    for i in range(11):
        r = Random(887+i)
        t = i/10
        angle = _GOLDEN*i
        start = _sample(trunk,.28+.72*t)
        span = (.388-.195*t*t)*r.uniform(.86,1.06)
        peak = .567+.357*t+r.uniform(-.055,.055)
        end = _polar(angle,span,peak-.053)
        shoulder = _polar(angle+r.uniform(-.28,.28),span*.52,peak+.13)
        arm = _bezier(start,shoulder,end,6 if p.draft else 13)
        thick = .028-.017*t
        p.tube(arm,thick,.003,5 if p.draft else 11,ridge=.07)
        if p.season==3:
            _snowcap(p,arm,thick*.75)
        for j in range(7 if p.draft else 10):
            r = Random(94+i*136+j)
            base = _sample(arm,.36+.637*j/(6 if p.draft else 9))
            a = angle+(-1)**j*r.uniform(.3,1.46)
            tip = base+_polar(a,r.uniform(.085,.159),r.uniform(-.072,.074))
            fork = _bezier(base,(base+tip)*.5+_Z*r.uniform(.069,.149),tip,4 if p.draft else 7)
            p.tube(fork,.005,.0017,3 if p.draft else 6)
            if p.season==3:
                _snowcap(p,fork,.006)
            for n in range(2 if p.draft else 3):
                r = Random(4078+i*101+j*7+n)
                root = _sample(fork,1.-n*.268)
                reach = min(root[2]-.166,root[2]*r.uniform(.21,.81))
                if i>6 and n:
                    reach *= .68
                if p.season==3:
                    reach *= .79
                bearing = a+r.uniform(-1.9,1.9)
                length = r.uniform(.035,.126)
                strand = []
                for u in np.linspace(0,1,6 if p.draft else 11):
                    radial = (1-(1-u)**5)*length+.014*sin(6*u+i)*u
                    z = (.029+.022*cos(i-j*2))*sin(u*pi*1.24)-reach*u**1.29
                    q = root+_polar(bearing,radial,z)
                    q += _polar(bearing+pi/2,.013*sin(7*u+j)*u)
                    strand.append(q)
                strand[0] = root
                p.tube(strand,.0019,.00056,3 if p.draft else 4,whip)
                tips.append(root)
                if p.season==3:
                    if not p.draft:
                        for u in (.27,.56,.92):
                            pt = _sample(strand,u)
                            p.tube([pt,pt+_polar(a+u*11,.017,-.039)],.0009,.00023,3,whip)
                    continue
                count = round((16 if p.draft else 24)+reach*(13 if p.draft else 25))
                for k in range(count):
                    u = (k+1)/count
                    point = _sample(strand,u)
                    size = r.uniform(.053,.11) if p.draft else r.uniform(.043,.093)
                    leaf = _polar(bearing+k*_GOLDEN,size*r.uniform(.19,.67),
                                  size*(r.uniform(.06,.58)*(1-u)**12-.81))
                    p.blade(point,leaf,size*(.21 if p.draft else .112),r.uniform(-1.2,1.2),
                            r.choice(palette),'needle' if p.draft else 'willow',.11)
    _drift(p,tips,palette)


def _spruce(p):
    """Horizontal whorls bearing upward-curving, densely needled lateral sprays."""
    palette = p.palette(('385845 456953 628659 719260 78926a','214437 35594a 356251 4a745f 517f72',
                         '364634 445c3c 506345 626f43 668459','1c3837 25423d 395952 4c6964 648386')[p.season])
    bud = p.slot('#b1c555' if p.season==0 else '#8b6c42','leaf')
    cones = p.palette('64391e 764826 975737 b86e3e','bark')
    trunk = np.array([_polar(j*1.13,.0037*j/14,j/14) for j in range(15)])
    trunk = _spline(trunk,1 if p.draft else 4)
    p.tube(trunk,.031,.0014,9 if p.draft else 31,ridge=.069)
    _roots(p,_sample(trunk,.076),.106)
    tips = []
    sprays = []
    for i in range(13):
        t = i/12
        branches = round(8.4-3*t*t)
        for j in range(branches):
            r = Random(i*427+681+j)
            a = i*_GOLDEN+(tau*j/branches)+r.uniform(-.22,.22)
            pos = _sample(trunk,.145+.812*t+r.uniform(-.027,.024))
            length = (.295*(1-t)**.81+.016)*r.uniform(.78,1.06)
            tip = pos+_polar(a,length,r.uniform(-.098,.009)*(1-t)+.03*t)
            mid = .5*(pos+tip)+_polar(a+pi/2,r.uniform(-.026,.026),-.074*(1-t)-.007)
            arm = _bezier(pos,mid,tip,4 if p.draft else 7)
            p.tube(arm,.0056-.0034*t,.0014,3 if p.draft else 5)
            tips.append(tip)
            sections = round((10.7 if p.draft else 15.8)*(1-.42*t))
            for k in range(sections):
                u = .12+.88*(k+1)/sections
                base = _sample(arm,u)
                az = a+(-1)**k*(r.uniform(.63,1.37) if u<1 else 0)
                reach = (.112-.075*t)*r.uniform(.71,1.05)*(1-.68*u**3)
                end = base+_polar(az,reach,r.uniform(-.031,.041)*(1-t)+.023)
                if p.draft:
                    p.blade(base,end-base,.004,.1,palette[0],'needle',0)
                else:
                    p.tube([base,end],.0017,.00078,3,palette[0])
                sprays.append((base,end,az,t,k%2))
                if p.season==3 and k%4==1 and t<.99 and not (p.draft and j==0):
                    # Lay narrow sinuous strips along the top of the spray.
                    snow = _bezier(base+_Z*.007,(base+end)*.5+_Z*.031,end+_Z*.017,
                                   3 if p.draft else 6)
                    thickness = .021*(1-.46*t)*r.uniform(.57,1.52)
                    profile = thickness*(.29+.78*np.sin(np.linspace(.05,2.98,len(snow))))
                    p.tube(snow,profile,None,3 if p.draft else 6,p.snow)
            if p.season==2 and j%4==0 and .18<t<.92:
                pt = _sample(arm,.79)
                p.seed(pt-_Z*.023,(.009,.009,.024),cones[0],5 if p.draft else 9,2 if p.draft else 6)
                if not p.draft:
                    for m in range(23):
                        axis = m*_GOLDEN
                        q = pt+_polar(axis,.006,-.003-m*.0016)
                        p.blade(q,_polar(axis,.007,-.012),.005,.15,r.choice(cones),'petal')
    _needles(p,sprays,palette,bud)
    _drift(p,tips,palette)


def _needles(p, sprays, palette, bud):
    """Sweep each spray with two ranks of individual tapered blue-green needles."""
    base,tip,az,t,new = map(np.asarray,zip(*sprays))
    rng = np.random.default_rng(49017)
    count = 12 if p.draft else 39
    size = (len(sprays),count)
    m = np.arange(count)
    u = (m+1)/count
    roots = base[:,None,:]+u[:,None]*(tip-base)[:,None,:]
    angle = az[:,None]+(-1.)**m*rng.uniform(.08,1.3,size)
    length = rng.uniform(.022,.057,size) if p.draft else rng.uniform(.012,.039,size)
    length *= 1-.35*t[:,None]
    direction = np.stack((np.cos(angle),np.sin(angle),rng.uniform(-.56,1.14,size)),axis=2)
    axes = length[:,:,None]*direction
    widths = length*(.245 if p.draft else .114)
    roll = rng.uniform(-1.42,1.42,size)
    ink = rng.choice(palette,size)
    if p.season==0:
        ink[(u>.82)&(new[:,None]==1)] = bud
    p.leaf_batch('needle',roots.reshape(-1,3),axes.reshape(-1,3),widths.ravel(),
                 roll.ravel(),ink.ravel(),np.full(length.size,.024))


def _lemon(p):
    """Dwarf standard citrus. Spring flowers give way to hanging, pointed lemons."""
    _pot(p,.295,.224,flare=.713)
    trunk = np.array([(0,0,.224),(.011,-.009,.274),(.006,-.012,.363),(-.014,.01,.438),
                      (-.023,.016,.521),(.014,.007,.612),(.031,-.018,.72),(.025,-.009,.807)])
    trunk = _spline(trunk,2 if p.draft else 4)
    width = np.interp(np.linspace(0,7,len(trunk)),np.arange(8),
                      [.019,.016,.015,.014,.012,.007,.005,.002])
    p.tube(trunk,width,None,8 if p.draft else 21,ridge=.07)
    _roots(p,_sample(trunk,.13),.062)
    palette = p.palette(('254a20 3e642b 608734 779c39 7e9e41','223e1b 28521b 416727 497622 678a2c',
                         '264519 315624 38652c 61802b 67812c','283c22 364d28 506636 576e32 777b3c')[p.season])
    white = p.palette('fffef0 eee6e8 f4ebe2 fddfdc','petal')
    honey = p.slot('#ecaa3a','petal')
    fruit = p.palette(('e6c233 f7d149 ffd358','a5b428 c1c43a 90a133',
                       'f2bd17 e4970d ffce1d f9b006','ecd53a f0b21d ed9b1c')[p.season],'petal')
    for i in range(12):
        r = Random(226+i)
        a = i*_GOLDEN+.46
        t = i/11
        base = _sample(trunk,.414+.586*t)
        reach = (.167-.096*t**3)*r.uniform(.77,1.13)
        end = _polar(a,reach,.542+.327*t+r.uniform(-.073,.041))
        mid = .5*(base+end)+_polar(a+.76,.052,-.023)
        branch = _bezier(base,mid,end,4 if p.draft else 8)
        p.tube(branch,.0068-.003*t,.0019,5 if p.draft else 9,ridge=.033)
        for k in range(4):
            r = Random(2607+i*223+k)
            angle = a+(-1)**k*r.uniform(.63,1.79)
            base = _sample(branch,.36+.64*k/3)
            tip = base+_polar(angle,r.uniform(.048,.106),r.uniform(-.062,.081))
            mid = .5*(base+tip)+_Z*r.uniform(.013,.058)
            twig = _bezier(base,mid,tip,4 if p.draft else 7)
            p.tube(twig,.0026,.00092,4 if p.draft else 7,p.stem)
            count = 7 if p.draft else 9
            for j in range(count):
                u = (j+1)/count
                axis = angle+j*_GOLDEN+r.uniform(-.31,.27)
                root = _sample(twig,u)
                size = r.uniform(.052,.112)*(.71+.34*u)
                vector = _polar(axis,size,r.uniform(-.78,.53)*size)
                ink = r.choice(palette[int(2*u) if p.season==0 else 0:])
                p.blade(root,vector,size*r.uniform(.184,.273),r.uniform(-1.04,1.04),
                        ink,'citrus',r.uniform(.064,.233))
            if p.season==0 and k in (2,3):
                for j in range(5):
                    axis = angle+j*_GOLDEN
                    pt = _sample(twig,.83)
                    base = pt+_polar(axis,.031,.009)
                    p.tube([pt,base],.0012,.0007,3,p.stem)
                    _blossom(p,base,r.uniform(.014,.024),axis,white,honey,True)
            elif k==3 and (p.season!=0 or i in (1,5)):
                # A short pedicel, green calyx and blossom scar at the distal pole.
                root = _sample(twig,.78)
                top = root+_polar(angle,.019,-.029)
                radius = (.022 if p.season==1 else .031)*r.uniform(.84,1.11)
                p.tube([root,top],.0023,.0016,4 if p.draft else 7,p.stem)
                ink = r.choice(fruit)
                center = top-_Z*1.26*radius
                p.seed(center,(radius,radius*.982,radius*1.29),ink,
                       9 if p.draft else 22,6 if p.draft else 15)
                bottom = center-_Z*radius*1.23
                p.seed(bottom,(radius*.29,radius*.28,radius*.26),ink,
                       5 if p.draft else 13,2 if p.draft else 6)
                p.seed(top,(radius*.24,radius*.24,radius*.16),p.stem,6,2)
                if not p.draft:
                    p.seed(bottom-_Z*radius*.25,(.0017,.0019,.0007),p.flute,6,2)
                    for j in range(5):
                        p.blade(top,_polar(angle+j*tau/5,radius*.43,-.0038),
                                .0037,.15,p.stem,'ovate',.071)


def _fern(p):
    """Boston fern with paired serrated pinnae and unfurling croziers."""
    _pot(p,.58,.348,flare=.674)
    palette = p.palette(('517422 69952f 88ab3b 9aca45 b6d352','335716 437222 588329 6c9c2f 78b742',
                         '42591d 6b7024 829235 a8aa4b c59938','314724 3c5923 54652f 6d743b 919746')[p.season])
    stem = p.slot('#819c3c')
    young = p.slot('#b7ce69' if p.season<2 else '#a7904c')
    for i in range(33):
        r = Random(1095+i)
        juvenile = i>=25
        t = .31 if juvenile else (i/24)**.86
        a = i*_GOLDEN+r.uniform(-.18,.18)
        start = _polar(a,r.uniform(.024,.12),.349)
        reach = (.692-.476*t*t)*r.uniform(.82,1.09)
        end = _polar(a+r.uniform(-.39,.39),reach,.136+.738*t+r.uniform(-.055,.069))
        peak = _polar(a,reach*r.uniform(.26,.74),1.146+.092*t+r.uniform(-.11,.122))
        if juvenile:
            peak = _polar(a,r.uniform(.15,.27),r.uniform(.73,.97))
            end = _polar(a,r.uniform(.33,.459),r.uniform(.314,.468))
        stem_path = _bezier(start,peak,end,12 if p.draft else 30)
        p.tube(stem_path,.006,.0012,4 if p.draft else 7,stem)
        count = 12 if juvenile else 21 if p.draft else 28
        for k in range(count):
            u = .119+.874*(k+.34)/count
            size = (.092 if juvenile else .162-.051*t)*sin(pi*(.05+.95*u))**.62*r.uniform(.81,1.03)
            for sign in (-1,1):
                pt = _sample(stem_path,u+sign*.005)
                axis = a+sign*(1.46-.64*u**2+r.uniform(-.12,.12))
                delta_z = size*(r.uniform(-.22,.103)+.314*t-.37*u**5)
                vec = _polar(axis,size,delta_z)
                w = min(size*.312,.026*(1.09-.21*t))
                index = min(4,max(0,int(r.uniform(-.83,1.21)+.48+2.7*t+u)))
                if p.season==2 and i%6==0:
                    index = 4
                fertile = not p.draft and p.season>0 and i%5==0 and k%2 and not juvenile
                p.blade(pt,vec,w,sign*r.uniform(-.25,.39),palette[index],
                        'fertile' if fertile else 'pinna',r.uniform(.061,.166))
    for j in range(6 if p.season==0 else 3):
        # Fold the top of a new frond into a gradually tightening spiral.
        axis = j*_GOLDEN+.748
        start = _polar(axis,.041,.35)
        end = _polar(axis,.09,.93-.051*j)
        spine = list(_bezier(start,.51*(start+end)+_polar(axis+.8,.07),end,
                             9 if p.draft else 18))
        center = end+_polar(axis,.056)
        for theta in np.linspace(.15,tau*1.61,16 if p.draft else 34):
            radius = .056*(1-theta/(tau*2.1))
            spine.append(center+_polar(axis,-radius*cos(theta),radius*sin(theta)))
        p.tube(spine,.0088,.0046,5 if p.draft else 9,young)
        for u in np.linspace(.28,.63,9):
            q = _sample(spine,u)
            p.blade(q,_polar(axis+pi/2,.032,.018),.012,.45,young,'ovate')


def _lavender(p):
    """Silvery decussate foliage and tiers of two-lipped purple flowers."""
    _pot(p,.514,.321,flare=.743)
    palette = p.palette(('586e42 708657 86a064 9caa75','41593e 55724f 6b815b 829371',
                         '606639 77784e 898867 a59867','515544 626753 74735f 94896a')[p.season])
    purple = p.palette(('6c5082 966dac 9175ae b084c6 c4a6dc','39285b 513679 644391 8358b5 b596dc',
                        '60435d 7d587e 9c719d a1769e c89ebe','66533a 775338 976c44 af8052 be9c62')[p.season],
                        'petal')
    stem = p.slot('#757f50' if p.season<2 else '#9d885d')
    for j in range(51):
        r = Random(802+j)
        t = j/50
        axis = j*_GOLDEN
        reach = (.425-.373*t)*r.uniform(.79,1.17)
        origin = _polar(axis,r.uniform(.014,.137),.321)
        tip = _polar(axis+r.uniform(-.16,.23),reach,.699+.337*t+r.uniform(-.098,.113))
        bend = .5*(origin+tip)+_polar(axis+pi/2,r.uniform(-.063,.052),r.uniform(-.048,.034))
        stalk = _bezier(origin,bend,tip,7 if p.draft else 12)
        p.tube(stalk,.0057,.0027,3 if p.draft else 5,stem)
        for k in range(7):
            base = _sample(stalk,.055+.08*k)
            for n in range(2):
                angle = axis+k*pi*.5+pi*n+r.uniform(-.33,.34)
                length = r.uniform(.047,.102)*(1.18-.064*k)
                vec = _polar(angle,length,length*r.uniform(.32,1.39))
                p.blade(base,vec,length*r.uniform(.114,.199),r.uniform(-.91,.91),
                        r.choice(palette),'strap' if p.draft else 'ovate',.121)
        head = r.uniform(.154,.246) if p.season==1 else r.uniform(.132,.199)
        for k in range(7):
            u = 1-head*(1-k/6)**1.3
            base = _sample(stalk,u)
            length = (.027 if p.season==1 else .022)*r.uniform(.78,1.21)*(1.29-.081*k)
            count = 3 if p.draft else 5
            for n in range(count):
                angle = axis+k*1.63+tau*n/count
                vec = _polar(angle,length*.67,length*.72)
                ink = purple[r.randrange(3)]
                if p.draft:
                    p.blade(base,vec,length*.516,r.uniform(-1.31,1.31),ink,'petal')
                else:
                    p.tube([base,base+vec*.81],length*.129,length*.273,5,ink)
                if p.season!=3:
                    point = base+vec*.78
                    for sign in ((1,) if p.draft else (-1,1)):
                        lip = _polar(angle+sign*.53,length*.63,length*r.uniform(-.06,.434))
                        p.blade(point,lip,length*.386,sign*.48,purple[r.randrange(2,5)],'petal',-.13)


@lru_cache(maxsize=12)
def _rest(kind, color, season, draft):
    p = _Plant(kind,color,season,draft)
    if p.kind in ('maple','cherry','birch','bonsai'):
        _broadleaf(p)
    elif p.kind=='willow':
        _willow(p)
    elif p.kind=='spruce':
        _spruce(p)
    elif p.kind=='lemon':
        _lemon(p)
    elif p.kind=='fern':
        _fern(p)
    elif p.kind=='lavender':
        _lavender(p)
    v, faces, slots, materials, blades = p.finish()
    x,y,z = v.T
    z -= z.min()
    w,d,h = MODELS[kind][2:5]
    xscale = w*.5/abs(x).max()
    yscale = d*.5/abs(y).max()
    if not p.outdoors:
        xscale = yscale = min(xscale,yscale)
    height = z.max()
    # Cache the spatial part of travelling waves. Branches and all their
    # attachments sample the same displacement field, with no joint seams.
    u = np.clip((z-p.soil*1.16)/(height-p.soil*1.16),0,1)
    root = np.clip((u-.023)*6,0,1)
    radius = np.sqrt(x*x+y*y)
    flex = .63*u*u+radius**1.7*1.76*root
    if p.kind=='willow':
        flex += root*radius*(1-u)*2.31
    elif p.kind=='fern':
        # The tips of arching fronds hang below the (stationary) rim.
        flex += np.maximum(0,radius-.34)*2.1*(1-root)
    elif p.kind=='bonsai':
        blades[z<p.soil+.074] = 0.
    amplitude = (.016 if p.outdoors else .024)*h
    phase = 3.8*x+1.46*z-1.86*y
    wave = np.column_stack((amplitude*flex*np.cos(phase),amplitude*flex*np.sin(phase),
                            amplitude*flex,blades*h*.135*np.cos(phase*5),
                            blades*h*.135*np.sin(phase*5))).T.copy().astype(np.float32)
    v *= [xscale,yscale,h/height]
    v = np.asarray(v,dtype=np.float32)
    return v, faces, slots, materials, wave, p.drifters


def _fall(v, ids, t):
    """An independently tumbling cluster returns to the canopy between gusts."""
    n = np.arange(len(ids))
    f = (t/tau-.018-.369*(n*.67%1))/(.434+.164*(n*.73%1))
    live = (f>0)&(f<1)
    group = ids[live]
    if not len(group):
        return
    u, index = f[live]/.856, n[live]
    path = v[group]
    center = path.mean(axis=1)
    local = path-center[:,None,:]
    a = u*tau*(1.6+index%4*.52)*(u<1)
    c,s = np.cos(a)[:,None],np.sin(a)[:,None]
    ct,st = np.cos(a[:,None]*.64),np.sin(a[:,None]*.64)
    x,y,z = local.transpose(2,0,1)
    pitched = x*ct-z*st
    tumble = np.stack((pitched*c-y*s,pitched*s+y*c,x*st+z*ct),axis=2)
    h = v[:,2].max()
    # Become subpixel as the leaf lands and as it reappears in the crown.
    scale = np.clip(np.where(u<1,(1-u)/.157,(u-1)/.16),.006,1.)
    tumble *= scale[:,None,None]
    progress = u*(u<1)
    center[:,0] += h*(.131+.036*np.sin(a))*progress
    center[:,1] += h*.044*np.sin(a*.71)*progress
    center[:,2] *= 1-.99*progress**1.23
    center[:,2] = np.maximum(center[:,2],.0004-tumble[:,:,2].min(axis=1))
    v[group] = center[:,None,:]+tumble


def mesh(kind, color, action, season, seconds, draft=True):
    """Return local XYZ vertices, triangle indices, face slots and a material table."""
    if season not in _SEASONS:
        season = 'summer'
    rest, faces, slots, materials, wave, drift = _rest(
        kind,color or MODELS[kind][5],season,bool(draft))
    v = rest.copy()
    t = (seconds%6)*tau/6
    if action!='still' and t:
        a,b,lever,flutter,twist = wave
        pulse = sin(t*.5)**2
        strength = .39 if action=='rustle' else 1.
        broad = (.67*sin(t)+.21*sin(2*t))*strength
        if action=='gust':
            broad += (2.85+.52*sin(3*t))*pulse**2
        ripple = 1.03 if action=='rustle' else .79 if action=='gust' else .37
        # Phase-shift motion across the canopy. Subtract the starting pose
        # to keep the rest mesh an exact frame on the loop.
        wobble = (.51*sin(2*t)*a+.33*(cos(3*t)-1)*b)*strength
        fluttering = (sin(5*t)*flutter+.71*(cos(7*t)-1)*twist)*ripple
        v[:,0] += lever*broad+wobble+.53*fluttering
        v[:,1] += lever*(broad*.36+.19*(cos(2*t)-1))-.51*wobble+.36*fluttering
        v[:,2] += fluttering-.18*wobble-.07*lever*broad
        if action=='shed' and len(drift):
            _fall(v,drift,t)
    return v,faces,slots,list(materials)
