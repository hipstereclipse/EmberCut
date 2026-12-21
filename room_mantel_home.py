"""Residential fireplace millwork and a hand-trowelled chimney breast."""
from math import ceil, cos, hypot, pi, sin, sqrt
from random import Random

from room_mantel_relief import panel, part, shade


_STONES = ('#a5a29d','#bab7b1','#b1afa9','#c6c3bd','#b0b1b0')
TILES = tuple(f'mantel_herringbone_{i}' for i in range(len(_STONES)))
SHAPES = (*TILES,'mantel_plaster','mantel_cove')
_IRON = '#2c2927'


def _crop(points,axis,edge,sign):
    """Clip a tile at the jamb or reveal, retaining its winding."""
    result = []
    for a,b in zip(points,points[1:]+points[:1]):
        u,v = sign*(a[axis]-edge),sign*(b[axis]-edge)
        if u>=0:
            result.append(a)
        if u*v<0:
            result.append(tuple(x+(y-x)*u/(u-v) for x,y in zip(a,b)))
    return result


def _herringbone(size, tint):
    # A 3:1 running zig-zag. Each group of six diagonals supports one
    # horizontal and one vertical bar before the entire field turns 45°.
    w,d,h = size
    v,f = [],[]
    rng = Random(721)
    unit = .052/sqrt(2)
    reach = ceil((w+h)/unit/4)+5
    for i in range(-reach,reach):
        for j in range(-reach,reach):
            turn = (i+j)%6
            if turn not in (0,3):
                continue
            a,b = (1,3) if turn else (3,1)
            outline = [((x+y)*unit+.012,(y-x)*unit+.016)
                       for x,y in ((i+.02,j+.02),(i+a-.02,j+.02),
                                   (i+a-.02,j+b-.02),(i+.02,j+b-.02))]
            # Tint and relief must consume the same sequence on every
            # material pass or a stone could be dropped or drawn twice.
            color = rng.randrange(len(_STONES))
            inset = rng.uniform(0,.0013)
            if color!=tint:
                continue
            for axis,extent in ((0,w),(1,h)):
                for direction in (-1,1):
                    outline = _crop(outline,axis,-direction*extent/2,direction)
            if len(outline)<3:
                continue
            n = len(outline)
            x0,z0 = (sum(row)/n for row in zip(*outline))
            # Collapse the front perimeter slightly to leave a honed edge.
            start = len(v)
            for scale,y in ((1,d/2),(1,-d/2+inset+.0014),(.96,-d/2+inset)):
                offset = len(v)
                v.extend((x0+(x-x0)*scale,y,z0+(z-z0)*scale) for x,z in outline)
                if offset!=start:
                    for k in range(n):
                        p,q = offset+k,offset+(k+1)%n
                        f.extend(((p-n,q-n,q),(p-n,q,p)))
            for k in range(1,n-1):
                f.extend(((start,start+k+1,start+k),(offset,offset+k,offset+k+1)))
    return v,f,[False]*len(f)


def _plaster(size,draft):
    """Sweep the soft inside and outside arrises around one uninterrupted U."""
    w,d,h = size
    n = 14 if draft else 40
    edges = []
    # The toes are wider than the head. Both curves leave the grate clear.
    for i in range(n+1):
        t = i/n
        edges.append(((-w/2+.081*(3*t*t-2*t**3),.805*h*t),(-.542,.726*h*t)))
    for i in range(1,n+1):
        a = pi/2*i/n
        edges.append(((-w/2+.081+.162*(1-cos(a)),h*(.805+.195*sin(a))),
                      (-.542+.132*(1-cos(a)),h*(.726+.102*sin(a)))))
    half = len(edges)
    outer,inner = edges[-1]
    for i in range(1,2*n):
        t = 1-i/n
        edges.append(((outer[0]*t,outer[1]),(inner[0]*t,inner[1])))
    for (x,z),(u,r) in reversed(edges[:half]):
        edges.append(((-x,z),(-u,r)))

    rows = []
    steps = 6 if draft else 14
    for (x,z),(u,r) in edges:
        span = hypot(x-u,z-r)
        # The floating shelf casts a deeper shadow over the tapered top.
        y = -d/2+.037*(z/h)**2
        profile = []
        for i in range(steps+1):
            a = pi/2*i/steps
            profile.append((.071*(1-cos(a))/span,.071*(1-sin(a))))
        for i in range(steps+1):
            a = pi/2*i/steps
            profile.append((1-.036*(1-sin(a))/span,.036*(1-cos(a))))
        rows.append([(x+(u-x)*t,y+lip,z+(r-z)*t-h/2) for t,lip in profile])
    return panel(rows,d/2,True)


