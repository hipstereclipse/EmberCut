"""Rug finishes, floor clearance and anchored transforms in local metres."""
from functools import lru_cache
from math import atan2, cos, degrees, dist, hypot, isfinite, radians, sin, tau
from random import Random

from rug_catalog import DESIGNS as PHOTOS

# Keep these in step with the material indices in room_surfaces_draft.hpp.
PATTERNS = ('Berber', 'Kilim', 'Trellis', 'Pinstripe', 'Double border', 'Solid')
FIBRES = ('Knotted wool', 'Flatweave', 'Silk', 'Bouclé')
TRIM = '#ebe1ce'
OPTIONS = {
    'rug_pattern': ('Pattern', (*PATTERNS, *PHOTOS)),
    'rug_fibre': ('Material', FIBRES),
    'rug_edge': ('Ends', ('Fringe', 'Bound')),
}
DESIGNS = {
    'Atlas wool': ('Berber', 'Knotted wool', 'Fringe', '#c6aa87', TRIM),
    'Cochineal': ('Kilim', 'Flatweave', 'Fringe', '#8d2e2a', '#f0cc90'),
    'Indigo lattice': ('Trellis', 'Silk', 'Bound', '#24415a', '#dec69b'),
    'Coastal linen': ('Pinstripe', 'Flatweave', 'Fringe', '#d9c9ad', '#417073'),
    'Cypress': ('Double border', 'Silk', 'Bound', '#225448', '#dfb575'),
    'Oatmeal': ('Solid', 'Bouclé', 'Bound', '#d6c5a5', TRIM),
}


def dress(obj, design):
    if design in PHOTOS:
        # Start in the textile's own colours. Preserve a custom tint when
        # switching photographs, as well as the existing pile and edging.
        if obj.get('rug_pattern') not in PHOTOS:
            obj['color'] = '#ffffff'
        obj['rug_pattern'] = design
        return
    obj.update(zip((*OPTIONS, 'color', 'rug_trim'), DESIGNS[design]))


SHAPES = ('rug_pile', 'rug_fringe')


@lru_cache(maxsize=4)
def woven_mesh(shape, size, draft=False):
    """A rolled binding and individual tied yarns, shared by both renderers."""
    w,d,h = size
    if shape == 'rug_fringe':
        return _fringe(w,d,h,draft)
    # Cross-section from the underside, over the binding and through the
    # recessed stitch line into the flat field. The pile top supports props.
    profile = ((.012,0),(.004,.001),(0,.005),(0,.010),(.002,.014),
               (.006,.016),(.010,.015),(.013,.012),(.016,.013),
               (.022,.017),(.028,.018),(.036,.018))
    vertices, faces = [], []
    corners = 3 if draft else 7
    n = 4*(corners+1)
    for inset,elevation in profile:
        r = max(.005, .024-inset)
        for corner,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for j in range(corners+1):
                a = (corner+j/corners)*tau/4
                vertices.append((sx*(w/2-inset-r)+r*cos(a),sy*(d/2-inset-r)+r*sin(a),
                                 h*(elevation/.018-.5)))
    end = len(vertices)-n
    for i in range(n):
        j = (i+1)%n
        for k in range(0,end,n):
            a,b = i+k,j+k
            faces.extend(((a,b,b+n),(a,b+n,a+n)))
        faces.extend(((j,i,end+n),(i+end,j+end,end+n+1)))
    vertices.extend(((0,0,-h/2),(0,0,h/2)))
    return vertices,faces


