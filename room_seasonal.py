"""Woven baskets, pastry and small candle fittings in local metres."""
from math import cos, sin, sqrt, tau

SHAPES = ('wicker', 'pastry', 'pie_crimp', 'taper', 'wick_flame', 'candelabrum')


def _sweep(vertices, faces, rows, loop=False):
    """Stitch a sequence of closed sections into one band."""
    start = len(vertices)
    for j,row in enumerate(rows):
        n = len(row)
        base = len(vertices)
        vertices.extend(row)
        if j or loop:
            previous = base-n if j else start+(len(rows)-1)*n
            for i in range(n):
                k = (i+1)%n
                faces.extend(((previous+i,previous+k,base+k),(previous+i,base+k,base+i)))
    if not loop:
        for offset in (start,base):
            centre = len(vertices)
            vertices.append(tuple(sum(c)/n for c in zip(*vertices[offset:offset+n])))
            for i in range(n):
                face = (centre,offset+i,offset+(i+1)%n)
                faces.append(face if offset==base else face[::-1])


def _wicker(w,d,h,draft):
    """Alternate the cane over and under the uprights on consecutive rows."""
    vertices, faces = [], []
    count, bands, resolution = (20,7,4) if draft else (32,11,8)
    def point(t,a,offset):
        scale = .365+.119*t
        return ((w*scale+offset)*cos(a),(d*scale+offset)*sin(a),h*(t-.5))
    for j in range(bands):
        rows = []
        for i in range(count*resolution):
            a = tau*i/(count*resolution)
            bend = .0045*cos(a*count/2+j*tau/2)
            rows.append([point((j+t)/bands,a,bend+delta) for t,delta in
                         ((.03,-.0015),(.96,-.0015),(.96,.0015),(.03,.0015))])
        _sweep(vertices, faces, rows, True)
    for i in range(count):
        a = i*tau/count
        rows = []
        for j in range(bands*2+1):
            t = j/(bands*2)
            bend = -.001*sin(t*tau*bands/2)*(-1)**i
            rows.append([point(t,a+da,bend+delta) for da,delta in
                         ((-.031,.0028),(.031,.0028),(.031,-.0028),(-.031,-.0028))])
        _sweep(vertices,faces,rows)
    return vertices,faces


def _pastry(w,d,h,draft):
    """Cross the two courses of dough at alternating heights."""
    vertices,faces = [],[]
    if draft:
        section = ((-.5,-.4),(.5,-.4),(.5,.28),(.33,.44),(0,.5),(-.33,.44),(-.5,.28))
    else:
        section = [(.5*cos(a),.5*sin(a)) for a in (i*tau/16 for i in range(16))]
    pitch = w*.15
    steps = 36 if draft else 88
    for side in (-1,1):
        for i in range(-2,3):
            x = i*pitch
            rows = []
            for j in range(steps+1):
                y = (j/steps-.5)*sqrt(w*w-4*x*x)
                z = .248*h*cos(tau*.5*y/pitch)*(-1)**i*side
                points = []
                for a,b in section:
                    u = x + a*pitch*(.52+.019*sin(87*y+i))
                    v = z+b*h*.50+.00055*cos(125*y+8*i)
                    points.append((u,y,v) if side>0 else (y,-u,v))
                rows.append(points[::-1])
            _sweep(vertices,faces,rows)
    return vertices,faces


def mesh(shape,size,draft=False):
    w,d,h = size
    vertices,faces = [],[]
    if shape == 'wicker':
        return _wicker(w,d,h,draft)
    if shape == 'pastry':
        return _pastry(w,d,h,draft)
    n = 8 if draft else 32
    ring = [(cos(tau*i/n),sin(tau*i/n)) for i in range(n)]
    rows = []
    if shape == 'pie_crimp':
        count = 120 if draft else 360
        for i in range(count):
            a = tau*i/count
            wave = cos(30*a)
            r = w*.448+.003*wave
            rows.append([((r-.011*x)*cos(a),(r-.011*x)*sin(a),h*(.37*y+.12*wave))
                         for x,y in ring])
    elif shape == 'candelabrum':
        # Quarter ellipse tangent to the candle cup.
        steps = 8 if draft else 32
        for j in range(steps+1):
            a = tau*j/(4*steps)
            rows.append([(w*(sin(a)-.5)+d*.5*x*sin(a),d*.5*y,
                          h*(.5-cos(a))-d*.5*x*cos(a)) for x,y in ring])
    else:
        flame = shape == 'wick_flame'
        profile = ((.19,0),(.94,.16),(1,.32),(.52,.58),(.18,.82),(.02,1)) if flame else (
            (.95,0),(1,.04),(1,.92),(.89,1),(.55,.96),(.42,.917))
        for r,t in profile:
            bend = -.28*t**3 if flame else 0
            rows.append([(w*(bend+.5*r*x),d*.5*r*y,h*(t-.5)) for x,y in ring])
    _sweep(vertices,faces,rows,shape=='pie_crimp')
    return vertices,faces
