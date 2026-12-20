"""Circular walls for a counterclockwise floor plan, in metres.

The saved outline contains only control corners. A positive signed sagitta
moves the middle of an edge to the right of its chord, out of the room.
"""
import math


MAX_SEGMENTS = 512
_EPS = 1.e-8


def _chord(room, index):
    poly = room['outline']
    return poly[index], poly[(index+1) % len(poly)]


def limit(room, index):
    """Largest displacement of the arc midpoint, a semicircle."""
    return math.dist(*_chord(room, index)) / 2


def bulge(room, index, x, y):
    """Signed perpendicular displacement. The caller can clamp it to ±limit."""
    (ax, ay), (bx, by) = _chord(room, index)
    dx, dy = bx-ax, by-ay
    return ((x-ax)*dy - (y-ay)*dx) / math.hypot(dx, dy)


class _Wall:
    def __init__(self, room, index):
        self.a, self.b = _chord(room, index)
        ax, ay = self.a
        bx, by = self.b
        length = math.hypot(bx-ax, by-ay)
        if length == 0:
            raise ValueError('Move the two wall corners apart.')
        self.h = length/2
        self.x, self.y = (ax+bx)/2, (ay+by)/2
        self.tx, self.ty = (bx-ax)/length, (by-ay)/length
        self.s = room.get('curves', {}).get(str(index), 0)
        self.k = self.s / self.h

    def at(self, u):
        # Rational circle parameter, -1 at the start, +1 at the end. Working
        # about the chord avoids a very distant centre for nearly flat arcs.
        if u == -1:
            return list(self.a)
        if u == 1:
            return list(self.b)
        denom = 1 + (self.k*u)**2
        along = self.h*(1+self.k**2)*u/denom
        out = self.s*(1-u*u)/denom
        return [self.x + self.tx*along + self.ty*out,
                self.y + self.ty*along - self.tx*out]

    def point(self, t):
        # tan(angle/2) = k*u. Equal steps in angle give equal chord lengths.
        u = 2*t-1
        if self.k and 0 < t < 1:
            u = math.tan(u * math.atan(self.k)) / self.k
        return self.at(u)

    def count(self):
        if not self.s:
            return 1
        # An even count keeps the grab handle on the mesh. Aim for a maximum
        # 6° turn and ~2 mm chord error on a residential scale.
        sweep = 4*math.atan(abs(self.k))
        n = max(sweep/math.radians(6), math.sqrt(1.25*abs(self.s)/.002))
        return min(96, 2*math.ceil(n/2))

    def signed(self, p):
        # Circle in local chord coordinates, also valid for a straight line.
        dx, dy = p[0]-self.x, p[1]-self.y
        normal = self.ty*dx-self.tx*dy
        return (1-self.k**2)*normal + self.k/self.h*(dx*dx+dy*dy-self.h**2)

    def includes(self, p):
        """Is a point on this supporting line or circle on the finite wall?"""
        dx, dy = p[0]-self.x, p[1]-self.y
        if abs(self.tx*dx+self.ty*dy) > self.h+_EPS:
            return False
        normal = self.ty*dx-self.tx*dy
        return not self.s or normal*math.copysign(1, self.s) >= -_EPS


def length(room, index):
    wall = _Wall(room, index)
    if not wall.k:
        return 2 * wall.h
    return 2 * wall.h * (1 + wall.k**2) * math.atan(wall.k) / wall.k


def curve_point(room, index, t=.5):
    """XY at the fraction t of a wall's length, including both endpoints."""
    return _Wall(room, index).point(t)


def segments(room):
    """Tessellated (original wall index, start, end) triples in boundary order."""
    result = []
    for i in range(len(room['outline'])):
        wall = _Wall(room, i)
        count = wall.count()
        if len(result)+count > MAX_SEGMENTS:
            raise ValueError('Reduce the number or depth of curved walls.')
        a = list(wall.a)
        for j in range(1,count+1):
            b = wall.point(j/count)
            result.append((i,a,b))
            a = b
    return result


