"""Fine joinery, instruments and stationery in local metres.

Curves are shared between the placement view and final shots. Small integrated
features (numerals, engraved lines, page edges) share one mesh per material.
"""
from functools import lru_cache
from math import cos, exp, hypot, sin, tau

from room_furnishings import revolve


# Normalized radius and height along each meridian. Closed loops have a
# rolled rim and a central opening. Solid profiles are capped on their axis.
_RINGS = {
    'bezel': ((.976,0),(1,.16),(1,.67),(.993,.86),(.981,1),
              (.964,.94),(.952,.72),(.935,.65),(.931,.52),(.931,0)),
    'gimbal': ((.915,0),(.991,0),(1,.12),(1,.89),(.991,1),
               (.915,1),(.906,.87),(.906,.14)),
    'fillet': ((.981,0),(.995,0),(1,.21),(1,.79),(.995,1),(.981,1)),
    'urn_handle': tuple((.898+.102*cos(i*tau/12), .5+.5*sin(i*tau/12)) for i in range(12)),
}
_SOLIDS = {
    'urn_bowl': (
        (.34,0),(.38,.024),(.42,.039),(.47,.048),(.606,.07),(.73,.109),
        (.824,.151),(.883,.202),(.913,.278),(.926,.352),(.924,.406),
        (.913,.448),(.888,.49),(.801,.555),(.692,.612),(.651,.647),
        (.64,.682),(.641,.73),(.665,.798),(.738,.865),(.823,.904),
        (.89,.924),(.951,.928),(.987,.943),(1,.969),(.98,.991),
        (.95,1),(.897,1),(.88,.986),(.856,.95),(.785,.93),
        (.705,.883),(.624,.809),(.575,.726),(.578,.63),(.627,.569),
        (.763,.51),(.846,.416),(.855,.291),(.8,.186),(.581,.111),(.37,.083)),
    'ink_bottle': (
        (.68,0),(.902,.015),(.945,.067),(.924,.11),(.909,.149),
        (.956,.193),(1,.355),(.993,.535),(.951,.649),(.822,.758),
        (.616,.832),(.581,.868),(.581,.93),(.643,.944),(.643,.993),
        (.62,1),(.427,1),(.421,.86),(.771,.539),(.742,.233),(.605,.124)),
    'sand_bulb': (
        (.51,0),(.67,.023),(.812,.064),(.916,.126),(.987,.203),
        (1,.286),(.965,.403),(.86,.515),(.668,.623),(.397,.745),
        (.214,.836),(.119,.89),(.07,.944),(.058,1)),
    'upper_sand': (
        (.052,0),(.072,.076),(.128,.164),(.231,.241),(.47,.365),
        (.692,.5),(.84,.628),(.941,.804),(1,.969),(.995,1),
        (.91,1),(.28,.974),(.075,.888)),
    'lower_sand': (
        (.48,0),(.667,.023),(.823,.109),(.923,.198),(.99,.328),
        (1,.455),(.963,.549),(.928,.583),(.744,.614),(.472,.722),
        (.197,.906),(.065,.993),(.026,1)),
}
SHAPES = (*_RINGS, *_SOLIDS, 'chapter', 'quill', 'atlas_leaves', 'atlas_edges', 'chart_west',
          'chart_east', 'spine', 'compass_rose')


@lru_cache(maxsize=64)
def mesh(shape, size, draft=False):
    if shape in _RINGS:
        profile = _RINGS[shape]
        n = 36 if draft else 128
        if draft and shape in ('fillet', 'gimbal'):
            inner = min(p[0] for p in profile)
            profile = ((inner,0),(1,0),(1,1),(inner,1))
        return revolve(shape, size, profile, n, draft, opening=True)
    if shape in _SOLIDS:
        n = (60 if draft else 160) if shape == 'urn_bowl' else (24 if draft else 72)
        if shape == 'sand_bulb' and draft:
            return _glass_highlights(size)
        return revolve(shape, size, _SOLIDS[shape], n, draft)
    if shape == 'chapter':
        return _chapter(size, draft)
    if shape == 'quill':
        return _quill(size, draft)
    if shape == 'spine':
        return _spine(size, draft)
    if shape == 'compass_rose':
        return _compass_rose(size)
    return _atlas(shape, size, draft)


