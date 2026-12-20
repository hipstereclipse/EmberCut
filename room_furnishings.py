"""Turned vessels and bed linens, in local metres in both room renderers."""
from math import cos, hypot, sin, tau


# Cross sections run up the exterior and back down the inside. Radii are
# fractions of the widest ring, heights are fractions above the base.
_PROFILES = {
    'stoneware': (
        (.43,.015),(.46,.015),(.47,.002),(.50,0),(.53,.004),(.53,.038),
        (.54,.05),(.66,.096),(.77,.154),(.88,.231),(.966,.316),(1,.416),
        (.991,.496),(.949,.581),(.86,.648),(.726,.709),(.58,.755),
        (.46,.793),(.391,.829),(.364,.87),(.357,.924),(.365,.96),
        (.39,.977),(.395,.991),(.385,.998),(.352,1),(.332,.997),
        (.32,.984),(.304,.929),(.306,.859),(.337,.81),(.408,.774),
        (.66,.68),(.827,.594),(.927,.484),(.929,.358),(.801,.219),
        (.637,.131),(.446,.058),(.368,.047)),
    'lampbody': (
        (.49,0),(.55,.01),(.59,.045),(.621,.098),(.66,.2),(.73,.302),
        (.865,.421),(.962,.543),(1,.642),(.977,.712),(.905,.76),
        (.782,.796),(.592,.826),(.412,.854),(.348,.892),(.34,.94),
        (.346,.979),(.37,.984),(.37,.997),(.33,1),(.30,1)),
    'lampshade': ((1,0),(.998,.01),(.752,.99),(.75,1),(.742,1),(.992,0)),
    'binding': ((.952,0),(.994,0),(1,.13),(1,.87),(.994,1),(.957,1),(.952,.87)),
    'opal': (
        (.1,0),(.289,.011),(.48,.04),(.663,.094),(.812,.172),(.913,.268),
        (.977,.366),(1,.48),(.987,.579),(.946,.676),(.876,.755),
        (.757,.832),(.633,.882),(.487,.917),(.326,.942),(.255,.963),
        (.252,1),(.2,1)),
    'wax': (
        (.88,0),(.968,.002),(.996,.016),(1,.06),(1,.91),(.997,.982),(.969,1),
        (.912,.993),(.855,.955),(.82,.927),(.736,.903),(.54,.89),(.45,.889)),
    'flame_tip': (
        (.11,0),(.52,.053),(.85,.112),(1,.205),(.972,.308),(.8,.44),
        (.56,.549),(.333,.674),(.189,.787),(.081,.92),(.02,1)),
    'mirror_rim': (
        (.996,0),(1,.053),(1,.92),(.998,.98),(.994,1),(.99,.988),
        (.987,.924),(.985,.826),(.979,.754),(.966,.726),(.959,.74),
        (.955,.793),(.95,.854),(.942,.878),(.939,.847),(.938,.80),(.938,0)),
}
_CLOTH = ('duvet', 'coverlet', 'fold')
SHAPES = (*_PROFILES, *_CLOTH)


def mesh(shape, size, draft=False):
    if shape in _CLOTH:
        return _cloth(shape, size, draft)
    return _turn(shape, size, draft)


def _turn(shape, size, draft):
    profile = _PROFILES[shape]
    opening = shape in ('lampshade', 'mirror_rim', 'binding')
    n = 28 if draft else 96
    if shape in ('lampshade', 'binding', 'opal'):
        n = 64 if draft else 192
    elif shape == 'mirror_rim':
        n = 48 if draft else 128
    elif shape in ('stoneware', 'lampbody'):
        n = 48 if draft else 144
    return revolve(shape, size, profile, n, draft, opening)


