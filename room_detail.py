"""Secondary forms for fittings, hearths, and foliage. Coordinates in metres."""
from functools import lru_cache
from math import cos, sin, tau
from random import Random

from room_furnishings import revolve

# Cross sections from the underside to the top. The planter turns back in
# under its rolled lip so the clay remains visible above the potting soil.
_PROFILES = {
    'planter': ((.695,.009),(.74,0),(.759,.006),(.765,.045),(.753,.063),
                (.766,.073),(.945,.823),(.963,.834),(.979,.855),(.982,.885),
                (.994,.895),(1,.925),(.997,.977),(.984,.997),(.934,1),
                (.91,.98),(.906,.93),(.888,.876),(.693,.113),(.642,.091)),
    'saucer': ((.775,0),(.933,.019),(.954,.098),(1,.83),(.997,.95),(.98,1),
               (.942,.97),(.931,.73),(.902,.32),(.88,.28)),
    'curtain_ring': tuple((.898+.102*cos(i*tau/10),.5+.5*sin(i*tau/10)) for i in range(10)),
    'newel': ((.76,0),(.76,.085),(.96,.09),(1,.10),(.98,.124),(.71,.134),
              (.48,.175),(.43,.216),(.48,.266),(.72,.344),(.87,.377),
              (.88,.404),(.78,.43),(.46,.452),(.48,.464),(.72,.47),
              (.72,.491),(.51,.506),(.42,.568),(.36,.64),(.32,.808),
              (.37,.852),(.6,.88),(.62,.899),(.51,.911),(.54,.918),
              (.72,.927),(.74,.945),(.6,.956),(.6,1)),
    'pouf_top': ((.82,0),(.91,.015),(.965,.085),(.99,.247),(1,.38),
                 (.994,.62),(.966,.784),(.932,.879),(.82,.95),(.631,.988),(.12,1)),
}
SHAPES = (*_PROFILES, 'curtain', 'split_log', 'fire_tongue', 'bough', 'petal', 'blade',
          'saddle', 'crest')


@lru_cache(maxsize=80)
def mesh(shape, size, draft=False):
    if shape == 'curtain':
        from room_models import drape
        return drape(size, draft)
    if shape in ('fire_tongue','split_log'):
        return _firewood(shape, *size, draft)
    if shape == 'bough':
        return _bough(*size, draft)
    if shape in ('petal','blade'):
        return _petal(*size, draft, shape=='blade')
    if shape in ('saddle','crest'):
        return _chair(*size, draft, shape=='crest')
    profile = _PROFILES[shape]
    if draft and shape == 'newel':
        # Read the same turned silhouette on a whole gallery of spindles.
        profile = tuple(profile[i] for i in (0,3,7,11,16,20,23,29))
    steps = 10 if shape=='newel' else 14 if shape=='curtain_ring' else 40
    return revolve(shape, size, profile, steps if draft else steps*3, draft,
                   opening=shape=='curtain_ring')


def _chair(w, d, h, draft, back):
    """A scooped wooden seat and a steam-bent crest, with eased edges."""
    # Trace concentric rounded rectangles from the underside to the seat.
    rings = ((.78,0),(.91,.02),(.982,.13),(1,.32),(1,.72),(.987,.88),
             (.951,.97),(.91,1),(.78,1),(.65,1),(.47,1),(.31,1),(.15,1))
    n = 32 if draft else 96
    vertices,faces = [],[]
    def point(x,y,t):
        if back:
            return (w*x/2, d*(y*.5-.72*x*x), h*(t-.5-.35*x*x))
        scoop = max(0.,1-1.27*x*x-1.21*(y-.13)**2)
        return (w*.5*x*(1-.064*(y+1)),d*.5*y,h*(t-.5-.29*t*scoop*scoop))

    for radius,t in rings:
        start = len(vertices)
        for j in range(n):
            a = tau*j/n
            c,s = cos(a),sin(a)
            r = radius/(c**4+s**4)**.25
            vertices.append(point(r*c,r*s,t))
            if start:
                i,k = start+j,start+(j+1)%n
                faces.append((i-n,k-n,k,i))
    for start,sign in ((0,-1),(len(vertices)-n,1)):
        centre = len(vertices)
        vertices.append(point(0,0,int(sign>0)))
        for j in range(0,n,2):
            faces.append((centre,start+j,start+(j+sign)%n,start+(j+sign*2)%n))
    return vertices,faces


def _firewood(shape, w, d, h, draft):
    """Axial sections of twisted flames or irregular split, checked logs."""
    flame = shape == 'fire_tongue'
    cols = (6 if draft else 16) if flame else (16 if draft else 56)
    rows = (10 if draft else 32) if flame else (6 if draft else 28)
    phase = h*107+w*151
    verts, faces = [], []
    for j in range(rows+1):
        t = j/rows
        for i in range(cols):
            a = i*tau/cols
            if flame:
                # Change curvature and twist with height, taper to a fine tip.
                b = a + 2.1*t + phase
                r = .008+(.42+.52*sin(t*10+phase)**2)*(1-t)**.72
                x = w*(.26*sin(t*8+phase)*t + .28*sin(3*t+phase) + r*cos(b)*.5)
                y = d*(.19*cos(5*t+phase) + r*sin(b)*.5)
                z = h*(t-.5)
            else:
                r = .49+.038*sin(3*a+phase)+.027*cos(7*a-t*2)
                r -= .031*max(0,cos(13*a+sin(t*3)))**4
                # Truncate the radial section, keeping the split face flat.
                if r*sin(a) > .31:
                    r = .31/sin(a)
                x = w*(r*cos(a)+.08*sin(t*4)*sin(phase))
                y = d*(r*sin(a)+.04*sin(phase+4*t))
                z = h*(t-.5)+.032*w*cos(a*7+3*t)
            verts.append((x,y,z))
            if j:
                k = j*cols+i
                next_i = j*cols+(i+1)%cols
                faces.append((k-cols,next_i-cols,next_i,k))
    smooth = [flame]*len(faces)
    for start,sign in ((0,-1),(rows*cols,1)):
        center = len(verts)
        verts.append(tuple(sum(p[j] for p in verts[start:start+cols])/cols for j in range(3)))
        for i in range(0,cols,2):
            faces.append((center,start+i,start+(i+sign)%cols,start+(i+sign*2)%cols))
            smooth.append(False)
    return verts, faces, smooth


