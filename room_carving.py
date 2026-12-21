"""Relief carving, cast hardware and brass stringing for the sitting room."""
from math import cos, pi, sin, tau

from room_seasonal import _sweep

SHAPES = ('patera','laurel','pearling','stringing','nailheads','andirons','wax_lace')


def _flower(v, f, w, d, h, draft):
    # Recessed ribs in the petals of a shallow stone or cast-brass rosette.
    n = 40 if draft else 120
    rows = []
    for r,depth,rib in ((.84,-.49,0),(.97,-.28,.06),(1,-.16,.14),
                        (.91,.02,.28),(.74,.13,.31),(.49,.21,.24),
                        (.36,.19,.12),(.295,.11,0),(.25,.31,0),(.17,.43,0),(.09,.49,0)):
        row = []
        for i in range(n):
            a = i*tau/n
            fold = (.5+.5*cos(10*a))**.64
            radius = .5*r*(1-.38*rib*(1-fold))
            row.append((w*radius*cos(a),-d*(depth+rib*fold),h*radius*sin(a)))
        rows.append(row)
    _sweep(v,f,rows)


def _laurel(v,f,w,d,h,draft):
    # Each sprig grows outwards along the two mirrored curves. The raised
    # central vein and the cupped blade are one continuous carved surface.
    n,steps = (6,5) if draft else (14,12)
    for side in (-1,1):
        def height(t):
            return .14*cos(t*tau)
        rows = []
        for i in range(41):
            t = i/40
            x,z = side*(.028+.45*t),height(t)
            rows.append([(x*w,d*(.25+.19*cos(a)),h*(z+side*.034*sin(a)))
                         for a in (j*tau/n for j in range(n))])
        _sweep(v,f,rows)
        for j in range(11):
            for sign in (-1,1):
                rows = []
                base = (j+.18*sign)/12.5
                for i in range(steps+1):
                    t = i/steps
                    x = side*(.028+.45*base+.06*t)
                    z = height(base+.072*t)+sign*(.235*t+.073*sin(pi*t))
                    amp = .02+sin(pi*t**1.17)**.66
                    row = []
                    for k in range(n):
                        a = tau*k/n
                        u = amp*cos(a)
                        height_y = amp*sin(a)*(.208+.23*abs(sin(a))**9)
                        row.append((w*(x-side*sign*.006*u), d*(.17-side*height_y-.11*t),
                                    h*(z+.082*u)))
                    rows.append(row)
                _sweep(v,f,rows)


def _beads(v,f,w,d,h,draft,flat):
    n = 6 if draft else 12
    count = round(w/.022) if flat else 132
    radius = (w/count if flat else pi*w/count)*.402
    for i in range(count):
        a = i*tau/count
        x = w*((i+.5)/count-.5) if flat else (w/2-radius)*cos(a)
        z = 0 if flat else (h/2-radius)*sin(a)
        rows = []
        for lat in ((-.95,0,.95) if draft else (-1.38,-1,-.6,-.23,.23,.6,1,1.38)):
            r = radius*cos(lat)
            rows.append([(x+r*cos(b),-d*.5*sin(lat),z+r*sin(b))
                         for b in (j*tau/n for j in range(n))])
        _sweep(v,f,rows)


def _stringing(v,f,w,d,h,draft):
    # Two fine elliptical brass inlays under the table's bullnose.
    n = 84 if draft else 224
    for r in (.976,.995):
        rows = []
        for i in range(n):
            a = i*tau/n
            rows.append([((.5*w*r-u)*cos(a),(.5*d*r-u)*sin(a),h*z)
                         for u,z in ((0,-.43),(.001,-.5),(.0035,-.25),(.0035,.5),(.0004,.38))])
        _sweep(v,f,rows,True)


def _drips(v,f,w,d,h,draft):
    n = 6 if draft else 14
    for i,(angle,length) in enumerate(((-1.9,.71),(-1.72,.52),(-1.58,.91),(-.68,.35),
                                       (.41,.8),(1.7,.31),(2.3,.64),(3.3,.41))):
        rows = []
        for t,r in ((0,.38),(.018,.89),(.062,1),(.09,.85),(.16,.62),(.45,.57),
                    (.68,.61),(.84,.87),(.931,1.32),(.976,1.07),(1,.66)):
            a = angle+.028*sin(7*t+i)
            radius = .496-.043*t**12
            z = h*(.47-length*(1-t))
            rows.append([(w*(radius*cos(a)+.043*r*cos(b)),d*(radius*sin(a)+.043*r*sin(b)),z)
                         for b in (j*tau/n for j in range(n))])
        _sweep(v,f,rows)


def mesh(shape,size,draft=False):
    w,d,h = size
    v,f = [],[]
    if shape == 'andirons':
        from room_furnishings import revolve
        profile = ((.91,0),(1,.065),(.96,.11),(.75,.15),(.65,.26),(.4,.37),
                   (.38,.43),(.86,.51),(.88,.59),(.48,.65),(.62,.69),
                   (.91,.78),(.87,.845),(.62,.903),(.41,.92),(.36,.955),(.12,1))
        return revolve(shape,size,profile,20 if draft else 64,draft)
    if shape == 'patera':
        _flower(v,f,w,d,h,draft)
    elif shape == 'laurel':
        _laurel(v,f,w,d,h,draft)
    elif shape == 'stringing':
        _stringing(v,f,w,d,h,draft)
    elif shape == 'wax_lace':
        _drips(v,f,w,d,h,draft)
    else:
        _beads(v,f,w,d,h,draft,shape=='nailheads')
    return v,f
