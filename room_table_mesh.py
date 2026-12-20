"""Turned and profiled joinery, shared by the planner and Cycles.

Cross-sections are specified bottom to top in fractions of the blank. Each
section is (height, diameter, optional displacement along the local X axis).
"""
from functools import lru_cache
from math import cos, hypot, sin, tau


# Repeating a narrow cove or fillet in a spindle profile gives a crisp
# highlight without seams between the individual parts of a turning.
_PROFILES = {
    'baluster': (
        (0,.66), (.046,.66), (.05,.75), (.058,.8), (.074,.8), (.087,.72),
        (.094,.62), (.108,.62), (.113,.69), (.125,.69), (.133,.57),
        (.157,.51), (.21,.45), (.31,.44), (.415,.48), (.49,.57),
        (.55,.71), (.625,.91), (.67,.98), (.71,1), (.738,.99),
        (.775,.92), (.796,.81), (.806,.67), (.825,.6), (.839,.6),
        (.842,.79), (.853,.85), (.871,.85), (.884,.76), (.89,.67),
        (.905,.67), (.917,.76), (.933,.93), (.948,.96), (1,.96)),
    'spindle': (
        (0,.59), (.05,.59), (.077,.69), (.093,.69), (.11,.55),
        (.12,.54), (.128,.63), (.145,.63), (.15,.53), (.24,.44),
        (.31,.43), (.46,.48), (.556,.57), (.61,.72), (.681,.94),
        (.737,1), (.76,.985), (.795,.88), (.815,.70), (.82,.62),
        (.84,.60), (.845,.81), (.86,.87), (.875,.87), (.89,.76),
        (.915,.65), (.952,.71), (.973,.88), (1,.88)),
    'fluted_post': (
        (0,.99), (.008,1), (.025,1), (.06,.997), (.11,.993),
        (.89,.927), (.94,.923), (.975,.92), (.994,.92), (1,.91)),
    'spiral_post': (
        (0,.96), (.021,.99), (.075,1), (.25,.966), (.5,.88), (.7,.77),
        (.826,.707), (.90,.70), (.93,.72), (.959,.78), (1,.91)),
    'cabriole': (
        (0,.60,.07), (.018,.68,.07), (.036,.70,.07), (.05,.655,.05),
        (.067,.52,0), (.094,.415,-.061), (.14,.36,-.125),
        (.21,.34,-.172), (.32,.37,-.19), (.47,.44,-.14),
        (.6,.54,-.043), (.73,.70,.079), (.812,.89,.14),
        (.861,.988,.158), (.899,1,.16), (.94,.94,.147), (1,.83,.09)),
    'saber_foot': (
        (0,.95,.387), (.073,1,.386), (.14,1,.378), (.216,.88,.358),
        (.26,.74,.332), (.30,.72,.30), (.34,.81,.25), (.40,1.03,.17),
        (.50,1.31,.04), (.61,1.37,-.084), (.72,1.30,-.198),
        (.86,1.18,-.309), (1,1.12,-.383)),
    'oval_top': (
        (0,.92), (.018,.926), (.09,.936), (.48,.985), (.56,.994), (.66,.999),
        (.738,1), (.838,1), (.927,.998), (.979,.995), (1,.989)),
    'round_top': (
        (0,.985), (.032,.994), (.12,.999), (.2,1), (.8,1),
        (.88,.999), (.968,.994), (1,.985)),
    'taper_leg': ((0,.49), (.006,.52), (.814,1.), (.996,1.), (1.,.96)),
}

SHAPES = (*_PROFILES, 'bail')


def _ring(shape, count, level, diameter, shift=0):
    """Return horizontal coordinates around a section of the blank."""
    if shape == 'taper_leg':
        # Flat faces with small radiused arrises, tapering below the apron.
        for quadrant in range(4):
            a = tau*quadrant/4
            u, v = .44*(cos(a)-sin(a)), .44*(cos(a)+sin(a))
            for i in range(count//4):
                b = a + tau/4*i/(count//4-1)
                yield diameter*(u+.06*cos(b)), diameter*(v+.06*sin(b))
        return
    # The offset sections of a curved leg are narrower along the bend.
    xscale = {'cabriole':.61, 'saber_foot':.20}.get(shape, 1.)
    yscale = .72 if shape == 'saber_foot' else 1.
    for i in range(count):
        phase = tau*i/count
        a = phase
        if shape in ('fluted_post', 'spiral_post'):
            spiral = shape == 'spiral_post'
            a += .72*level if spiral else 0
            depth = (.052 if spiral else .038)*min(1., level*18, (1-level)*18)
            flute = 1 - depth*(1-cos(phase*(20 if spiral else 28)))
        else:
            flute = 1
        radius = diameter*.5*flute
        yield shift+radius*xscale*cos(a), radius*yscale*sin(a)


def _bail(w, d, h, count, steps):
    """Sweep a round brass rod around a semi-ellipse between the hinges."""
    r = d/2
    for j in range(steps+1):
        a = tau/2*j/steps
        x, z = (w/2-r)*cos(a), h/2-(h-r)*sin(a)
        u, v = (h-r)*cos(a), -(w/2-r)*sin(a)
        length = hypot(u,v)
        for i in range(count):
            b = tau*i/count
            yield (x+r*cos(b)*u/length, -r*sin(b), z+r*cos(b)*v/length)


@lru_cache(maxsize=96)
def mesh(shape, size, draft=False):
    """Join the profile rings, then close both ends with flat quad fans."""
    w, d, h = size
    count = 16 if draft else 48
    if shape == 'bail':
        count = 8 if draft else 16
        vertices = list(_bail(w,d,h,count,12 if draft else 36))
    else:
        profile = _PROFILES[shape]
        if shape == 'taper_leg':
            count = 8 if draft else 20
        elif shape in ('round_top','oval_top'):
            count = 48 if draft else 128
        elif shape in ('fluted_post', 'spiral_post'):
            count = (20 if shape == 'spiral_post' else 28)*(3 if draft else 8)
        elif draft and shape in ('baluster', 'spindle'):
            profile = (*profile[:-1:2], profile[-1])
        vertices = [(x*w, y*d, (section[0]-.5)*h)
                    for section in profile for x,y in _ring(shape,count,*section)]
    faces = []
    for base in range(count,len(vertices),count):
        for i in range(count):
            a, b = base+i, base+(i+1)%count
            faces.append((a-count,b-count,b,a))
    smooth = [True]*len(faces)
    for start, direction in ((0,-1), (len(vertices)-count,1)):
        mid = len(vertices)
        vertices.append(tuple(sum(v[i] for v in vertices[start:start+count])/count for i in range(3)))
        for k in range(0,count,2):
            faces.append((mid, start+k, start+(k+direction)%count, start+(k+2*direction)%count))
            smooth.append(False)
    return vertices, faces, smooth


def profile(m, shape, x, y, z, w, d, h, color, angle=0, surface='wood'):
    m.items.append((shape, (x,y,z), (w,d,h), color, surface, (0,0,angle), 0., 1.))