def _fringe(w, d, h, draft):
    """Draw strands bundled at the knot and splayed against the floor."""
    rng = Random(48)
    vertices,faces = [],[]
    strands,sides = (3,4) if draft else (4,6)
    for i in range(128):
        centre = (i-63.5)*(d-.037)/127 + rng.uniform(-.0012,.0012)
        twist = rng.uniform(-.007,.007)
        bend = rng.uniform(-.0025,.0025)
        length = rng.uniform(.78,.96)
        for j in range(strands):
            fan = (j+.5)/strands-.5
            tip = length+rng.uniform(-.08,.035)
            curl = rng.uniform(-.0035,.0035)
            lift = rng.uniform(.26,.42)
            radius = .006/strands
            # The hidden root passes under the binding. Narrow the tips and
            # settle them at different angles to break up the silhouette.
            path = [(0,.35,.78),(.28,.61,1.14),(.45,.43,.78),
                    (.62,lift,.71),(tip,.16,.35)]
            if not draft:
                path[2:2] = [(.33,.62,1.24),(.39,.47,.68)]
                path.insert(-1,((tip+.62)/2,.21,.58))
            start = len(vertices)
            for k,(t,z,s) in enumerate(path):
                y = centre + twist*t + bend*sin(tau*.5*t) + curl*sin(tau*(t-.25))
                y += fan*(.007+.010*t*t)
                for v in range(sides):
                    a = tau*v/sides + t*3.2
                    b = len(vertices)
                    vertices.append((w*(t-.5),y+radius*s*cos(a),h*(z-.5)+radius*s*sin(a)))
                    if k:
                        c = b+1 if v+1<sides else b+1-sides
                        faces.append((b-sides,c-sides,c,b))
            # Keep all faces quads for the vectorised HD preview as well
            # as the four-sided draft cords. Split each hex cap in two.
            for end in (tuple(range(len(vertices)-sides,len(vertices))),
                        tuple(range(start+sides-1,start-1,-1))):
                faces.append(end[:4])
                if sides==6:
                    faces.append(end[3:]+end[:1])
    return vertices,faces


MAX_POINTS = 48
_RECT = ((-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5))
_EPS = 1e-10


def outline(obj):
    """World-space corners in counterclockwise order, including legacy rugs."""
    from room_surfaces import world
    return [world(obj,x*obj['w'],y*obj['d']) for x,y in obj.get('rug_outline',_RECT)]


