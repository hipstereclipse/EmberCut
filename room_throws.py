"""Fitted sofa blankets. The same fabric grid drives the draft and Cycles meshes."""
from functools import lru_cache
from math import cos, dist, sin, tau

import numpy as np

import room_sofas

ARM_DRAPES = ('Left arm', 'Right arm')
CASCADES = ('Left cascade', 'Right cascade')
BACK_DRAPES = ('Over back', *CASCADES, 'Back runner')

OPTIONS = {
    'throw': ('Throw', ('None', 'Plain knit', 'Tartan', 'Stripes', 'Windowpane', 'Chevron')),
    'drape': ('Drape', ('Over back', *ARM_DRAPES, 'Across seat',
                        *CASCADES, 'Back runner', 'Folded on seat', 'Loose on seat')),
    'pillows': ('Pillows', ('Original', 'Coordinated', 'Linen', 'None')),
}
COLORS = {'throw_color': '#92383c', 'throw_trim': '#e9d6a5'}
IMPORTED = {'throw':OPTIONS['throw'], 'drape':OPTIONS['drape'],
            'sofa_front':('Seat faces',('Front','Back','Left','Right'))}
SOFAS = ('sofa','loft','loveseat',*room_sofas.MODELS)


def sofa(obj):
    return obj['kind'] in SOFAS or (obj['kind']=='glb' and obj.get('is_sofa',False))

# Profiles in local metres, measured from the rear towards the sitter
# (or outwards across an arm). Heights are above the floor. The GLB fitter
# uses the same three reference curves to recover fabric coordinates.
_ARM = ((.77,.475),(.94,.473),(.985,.504),(.994,.603),(1.015,.659),
        (1.068,.675),(1.148,.674),(1.183,.653),(1.192,.6),(1.195,.34),(1.201,.16))
_SEAT = ((.105,.479),(.261,.478),(.404,.472),(.458,.461),(.488,.427),
         (.493,.36),(.495,.227),(.498,.12))
_BACK = ((-.492,.616),(-.489,.771),(-.438,.805),(-.345,.855),(-.301,.879),
         (-.252,.893),(-.175,.89),(-.13,.854),(-.087,.653),(-.06,.523),
         (-.017,.486),(.042,.479)) + _SEAT
_RUNNER = _BACK[:9]

_BACKS = {
    'sofa': _BACK[:-len(_SEAT)], 'loveseat': _BACK[:-len(_SEAT)], 'glb': _BACK[:-len(_SEAT)],
    'loft': ((-.501,.59),(-.497,.771),(-.45,.814),(-.288,.832),(-.16,.831),
             (-.106,.797),(-.08,.57),(-.048,.502),(.016,.481)),
    'sectional': ((-.852,.536),(-.848,.726),(-.814,.761),(-.748,.8),(-.66,.832),
                  (-.575,.822),(-.531,.793),(-.476,.643),(-.434,.502),(-.39,.455)),
    'marea': ((-.578,.564),(-.575,.746),(-.522,.824),(-.417,.844),(-.333,.834),
              (-.276,.782),(-.251,.673),(-.238,.498),(-.199,.445)),
    'chesterfield': ((-.49,.535),(-.484,.728),(-.428,.822),(-.39,.843),
                     (-.327,.842),(-.237,.814),(-.197,.778),(-.16,.56),(-.125,.481)),
    'midcentury': ((-.443,.548),(-.439,.731),(-.39,.775),(-.291,.795),
                   (-.213,.791),(-.167,.755),(-.116,.591),(-.069,.465)),
    'cloud': ((-.568,.546),(-.559,.761),(-.506,.841),(-.464,.966),(-.39,1.01),
              (-.307,1.017),(-.231,.995),(-.168,.923),(-.118,.744),(-.079,.534),(-.029,.476)),
    'recliner': ((-.725,.754),(-.724,.893),(-.64,1.003),(-.574,1.055),
                 (-.484,1.071),(-.397,1.051),(-.357,.983),(-.343,.86),
                 (-.293,.703),(-.239,.611),(-.211,.515),(-.176,.49)),
    'canape': ((-.417,.612),(-.415,.921),(-.384,.978),(-.343,.982),(-.269,.978),
               (-.227,.934),(-.228,.636),(-.212,.521),(-.154,.48)),
}
# Front coordinate, cushion height and lateral centre for a straight drop.
_SEATS = {
    'sofa': (.48,.476,-.078), 'loveseat': (.47,.475,-.054),
    'loft': (.49,.475,-.078), 'glb': (.48,.48,-.078),
    'sectional': (.15,.441,0.), 'marea': (.58,.427,-.07),
    'chesterfield': (.49,.461,-.033), 'midcentury': (.43,.442,-.021),
    'cloud': (.556,.463,.205), 'canape': (.415,.467,-.055),
    'recliner': (.752,.482,-.421),
}
# Inner and outer edges of the arm, height, fore/aft offset and clear span.
_ARMS = {
    'sofa': (1.01,1.18,.671,-.18,.437), 'loft': (1.052,1.235,.782,-.18,.437),
    'loveseat': (.713,.805,.653,-.18,.437), 'glb': (1.01,1.18,.671,-.128,.508),
    'sectional': (1.275,1.496,.665,.133,.425),
    'marea': (.919,1.243,.719,-.146,.306),
    'chesterfield': (.963,1.23,.838,-.143,.48),
    'midcentury': (1.005,1.12,.598,-.166,.338),
    'cloud': (1.013,1.341,.761,-.231,.42),
    'recliner': (.826,1.085,.64,-.001,.356),
    'canape': (.794,.941,.728,-.012,.274),
}


