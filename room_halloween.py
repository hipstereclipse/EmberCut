"""Harvest lantern, gourd, porcelain drapery and a blocked felt hat.

The patterns below are in millimetres, facing -Y. Pieces of a model share
one coordinate frame so its cut edges, stitches and trim meet at both LODs.
"""
from bisect import bisect_left
from math import cos, exp, hypot, pi, sin, sqrt, tau


def _cross(a, b):
    x,y,z = a
    u,v,w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def _unit(v):
    length = hypot(*v)
    return tuple(x/length for x in v)


class _Surface:
    def __init__(self, draft):
        self.draft = draft
        self.vertices = []
        self.faces = []

    def row(self, points):
        start = len(self.vertices)
        self.vertices.extend(points)
        return range(start, len(self.vertices))

    def band(self, bottom, top, closed=True):
        for i in range(0 if closed else 1, len(bottom)):
            a,b,c,d = bottom[i-1],bottom[i],top[i],top[i-1]
            self.faces.extend(((a,b,c), (a,c,d)))

    def cap(self, ring, centre=None):
        if centre is None:
            centre = tuple(sum(axis)/len(ring) for axis in zip(*(self.vertices[i] for i in ring)))
        k, = self.row([centre])
        self.faces.extend((ring[i-1],ring[i],k) for i in range(len(ring)))

    def sweep(self, rows, loop=False):
        first = prev = self.row(rows[0])
        for points in rows[1:]:
            this = self.row(points)
            self.band(prev, this)
            prev = this
        if loop:
            self.band(prev, first)
        else:
            self.cap(first[::-1])
            self.cap(prev)

    def tube(self, path, radius, loop=False, sides=None, axis=(0,0,1)):
        """Transport a round cross-section along the cord or vine."""
        n = sides or (5 if self.draft else 10)
        circle = [(cos(i*tau/n), sin(i*tau/n)) for i in range(n)]
        rows = []
        for j, centre in enumerate(path):
            before = path[j-1] if j or loop else centre
            after = path[(j+1)%len(path)] if j+1<len(path) or loop else centre
            along = _unit(tuple(x-y for x,y in zip(after, before)))
            across = _unit(_cross(axis, along))
            up = _cross(along, across)
            if not loop:
                axis = up
            r = radius(j/(len(path)-1)) if callable(radius) else radius
            rows.append([tuple(x+r*(u*a+v*b) for x,u,v in zip(centre,across,up))
                         for a,b in circle])
        self.sweep(rows, loop)


# Each blade stroke follows a polyline in (arc length, elevation). The lower
# and upper edges meet at both tips. Including every corner in the angular
# sampling preserves the thin teeth and asymmetric knife cuts in the editor.
_CUTS = (
    (((-159,121),(-137,91),(-109,68),(-91,58),(-87,73),(-70,66),(-69,50),
      (-36,42),(-16,40),(-13,55),(7,54),(10,40),(42,44),(75,54),(78,69),
      (94,75),(100,64),(128,86),(145,104),(161,130)),
     ((-159,121),(-132,109),(-89,97),(-55,91),(-43,90),(-40,74),(-21,71),
      (-18,87),(17,88),(36,90),(39,74),(57,78),(60,95),(92,101),(131,114),(161,130))),
    (((-22,112),(-4,109),(24,113)), ((-22,112),(1,148),(24,113))),
    (((-128,162),(-91,154),(-65,151),(-31,146)),
     ((-128,162),(-84,212),(-61,181),(-31,146))),
    (((31,147),(63,151),(89,156),(129,167)),
     ((31,147),(62,183),(81,211),(129,167))),
)


def _edge(line, u):
    for (a,y), (b,z) in zip(line, line[1:]):
        if u <= b:
            return y+(z-y)*((u-a)/(b-a))


def _zip(s, left, right, low, high):
    """Triangulate between meridians, stopping exactly at the cut contour."""
    z,indices = left
    w,others = right
    a,b = (bisect_left(row, bound) for row,bound in zip((z,w),low))
    x,y = (bisect_left(row, bound) for row,bound in zip((z,w),high))
    while a < x or b < y:
        i,j = indices[a],others[b]
        if b == y or a < x and abs(z[a+1]-w[b]) < abs(w[b+1]-z[a]):
            s.faces.append((i,j,i+1))
            a += 1
        else:
            s.faces.append((i,j,j+1))
            b += 1