def _turn(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _intersect(a,b,c,d):
    """Include touches and overlapping collinear sections."""
    if any(max(a[i],b[i])+_EPS < min(c[i],d[i]) or
           max(c[i],d[i])+_EPS < min(a[i],b[i]) for i in (0,1)):
        return False
    for x,y,u,v in ((a,b,c,d),(c,d,a,b)):
        first,second = _turn(x,y,u),_turn(x,y,v)
        if min(first,second)>_EPS or max(first,second)<-_EPS:
            return False
    return True


def triangles(poly):
    """Clip ears, retaining collinear handles for a continuous side seam."""
    if not 3 <= len(poly) <= MAX_POINTS:
        raise ValueError(f'Choose 3 to {MAX_POINTS} rug corners.')
    return list(_triangulate(tuple(map(tuple,poly))))


@lru_cache(maxsize=128)
def _triangulate(poly):
    # Pose edits leave the local outline unchanged. Reuse its validity check
    # and triangulation on the next drag event and in the placement view.
    for i,b in enumerate(poly):
        a,c = poly[i-1],poly[(i+1)%len(poly)]
        if dist(a,b)<=_EPS:
            raise ValueError('Leave space between rug corners.')
        if abs(_turn(a,b,c))<=_EPS and sum((x-y)*(z-y) for x,y,z in zip(a,b,c))>0:
            raise ValueError('Rug edges cannot double back.')
        for j in range(i-1):
            if j==0 and i==len(poly)-1:
                continue
            if _intersect(a,b,poly[j-1],poly[j]):
                raise ValueError('Keep rug edges from crossing or touching.')
    indices = list(range(len(poly)))
    faces = []
    while len(indices)>3:
        for k,j in enumerate(indices):
            i,nxt = indices[k-1],indices[(k+1)%len(indices)]
            a,b,c = poly[i],poly[j],poly[nxt]
            if _turn(a,b,c)<=_EPS:
                continue
            # A point exactly on the proposed diagonal blocks this ear too.
            if any(_turn(a,b,poly[p])>=-_EPS and _turn(b,c,poly[p])>=-_EPS and
                   _turn(c,a,poly[p])>=-_EPS for p in indices if p not in (i,j,nxt)):
                continue
            faces.append((i,j,nxt))
            indices.pop(k)
            break
        else:
            raise ValueError('Keep the rug outline simple and counterclockwise.')
    if _turn(*(poly[i] for i in indices))<=_EPS:
        raise ValueError('Leave space between rug corners.')
    faces.append(tuple(indices))
    return tuple(faces)


def _binding(points,h):
    """Parallel insets for a rolled selvage and the stitching at its inner edge."""
    # At each corner intersect the two parallel seam lines. Use one radius
    # around the entire cut, small enough to clear any notch or close handle.
    normals = []
    clearance = h*5
    for i,b in enumerate(points):
        a = points[i-1]
        length = dist(a,b)
        normals.append(((a[1]-b[1])/length,(b[0]-a[0])/length))
        for p in points:
            if p!=a and p!=b:
                clearance = min(clearance,_distance_squared(p,a,b)**.5)
    miters = []
    for (x,y),(u,v) in zip(normals,normals[1:]+normals[:1]):
        dot = 1+x*u+y*v
        if dot<.00001:
            return []
        miters.append(((x+u)/dot,(y+v)/dot))
    radius = min(.44*h,.12*clearance/max(hypot(*m) for m in miters))
    if radius<1.e-6:
        return []
    profile = ((0,.04),(.076,.216),(.293,.365),(.617,.466),(1,.50),
               (1.18,.50),(1.42,.415),(1.7,.47),(2,.50))
    rings = [[(x+t*radius*u,y+t*radius*v,z*h) for (x,y),(u,v) in zip(points,miters)]
             for t,z in profile]
    return rings


def mesh(poly, size, soft=False):
    """Watertight cloth with a flat top and optional rounded binding.

    Keep the side faces last. The draft shader uses the lower edge of the
    first triangle of each pair to follow the cut with the woven binding.
    """
    w,d,h = size
    n = len(poly)
    top = triangles(poly)
    bottom = top
    points = [(x*w,y*d) for x,y in poly]
    rings = _binding(points,h) if soft else []
    if rings:
        try:
            top = triangles([(x/w,y/d) for x,y,z in rings[-1]])
        except ValueError:
            # Retain even very thin hand-cut details if there is no room to roll them.
            rings = []
    if not rings:
        rings = [[(x,y,h/2) for x,y in points]]
    vertices = [(x,y,-h/2) for x,y in points]
    vertices.extend(p for ring in rings for p in ring)
    offset = n*len(rings)
    faces = [(a+offset,b+offset,c+offset) for a,b,c in top]
    faces.extend((c,b,a) for a,b,c in bottom)
    for start in reversed(range(0,offset,n)):
        for k in range(n):
            i,j = start+k,start+(k+1)%n
            faces.extend(((i,j,j+n),(i,j+n,i+n)))
    return vertices, faces


def _points(poly, saved):
    types = (list,) if saved else (list,tuple)
    if not isinstance(poly,types) or not 3 <= len(poly) <= MAX_POINTS:
        raise ValueError(f'Choose 3 to {MAX_POINTS} rug corners.')
    for p in poly:
        if (not isinstance(p,types) or len(p)!=2 or
                any(type(v) not in (int,float) or (saved and abs(v)>.5) or
                    (isinstance(v,float) and not isfinite(v)) for v in p)):
            raise ValueError('Invalid rug corner.')


def validate_outline(poly):
    """A saved rug fills its local bounding box, independent of world pose."""
    from room_data import area
    _points(poly,True)
    if any(abs(min(axis)+.5)>_EPS or abs(max(axis)-.5)>_EPS for axis in zip(*poly)):
        raise ValueError('Fit the rug outline to its width and depth.')
    if area(poly)<=_EPS:
        raise ValueError('Keep a counterclockwise rug outline with a positive area.')
    # Reject shapes that would collapse to an empty face in either renderer.
    triangles(poly)


def set_outline(obj,points):
    """Fit world-space edits without moving the remaining corners or turning the rug."""
    from room_data import area
    from room_surfaces import local,world
    _points(points,False)
    coords = [local(obj,x,y) for x,y in points]
    xs,ys = zip(*coords)
    left,bottom = min(xs),min(ys)
    w,d = max(xs)-left,max(ys)-bottom
    if any(not .001-_EPS <= span <= 40+_EPS for span in (w,d)):
        raise ValueError('Keep the rug width and depth between 1 mm and 40 m.')
    poly = [[(x-left)/w-.5,(y-bottom)/d-.5] for x,y in coords]
    if area(poly)<0:
        poly.reverse()
    validate_outline(poly)
    x,y = world(obj,left+w/2,bottom+d/2)
    obj.update(x=x,y=y,w=min(40.,max(.001,w)),d=min(40.,max(.001,d)),rug_outline=poly)


def transform(obj, handle, origin, point, snap=False):
    """From the press pose, keep the opposite corner or edge fixed in 3D."""
    from room_surfaces import local, world
    u, v = local(obj, *origin)
    x, y = local(obj, *point)
    if handle == 'rotate':
        turn = degrees(atan2(y,x)-atan2(v,u))
        angle = obj['angle']+turn
        if snap:
            angle = 5*round(angle/5)
        obj['angle'] = round((angle+180)%360-180, 2)
        return
    sx, sy = handle

    def resize(size, sign, delta):
        if not sign:
            return size
        return min(40., max(.15, round(size+sign*delta, 1 if snap else 3)))

    w = resize(obj['w'], sx, x-u)
    d = resize(obj['d'], sy, y-v)
    cx, cy = world(obj, sx*(w-obj['w'])/2, sy*(d-obj['d'])/2)
    obj.update(w=w, d=d, x=cx, y=cy)


def _separated(a, b, gap):
    """Projection test on the two axes of each rotated footprint."""
    from room_surfaces import local
    angle = radians(b['angle']-a['angle'])
    c,s = abs(cos(angle)),abs(sin(angle))
    for first,second in ((a,b),(b,a)):
        u,v = local(first,second['x'],second['y'])
        if (abs(u)*2 >= first['w']+second['w']*c+second['d']*s+gap*2 or
                abs(v)*2 >= first['d']+second['w']*s+second['d']*c+gap*2):
            return True
    return False


def _distance_squared(p,a,b):
    dx,dy = b[0]-a[0],b[1]-a[1]
    x,y = p[0]-a[0],p[1]-a[1]
    length = dx*dx+dy*dy
    t = min(1.,max(0.,(x*dx+y*dy)/length)) if length else 0.
    return (x-t*dx)**2+(y-t*dy)**2


def _clear_edges(first,second,gap):
    """Minimum segment distance, including the sides of a concave cutout."""
    gap2 = (gap-_EPS)**2
    for i,b in enumerate(first):
        a = first[i-1]
        x0,x1 = min(a[0],b[0])-gap,max(a[0],b[0])+gap
        y0,y1 = min(a[1],b[1])-gap,max(a[1],b[1])+gap
        for j,d in enumerate(second):
            c = second[j-1]
            if (c[0]<x0 and d[0]<x0 or c[0]>x1 and d[0]>x1 or
                    c[1]<y0 and d[1]<y0 or c[1]>y1 and d[1]>y1):
                continue
            if (_intersect(a,b,c,d) or _distance_squared(a,c,d)<gap2 or
                    _distance_squared(b,c,d)<gap2 or _distance_squared(c,a,b)<gap2 or
                    _distance_squared(d,a,b)<gap2):
                return False
    return True


def _clear_of(obj, other, gap):
    from room_data import contains
    if _separated(obj,other,gap):
        return True
    if 'rug_outline' not in obj and 'rug_outline' not in other:
        return False
    rug,footprint = outline(obj),outline(other)
    return (not contains(rug,*footprint[0]) and not contains(footprint,*rug[0])
            and _clear_edges(rug,footprint,gap))


def hearth_warning(room, obj):
    """Show the normal placement margin without moving an existing rug."""
    import room_mantels
    if obj['z']<=.05:
        fire = room_mantels.footprint(obj)
        for rug in room['objects']:
            if (rug['kind']=='rug' and not rug['z'] and 'support' not in rug
                    and not _clear_of(rug,fire,.25)):
                return 'Less than 25 cm to a rug. Try a shallower hearth or move the rug.'
    return ''


def check_position(room, obj):
    """Constrain edited floor pieces, leaving saved and custom raised pieces intact."""
    from room_curves import boundary
    from room_data import contains
    from room_surfaces import local
    from room_throws import sofa
    if obj['z'] or 'support' in obj:
        return
    rug = outline(obj)
    for other in room['objects']:
        if other is obj or other['z']>.05:
            continue
        if other['kind'] in ('fireplace','stove'):
            if other['kind']=='fireplace':
                import room_mantels
                other = room_mantels.footprint(other)
            gap = .25
        elif sofa(other):
            gap = .12
        elif other['kind']=='rug':
            gap = .03
        else:
            continue
        if _clear_of(obj,other,gap):
            continue
        raise ValueError(f"Leave {round(gap*100)} cm between the rug and {other['name']}.")
    if 'rug_outline' in obj:
        walls = boundary(room)
        # The bounding-box centre can lie outside an L-shaped rug or room.
        if contains(walls,*rug[0]) and _clear_edges(rug,walls,.035):
            return
        raise ValueError('Keep the rug inside the room.')
    # The centre must be inside, and no wall may enter the footprint. This
    # also catches a concave corner that fits between two corners of the rug.
    poly = [local(obj, *p) for p in boundary(room)]
    if contains(poly, 0, 0):
        w,d = obj['w']/2+.035, obj['d']/2+.035
        for i,(x,y) in enumerate(poly):
            u,v = poly[i-1]
            if (min(x,u)>=w or max(x,u)<=-w or min(y,v)>=d or max(y,v)<=-d or
                    abs(x*v-y*u)>=abs(u-x)*d+abs(v-y)*w):
                continue
            break
        else:
            return
    raise ValueError('Keep the rug inside the room.')


def fit_new(room, obj):
    """Allow a new mat to fit a small landing without shifting the click point."""
    obj['z'] = 0.
    w,d = obj['w'],obj['d']
    for size in (1., .9, .8, .7, .6, .5, .4, .3):
        obj.update(w=w*size,d=d*size)
        try:
            check_position(room,obj)
            return
        except ValueError:
            if size==.3:
                raise


def constrain_drag(room, obj, start):
    """Stop at a clearance boundary even when one cursor event overshoots it."""
    try:
        check_position(room,obj)
    except ValueError as error:
        delta = {k:obj[k]-start[k] for k in ('x','y','w','d','angle') if obj[k]!=start[k]}
        if 'angle' in delta:
            delta['angle'] = (delta['angle']+180)%360-180
        reshaping = obj.get('rug_outline') != start.get('rug_outline')
        if reshaping:
            source,target = outline(start),outline(obj)
            if len(source)!=len(target):
                raise
        low, high = 0., 1.
        valid = None
        for _ in range(11):
            fraction = (low+high)/2
            try:
                if reshaping:
                    # Interpolate world corners so fixed controls stay anchored
                    # as the local bounding box moves and changes size.
                    set_outline(obj,[(x+(u-x)*fraction,y+(v-y)*fraction)
                                     for (x,y),(u,v) in zip(source,target)])
                else:
                    for k,v in delta.items():
                        obj[k] = start[k]+fraction*v
                    if 'angle' in delta:
                        obj['angle'] = (obj['angle']+180)%360-180
                check_position(room,obj)
            except ValueError:
                high = fraction
            else:
                low = fraction
                valid = obj.copy()
        if not valid:
            raise
        obj.update(valid)
        return str(error)


def reset(room, obj):
    """Find an unobstructed floor position, preferring a hearth-facing rug."""
    from room_curves import boundary
    from room_models import MODELS
    from room_surfaces import world
    w,d,h = MODELS['rug'][2:5]
    xs, ys = zip(*boundary(room))
    cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
    dx, dy = (max(xs)-min(xs))/10, (max(ys)-min(ys))/10
    fire = next((o for o in room['objects'] if o['kind'] in ('fireplace','stove')),None)
    if fire and fire['kind']=='fireplace':
        import room_mantels
        fire = room_mantels.footprint(fire)
    angle = fire['angle'] if fire else 0
    obj.update(h=h, z=0., angle=angle)
    for key in ('support','taper','lean'):
        obj.pop(key,None)
    for size in (1., .85, .7, .5, .3, .15):
        obj.update(w=w*size, d=d*size)
        x,y = world(fire,0,-(fire['d']+obj['d'])/2-.48) if fire else (cx,cy)
        candidates = [(x,y),(cx,cy)]
        candidates.extend(sorted(((cx+i*dx,cy+j*dy)
                                  for i in range(-4,5) for j in range(-4,5)),
                                 key=lambda p:(p[0]-x)**2+(p[1]-y)**2))
        for point in candidates:
            obj['x'],obj['y'] = point
            try:
                check_position(room,obj)
                return
            except ValueError:
                pass
    raise ValueError('Make space on the floor before resetting this rug.')


def settle(room, before):
    """Lower furniture that was resting on the old pile, including its contents."""
    from room_data import contains
    from room_surfaces import local
    def rugs(scene):
        return [o for o in scene['objects'] if o['kind']=='rug' and not o['z']]

    old, new = rugs(before), rugs(room)
    if old == new:
        return

    def under(obj, candidates):
        for rug in candidates:
            u,v = local(rug,obj['x'],obj['y'])
            if 2*abs(u)<rug['w'] and 2*abs(v)<rug['d']:
                if 'rug_outline' in rug and not contains(rug['rug_outline'],u/rug['w'],v/rug['d']):
                    continue
                return rug['h']
        return 0.

    shifts = {}
    for i,obj in enumerate(room['objects']):
        if 'support' in obj:
            dz = shifts.get(obj['support'][0],0.)
        elif obj['kind'] not in ('rug','window','door','glassdoor','opening') and obj['z']<=.05:
            prev = under(obj,old)
            now = under(obj,new)
            dz = now-prev if abs(obj['z']-prev)<.0001 else 0.
        else:
            continue
        if dz:
            shifts[i] = dz
            obj['z'] = max(0.,obj['z']+dz)
