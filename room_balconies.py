"""Interior galleries, from the wall corbels up to the handrail.

The same plan cuts the floorboards and apron, routes the guard and bounds
furniture. The wall is at +Y, with one or two landings along the -Y edge.
"""
from math import ceil, copysign, cos, dist, pi, sin

import room_rails

DECK = .60
GAP = 1.30
TWIN_OFFSET = 2.90
TWIN_GAP = 1.40
MODELS = {
    'balcony_box': ('Box balcony', 'Interior balconies', 2.65, 1.25, 1.70, '#8d5937'),
    'balcony_bow': ('Bow balcony', 'Interior balconies', 3.85, 1.92, 1.70, '#74412b'),
    'balcony_bay': ('Bay balcony', 'Interior balconies', 4.6, 2.2, 1.70, '#9c6c45'),
    'balcony_loft': ('Mezzanine', 'Interior balconies', 6.4, 2.8, 1.70, '#643e2e'),
    'balcony_twin': ('Twin gallery', 'Interior balconies', 8.8, 1.85, 1.70, '#70452b'),
}
OPTIONS = {
    'access': ('Front rail', ('Stair opening', 'Wide opening', 'Continuous')),
    'railing': room_rails.RAIL,
}
SHAPES = ('gallery_corbel', *(kind+'_'+part for kind in MODELS
                             for part in ('apron', 'fillet', 'even', 'odd')))
_INSET = .092


def gap(kind, access):
    """Clear distance between the bases of the landing newels, before scaling."""
    standard = TWIN_GAP if kind=='balcony_twin' else GAP
    return {'Continuous': 0., 'Stair opening': standard, 'Wide opening': 1.90}[access]


def _edge(kind, inset=0., steps=40):
    """Right edge from the straight landing back to the wall in local metres."""
    w, d = MODELS[kind][2:4]
    a, b = w/2-inset, d/2-inset
    if kind == 'balcony_bow':
        # Two elliptical wings tangent to both the landing and side returns.
        for i in range(steps+1):
            t = pi*i/(2*steps)
            yield 1.06+(a-1.06)*sin(t), .55-(b+.55)*cos(t)
    elif kind == 'balcony_bay':
        yield 1.32-.45*inset, -b
        yield a, -.12+.45*inset
    else:
        yield a, -b
    yield a, b


def outline(kind, w, d):
    x, y = MODELS[kind][2:4]
    edge = [(u*w/x, v*d/y) for u,v in _edge(kind)]
    return edge + [(-u,v) for u,v in reversed(edge)]


def fit(kind, w, d, u, v, span, deep):
    """Fit a rotated item's bounding rectangle inside the rail, even on a bow."""
    sx, sy = w/MODELS[kind][2], d/MODELS[kind][3]
    edge = [(x*sx,y*sy) for x,y in _edge(kind, _INSET+.075)]
    back = edge[-1][1]
    # Each edge is a half-plane dy*(abs(u)+span/2-x) <= dx*(v-deep/2-y).
    # The largest possible item is centred against the wall.
    edge.insert(0,(0.,-back))
    planes = [(x,y,a-x,b-y) for (x,y),(a,b) in zip(edge,edge[1:])]
    scale = 1.
    for x,y,dx,dy in planes:
        scale = min(scale, (dy*x+dx*(back-y))/(dy*span/2+dx*deep))
    half, depth = span*scale/2, deep*scale/2
    # Project the outer front corner to the nearest usable point on the rail.
    # A drag around a curved side should slide along it, never jump to the rear.
    limit = back-2*depth
    a,b = abs(u)+half, min(v-depth,limit)
    if all(dy*(a-x)<=dx*(b-y) for x,y,dx,dy in planes):
        return u,b+depth,scale
    candidates = []
    for x,y,dx,dy in planes:
        if x+dx < half-1.e-9 or y > limit+1.e-9:
            continue
        lo = max(0.,(half-x)/dx) if dx else 0.
        hi = min(1.,(limit-y)/dy) if dy else 1.
        t = min(hi,max(lo,((a-x)*dx+(b-y)*dy)/(dx*dx+dy*dy)))
        candidates.append((x+t*dx,y+t*dy))
    x,y = min(candidates,key=lambda point:dist((a,b),point))
    return copysign(x-half,u),y+depth,scale