def revolve(shape, size, profile, n, draft, opening=False):
    """Join aligned rings around the axis, leaving rims and shades open."""
    w, d, h = size
    if not draft and not opening:
        # Round the shoulders between the control rings for close shots.
        cuts = [(.75*r+.25*s, .75*z+.25*t)
                for a,b in zip(profile,profile[1:])
                for (r,z),(s,t) in ((a,b),(b,a))]
        profile = (profile[0], *cuts, profile[-1])
    vertices, faces = [], []
    for radius, z in profile:
        for i in range(n):
            a = i*tau/n
            r, lift, offset = radius, 0., 0.
            if shape == 'lampbody':
                r *= 1 - .035*sin(z*tau/2)**.6 * (1+cos(24*a))
            elif shape == 'stoneware':
                # A combed fan of shallow cuts, fading out below the shoulder.
                cut = max(0., min(1., (z-.06)*5, (.674-z)*5))
                r *= 1 - .016*cut*(1+cos(16*a+z*4))
                r *= 1 + .003*sin(3*a+z*6) + .002*cos(5*a-z)
            elif shape == 'urn_bowl':
                cut = max(0., min(1., (z-.05)*7, (.41-z)*8))
                r *= 1 - .037*cut*(1+cos(20*a))
            elif shape == 'lampshade':
                r *= .988 + .012*cos(32*a)
            elif shape == 'opal':
                r *= 1 - .017*sin(z*tau/2)*(1+cos(32*a))
            elif shape == 'wax':
                lift = -.022*(1+.55*sin(4*a)+.27*sin(7*a)+.18*cos(3*a))*max(0,z-.9)*10
            elif shape == 'flame_tip':
                offset = w*(.14*sin(5*z) - .24*z*z)
            vertices.append((offset+.5*w*r*cos(a), .5*d*r*sin(a), h*(z-.5+lift)))
    for start in range(0, len(vertices) if opening else len(vertices)-n, n):
        end = (start+n) % len(vertices)
        for i in range(n):
            j = (i+1)%n
            faces.append((start+i, start+j, end+j, end+i))
    if not opening:
        # Pair adjacent sectors into quads without a pinhole at the axis.
        for start in (0,len(vertices)-n):
            centre = len(vertices)
            vertices.append((sum(v[0] for v in vertices[start:start+n])/n, 0., vertices[start][2]))
            for i in range(0,n,2):
                quad = (centre, start+i, start+i+1, start+(i+2)%n)
                faces.append(quad if start else quad[::-1])
    return vertices, faces


def _cloth(shape, size, draft):
    """Two sewn faces with a rounded fall over the mattress and gathered hems."""
    w, d, h = size
    duvet = shape == 'duvet'
    thickness = .066 if duvet else .043 if shape == 'fold' else .024
    # Bend the cloth around a rounded rectangle. At a corner the normal
    # fans out radially so the two falling edges can't collapse together.
    radius = w/2 - .80
    bend = radius*tau/4
    allowance = bend + h-radius
    foot = radius-d/2
    nx = 32 if draft else 120
    ny = (24 if draft else 108) if duvet else (8 if draft else 36)
    vertices, faces = [], []
    for underside in (False, True):
        for j in range(ny+1):
            v = j/ny
            flat_y = d*(v-.5) - ((allowance-radius)*(1-v) if duvet else 0.)
            dy = max(0.,foot-flat_y) if duvet else 0.
            for i in range(nx+1):
                u = 2*i/nx-1
                flat_x = u*(.80+allowance)
                dx = flat_x - max(-.80,min(.80,flat_x))
                dist = hypot(dx, dy)
                angle = min(tau/4, dist/radius)
                s, c = sin(angle), cos(angle)
                drop = radius*(1-c) + max(0.,min(allowance,dist)-bend)
                # A little extra length at the foot corners.
                drop += .17*max(0.,dist-allowance)
                ax, ay = (dx/dist, dy/dist) if dist else (0., 0.)
                x = flat_x-dx+ax*radius*s
                y = flat_y+dy-ay*radius*s
                folds = sin(19*y+4*x) + .43*cos(41*y-3*x) + .32*sin(36*x+9*y)
                wave = .008*sin(9*x+3*y)+.006*cos(14*y-2*x) + .005*folds
                if duvet:
                    # Shallow channels pressed into the loft at the seams.
                    wave -= .012*max(0,cos(21*x+sin(5*y)*.47))**8
                else:
                    wave += .005*sin(27*x+2*y)
                z = h/2-drop + wave*(1-.77*s) + .012*folds*max(0.,(dist-bend)/(h-radius))
                # Narrow both layers towards the stitched perimeter.
                seam = max(abs(u), abs(2*v-1))**24
                inset = thickness*((1-.36*seam) if underside else .36*seam)
                ripple = (.007*folds-inset)*s
                vertices.append((x+ax*ripple, y-ay*ripple+.008*sin(6*x+7*y), z-c*inset))
                if i and j:
                    k = len(vertices)-1
                    q = (k-nx-2,k-nx-1,k,k-1)
                    faces.append(q[::-1] if underside else q)
    count = (nx+1)*(ny+1)
    rim = (list(range(nx)) + [j*(nx+1)+nx for j in range(ny)]
           + [count-1-i for i in range(nx)] + [(ny-j)*(nx+1) for j in range(ny)])
    for i, b in enumerate(rim):
        a = rim[i-1]
        faces.append((b,a,a+count,b+count))
    return vertices, faces