def _meridians(cuts, steps, radius):
    knots = {u for cut in cuts for line in cut for u,_ in line}
    pitch = radius*tau/steps
    return sorted(knots.union(pitch*i for i in range(-steps//2,steps//2)
                              if all(abs(pitch*i-u) > pitch*.38 for u in knots)))


def _carve(s, cuts, us, height, point, outside, inside=None):
    """Cut through a curved wall and retain its exact boundary for the reveal."""
    if inside:
        for lower,upper in cuts:
            path = [u for u in us if lower[0][0] <= u <= lower[-1][0]]
            loop = [(u,_edge(lower,u)) for u in path]
            loop += [(u,_edge(upper,u)) for u in path[-2:0:-1]]
            inside([point(u,z) for u,z in loop])
        return

    columns = []
    for u in us:
        gaps = [(_edge(lo,u), _edge(hi,u)) for lo,hi in cuts if lo[0][0] <= u <= lo[-1][0]]
        levels = {z for z in height if all(z < a-1 or z > b+1 for a,b in gaps)}
        levels.update(z for gap in gaps for z in gap)
        levels = sorted(levels)
        columns.append((levels, s.row(point(u,z) for z in levels)))
    for i, u in enumerate(us):
        previous = us[i-1]
        low = (height[0],)*2
        if i:
            for lo,hi in cuts:
                if lo[0][0] <= previous and u <= lo[-1][0]:
                    _zip(s, columns[i-1], columns[i], low, (_edge(lo,previous),_edge(lo,u)))
                    low = _edge(hi,previous),_edge(hi,u)
        _zip(s, columns[i-1], columns[i], low, (height[-1],)*2)
    outside(us, [indices[0] for _,indices in columns], [indices[-1] for _,indices in columns])


def _gourd(s, shape):
    carved = shape != 'heirloom_rind'
    lobes = 13 if carved else 16
    steps = lobes*(8 if s.draft else 21)
    spacing = 12 if s.draft else 4

    def surface(u, r, z):
        a = u/180
        t = z/270
        # Ribs turn slightly on their way from blossom end to stem. Narrow
        # furrows bite farther into the shoulder than into the belly.
        phase = lobes*a + .49*sin(3*a+.6) + .21*sin(5*a)
        phase += .31*t + (.56*t-.3)*cos(4*a-.2)
        groove = .5-.5*cos(phase)
        shoulder = (2*t-1)**2
        depth = .047*groove + (.042+.035*shoulder)*groove**5
        r *= 1 + .026*sin(3*a+1.5*t) + .015*sin(7*a+.6) - depth*(1 if carved else 1.23)
        z += r/185*(3.5*sin(2*a+.2)+2*sin(5*a+3*t)-6*groove*shoulder)*min(1,z/42)
        return r*sin(a)+5*t, -r*cos(a)*(1+.019*cos(2*a)), z

    def point(u, z):
        r = 188*(1-abs((z-132)/136)**2.28)**.458
        return surface(u, r, z)

    def shoulders(us, base, top):
        for r,z in ((116,16),(102,9),(84,3),(62,0),(43,1.5),(25,6),(13,9)):
            row = s.row(surface(u,r,z) for u in us)
            s.band(row,base)
            base = row
        s.cap(base[::-1],(0,0,11))
        profile = [(139,235),(128,243),(116,250)]
        if carved:
            profile += [(111,252),(108,248),(106,247),(104,255)]
        profile += [(98,257),(86,260),(72,261),(59,260),(47,257),(34,252),(23,247),(12,244)]
        for r,z in profile:
            row = s.row(surface(u,r,z) for u in us)
            s.band(top,row)
            top = row
        s.cap(top,(5,0,243))

    def reveal(loop):
        # Cut towards the centre, retaining the fibrous, pale inner wall.
        prev = s.row(loop)
        for d in (1, 3, 17, 21):
            row = s.row((x*(1-d/345), y+d*(.94+.10*sin(z*.22+x*.09)),
                         z+(135-z)*d/460) for x,y,z in loop)
            s.band(prev,row)
            prev = row

    cuts = _CUTS if carved else ()
    _carve(s,cuts,_meridians(cuts,steps,180),range(24,229,spacing),
           point,shoulders,reveal if shape == 'lantern_flesh' else None)


def _glow(s):
    """Recess the amber light well behind every opening."""
    n = 32 if s.draft else 80
    s.sweep([[(r*sin(i*tau/n),-r*cos(i*tau/n),z) for i in range(n)]
             for r,z in ((51,20),(96,34),(119,52),(140,93),(144,145),(132,186),(99,223),(62,236))])


def _stem_point(t,a):
    r = 16 + 28*(1-t)**8 + 3*(1-t) + 2*t**6
    r *= 1 + (.125+.18*(1-t)**4)*cos(6*a+.86*t) + .04*sin(13*a+2*t)
    x = 5+28*t*t-9*sin(pi*t)
    return x+r*sin(a), 17*t-r*cos(a), 243+87*t+t**12*(4*sin(3*a)+2*cos(8*a)+2*sin(a))


def _stem(s, shape):
    if shape == 'straw_fibres':
        count = 8 if s.draft else 24
        for j in range(6 if s.draft else 12):
            a = j*tau/(6 if s.draft else 12)
            s.tube([_stem_point(.11+.86*i/count, a-.14*i/count) for i in range(count+1)],
                   lambda t:.68-.34*t, axis=(1,0,0))
        return
    n = 36 if s.draft else 96
    steps = 10 if s.draft else 29
    s.sweep([[_stem_point(j/steps,i*tau/n) for i in range(n)] for j in range(steps+1)])


def _vine(s):
    n = 40 if s.draft else 124
    path = []
    for i in range(n+1):
        t = i/n
        a = t*6*pi
        radius = min(1,t*4)*(12-6*t)
        path.append((11+121*t, -6-40*t+radius*sin(a), 268+11*sin(pi*t)+radius*cos(a)-16*t))
    s.tube(path, lambda t:2.9-2.35*t)
    s.tube([(5,-4,270),(-12,-13,280),(-19,-25,280),(-26,-38,274)], 3)


def _leaf_point(t,v):
    # A folded, serrated, five-lobed leaf bent over the pumpkin shoulder.
    w = 46*(.02+sin(pi*t**.73)**.76)
    w *= 1+.19*cos(4*pi*t-1.3)+.061*cos(21*pi*t)
    x = -26-110*t+7*sin(4*t)
    y = -38-44*t
    z = 274+6*sin(pi*t)-56*t*t
    return x+.42*v*w, y-v*w, z+abs(v)*w*.24+4*v*sin(8*t)-5*t**3


def _leaf(s, shape):
    if shape == 'vine_veins':
        s.tube([_leaf_point(i/22,0) for i in range(23)],lambda t:1.4-t)
        for j in range(0,5,2 if s.draft else 1):
            for side in (-1,1):
                s.tube([_leaf_point(.03+.14*j+.22*t/10, t*.9*side/10) for t in range(11)],
                       lambda t:.72-.47*t, sides=5)
        return
    steps,width = (25,6) if s.draft else (88,20)
    for j in range(steps+1):
        row = s.row(_leaf_point(j/steps, i*2/width-1) for i in range(width+1))
        if j:
            s.band(row,prev,False)
        prev = row


def _part(m, kind, shape, paint, family):
    from room_models import MODELS, _form
    dims = MODELS[kind][2:5]
    # Turn the heirloom's stalk and leaf away from the lantern beside it.
    angle = 114 if kind == 'pumpkin' and shape != 'heirloom_rind' else 0
    _form(m,shape,(0,0,dims[2]/2),dims,paint,family,(0,0,angle))


def pumpkin(m, kind, color):
    carved = kind == 'jackolantern'
    if carved:
        _part(m,kind,'lantern_rind',color,'rind')
        _part(m,kind,'lantern_flesh','#e99231','wax')
        _part(m,kind,'lantern_glow','#ffbc42','shade')
    else:
        _part(m,kind,'heirloom_rind',color,'rind')
    _part(m,kind,'gourd_stem','#70542c' if carved else '#998155','leather')
    _part(m,kind,'vine_curl','#717134','leaf')
    _part(m,kind,'vine_leaf','#566135' if carved else '#807433','leaf')
    if m.detail:
        _part(m,kind,'vine_veins','#929050','leaf')
        _part(m,kind,'straw_fibres','#b18f53','fabric')


def _oval(cx, cz, w, h, lean, count):
    sides = []
    for sign in (-1,1):
        path = []
        for i in range(count+1):
            x = -cos(pi*i/count)
            height = 0 if i in (0,count) else h*sin(pi*i/count)
            path.append((cx+w*x,cz+lean*x+sign*height))
        sides.append(path)
    return tuple(sides)


def _drape(u, z):
    """Drape the mould over a tilted head and two unequal shoulders."""
    a = u/86
    t = max(0,1-z/318)
    r = 84+23*t
    x = -12*(1-t)**2 + 8*t*t
    if z > 318:
        r *= sqrt(1-((z-318)/82)**2)
        x -= (z-318)*.06
    # Folds taper into the neck. The hem follows the floor in several
    # places and lifts at the back of the deeper pleats.
    p = a+.09*t*sin(3*a+4*t)+.21*t
    fold = .5+.5*cos(10*p+.63*sin(4*p))
    creases = 25*fold-14*fold**4+5*sin(5*p)-9
    creases += 9*cos(7*p+1)+5*sin(13*p)
    r += creases*min(1,1.8*t)**.84
    shoulder = exp(-((z-234-19*sin(a))/47)**2)*sin(a)**8
    r += 38*shoulder
    # Long creases fall from the raised sides down the drape.
    fall = exp(-((z-155-19*sin(a))/75)**2)
    r += 10*fall*sin(a)**4*cos(15*a+.015*z)
    r += 5*sin(3*a+.25)*t
    hem = t**4*(16*fold**2+8*(.5+.5*cos(7*p))-1.1)
    return x+r*sin(a), -r*cos(a)*.955-5*(1-t), z+hem


def _china(s,shape):
    count = 8 if s.draft else 21
    cuts = (_oval(0,274,11,16,-1,count),
            _oval(-35,317,12,19,3,count), _oval(35,315,12,19,-3,count))
    us = _meridians(cuts,96 if s.draft else 240,86)
    if shape in ('porcelain_gilt','porcelain_fillet'):
        z,width = (10,2.1) if shape == 'porcelain_gilt' else (16,.84)
        rings = []
        for j in range(2):
            row = []
            for u in us:
                a = u/86
                x,y,h = _drape(u,z+j*width)
                row.append((x+.19*sin(a),y-.19*cos(a),h))
            rings.append(s.row(row))
        s.band(*rings)
        return

    def body(us, base, crown):
        rows = range(234,18,-12) if s.draft else range(240,18,-5)
        for z in (*rows,16.84,16,12.1,10,6):
            row = s.row(_drape(u,z) for u in us)
            s.band(row,base)
            base = row
        for z,offset in ((2,-.5),(1,-1.5),(1,-3.5),(2,-5.5),(6,-6.5)):
            row = []
            for u in us:
                x,y,h = _drape(u,z)
                row.append((x+offset*sin(u/86),y-offset*cos(u/86),h))
            indices = s.row(row)
            s.band(indices,base)
            base = indices
        s.cap(base[::-1], (0,0,40))
        for z in (364,371,378,384,389,393,396,398,399.5):
            row = s.row(_drape(u,z) for u in us)
            s.band(crown,row)
            crown = row
        s.cap(crown,_drape(0,400))

    def reveal(loop):
        x,y,z = (sum(axis)/len(loop) for axis in zip(*loop))
        if shape == 'porcelain_rim':
            bevel = ((0,1),(.58,.94),(1.6,.88),(3,.855))
        else:
            bevel = ((3,.855),(13,.84),(20,.64),(24,.31))
        prev = None
        for d,r in bevel:
            row = s.row((x+r*(u-x),v+d,z+r*(w-z)) for u,v,w in loop)
            if prev is not None:
                s.band(prev,row)
            prev = row
        if shape == 'porcelain_recess':
            s.cap(row,(x,y+25,z))

    _carve(s,cuts,us,range(246,361,6 if s.draft else 3),_drape,body,
           None if shape == 'porcelain_shroud' else reveal)


def ghost(m,kind,color):
    _part(m,kind,'porcelain_shroud',color,'ceramic')
    _part(m,kind,'porcelain_rim',color,'ceramic')
    _part(m,kind,'porcelain_recess','#20181a','paint')
    _part(m,kind,'porcelain_gilt','#b48645','metal')
    if m.detail:
        _part(m,kind,'porcelain_fillet','#d1a567','metal')


# Radius, lateral displacement, elevation and local pitch of the blocked
# sections. The silhouette first buckles to the right then turns past 90°.
_CROWN = (
    (134,0,16,0),(130,0,35,0),(119,0,86,0),(116,0,98,0),
    (110,-2,107,0),(104,-4,112,0),(108,-4,119,0),(106,-1,125,0),
    (95,4,142,0),(86,10,157,0),(80,14,172,0),(75,15,184,0),
    (67,14,190,0),(70,12,197,0),(68,12,203,0),(61,9,220,3),
    (54,4,239,8),(49,-2,255,14),(45,-10,271,21),(40,-19,286,29),
    (37,-30,298,37),(34,-41,308,48),(30,-54,316,60),(26,-69,321,73),
    (22,-84,323,89),(18,-99,321,101),(15,-114,316,113),(11,-130,308,121),
    (7,-144,297,130),(4,-156,283,140),(1,-163,270,148),
)


def _crown_point(section, a, offset=0):
    r,x,z,pitch = section
    # Keep the leather flush against the lower crown. The felt above it
    # relaxes into deeper folds interrupted by a pressed seam on the bias.
    f = min(1,max(0,(z-89)/30))*min(1,r/52)
    wrinkle = 1.8*sin(4*a+z/42)+1.5*sin(7*a-z/39)+2.8*cos(2*a+.29)
    r += offset+min(1,r/60)*wrinkle+f*2*sin(9*a+.04*z)
    z += f*(6*cos(2*a+z/57)+2.3*sin(5*a+.4))
    pitch *= pi/180
    return x+r*sin(a)*cos(pitch),-r*cos(a)+f*6*sin(z/42),z+r*sin(a)*sin(pitch)


def _crown(s, shape):
    n = 72 if s.draft else 184
    profile = _CROWN
    if not s.draft:
        # Cut the sharpest corners of the felt profile while retaining folds.
        profile = [_CROWN[0]]
        for a,b in zip(_CROWN, _CROWN[1:]):
            profile.extend(tuple(x+(y-x)*t for x,y in zip(a,b)) for t in (.23,.77))
        profile.append(_CROWN[-1])
    if shape == 'hat_seam':
        pts = [_crown_point(section,.94+.13*sin(section[2]/74),.25)
               for section in profile if section[2] > 92 and section[0] > 3]
        s.tube(pts,1.48,axis=(0,-1,0))
        return
    s.sweep([[_crown_point(section,i*tau/n) for i in range(n)] for section in profile])


def _brim_point(t,a,offset=0):
    # The front edge touches the table. The two sides have different curls.
    r = 119+t*(91+5*cos(3*a-.5)+3*sin(5*a))
    curl = 34*sin(a-.21)**2 + 8*(1-cos(3*a-.63))+11*max(sin(a),0)**6
    z = 3.3+24*(1-t)**2+curl*t**2.29+8*sin(5*a+.5)*t*(1-t)
    return r*sin(a),-r*cos(a),z+offset


def _brim(s, shape):
    n = 72 if s.draft else 176
    angles = [i*tau/n for i in range(n)]
    if shape == 'hat_binding':
        s.tube([_brim_point(1,a) for a in angles],3.35,True)
        return
    steps = 6 if s.draft else 20
    rows = [[_brim_point(i/steps,a,z) for a in angles] for z in (-2.4,2.4)
            for i in (range(steps+1) if z<0 else range(steps,-1,-1))]
    s.sweep(rows,True)


def _belt(a,t,ridge=0):
    z = 36+53*t+3.1*sin(3*a)+2*sin(a+1.4)
    return _crown_point((137.45-.216*z,0,z,0),a,4+ridge)


def _band(s,shape):
    n = 80 if s.draft else 176
    angles = [i*tau/n for i in range(n)]
    if shape == 'hat_band':
        section = [(-5,0),(-1,0),(0,.024),(0,.97),(-1,1),(-5,1)]
        if not s.draft:
            section = [(-5,0),(-1,0),(-.3,.009),(0,.03),(.17,.071),(-.32,.09),
                       (.07,.11),(.22,.17),(.13,.49),(.21,.84),(.13,.89),(-.36,.91),
                       (.14,.93),(0,.97),(-.3,.99),(-1,1),(-5,1)]
        s.sweep([[_belt(a,t,r) for a in angles] for r,t in section],True)
        return
    if shape == 'hat_casing':
        for t in (.042,.958):
            s.tube([_belt(a,t,.15) for a in angles],1.25,True)
        return
    # Two lines of saddle stitching. Every dash dives back into the hide.
    count = 80 if s.draft else 123
    for i in range(count):
        for t in (.118,.882):
            s.tube([_belt((i+p)*tau/count, t+.018*(p-.4),d)
                    for p,d in ((0,-.41),(.21,.63),(.61,.59),(.82,-.4))],
                   .54,sides=3 if s.draft else 6,axis=(0,0,1))
    if not s.draft:
        for i in range(196):
            s.tube([_brim_point(.912,(i+p)*tau/196,z)
                    for p,z in ((0,2.18),(.17,2.67),(.58,2.67),(.74,2.18))],
                   .33,sides=5)


def _hardware(s):
    # The bent brass frame follows the curvature of the hatband.
    pts = []
    n = 3 if s.draft else 9
    for j,(x,y) in enumerate(((32,14),(-32,14),(-32,-14),(32,-14))):
        for i in range(n+1):
            a = pi/2*(j+i/n)
            pts.append((x+9*cos(a),y+9*sin(a)))
    frame = []
    for i,p in enumerate(pts):
        q = pts[i-1]
        steps = 1 if hypot(p[0]-q[0],p[1]-q[1]) < 12 else 10
        for j in range(steps):
            u,v = (a+(b-a)*j/steps for a,b in zip(q,p))
            frame.append(_belt(u/126,.5+v/53,5))
    s.tube(frame,3.85,True,sides=8 if s.draft else 18,axis=(0,-1,0))
    s.tube([_belt(0,i/8*.88+.06,4.7) for i in range(9)],2.95,axis=(0,-1,0))
    s.tube([_belt(a,.5,d) for a,d in ((-.02,4),(0,7),(.09,10),(.24,10),(.33,9),(.36,5))],
           lambda t:2.57-.93*t,axis=(0,-1,0))
    for side in (-1,1):
        for i in range(4):
            a = side*(.515+i*.298)
            if not i:
                s.tube([_belt(a,.5,d) for d in (-1,1,2,3,3.55)],
                       lambda t:4.7-3.4*t**4, sides=10 if s.draft else 24)
            else:
                n = 10 if s.draft else 24
                s.tube([_belt(a+.031*sin(j*tau/n),.5+.074*cos(j*tau/n),.6)
                        for j in range(n)],1.17,True,axis=(sin(a),-cos(a),0))


def hat(m,kind,color):
    _part(m,kind,'witch_brim',color,'felt')
    _part(m,kind,'hat_crown',color,'felt')
    _part(m,kind,'hat_binding','#302439','velvet')
    _part(m,kind,'hat_seam','#291f32','felt')
    _part(m,kind,'hat_band','#603425','leather')
    _part(m,kind,'hat_casing','#3e241b','leather')
    _part(m,kind,'hat_buckle','#bb8e4c','metal')
    if m.detail:
        _part(m,kind,'hat_thread','#ba9058','weave')


_PUMPKIN = ('heirloom_rind','lantern_rind','lantern_flesh','lantern_glow',
            'gourd_stem','straw_fibres','vine_curl','vine_leaf','vine_veins')
_GHOST = ('porcelain_shroud','porcelain_rim','porcelain_recess','porcelain_gilt','porcelain_fillet')
_HAT = ('hat_crown','witch_brim','hat_binding','hat_seam','hat_band','hat_casing','hat_buckle','hat_thread')
SHAPES = _PUMPKIN+_GHOST+_HAT


def mesh(shape,size,draft=False):
    s = _Surface(draft)
    if shape in _PUMPKIN:
        width,depth,height = 390,390,340
        if shape == 'lantern_glow':
            _glow(s)
        elif shape == 'vine_curl':
            _vine(s)
        elif shape in ('gourd_stem','straw_fibres'):
            _stem(s,shape)
        elif shape in ('vine_leaf','vine_veins'):
            _leaf(s,shape)
        else:
            _gourd(s,shape)
    elif shape in _GHOST:
        width,depth,height = 280,250,400
        _china(s,shape)
    else:
        width,depth,height = 430,430,350
        if shape in ('hat_crown','hat_seam'):
            _crown(s,shape)
        elif shape in ('witch_brim','hat_binding'):
            _brim(s,shape)
        elif shape == 'hat_buckle':
            _hardware(s)
        else:
            _band(s,shape)
    w,d,h = size
    return [(x*w/width,y*d/depth,(z/height-.5)*h) for x,y,z in s.vertices], s.faces