def _prism(vertices, faces, sections):
    """Join horizontal rings and close the caps in strips between mirrored edges."""
    start = len(vertices)
    for z, edge in sections:
        n, k = 2*len(edge), len(vertices)
        vertices.extend((x,y,z) for x,y in edge)
        vertices.extend((-x,y,z) for x,y in reversed(edge))
        if k > start:
            for i in range(n):
                a, b = k+i, k+(i+1)%n
                faces.append((a-n,b-n,b,a))
    for i in range(n//2-1):
        quad = (i,i+1,n-2-i,n-1-i)
        faces.append(tuple(start+j for j in reversed(quad)))
        faces.append(tuple(k+j for j in quad))


def _corbel(w, d, h, draft):
    """Saw a coved knee out of a beam and chamfer both cheeks."""
    vertices, faces = [], []
    profile = ((0,.79),(.016,.665),(.04,.602),(.08,.589),(.135,.638),(.20,.68),
               (.30,.675),(.42,.63),(.56,.55),(.67,.45),(.765,.337),(.83,.222),
               (.861,.121),(.875,.058),(.90,.012),(.93,0),(1,0))
    if not draft:
        for _ in range(2):
            profile = (profile[0], *(tuple((3*x+y)*.25 for x,y in zip(a,b))
                       for p,q in zip(profile,profile[1:]) for a,b in ((p,q),(q,p))), profile[-1])
    for t, cut in profile:
        y, k = d*(t-.5), len(vertices)
        for x,z in ((-.5,1),(-.5,cut+.046),(-.39,cut),(.39,cut),(.5,cut+.046),(.5,1)):
            vertices.append((x*w,y,h*(z-.5)))
        if k:
            for i in range(6):
                a,b = k+i, k+(i+1)%6
                faces.append((a-6,a,b,b-6))
    for quad in ((0,1,4,5),(1,2,3,4)):
        faces.extend((quad,tuple(k+j for j in reversed(quad))))
    return vertices,faces,[False]*len(faces)


def mesh(shape, size, draft=False):
    if shape == 'gallery_corbel':
        return _corbel(*size, draft)
    kind, part = shape.rsplit('_',1)
    _, d, h = size
    steps = 14 if draft else 56
    vertices, faces = [], []
    if part in ('apron','fillet'):
        # Quirk, bead and cove on the exposed edge, with a recessed fascia.
        profile = ((0,.017),(.04,.010),(.08,.009),(.105,.012),(.126,.024),
                   (.17,.024),(.19,.032),(.62,.032),(.645,.025),(.68,.025),
                   (.695,.029),(.72,.028),(.78,.019),(.82,.011),(.84,.005),
                   (.86,.003),(.9,.001),(.94,.001),(.98,.003),(1,.006))
        if part == 'fillet':
            profile = ((0,.004),(.23,.001),(.5,0),(.77,.001),(1,.004))
        sections = [(h*(z-.5),list(_edge(kind,inset,steps))) for z,inset in profile]
        _prism(vertices,faces,sections)
    else:
        # Clip each plank at the actual contour, including any corners midway
        # through the board. Alternating blanks get distinct grain in Cycles.
        edge = list(_edge(kind,0.,steps))
        def cut(y):
            for (x0,y0),(x1,y1) in zip(edge,edge[1:]):
                if y <= y1:
                    return x0+(x1-x0)*(y-y0)/(y1-y0), y
        count = round(d/.145)
        for i in range(int(part=='odd'),count,2):
            # Keep expansion joints between planks, flush edges at the landing and wall.
            lo = d*(i/count-.5)+.001 if i else edge[0][1]
            hi = d*((i+1)/count-.5)-.001 if i+1<count else edge[-1][1]
            board = [cut(lo), *((x,y) for x,y in edge if lo<y<hi), cut(hi)]
            _prism(vertices,faces,[(-h/2,board),(h/2,board)])
    return vertices,faces,[False]*len(faces)


def _guards(m,kind,color,style,opening):
    edge = list(_edge(kind,_INSET))
    front = edge[0][1]
    offset = TWIN_OFFSET if kind=='balcony_twin' and opening else 0.
    half = opening/2+.058 if opening else 0.  # Include half a newel base.
    path = [(offset+half,front),*edge]
    # The bow stays tangent through the returns. Give each sharp corner on a
    # box or bay its own newel, splitting longer runs into equal panels.
    runs = [path] if kind=='balcony_bow' else list(zip(path,path[1:]))
    if offset:
        runs.insert(0,[(0.,front),(offset-half,front)])
    for side in (-1,1):
        # Share the centre post and corner posts, restarting across a landing.
        previous = (0.,front) if side==1 else None
        for run in runs:
            first = run[0] != previous
            previous = run[-1]
            lengths = [dist(a,b) for a,b in zip(run,run[1:])]
            length = sum(lengths)
            panels = ceil(length/1.65)
            count = max(1,round(length/panels/.155))
            j,offset = 0,0.
            for panel in range(panels):
                points = []
                for i in range(count+1):
                    s = (panel+i/count)*length/panels
                    while j+1<len(lengths) and s>offset+lengths[j]:
                        offset += lengths[j]
                        j += 1
                    t = (s-offset)/lengths[j]
                    x,y = (a+(b-a)*t for a,b in zip(run[j],run[j+1]))
                    points.append((side*x,y,DECK))
                room_rails.rail(m,points,color,style,start=first)
                first = False


def build(m, kind, color, options):
    w,d = MODELS[kind][2:4]
    style = options.get('railing',room_rails.RAIL[1][0])
    metal = room_rails.STEEL if style=='Modern steel' else room_rails.BRASS
    for part,z,h in (('even',.582,.036),('odd',.582,.036),('fillet',.559,.010),
                     ('apron',.474,.160),('fillet',.404,.008)):
        tint, family = (metal,'metal') if part=='fillet' else (color,'wood')
        m.items.append((kind+'_'+part,(0,0,z),(w,d,h),tint,family,(0,0,0),0.,1.))

    # Shorten the outermost supporting joists to follow the curved overhang.
    edge = list(_edge(kind,.156))
    n = ceil(w/1.48)
    for i in range(n+1):
        x = (i/n-.5)*(w-.86)
        front = max([edge[0][1]]+[v+(b-v)*(abs(x)+.07-u)/(a-u)
                    for (u,v),(a,b) in zip(edge,edge[1:]) if a>u])
        back = d/2
        m.box(x,(front+back)/2,.338,.15,back-front,.112,color,bevel=.008)
        m.box(x,back-.053,.142,.145,.106,.284,color,bevel=.009)
        m.box(x,back-.067,.026,.19,.134,.052,color,bevel=.009)
        m.items.append(('gallery_corbel',(x,(front+back)/2,.170),
                        (.108,back-front-.14,.232),color,'wood',(0,0,0),0.,1.))
        if m.detail:
            m.box(x,back-.069,.058,.161,.138,.012,metal,'metal')
            m.drum(x,front,.338,.058,.058,.013,metal,'metal',rot=(90,0,0))
            m.oval(x,front-.007,.338,.039,.017,.039,metal,'metal')
    _guards(m,kind,color,style,gap(kind,options.get('access','Stair opening')))
