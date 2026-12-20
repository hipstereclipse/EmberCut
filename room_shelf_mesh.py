"""Small, reusable bindings and turned pottery for walls of bookcases."""
from functools import lru_cache
from math import atan2, cos, sin, tau

# All editions share the case, inset paper block and spine curvature. The
# tooling is a thin foil applique, so it has no hidden faces behind the stamp.
SERIES = ('spine_i', 'spine_ii', 'spine_iii')
_FOIL = ('spine_gilt', 'spine_star', 'spine_lozenge', 'spine_label')
_PROFILES = {
    # (radius, height) from the foot up to the lip and back down the inside.
    'shelf_bowl': ((.39,0),(.44,0),(.46,.08),(.46,.15),(.60,.23),(.76,.36),
                   (.89,.57),(.97,.81),(1,.97),(.99,1),(.95,1),(.91,.80),
                   (.83,.61),(.71,.44),(.54,.30),(.37,.24),(.19,.22)),
    'shelf_vase': ((.39,0),(.52,0),(.54,.045),(.66,.10),(.86,.23),(.98,.38),
                   (1,.49),(.96,.58),(.81,.69),(.57,.765),(.37,.82),(.31,.88),
                   (.31,.945),(.36,.98),(.35,1),(.29,1),(.25,.975),(.25,.855),
                   (.41,.781),(.77,.67),(.925,.533),(.91,.37),(.71,.20),(.46,.08)),
    'shelf_flask': ((.62,0),(.78,0),(.86,.016),(.94,.06),(1,.17),(.985,.26),
                    (.90,.34),(.77,.40),(.48,.47),(.32,.50),(.265,.57),(.25,.72),
                    (.26,.9),(.36,.93),(.36,.98),(.31,1),(.21,1)),
}
_BINDINGS = ('hardcover', 'shelf_pages', *_FOIL)
SHAPES = ('shelf_lancet', 'herb_leaf', *SERIES, *_BINDINGS, *('folio_'+shape for shape in _BINDINGS), *_PROFILES)


def _spine(w, d, u):
    # Reserve a millimetre inside the bounding box for raised foil and labels.
    return -d/2 + .001 + .185*w*u*u