def boundary(room):
    """Floor vertices without a repeated closing vertex."""
    return [p for _,p,_ in segments(room)]


def _contacts(a, b):
    """Exact arc/arc and arc/line contacts, including tangencies between samples.

    Substituting a.at(u) into b.signed gives a quadratic divided by
    1+(k*u)². Three samples determine that quadratic without constructing
    or subtracting large radii for shallow curves.
    """
    left = b.signed(a.a)*(1+a.k**2)
    right = b.signed(a.b)*(1+a.k**2)
    c = b.signed(a.at(0))
    quad, linear = (right+left)/2-c, (right-left)/2
    if abs(quad) < _EPS:
        if abs(linear) < _EPS:
            if abs(c) < _EPS:
                # Coincident circles or lines overlap if one contains an
                # endpoint of the other beyond their shared control corner.
                yield from (p for p in (a.a,a.b) if b.includes(p))
                yield from (p for p in (b.a,b.b) if a.includes(p))
            return
        roots = [-c/linear]
    else:
        discriminant = linear*linear-4*quad*c
        if discriminant < -4*abs(quad)*_EPS:
            return
        if abs(discriminant) <= 4*abs(quad)*_EPS:
            roots = [-linear/(2*quad)]
        else:
            q = -.5*(linear+math.copysign(math.sqrt(discriminant),linear))
            roots = [q/quad,c/q]
    for u in roots:
        if -1-_EPS <= u <= 1+_EPS:
            p = a.at(max(-1,min(1,u)))
            if b.includes(p):
                yield p


def _check_mesh(poly):
    """Check area and the actual chords used by the floor triangulator."""
    def side(a,b,p):
        return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])

    edges = list(zip(poly,poly[1:]+poly[:1]))
    if sum(a[0]*b[1]-a[1]*b[0] for a,b in edges) < 2:
        raise ValueError('Keep at least 1 m² of floor inside the curved walls.')
    boxes = []
    for i,(a,b) in enumerate(edges):
        p = poly[i-1]
        if abs(side(p,a,b)) < 1e-10 and (p[0]-a[0])*(b[0]-a[0])+(p[1]-a[1])*(b[1]-a[1]) > 0:
            raise ValueError('Curved walls cannot double back.')
        boxes.append((min(a[0],b[0]), max(a[0],b[0]), min(a[1],b[1]), max(a[1],b[1]), i))
    active = []
    for left,right,low,high,i in sorted(boxes):
        active = [box for box in active if box[0] >= left]
        a,b = edges[i]
        for _,bottom,top,j in active:
            if high < bottom or low > top or abs(i-j) in (1,len(poly)-1):
                continue
            c,d = edges[j]
            if side(a,b,c)*side(a,b,d) <= 0 and side(c,d,a)*side(c,d,b) <= 0:
                raise ValueError('Keep curved walls from crossing or touching.')
        active.append((right,low,high,i))


def validate_curves(room):
    """Call after validating the control polygon. Never change the document."""
    curves = room.get('curves', {})
    n = len(room['outline'])
    if not isinstance(curves, dict) or len(curves)>n:
        raise ValueError('Invalid curved wall settings.')
    if not curves:
        return
    keys = {str(i) for i in range(n)}
    for key,s in curves.items():
        if key not in keys:
            raise ValueError('Unknown curved wall.')
        half = limit(room,int(key))
        if type(s) not in (int,float) or not -half <= s <= half:
            raise ValueError('A curved wall can bend up to a semicircle.')
    _check_mesh(boundary(room))
    walls = [_Wall(room,i) for i in range(n)]
    for i,a in enumerate(walls):
        for j,b in enumerate(walls[:i]):
            if not (a.s or b.s):
                continue
            shared = a.a if j == i-1 else a.b if j == 0 and i == n-1 else None
            for p in _contacts(a,b):
                if shared is None or math.dist(shared,p) > 1.e-6:
                    raise ValueError('Keep curved walls from crossing or touching.')