def _cove(size,draft):
    """A continuous crown moulding terminating in two mitred returns."""
    w,d,h = size
    n = 8 if draft else 24
    rows = []
    for i in range(n+1):
        t = i/n
        setback = .059*cos(t*pi/2)
        x = .5*w-setback
        rows.append([(-x,-.5*d+setback,h*(t-.5)),(x,-.5*d+setback,h*(t-.5))])
    return panel(rows,d/2,True)


def mesh(shape,size,draft=False):
    if shape=='mantel_plaster':
        return _plaster(size,draft)
    if shape=='mantel_cove':
        return _cove(size,draft)
    return _herringbone(size,TILES.index(shape))


def _frame(m,x,z,w,h,rail,c):
    # Stiles run through, rails sit between them. The field is set back
    # just over half an inch, enough to catch light in the reveal.
    m.box(x,-.245,z,w-.012,.049,h-.012,shade(c,.95),'paint',.003)
    for s in (-1,1):
        m.box(x+s*(w-rail)/2,-.266,z,rail,.044,h,c,'paint',.002)
        m.box(x,-.266,z+s*(h-rail)/2,w-2*rail,.044,rail,c,'paint',.002)


def craftsman(m,c):
    """Inset panels and a matt marble herringbone slip within painted millwork."""
    mortar = '#8e8b84'
    for s in (-1,1):
        m.box(.63*s,.088,.498,.193,.57,.812,mortar,'concrete')
        m.box(.535*s,-.193,.493,.0285,.076,.806,_IRON,'metal',.003)
        x = s*.779
        m.box(x,.067,.655,.161,.615,1.088,c,'paint',.003)
        m.box(x,.036,.17,.196,.67,.16,c,'paint',.005)
        m.box(x,.034,.25,.203,.682,.021,c,'paint',.005)
        _frame(m,x,.656,.178,.796,.035,c)
        m.box(x,-.266,1.059,.191,.063,.02,c,'paint',.003)
        m.box(x,-.238,1.125,.177,.097,.116,c,'paint',.003)
        for tile,stone in zip(TILES,_STONES):
            part(m,tile,(.622*s,-.2,.493),(.157,.027,.806),stone,'marble')
    m.box(0,.093,1.015,1.424,.573,.239,mortar,'concrete')
    m.box(0,-.197,.889,1.077,.078,.017,_IRON,'metal',.003)
    for tile,stone in zip(TILES,_STONES):
        part(m,tile,(0,-.2,.972),(1.403,.027,.151),stone,'marble')
    m.box(0,.066,1.12,1.39,.616,.146,c,'paint',.003)
    _frame(m,0,1.114,1.38,.133,.03,c)
    m.box(0,.036,1.189,1.745,.671,.018,c,'paint',.003)
    part(m,'mantel_cove',(0,.034,1.221),(1.797,.675,.054),c,'paint')
    m.box(0,.032,1.251,1.799,.682,.014,c,'paint',.003)
    return c,'paint'


def plaster(m,c):
    """A continuous lime-plaster breast below a cantilevered oak slab."""
    part(m,'mantel_plaster',(0,.062,.64),(1.7,.628,1.1),c,'plaster')
    # Recess the support into the wall so daylight can travel under the beam.
    m.box(0,.348,1.224,1.16,.058,.068,c,'plaster',.023)
    for s in (-1,1):
        m.box(.5423*s,-.15,.541,.044,.057,.902,_IRON,'metal',.003)
    m.box(0,-.152,.955,1.11,.054,.148,_IRON,'metal',.004)
    return '#956744','wood'