def _glass_highlights(size):
    """Only the long reflections on clear glass are opaque in the draft."""
    w, d, h = size
    vertices, faces = [], []
    for a, width in ((.4,.033),(1.8,.071),(2.1,.024),(3.4,.033),(4.5,.06),(5.,.023)):
        for i, (r, z) in enumerate(_SOLIDS['sand_bulb']):
            for theta in (a, a+width):
                vertices.append((w*r*cos(theta)/2,d*r*sin(theta)/2,h*(z-.5)))
            if i:
                b = len(vertices)-4
                faces.append((b,b+1,b+3,b+2))
    return vertices, faces


def _chapter(size, draft):
    """Printed Roman chapter ring. Use a clockmaker's IIII at four o'clock."""
    w, d, h = size
    vertices, faces = [], []
    numerals = ('XII','I','II','III','IIII','V','VI','VII','VIII','IX','X','XI')
    for i in range(60):
        a = i*tau/60
        c, s = cos(a), sin(a)

        def stroke(x0,z0,x1,z1,width):
            # A quad in the local tangential/radial axes of this hour.
            dx, dz = x1-x0, z1-z0
            t = width/(2*hypot(dx,dz))
            j = len(vertices)
            for x, z in ((x0-dz*t,z0+dx*t), (x0+dz*t,z0-dx*t),
                         (x1+dz*t,z1-dx*t), (x1-dz*t,z1+dx*t)):
                vertices.append((.5*w*(x*c+z*s), -.5*d, .5*h*(z*c-x*s)))
            faces.append((j,j+1,j+2,j+3))

        stroke(0,.941 if i%5==0 else .966, 0,1,.014 if i%5==0 else .007)
        if i%5:
            continue
        text = numerals[i//5]
        widths = [.052 if letter == 'I' else .106 for letter in text]
        x = -.5*sum(widths)
        for letter, width in zip(text,widths):
            mid = x+width*.5
            if letter == 'I':
                stroke(mid,.689,mid,.881,.021)
            else:
                foot = mid if letter == 'V' else x+width*.89
                stroke(foot,.689,x+.012,.881,.022)
                stroke(2*mid-foot,.689,x+width-.012,.881,.011)
            if not draft:
                for z in (.689,.881):
                    if letter=='I' or (letter=='V' and z==.689):
                        stroke(mid-.021,z,mid+.021,z,.009)
                    else:
                        stroke(x-.005,z,x+.028,z,.009)
                        stroke(x+width-.028,z,x+width+.005,z,.009)
            x += width
    return vertices, faces, [False]*len(faces)


def _quill(size, draft):
    """Two asymmetrical webs swept up a shaft, with little splits in the barbs."""
    w, d, h = size
    count = 44 if draft else 156
    vertices, faces = [], []
    for i in range(count+1):
        t = i/count
        span = (.016+.98*sin(t*tau/2)**.75)*(1.14-.41*t)
        for j in range(-4,5):
            u = j/4
            edge = span
            for split in ((.14,.26,.63,.77) if u<0 else (.23,.49,.53,.88)):
                edge *= 1-.47*max(0,1-abs(t-split)*(.78*count))
            x = w*.5*u*edge*(1.13 if u<0 else .87)
            q = 2*x/w
            y = d*(.48*q*q+.026*abs(q)*sin(i*.78)+.12*q*sin(t*6))
            z = h*(t-.5)+.49*abs(x)
            vertices.append((x,y,z))
            if i and j>-4:
                b = len(vertices)-1
                faces.append((b-10,b-9,b,b-1))
    return vertices, faces


def _spine(size, draft):
    """Bent book cloth wrapping a sewn binding with four raised cords."""
    w, d, h = size
    count = 10 if draft else 24
    sections = [(-.5,0.)]
    for mid in (-.44,-.32,.32,.44):
        for x, relief in ((-.015,0.),(-.009,.75),(0.,1.),(.009,.75),(.015,0.)):
            sections.append((mid+x,relief))
    sections.append((.5,0.))
    vertices, faces = [], []
    for k, (x, relief) in enumerate(sections):
        for i in range(count+1):
            a = tau/2*i/count
            vertices.append((x*w, d*(.5-(.84+.16*relief)*sin(a)), -.5*h*cos(a)))
            if k and i:
                b = len(vertices)-1
                faces.append((b-count-2,b-1,b,b-count-1))
    smooth = [True]*len(faces)
    # Turn in the cloth at the head and tail to meet the ends of the boards.
    for start, direction in ((0,-1), (len(vertices)-count-1,1)):
        centre = len(vertices)
        vertices.append((direction*w/2,d*.5,0.))
        for i in range(0,count,2):
            quad = (centre,start+i,start+i+1,start+i+2)
            faces.append(quad if direction<0 else quad[::-1])
            smooth.append(False)
    return vertices, faces, smooth


def _compass_rose(size):
    """A gilt eight-point wind rose tooled into the top board."""
    w, d, h = size
    vertices, faces = [], []
    for i in range(8):
        a = i*tau/8
        b = a+tau/16
        radii = (1 if i%2==0 else .68, .268, .085, .268)
        for angle, radius in zip((a,b,a,a-tau/16),radii):
            vertices.append((.5*w*radius*cos(angle),.5*d*radius*sin(angle),h/2))
        j = 4*i
        faces.append((j,j+1,j+2,j+3))
    return vertices, faces, [False]*len(faces)


def page_rise(x):
    """Top surface, in metres relative to the top of the cover."""
    t = abs(x)/.208
    return .024 + .017*(1-exp(-12*t)) - .014*t**1.35 + .0012*t**10


def _atlas(shape, size, draft):
    """The chart follows the same camber as the stacked signatures below it."""
    w, d, h = size
    vertices, faces = [], []
    if shape == 'atlas_edges':
        # Fine stripes at the folds of the signatures on the three cut edges
        # of each page block. The ink follows the same rise as the page.
        steps = 32 if draft else 96
        layers = 6 if draft else 14
        for sign in (-1,1):
            for j in range(1,layers):
                for i in range(steps+1):
                    x = w*(i/steps-.5)
                    z = (j/layers)*page_rise(x)-h/2
                    vertices.extend(((x,sign*d/2,z), (x,sign*d/2,z+.00046)))
                    if i:
                        b = len(vertices)-4
                        quad = (b,b+2,b+3,b+1)
                        faces.append(quad if sign<0 else quad[::-1])
                # The fore-edge ends at an almost constant height.
                b = len(vertices)
                vertices.extend(((sign*w/2,-d/2,z), (sign*w/2,d/2,z),
                                 (sign*w/2,d/2,z+.00046), (sign*w/2,-d/2,z+.00046)))
                quad = (b,b+1,b+2,b+3)
                faces.append(quad if sign>0 else quad[::-1])
        return vertices, faces, [False]*len(faces)
    if shape != 'atlas_leaves':
        # In draft the quads also carry the colors of downsampled map pixels.
        steps = 44 if draft else 72
        rows = 44 if draft else 1
        x0 = .104 if shape == 'chart_east' else -.104
        for row in range(rows+1):
            for i in range(steps+1):
                x = w*(i/steps-.5)
                vertices.append((x,d*(row/rows-.5),page_rise(x+x0)-.033+h/2))
                if row and i:
                    b = len(vertices)-1
                    faces.append((b-steps-2,b-steps-1,b,b-1))
        return vertices, faces

    # Equal subdivisions on both sides of the valley fold. The upright edges
    # are kept flat so highlights do not bleed around the cut edges of the paper.
    count = 56 if draft else 144
    for i in range(count+1):
        x = w*(i/count-.5)
        top = page_rise(x)-h/2
        vertices.extend(((x,-d/2,-h/2), (x,d/2,-h/2), (x,d/2,top), (x,-d/2,top)))
        if i:
            for k in range(4):
                a, b = i*4+k, i*4+(k+1)%4
                faces.append((a-4,b-4,b,a))
    faces.extend(((3,2,1,0),tuple(range(count*4,count*4+4))))
    return vertices, faces, [i%4==2 for i in range(count*4)]+[False,False]
