"""Fitted sofa blankets. The same fabric grid drives the draft and Cycles meshes."""
from functools import lru_cache
from math import cos, dist, sin, tau

OPTIONS = {
    'throw': ('Throw', ('None', 'Plain knit', 'Tartan', 'Stripes', 'Windowpane', 'Chevron')),
    'drape': ('Drape', ('Over back', 'Left arm', 'Right arm', 'Across seat')),
    'pillows': ('Pillows', ('Original', 'Coordinated', 'Linen', 'None')),
}
COLORS = {'throw_color': '#92383c', 'throw_trim': '#e9d6a5'}
IMPORTED = {'throw':OPTIONS['throw'], 'drape':OPTIONS['drape'],
            'sofa_front':('Seat faces',('Front','Back','Left','Right'))}
SOFAS = ('sofa','loft','loveseat')


def sofa(obj):
    return obj['kind'] in SOFAS or (obj['kind']=='glb' and obj.get('is_sofa',False))

# Paths follow the padded profile in local metres. The second coordinate is
# height. The first increases toward the front of the seat or outside an arm.
_ARM = ((.88,.479),(.964,.478),(.99,.503),(.993,.603),(1.015,.659),
        (1.068,.677),(1.148,.676),(1.183,.653),(1.197,.6),(1.2,.34),(1.217,.16))
_SEAT = ((.19,.486),(.38,.48),(.455,.468),(.491,.434),(.5,.36),(.51,.227),(.53,.12))
_BACK = ((-.502,.616),(-.493,.771),(-.438,.811),(-.345,.846),(-.301,.884),
         (-.256,.897),(-.169,.892),(-.128,.857),(-.088,.653),(-.063,.517),
         (-.03,.494),(.05,.486)) + _SEAT


def _profile(path, detail):
    """Sample a smooth bend, with roughly equal stitch lengths on each span."""
    points = []
    for i, (a, b) in enumerate(zip(path, path[1:])):
        before, after = path[max(i-1, 0)], path[min(i+2, len(path)-1)]
        steps = max(2, round(dist(a, b)*(135 if detail else 65)))
        # A cubic Bezier with short tangent handles at tight corners.
        def handle(p, u, v):
            k = .32*dist(a,b)/dist(u,v)
            return [x+k*(z-y) for x,y,z in zip(p,u,v)]
        left, right = handle(a,before,b), handle(b,after,a)
        for j in range(steps):
            t = j/steps
            points.append(tuple((1-t)**3*x+3*t*(1-t)**2*u+3*t*t*(1-t)*v+t**3*y
                                for x,u,v,y in zip(a,left,right,b)))
    return points + [path[-1]]


def _yarn(pattern, x, y):
    """Palette slots in fabric coordinates, independent of mesh resolution."""
    a, b = x % .16, y % .16
    if pattern == 'Tartan':
        if .09 <= a < .104 or .09 <= b < .104:
            return 1
        return (0, 2, 3)[int(a < .055)+int(b < .055)]
    if pattern == 'Windowpane':
        return int(a < .016 or b < .016)
    if pattern == 'Stripes':
        return 1 if b < .045 else 2 if .065 <= b < .081 else 0
    if pattern == 'Chevron':
        return int((y+abs(a-.08)*.8) % .13 < .046)
    return 0


def palette(options):
    base, trim = (options.get(k,v) for k,v in COLORS.items())
    rgb = bytes.fromhex(base[1:])
    def shade(scale):
        return '#' + bytes(round(v*scale) for v in rgb).hex()
    return base, trim, shade(.66), shade(.39)


@lru_cache(maxsize=36)
def mesh(pattern, drape, detail=False, kind='sofa'):
    """Generate quads, including a bound hem and individually splayed tassels."""
    arm = drape in ('Left arm', 'Right arm')
    side = -1 if drape == 'Left arm' else 1
    path = _ARM if arm else _BACK if drape == 'Over back' else _SEAT
    width = .508 if arm else .654 if path is _BACK else 1.24
    if kind == 'loft':
        if arm:
            path = tuple((x+.055,z+.11*max(0,min(1,(z-.48)/.18))) for x,z in path)
        elif path is _BACK:
            path = ((-.51,.59),(-.51,.771),(-.45,.819),(-.3,.84),(-.16,.837),
                    (-.104,.803),(-.08,.57),(-.035,.497),(.06,.486)) + _SEAT
    elif kind == 'loveseat':
        if arm:
            path = ((.611,.48),(.695,.486),(.7,.615),(.718,.652),(.75,.666),
                    (.802,.665),(.822,.638),(.827,.32),(.85,.147))
        else:
            width *= .84
    n = round(width*(144 if detail else 72))
    points = _profile(path, detail)
    length = sum(map(dist, points, points[1:]))
    vertices, faces, slots = [], [], []
    s = 0.
    def quad(a,b,c,d,slot):
        faces.append((a,b,c,d) if arm and side==-1 else (d,c,b,a))
        slots.append(slot)
    for j,(out,z) in enumerate(points):
        if j:
            s += dist(points[j-1], points[j])
        a,b = points[max(0,j-1)],points[min(len(points)-1,j+1)]
        nx,nz = (a[1]-b[1])/dist(a,b), (b[0]-a[0])/dist(a,b)
        fall = max(0., min(1., (.66 if arm else .46)-z)*3)
        for i in range(n+1):
            u = i/n-.5
            wave = sin(tau*(u*4.4+.12*sin(s*6))) + .49*cos(tau*(u*7.1+s*.24))
            fold = (.006+.012*fall)*(.95+.66*wave) + .006*(2*u)**8
            x = u*width + .012*sin(s*7+u) + .026*fall
            y = out + nx*fold
            height = z + nz*fold + fall*(.037*u+.009*sin(12*u)+.006*wave)
            vertices.append((side*y,x-.128,height) if arm else (x-.078,-y,height))
            if i and j:
                k = len(vertices)-1
                hem = length-s
                slot = _yarn(pattern, i*width/n, s)
                if i in (1,n) or j == 1 or hem < .016 or .039 <= hem < .057:
                    slot = 1
                quad(k-n-2,k-n-1,k,k-1,slot)
    start = len(vertices)-n-1
    step = 2 if detail else 3
    for i in range(0,n-step+1,step):
        # Two ribbons cross near the knot and separate at the ends.
        for strand in range(2 if detail else 1):
            for j,t in enumerate((0.,.28,1.)):
                for edge in (0,1):
                    x,y,z = vertices[start+i+edge*(step-1)]
                    dx = t*(.009*sin(i*19)+(.005 if strand else -.005))
                    dy = t*(.007*cos(i*8)+strand*.004)
                    vertices.append((x+dx,y+dy,z-t*(.055+.009*sin(i*3))))
                if j:
                    k = len(vertices)
                    quad(k-4,k-3,k-1,k-2,1)
    return vertices, faces, slots