def _arm(kind, z):
    inner,outer,top,centre,width = _ARMS[kind]
    if kind=='glb':
        return _ARM,width,centre
    if kind=='sofa':
        return ((.645,.476),)+_ARM,width,centre
    radius = {'chesterfield':.107,'loveseat':.026,'loft':.047,'sectional':.053,
              'recliner':.056,'midcentury':.032}.get(kind,.061)
    path = ((inner-.356,z+.002),(inner-.226,z+.002),(inner-.12,z+.002),(inner-.055,z+.012),
            (inner-.02,z+.055),(inner-.012,top-.93*radius),
            (inner+.21*radius,top-.24*radius),(inner+radius,top+.004),
            (outer-radius,top+.004),(outer-.21*radius,top-.21*radius),
            (outer+.011,top-.89*radius),(outer+.014,top-.145),
            (outer+.018,.327),(outer+.024,.16))
    return path,width,centre


def _folded(kind, z):
    # One continuous cloth, doubled back twice. Leave both round returns
    # visible, with the upper selvedge just beyond the bottom turn.
    depth, centre, _ = room_sofas.DECK.get(kind,(.56,-.17,z))
    depth = min(.327,depth*.56)
    rear = -centre-depth/2+.032
    front = rear+depth
    path = ((rear,z+.007),(front-.053,z+.006),(front-.019,z+.008),
            (front-.009,z+.019),(front-.018,z+.03),(front-.058,z+.032),
            (rear+.012,z+.031),(rear-.003,z+.046),(rear+.009,z+.059),
            (rear+.086,z+.064),(front-.024,z+.06),(front+.005,z+.055))
    return path,(.64 if kind in ('glb','recliner') else .715),(-.42 if kind=='recliner' else -.14)