def _cover(w, d, h, draft):
    """Sweep both boards around the back, including the hinge and turn-ins."""
    t = min(.003, w*.085)
    n = 3 if draft else 12
    # Pairs of outer and inner points in a horizontal slice of the case.
    side = [(w/2,d/2,w/2-t,d/2)]
    if not draft:
        joint = _spine(w,d,1)
        for offset,groove in ((.010,0),(.006,.48),(.003,0)):
            side.append((w/2-t*groove,joint+offset,w/2-t,joint+offset))
    path = [(-x,y,-u,v) for x,y,u,v in side]
    for i in range(n+1):
        s = 2*i/n-1
        y = _spine(w,d,s)
        path.append((s*w/2,y,s*(w/2-t),y+t*(1-abs(s))))
    path.extend(reversed(side))
    vertices, faces, smooth = [], [], []
    for x,y,u,v in path:
        k = len(vertices)
        vertices.extend(((x,y,-h/2),(x,y,h/2),(u,v,h/2),(u,v,-h/2)))
        if k:
            for i in range(4):
                j = (i+1)%4
                faces.append((k-4+i,k+i,k+j,k-4+j))
                smooth.append(i%2==0 and len(side) < k//4 <= len(side)+n)
    faces.extend(((0,1,2,3),(k+3,k+2,k+1,k)))
    return vertices, faces, smooth+[False,False]


def _pages(w, d, h, draft):
    """Inset paper block with a concave fore edge opposite the rounded spine."""
    t = min(.003,w*.085)
    n = 3 if draft else 12
    half = h/2-min(.003,h*.02)
    vertices, faces = [], []
    for i in range(n+1):
        u = 2*i/n-1
        x = u*(w/2-t)
        front = _spine(w,d,u)+t*(1-abs(u))
        back = d/2-.004-.095*w*(1-u*u)
        k = len(vertices)
        vertices.extend(((x,front,-half),(x,front,half),(x,back,half),(x,back,-half)))
        if k:
            for j in range(4):
                a = (j+1)%4
                faces.append((k-4+j,k+j,k+a,k-4+a))
    faces.extend(((0,1,2,3),(k+3,k+2,k+1,k)))
    return vertices, faces, [False]*len(faces)


def _tooling(shape, w, d, h, draft):
    """Bend gilt rules, a spine ticket and the binder's device over the case."""
    vertices, faces = [], []
    n = 3 if draft else 12

    def stamp(left, right, low, high, peak=0):
        start = len(vertices)
        cuts = [i*2/n-1 for i in range(1,n) if left<i*2/n-1<right]
        if peak:
            cuts = sorted(set(cuts+[(left+right)/2]))
        for u in (left,*cuts,right):
            # Interpolate on the actual facets so the foil follows the boards
            # even on the cheaper three-segment spines in the placement view.
            f = (u+1)*n/2
            i = int(f)
            y = (1-(f-i))*_spine(w,d,2*i/n-1) + (f-i)*_spine(w,d,2*(i+1)/n-1)
            y -= .00034 if shape=='spine_label' else .00078
            rise = peak*(1-abs(2*(u-left)/(right-left)-1))
            k = len(vertices)
            vertices.extend(((u*w/2,y,(low-rise-.5)*h),(u*w/2,y,(high+rise-.5)*h)))
            if k>start:
                faces.append((k-2,k,k+1,k-1))

    if shape == 'spine_label':
        stamp(-.76,.76,.663,.828)
    else:
        gilt = shape == 'spine_gilt' or shape in SERIES
        star = shape == 'spine_star'
        bands = (.094,.632,.854,.944) if gilt else (.146,.81) if star else (.096,.922)
        if draft:
            bands = bands[:1] + bands[-1:]
        for z in bands:
            stamp(-.915,.915,z-.007,z+.007)
            if not draft and not star:
                stamp(-.915,.915,z-.019,z-.014)
        if shape in SERIES and not draft:
            # A short run of matching Roman-numbered volumes.
            count = 1+SERIES.index(shape)
            stamp(-.46,.46,.789,.794)
            for i in range(count):
                x = (i-(count-1)/2)*.24
                stamp(x-.035,x+.035,.701,.767)
                for z in (.695,.767):
                    stamp(x-.094,x+.094,z,z+.006)
        elif gilt:
            stamp(-.52,.52,.758,.77)
            stamp(-.34,.34,.72,.729)
        elif star:
            stamp(-.48,.48,.627,.638,.05)
        else:
            stamp(-.39,.39,.695,.70,.078)
        if not draft:
            # Four tapered petals and a diamond-shaped centre.
            z = .388 if gilt else .307
            stamp(-.155,.155,z-.002,z+.002,.015)
            for s in (-1,1):
                stamp(-.12,.12,z+.054*s-.005,z+.054*s+.005,.024)
                x = .37*s
                stamp(x-.19,x+.19,z-.003,z+.003,.013)
            if gilt:
                for z in (.152,.559):
                    stamp(-.85,.85,z-.003,z+.003)
    return vertices, faces


def _vessel(profile, size, draft):
    w,d,h = size
    count = 20 if draft else 64
    if draft:
        # Retain both the flat foot and the return at the open lip.
        profile = [p for i,p in enumerate(profile) if i%2==0 or p[1] in (0,1) or p[0]>.93]
    vertices, faces = [], []
    for r,z in profile:
        k = len(vertices)
        for i in range(count):
            a = tau*i/count
            vertices.append((w*.5*r*cos(a),d*.5*r*sin(a),h*(z-.5)))
            if k:
                j = (i+1)%count
                faces.append((k-count+i,k-count+j,k+j,k+i))
    for k in (0,len(vertices)-count):
        center = len(vertices)
        vertices.append((0.,0.,vertices[k][2]))
        for i in range(0,count,2):
            quad = (center,k+i,k+i+1,k+(i+2)%count)
            faces.append(quad if k else quad[::-1])
    return vertices, faces


def _lancet(w, d, h, draft):
    """A pointed arch made from one continuous sweep of a stepped moulding."""
    profile = ((-1,.5),(-1,-.14),(-.71,-.44),(-.39,-.48),
               (.39,-.48),(.71,-.44),(1,-.14),(1,.5)) if draft else (
        (-1,.5),(-1,-.18),(-.92,-.27),(-.75,-.27),(-.67,-.42),(-.56,-.47),
        (-.4,-.44),(-.27,-.32),(-.16,-.45),(0,-.5),(.16,-.45),(.27,-.32),
        (.4,-.44),(.56,-.47),(.67,-.42),(.75,-.27),(.92,-.27),(1,-.18),(1,.5),(0,.5))
    n = len(profile)
    radius = .019
    run = w/2-radius
    rise = h-radius
    steps = 9 if draft else 36
    vertices,faces = [], []
    for j in range(-steps,steps+1):
        t = 1-abs(j)/steps
        sign = -1 if j<0 else 1
        x,z = sign*run*(1-t*t),rise*t-h/2
        # Miter both halves at the apex and turn the section along the curve.
        angle = atan2(sign*rise,2*run*t) if j else 0.
        k = len(vertices)
        for r,y in profile:
            vertices.append((x+r*radius*sin(angle),y*d,z+r*radius*cos(angle)))
        if k:
            for i in range(n):
                a = (i+1)%n
                faces.append((k-n+i,k+i,k+a,k-n+a))
    for k in (0,len(vertices)-n):
        center = len(vertices)
        vertices.append((run if k else -run,0.,-h/2))
        for j in range(0,n,2):
            face = (center,k+j,k+j+1,k+(j+2)%n)
            faces.append((center,*face[:0:-1]) if k else face)
    return vertices,faces,[False]*len(faces)


def _herb(w, d, h, draft):
    """A shallow V across a narrow leaf, arched down from a slender stem."""
    steps = 5 if draft else 15
    vertices,faces = [], []
    for i in range(steps+1):
        t = i/steps
        s = .017+.483*sin(t*tau/2)**.82
        for j in (-1,0,1):
            vertices.append(((t-.5)*w,j*s*d,(.5-(1-t)**2-.14*t**6-.09*(s-.017)*abs(j))*h))
        if i:
            k = 3*i
            faces.extend(((k-3,k,k+1,k-2),(k-2,k+1,k+2,k-1)))
    return vertices,faces


@lru_cache(maxsize=256)
def mesh(shape, size, draft=False):
    if shape == 'shelf_lancet':
        return _lancet(*size,draft)
    if shape == 'herb_leaf':
        return _herb(*size,draft)
    if shape.startswith('folio_'):
        # Keep the part's declared footprint and height in shelf coordinates.
        vertices,faces,*flags = mesh(shape[6:],size[::-1],draft)
        return ([(z,y,-x) for x,y,z in vertices],faces,*flags)
    if shape == 'hardcover':
        return _cover(*size,draft)
    if shape == 'shelf_pages':
        return _pages(*size,draft)
    if shape in _FOIL or shape in SERIES:
        return _tooling(shape,*size,draft)
    return _vessel(_PROFILES[shape],size,draft)