def _bough(w, d, h, draft):
    """An arched fir branch. Local Z runs outward, X down and Y sideways.

    The needles are attached to curved axes, pitched towards the tip and
    combed into two ranks, with a shorter brush on top. In the planner each
    wider blade represents a cluster. Cycles resolves the individual leaves.
    """
    from math import hypot
    rng = Random(round(h*10000))
    growth = Random(round(h*10000)+1).uniform
    uniform = rng.uniform
    verts, faces = [], []

    def twig(root, tip, arch, radius, main=False):
        x, y, z = root
        dx, dy, dz = (end-start for start,end in zip(root,tip))
        length = hypot(dx,dy,dz)
        # Side vector perpendicular to the twig in the YZ plane.
        u, v = dz/hypot(dy,dz), -dy/hypot(dy,dz)

        def axis(t):
            return x+dx*t+arch*t*(1-t), y+dy*t, z+dz*t

        steps = 4 if draft else 6
        for j in range(steps+1):
            t = j/steps
            a,b,c = axis(t)
            r = radius*(1-.83*t)
            k = len(verts)
            if draft:
                # A darker central band under the groups of needles.
                r = (.012 if not main else .018)*(1-.91*t)
                verts.extend(((a,b-r*u,c-r*v),(a-.38*r,b+r*u,c+r*v)))
                if j:
                    faces.append((k-2,k-1,k+1,k))
            else:
                verts.extend(((a+r,b,c),(a,b+r*u,c+r*v),(a-r,b,c),(a,b-r*u,c-r*v)))
                if j:
                    for i in range(4):
                        l = k+(i+1)%4
                        faces.append((k+i-4,l-4,l,k+i))
        count = (max(6,round(length*39)) if draft else max(22,round(length*337)))
        for j in range(count):
            t = (j+uniform(.05,.95))/count
            a,b,c = axis(t)
            # Vary the cant and combine a lateral fan with upright shoots.
            side = -1 if j%2 else 1
            angle = uniform(-.19,.8) if j%5 else uniform(.87,1.64)
            lateral = cos(angle)*side
            up = sin(angle)
            reach = min(.037,h*.17)*uniform(.66,1.15)*(.96-.25*t)
            width = uniform(.00108,.00185)
            if draft:
                width,reach = .013,reach*1.56
            lean = .58+.53*t*t
            rx,ry,rz = -up+lean*dx/length,lateral*u+lean*dy/length,lateral*v+lean*dz/length
            k = len(verts)
            # A backward tangent keeps taper and camber coherent around the
            # whole brush. Each strip has a shallow upsweep towards its point.
            for s, scale in (((0,1), (1,.11)) if draft else ((0,.79),(.57,1),(1,.21))):
                vx = a+reach*s*(rx-.10*s)
                vy = b+reach*s*ry
                vz = c+reach*s*rz
                r = width*scale/length
                verts.extend(((vx-r*dx,vy-r*dy,vz-r*dz),(vx+r*dx,vy+r*dy,vz+r*dz)))
                if s:
                    faces.append((k,k+1,k+3,k+2))
                    k += 2
        return axis

    spine = twig((0,0,-h*.5),(0,0,h*.5),.57*w,.014*h,True)
    pairs = min(9,3+round(9*h))
    for i in range(pairs):
        for side in (-1,1):
            t = .10+.78*(i+growth(-.28,.28))/pairs
            x,y,z = spine(t)
            rise = w*growth(-.31,.35)
            width = d*side*growth(.39,.57)*(1-.66*t)
            reach = min((1-t)*h*.89,h*growth(.24,.44)*(1-.36*t))
            fork = twig((x,y,z),(x+rise,y+width,z+reach),.28*w,.005*h)
            if i%2 == 0 or not draft:
                # Radial shoots grow into the gaps above and below the fan.
                for s in ((-1,1) if not draft and h>.32 else (-1,)):
                    p,q,r = fork(uniform(.28,.57))
                    twig((p,q,r),(p+s*w*uniform(.11,.36),q+width*.3,
                                    r+.64*reach),.11*w,.0026*h)
    return verts,faces,[not draft]*len(faces)


def _petal(w,d,h,draft,leaf):
    """A cupped petal with a flared upper lip, or a lance-shaped leaf."""
    rows,cols = (5,4) if draft else (16,10)
    verts,faces = [],[]
    for i in range(rows+1):
        t = i/rows
        radius = .025+sin(t*tau/2)**(.74 if leaf else .42)*(.78 if leaf else .57+.65*t)
        for j in range(cols+1):
            u = 2*j/cols-1
            x = .5*w*radius*u
            y = d*((.32 if leaf else .63)*t*t - .45*u*u*radius + .05*radius*sin(5*t+2*u))
            z = h*(t-.5-.025*u*u*t*t*radius)
            k = len(verts)
            verts.append((x,y,z))
            if i and j:
                faces.append((k-cols-2,k-cols-1,k,k-1))
    return verts, faces