def _cut(kind, drape):
    """Choose a support curve, width and centre. A chaise and an open
    footrest have different front edges on the left and right seats."""
    front,z,centre = _SEATS[kind]
    if drape in ARM_DRAPES:
        return _arm(kind,z)
    if drape=='Folded on seat':
        return _folded(kind,z)
    half = _ARMS[kind][0]
    back = drape in BACK_DRAPES
    crown = _BACKS[kind]
    if drape=='Back runner':
        width = min(1.52,1.45*half)
        if kind=='glb':
            return _RUNNER,width,0.
        top = max(h for _,h in crown)
        # End on the front of the back cushion, well above the deck.
        stop = top-.205
        for i in range(1,len(crown)):
            y0,h0 = crown[i-1]
            y1,h1 = crown[i]
            if h0 >= stop > h1:
                end = (y0+(y1-y0)*(h0-stop)/(h0-h1),stop)
                return crown[:i]+(end,),width,0.
        raise ValueError(f'Missing front slope for {kind}')
    width = min(.67,.77*half) if back else min(1.18,1.34*half)
    if drape in CASCADES:
        sign = -1 if drape=='Left cascade' else 1
        width = min(.625,.69*half)
        centre = sign*half*.49
    elif drape=='Loose on seat':
        width *= .92
        centre = -.22*half
    if kind=='sectional':
        if drape=='Right cascade':
            front,centre,width = .85,.83,.566
        elif not back:
            centre = -.365
    if kind=='recliner':
        width = .58
        if drape=='Right cascade':
            front = .251
        else:
            foot = ((-.052,.486),(.135,.483),(.22,.471),(.371,.452),(.478,.419),
                    (.593,.4),(.711,.374),(.759,.338),(.766,.262),(.776,.135))
            return (crown+foot if back else foot),width,-.421
    if kind=='glb':
        return (_BACK if back else _SEAT),width,centre
    start = crown[-1][0]+.068 if back else front-.369
    path = ((start,z+.002),(front-.184,z+.001),(front-.064,z-.003),
            (front-.009,z-.02),(front+.014,z-.064),(front+.015,z-.144),
            (front+.018,.129))
    if back:
        path = crown+path
    return path,width,centre


def _bend(kind, arm, x, out, z):
    """Follow the changing cross-sections of shaped arms and curved backs."""
    if arm:
        if kind in ('midcentury','canape','loveseat'):
            slope = {'midcentury':.123,'canape':.176,'loveseat':.052}[kind]
            h = _SEATS[kind][1]
            z += slope*x*np.clip((z-h-.024)/.1,0,1)
        elif kind=='marea':
            # The end of a continuous rolled back drops towards the front.
            t = (x+.142)/(.557+np.clip(out-1.084,-.154,.154))
            out *= np.sqrt(1-t*t)
            crown = .848-.241*(np.arccos(t)/1.96)**2.7
            z += (crown-.719)*np.clip((z-.44)/.18,0,1)
    elif kind=='cloud':
        # The two loose pads sink at the centre seam and at the arms.
        edge = np.clip((abs(x)-.539)/.54,-1,1)
        z -= (.014*edge**2+.012*((out-.152)/.404)**2)*np.exp(-((z-.46)/.057)**2)
        z -= .014*_ease((z-.88)/.12)*_ease((abs(x)-.22)/.39)
    elif kind=='canape':
        crest = np.vectorize(room_sofas._crest)(x)
        z += (crest-.134)*np.clip((z-.58)/.315,0,1)
    elif kind=='marea':
        # Trace the elliptical back shell and retreating front edge.
        radius = np.clip(1.084-out-.415,.93,1.238)
        arc = np.arcsin(x/radius)
        out += np.where(out<0, (radius-.527)*(1-np.cos(arc)), -.104*x*x)*np.clip(abs(out)/.214,0,1)
        z -= .241*(abs(arc)/1.96)**2.7*np.clip((z-.44)/.2,0,1)
    return out,z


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


def _ease(t):
    t = np.clip(t,0,1)
    return t*t*(3-2*t)


def _lay(kind, drape, u, s, length, width, centre):
    """Map threads onto the support curve. Skew the weave along the curve,
    so the short side of a diagonal hem still rolls over the cushion."""
    t = s/length
    arm = drape in ARM_DRAPES
    sign = -1 if drape in ('Left arm','Left cascade') else 1
    if drape=='Folded on seat':
        return centre+width*u+.012*np.cos(6*t), s
    # A little extra cloth is gathered into the inside of a bend. Keep
    # the hanging end plumb once it has passed the edge of its support.
    shift = .014*np.sin(6*t+.43) + .011*np.cos(11*t+4*u)
    slack = .05*np.sin(5*t)**2
    skew = .071*u+.012*np.sin(11*u+1.1)
    if drape=='Back runner':
        skew = .058*u-.022*np.cos(7*u)
        slack *= .42
    elif drape in BACK_DRAPES:
        gather = np.exp(-((t-.54)/.155)**2)
        slack += .177*gather
        if drape in CASCADES:
            travel = .42*_ARMS[kind][0]
            if kind=='recliner' or (kind=='sectional' and sign>0):
                # Keep the entire hanging edge on one module.
                travel = .174
                shift += sign*travel*(.77-_ease((t-.19)/.5))
            else:
                shift += sign*travel*(.15-_ease((t-.23)/.61))
            skew = sign*.19*u+.021*np.cos(9*u)-.073
        else:
            shift += .093*np.sin(4.7*t+.92)
            skew = .099*u+.019*np.cos(9*u+.8)-.017
    elif drape=='Loose on seat':
        # Pull one corner forward, leaving the far end resting on the seat.
        shift += .074*np.cos(3.1*t+.15)
        slack += .12*np.sin(4.3*t+.72)**2
        skew = .015-.345*np.sqrt((u+.168)**2+.004)+.009*np.sin(13*u)
        if kind=='recliner':
            skew *= .67
    elif arm:
        shift += .032*np.sin(5*t+1.4)
        skew = sign*.127*u+.015*np.cos(9*u)-.025
    shift += .018*np.sin(14*t+4*u+.5)*np.exp(-((t-.54)/.185)**2)
    x = centre+shift+width*u*(1-slack)
    start = .007*np.sin(14*u)+.016*np.cos(6*u)
    if drape in CASCADES:
        start += sign*.092*u
    if drape=='Loose on seat':
        # Ease the tucked-in corners of the short edge into the pad.
        x -= .032*(2*u)**5*np.exp(-s/.047)
        start += .095*(u+.26)**2+.025*np.sin(7*u)+.009*(2*u)**8
    return x, s+(1-t)*start+t*skew


def _cloth(kind, drape, detail):
    path,width,centre = _cut(kind,drape)
    points = np.asarray(_profile(path,detail))
    rows = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
    length = rows[-1]
    n = round(width*(144 if detail else 72))
    u = np.linspace(-.5,.5,n+1)
    s = rows[:,None]
    x,travel = _lay(kind,drape,u,s,length,width,centre)
    # A thick fold cannot turn through the tight radius of the crease
    # between pads. Span that joint with a wider chord for the normals.
    reach = .085 if drape in BACK_DRAPES else .045
    tangent = np.column_stack([np.interp(rows+reach,rows,col)-np.interp(rows-reach,rows,col)
                               for col in points.T])
    tangent /= np.linalg.norm(tangent,axis=1)[:,None]
    def sample(column):
        return np.interp(travel,rows,column)
    ny,nz = -sample(tangent[:,1]), sample(tangent[:,0])
    # Continue the tangent beyond the two hems, including a longer corner.
    extra = travel-np.clip(travel,0,length)
    out = sample(points[:,0])+nz*extra
    z = sample(points[:,1])-ny*extra
    arm = drape in ARM_DRAPES
    if drape=='Folded on seat':
        # Keep adjacent layers parallel and turn the edged top flap down.
        out = out + .05*u+.009*np.sin(7*u+3*s)
        z = z + .0035*np.sin(12*u+2*out)+.004*(2*u)**6
    else:
        # Broad folds supported at the crest split and deepen into flutes
        # below the cushion lip. Narrow, slanted creases pool in the seat.
        deck = _SEATS[kind][1]
        drop = _ARMS[kind][2] if arm else deck
        fall = _ease((drop-z)/.27)*_ease((travel/length-.46)/.21)
        rear = _ease((.24-travel)/.24) if drape in BACK_DRAPES else 0.
        loose = drape=='Loose on seat'
        contact = _ease((.14-abs(z-deck))/.14)
        phase = u*(1.1+width*2.44)+.14*np.sin(7*u-2*s)+.14*np.sin(5*s+1.8*u)
        ridge = (.5+.5*np.cos(tau*phase))**2
        ripple = (.5+.5*np.cos(tau*(1.67*phase+.31*s+.16*np.sin(9*u+4*s))))**3
        fold = .003+(.013+.031*fall+.011*rear)*ridge+(.005+.009*fall)*ripple
        # Excess length pools into crosswise folds against the back pad,
        # tapering towards the tensioned side of the throw. Offset their
        # crests so the wool does not form identical parallel ripples.
        if drape in (*CASCADES,'Over back','Loose on seat'):
            t = s/length
            across = -u if drape=='Right cascade' else u
            peak = (.19 if loose else .54)+.076*across+.033*np.sin(8*across)
            radius = .086 if loose else .044
            crease = np.exp(-((t-peak)/radius)**2)*np.exp(-((across+.16)/.31)**2)
            crease += .68*np.exp(-((t-peak-.11+.14*across)/radius)**2)*np.exp(-((across-.22)/.29)**2)
            fold += (.055 if loose else .036)*crease
        fold += contact*(.011 if loose else .006)*ripple
        fold += (.002+.004*np.sin(13*s+3*u)**2)*(2*u)**10
        if loose or arm:
            # The short edge rests on the cushion even where the body
            # of the throw is gathered up against the arm.
            fold *= .28+.72*_ease(s/.104)
        if kind=='glb':
            # The fitter adds its own clearance on imported upholstery.
            fold *= .53
        out += ny*fold
        z += nz*fold
    out,z = _bend(kind,arm,x,out,z)
    if arm:
        grid = np.stack((-out if drape=='Left arm' else out,x,z),axis=2)
    else:
        grid = np.stack((x,-out,z),axis=2)
    return grid,rows,width


def _fringe(hem, width, drape, detail):
    """Narrow the warp into loose knots and let individual strands splay."""
    count = round(width/.026)
    ends = np.linspace(0,len(hem)-1,count+1)
    t = np.array([0.,.23,.46,1.] if detail else [0.,.26,1.])[:,None]
    fringe = []
    for i,(left,right) in enumerate(zip(ends,ends[1:])):
        a,b = hem[round(left)],hem[round(right)]
        center = (a+b)*.5
        length = .052+.007*sin(1.6*i)+.005*cos(i*7)
        for strand in range(2 if detail else 1):
            spread = (.005 if strand else -.005) if detail else 0.
            direction = (.009*sin(i*19)+spread,.007*cos(i*8)+spread,-length)
            if drape=='Back runner':
                # Lead the tassels forward to clear the sloped back pad.
                direction = (direction[0],-.023+.004*cos(8*i),-length)
            if drape=='Folded on seat':
                direction = (direction[0],-.042,-.042+.004*cos(i*7))
            line = center+t*direction
            if drape=='Folded on seat':
                line[:,2] += .026*t[:,0]*(1-t[:,0])
            taper = .21 if detail else .29
            half = taper*(b-a)*(.55+.39*np.cos(5*t))
            fringe.append(np.stack((line-half,line+half),axis=1))
    return np.array(fringe)


@lru_cache(maxsize=16)
def _fabric(drape, detail, kind):
    """Share geometry and fabric coordinates across all five patterns."""
    grid,rows,width = _cloth(kind,drape,detail)
    fringe = _fringe(grid[-1],width,drape,detail)
    def quads(index):
        return np.stack((index[...,:-1,:-1],index[...,:-1,1:],
                         index[...,1:,1:],index[...,1:,:-1]),axis=-1).reshape(-1,4)
    count = grid.size//3
    vertices = np.vstack((grid.reshape(-1,3),fringe.reshape(-1,3)))
    faces = np.vstack((quads(np.arange(count).reshape(grid.shape[:-1])),
                       quads(np.arange(fringe.size//3).reshape(fringe.shape[:-1]))+count))
    if drape!='Left arm':
        faces = faces[:,::-1]
    return vertices.tolist(),faces.tolist(),rows,width,grid.shape[1]-1


@lru_cache(maxsize=36)
def mesh(pattern, drape, detail=False, kind='glb'):
    """Build the standard cloth for GLB fitting or drape it on a specific seat."""
    vertices,faces,rows,width,n = _fabric(drape,detail,kind)
    slots = []
    for j,s in enumerate(rows[1:]):
        hem = rows[-1]-s
        if j==0 or hem < .015 or .037 <= hem < .051:
            slots.extend([1]*n)
        else:
            slots.append(1)
            slots.extend(_yarn(pattern,i*width/n,float(s)) for i in range(2,n))
            slots.append(1)
    slots.extend([1]*(len(faces)-len(slots)))
    return vertices,faces,slots
