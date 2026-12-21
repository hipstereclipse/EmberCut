"""Soft furnishings and turned Christmas ornaments, shared by draft and Cycles.

Work in millimetres on the small patterns. Each mesh is centered and converted
to metres at the end. Parts with the same cut share the renderer's mesh cache.
"""
from bisect import bisect
from math import cos, exp, hypot, pi, radians, sin, sqrt, tau

from room_seasonal import _sweep

IVORY = '#f1dfbf'
GOLD = '#d69d48'
BRASS = '#a76e34'
INK = '#1f1b21'


def _form(m, name, centre, size, tint, family, rot=(0, 0, 0)):
    from room_models import _form as part
    part(m, name, tuple(v*.001 for v in centre), tuple(v*.001 for v in size),
         tint, family, rot)


def _strip(v, f, rows):
    """Connect an open sheet, with rows ordered bottom to top."""
    for j, row in enumerate(rows):
        n = len(row)
        first = len(v)
        v.extend(row)
        if j:
            for k in range(first, first+n-1):
                f.extend(((k-n,k+1-n,k+1), (k-n,k+1,k)))


def _cross(a,b):
    x,y,z = a
    u,w,t = b
    return y*t-z*w, z*u-x*t, x*w-y*u


def _unit(a):
    length = hypot(*a)
    return tuple(k/length for k in a)


def _cord(v, f, path, sides, loop=False):
    """Parallel-transport a round section along a bent thread with varying radius."""
    rows = []
    axis = None
    for i, (x,y,z,r) in enumerate(path):
        before = path[i-1] if i or loop else path[0]
        after = path[(i+1)%len(path)] if i+1<len(path) or loop else path[-1]
        t = _unit(tuple(b-a for a,b in zip(before[:3],after[:3])))
        if axis is None:
            axis = (0,0,1) if abs(t[2])<.85 else (0,1,0)
        across = _unit(_cross(t,axis))
        axis = _cross(across,t)
        rows.append([tuple(p+r*(a*cos(j*tau/sides)+b*sin(j*tau/sides))
                           for p,a,b in zip((x,y,z),axis,across))
                     for j in range(sides)])
    _sweep(v,f,rows,loop)


# Centre line of the side seam. Each course specifies elevation, left and
# right silhouettes, and stuffed depth. The instep rolls into a narrow ankle.
_SEAM = ((0,-99,-66,4),(3,-121,-18,16),(15,-138,41,31),(28,-143,92,38),
         (47,-144,115,42),(68,-135,124,44),(82,-112,126,43),
         (98,-72,124,42),(112,-48,118,41),(130,-38,115,39),
         (143,-38,114,38),(151,-35,119,41),(164,-37,117,39),
         (202,-37,120,41),(280,-40,123,44),(318,-43,124,43),
         (332,-40,122,40),(346,-37,120,39),(385,-35,119,38))


def _soften(samples, passes):
    for _ in range(passes):
        samples = (samples[0], *(tuple((3*x+y)*.25 for x,y in zip(s,t))
                                 for a,b in zip(samples,samples[1:]) for s,t in ((a,b),(b,a))),
                   samples[-1])
    return samples


_COURSES = _soften(_SEAM, 3)
_HEIGHT = [p[0] for p in _COURSES]


def _knit(a,z,lift=0.):
    """Sample the same softly rumpled fabric for the body and all embroidery."""
    i = max(1, min(len(_HEIGHT)-1, bisect(_HEIGHT,z)))
    t = (z-_HEIGHT[i-1])/(_HEIGHT[i]-_HEIGHT[i-1])
    left,right,depth = (x+(y-x)*t for x,y in zip(_COURSES[i-1][1:],_COURSES[i][1:]))
    fold = .74*sin(11*a+.029*z)+.49*cos(18*a-.033*z)+.84*sin(5*a+.017*z)
    fold += 1.68*sin(.26*z+3*a)*exp(-((z-143)/23)**2)
    r = fold+lift
    return ((left+right)*.5+((right-left)*.5+r)*sin(a), -(depth+r)*cos(a), z-192.5)


def _sock(name, draft):
    v,f = [],[]
    n = 36 if draft else 96
    angles = [i*tau/n for i in range(n)]
    if name == 'stocking':
        levels = [p[0] for p in _soften(_SEAM,1)] if draft else _HEIGHT[::2]+[_HEIGHT[-1]]
        _sweep(v,f,[[_knit(a,z) for a in angles] for z in levels])
    elif name == 'sock_patches':
        # Integral heel and toe gussets, bordered with a narrow raised welt.
        for toe in (False,True):
            limit = 91 if toe else 117
            arc = -pi/2 if toe else pi/2
            steps = 14 if draft else 40
            rows = []
            for j in range(steps+1):
                t = j/steps
                span = (.79 if toe else .65)*sin(t*pi)**.52+.08
                if toe:
                    span += .77*(1-t)**5
                else:
                    span += .38*t
                start = 2 if toe else 23
                z = start+(limit-start)*t
                rows.append([_knit(arc+span*(2*i/steps-1), z, 1.58 if draft else .89)
                             for i in range(steps+1)])
            _strip(v,f,rows)
            for k in (0,-1):
                _cord(v,f,[(*row[k],1.7) for row in rows],4 if draft else 7)
    elif name == 'sock_cables':
        for k in range(4):
            # Two interwoven plies on each gusset with alternating relief.
            for side in (-1,1):
                path = []
                steps = 50 if draft else 140
                for i in range(steps+1):
                    t = i/steps
                    phi = t*tau*4.25
                    a = tau*(.125+k*.25)+side*.092*sin(phi)
                    path.append((*_knit(a,135+t*200,2+side*2.5*cos(phi)),2.82))
                _cord(v,f,path,4 if draft else 9)
    elif name == 'sock_gold':
        for z in (133,156,295,318):
            _cord(v,f,[(*_knit(a,z,1.2),1.65) for a in angles],4 if draft else 7,True)
    else:
        _star_stitches(v,f,draft)
    return v,f


# Eight-pointed Selbu rose in stockinette. The pattern is mirrored at the
# vertical and horizontal centre lines. Courses wrap around the stocking.
_ROSE = (
    '.........#.........',
    '........###........',
    '..###..#####..###..',
    '..####..###..####..',
    '..#####..#..#####..',
    '...####..#..####...',
    '....###..#..###....',
    '..#....#.#.#....#..',
    '.###....#.#....###.',
    '########.#.########',
)


def _star_stitches(v,f,draft):
    motif = _ROSE+_ROSE[-2::-1]
    for side in (0, pi):
        for j,row in enumerate(motif):
            z = 226+(9-j)*5.9
            for i,cell in enumerate(row):
                if cell != '#':
                    continue
                x = (i-9)*.063
                if draft:
                    _strip(v,f, [[_knit(side+x+k*.034,z+dz,1.94)
                                  for k in (-1,1)] for dz in (-3.,3.)])
                else:
                    path = [(*_knit(side+x+da,z+dz,h),1.45) for da,dz,h in
                            ((-.025,3.6,.5),(-.019,.8,1.75),(0,-2.6,1.1),
                             (.019,.8,1.75),(.025,3.6,.5))]
                    _cord(v,f,path,6)
    for z in (144.5,306.5):
        for k in range(24):
            a = tau*k/24
            # A double line of diamonds between the contrasting borders.
            points = [(a-.102,z),(a,z-6.9),(a+.102,z),(a,z+6.9)]
            if draft:
                _strip(v,f,[[_knit(u,dz,2.) for u,dz in row] for row in
                            ((points[0],points[1]),(points[3],points[2]))])
            else:
                path = [(*_knit(u,dz,1.3),1.86) for u,dz in points]
                _cord(v,f,path,7,True)


def _cuff(draft):
    """A rolled, fluted fold around a hollow opening."""
    v,f = [],[]
    n = 84 if draft else 252
    rows = []
    for z,r in ((-42,.85),(-44,.94),(-42,.977),(-36,1),(-18,.989),(6,1),(28,.99),
                (39,.972),(43,.941),(44,.884),(41,.805),(36,.779),(-36,.778)):
        row = []
        for i in range(n):
            a = tau*i/n
            radius = r*(.963+.037*cos(28*a+.019*z)+.013*sin(6*a-.034*z))
            row.append((92*radius*sin(a),-50*radius*cos(a), z+2.3*sin(4*a)+1.7*cos(7*a)))
        rows.append(row)
    _sweep(v,f,rows,True)
    return v,f


def _loop(draft):
    v,f = [],[]
    rows = []
    n = 14 if draft else 40
    for i in range(n+1):
        a = i*pi/n
        x = 14*cos(a)
        z = 69*sin(a)-34.5
        rows.append([(x+t*3*cos(a),y*2+5*cos(a),z+t*3*sin(a)) for t,y in
                     ((-1,-2.5),(1,-2.5),(1,2.5),(-1,2.5))])
    _sweep(v,f,rows)
    return v,f


def stocking(m,kind,color):
    for name,tint in (('stocking',color),('sock_patches',IVORY),('sock_cables',color),
                      ('sock_gold','#dcaf6c'),('sock_star',IVORY)):
        _form(m,name,(0,0,192.5),(270,88,385),tint,'knit')
    _form(m,'ribbed_cuff',(42,0,370),(184,100,88),IVORY,'knit')
    _form(m,'sock_loop',(102,0,422),(34,20,75),color,'knit')
    m.drum(.042,0,.384,.143,.076,.005,'#442a25','felt')
    # A pair of sleigh bells tied through the eyelet on the folded hem.
    m.drum(.101,-.038,.39,.019,.019,.006,BRASS,'metal',rot=(90,0,0))
    if m.detail:
        m.drum(.101,-.042,.39,.012,.012,.003,GOLD,'metal',rot=(90,0,0))
        m.oval(.101,-.044,.39,.006,.003,.006,INK,'lacquer')
        for x,y,z in ((.088,-.051,.347),(.11,-.042,.36)):
            m.rod((.101,-.045,.389),(x,y,z+.009),.0023,color,'satin')
            m.drum(x,y,z+.01,.006,.006,.005,BRASS,'metal')
            m.oval(x,y,z,.018,.018,.018,GOLD,'metal')
            m.drum(x,y,z,.019,.019,.0016,GOLD,'metal')
            m.oval(x,y-.0078,z-.0036,.0035,.0014,.0035,INK,'lacquer')
            m.box(x,y-.006,z-.006,.001,.003,.005,INK,'lacquer',.0004,(-36,0,0))


# Each paper face carries a repeat of hot-stamped stars. The top lid seam
# stays free of the print so the two folded edges cast a small real shadow.
def _foil(w,d,h,draft):
    v,f = [],[]
    for side in (-1,1):
        for sideways,(along,across) in enumerate(((w,d),(d,w))):
            nx = max(2,round(along/53))
            nz = max(2,round(h/50))
            for i in range(nx):
                for j in range(nz):
                    x = along*((i+.5)/nx-.5)
                    z = h*((j+.5)/nz-.5)
                    if abs(x)<22 or z>h/2-38:
                        continue
                    count = 4 if draft or (i+j)%2 else 8
                    radius = 6 if (i+j)%2 else 9
                    def point(a,r):
                        dx = side*(x+r*sin(a))
                        dy = -side*(across*.5+.32)
                        return (dx,dy,z+r*cos(a)) if not sideways else (-dy,dx,z+r*cos(a))
                    start = len(v)
                    v.append(point(0,0))
                    for k in range(2*count):
                        v.append(point(-k*pi/count,radius*(.33 if k%2 else 1.)))
                        f.append((start,start+k+1,start+(k+1)%(2*count)+1))
    return v,f,[False]*len(f)


def _bow(w,d,h,draft):
    """Six individual strips of pinched satin, threaded back into the knot."""
    v,f = [],[]
    steps = 11 if draft else 44
    across = 4 if draft else 12
    for k in range(6):
        rows = []
        a = k*tau/6 + .23
        for j in range(steps+1):
            t = j/steps
            r = .5-.5*cos(t*tau)
            fraction = .82+.16*cos(k*2.24)
            span = (w*.47*cos(a))**2+(d*.47*sin(a))**2
            length = sqrt(span)*fraction
            row = []
            for i in range(across+1):
                u = i*2/across-1
                x = r*length+2*u*sin(k+6*t)
                y = u*(6+12*r)+4*sin(t*tau+k)+u*5*cos(t*pi+k)
                z = h*(.012+.13*r+.337*sin(t*tau)+.15*u*r*cos(k-5*t))
                z += 1.9*cos(u*4.1+k+7*t)+1.2*sin(3*tau*t+k)
                row.append((x*cos(a)-y*sin(a),x*sin(a)+y*cos(a),z))
            rows.append(row)
        _strip(v,f,rows)
    return v,[face[::-1] for face in f]


def parcel(m,x,y,bottom,w,d,h,angle,paint,ribbon,index=0):
    """A lidded parcel tied with double-faced satin. Angle is in degrees."""
    from room_models import _form
    c,s = cos(radians(angle)),sin(radians(angle))
    rot = (0,0,angle)
    def p(u,t,z):
        return x+c*u-s*t,y+s*u+c*t,bottom+z
    def box(u,t,z,width,depth,height,tint,family,bevel=.001):
        m.box(*p(u,t,z),width,depth,height,tint,family,bevel,rot)
    lid = min(.037,h*.17)
    paper = 'kraft' if paint=='#b88c59' else 'giftwrap'
    box(0,0,(h-.003)*.5,w,d,h-.003,paint,paper,.003)
    box(0,0,h-lid*.5,w+.005,d+.005,lid,paint,paper,.002)
    _form(m,'gift_foil',p(0,0,h*.5),(w,d,h),GOLD if index%2==0 else IVORY,'metal',rot)
    box(0,0,h*.5+.0015,.033,d+.008,h+.003,ribbon,'satin',.0016)
    box(0,0,h*.5+.0025,w+.008,.033,h+.005,ribbon,'satin',.0016)
    for side in (-1,1):
        box(.013*side,-d*.5-.0044,h*.5,.0018,.001,h,GOLD,'metal')
        box(.013*side,0,h+.0035,.0018,d+.008,.001,GOLD,'metal')
        if m.detail:
            box(0,.013*side,h+.0055,w+.008,.0018,.001,GOLD,'metal')
            for k in (-1,1):
                box(k*(w*.5+.0044),.013*side,h*.5,.001,.0018,h,GOLD,'metal')
    _form(m,'gift_loops',p(0,0,h+.024),(min(w*.8,.193),min(d*.82,.165),.043),
          ribbon,'satin',(0,0,angle+index*8))
    m.oval(*p(0,0,h+.023),.042,.036,.036,ribbon,'satin',rot)
    if m.detail:
        # A folded paper edge reaching the skirt of the lid.
        for sign in (-1,1):
            box(sign*(w*.5+.0028),0,h-lid+.004,.0009,d+.004,.0014,GOLD,'metal')
            box(0,sign*(d*.5+.0028),h-lid+.004,w+.004,.0009,.0014,GOLD,'metal')
    if m.detail and index%3 != 2:
        # Manila stock, punched eyelet and a small wax seal.
        side = -1 if index%2 else 1
        location = p(.049*side,-d*.5-.006,h-.049)
        m.box(*location,.042,.0018,.067,IVORY,'kraft',.0007,(0,-19*side,angle))
        m.rod(p(.001,-d*.5-.005,h),p(.041*side,-d*.5-.008,h-.025),.0018,BRASS,'fabric')
        for u,z,dia,tint,family in ((.041,h-.025,.007,BRASS,'metal'),
                                     (.041,h-.025,.003,INK,'felt'),
                                     (.053,h-.059,.019,'#8c2432','wax'),
                                     (.053,h-.059,.012,'#ad3540','wax')):
            m.drum(*p(u*side,-d*.5-.008-.000006/dia,z),dia,dia,.002,tint,family,rot=(90,0,angle))


def gifts(m,kind,color):
    for index,(x,y,w,d,h,wrap,ribbon) in enumerate((
            (-.17,.067,.38,.34,.385,color,GOLD),
            (.20,.054,.32,.31,.253,'#1c493b',IVORY),
            (-.021,-.18,.292,.117,.155,IVORY,color))):
        parcel(m,x,y,0,w,d,h,0,wrap,ribbon,index)


# Profiles of the carved wooden figure, in fractions of the maximum diameter.
# Shoulder, waist, rim and cheek transitions are turned on the same axis.
_LATHE = {
    'guard_plinth': ((0,.93),(.04,.99),(.17,1),(.27,.985),(.35,.89),(.41,.85),
                     (.63,.85),(.75,.93),(.83,.94),(.95,.92),(1,.88)),
    'guard_tunic': ((0,.96),(.01,1),(.07,1),(.21,.865),(.29,.846),(.63,.932),
                    (.81,1),(.91,.98),(.95,.91),(1,.72)),
    'guard_face': ((0,.74),(.044,.86),(.12,.918),(.23,.95),(.45,.996),(.55,1),
                   (.79,.98),(.94,.947),(1,.79)),
    'guard_shako': ((0,.84),(.02,.87),(.15,.876),(.79,.973),(.84,.995),
                    (.92,1),(.97,.988),(1,.942)),
    'guard_sleeve': ((0,.97),(.08,.98),(.17,.84),(.46,.81),(.69,.915),(.82,.97),(.93,1),(1,.85)),
    'guard_sole': ((0,.97),(.13,.989),(.32,1),(.82,.992),(1,.965)),
    'guard_boot': ((0,.83),(.05,.89),(.29,.87),(.37,.8),(.76,.933),(.8,1),(.93,1),(1,.953)),
}


def _turned(name,w,d,h,draft):
    v,f = [],[]
    steps = 20 if draft else 72
    profile = _LATHE[name]
    rows = []
    for z,r in (profile if draft else _soften(profile,2)):
        row = []
        for i in range(steps):
            a = tau*i/steps
            x,y = r*sin(a)*w/2,-r*cos(a)*d/2
            if name == 'guard_face':
                # Cut a flat mortise for the hinged jaw and the upper incisors.
                recess = max(0,min(1,(.47-z)*12))
                y += max(0,-34-y)*recess
            row.append((x,y,(z-.5)*h))
        rows.append(row)
    _sweep(v,f,rows)
    return v,f


def _whiskers(name,draft):
    """Turned-up moustache, arched brows and the brush strokes framing each eye."""
    v,f = [],[]
    for side in (-1,1):
        if name=='guard_moustache':
            strokes = ((2,-51,-1,1.2),(6,-52,2,5),(12,-52,1,6),(20,-50,-3,5.6),
                       (28,-47,-3.6,4.7),(34,-43,-1,3.4),(37,-40,4,2.4),
                       (36,-40,8,1.44),(32,-42,9,.91),(30,-43,6,.34))
            if not draft:
                strokes = _soften(strokes,2)
            _cord(v,f,[(side*x,y,z,r) for x,y,z,r in strokes],7 if draft else 16)
        else:
            for path in (((7,-46,-4,1),(12,-44,-1,2.9),(20,-40,3,3.3),(28,-36,3,2),
                          (34,-31,.1,.36)),
                         ((10,-45,-14,.42),(16,-44,-10,1.2),(23,-41,-9,1.12),
                          (29,-37,-11,1.04),(33,-34,-11,.36))):
                strokes = path if draft else _soften(path,2)
                _cord(v,f,[(side*x,y,z,r) for x,y,z,r in strokes],5 if draft else 12)
    return v,f


def _hair(name,draft):
    """Short curls around the nape, and a combed, pointed tuft on the jaw."""
    v,f = [],[]
    beard = name=='guard_beard'
    count = (10 if beard else 22) if draft else (54 if beard else 126)
    steps = 6 if draft else 16
    for i in range(count):
        u = 2*((i*.61803398875)%1)-1
        path = []
        for j in range(steps+1):
            t = j/steps
            wave = sin(8*t+4*u)+.52*sin(11*t+31*i)
            if beard:
                x = u*(16+6*sin(pi*t)-9*t**2)+1.8*wave
                y = 3*cos(17*i)-5*sin(pi*t*.94)+1.8*wave
                z = 25-(49-14*u*u+2.5*cos(35*i))*t
            else:
                a = pi+1.97*u+.045*wave
                radius = 49+8*t+3.1*sin(17*i)+3.7*wave
                x,y = radius*sin(a),-radius*cos(a)
                z = 53-t*(100-13*abs(u)+6*cos(17*i))
            r = (4.7 if draft else 2.52)*(.82+.22*sin(17*i))*(1-.946*t**5)
            path.append((x,y,z,r))
        _cord(v,f,path,4 if draft else 7)
    return v,f


def _frogs(draft):
    """Four knotted rows of gold soutache braid, following the carved coat."""
    v,f = [],[]
    for k in range(4):
        z = -30+20*k
        radius = 37+1.63*k
        for side in (-1,1):
            path = []
            n = 6 if draft else 20
            for j in range(n+1):
                t = j/n
                x = 26*t
                y = -(radius+1.9)*sqrt(1-(x/(47+1.6*k))**2)
                path.append((side*x,y,z-6*sin(1.58*(1-t)),1.74))
            _cord(v,f,path,4 if draft else 8)
        if not draft:
            for side in (-1,1):
                x = 12
                y = -(radius+2.73)*sqrt(1-(x/(47+1.6*k))**2)
                path = [(side*(x+4*cos(a)),y+cos(a),z-6+3.1*sin(a),.91)
                        for a in (tau*j/18 for j in range(18))]
                _cord(v,f,path,7,True)
    return v,f


def _aiguillette(draft):
    v,f = [],[]
    for k in range(2):
        n = 16 if draft else 52
        path = []
        for j in range(n+1):
            t = 2*j/n-1
            x = 52*t
            y = -57*sqrt(1-(x/60)**2)
            z = -11+23*t*t+5.4*k
            path.append((x,y,z,1.79))
        _cord(v,f,path,5 if draft else 10)
    return v,f


def _emblem(w,d,h):
    """Pressed brass star with a crest down every point."""
    v,f = [(0,-d*.52,0),(0,d*.25,0)],[]
    for k in range(24):
        a = tau*k/24
        r = .47 if k%2==0 else .27
        v.append((w*r*sin(a),d*(.22 if k%2 else 0.),h*r*cos(a)))
        f.extend(((0,2+(k+1)%24,2+k),(1,2+k,2+(k+1)%24)))
    return v,f,[False]*len(f)


def nutcracker(m,kind,color):
    dark = '#191a24'
    red = '#9e252d'
    peach = '#e0ad7e'
    _form(m,'guard_plinth',(0,0,12),(150,150,24),color,'lacquer')
    for z,w,h,tint in ((3,150,3,INK),(8,138,2,GOLD),(12,130,6,dark),(19,142,3,GOLD)):
        m.drum(0,0,z*.001,w*.001,w*.001,h*.001,tint,'metal' if tint==GOLD else 'lacquer')
    _form(m,'guard_tunic',(0,0,208),(103,87,137),color,'lacquer')
    m.drum(0,0,.143,.104,.088,.005,GOLD,'metal')
    m.drum(0,0,.176,.092,.078,.022,INK,'leather')
    m.box(0,-.04,.176,.032,.007,.021,GOLD,'metal',.002)
    m.box(0,-.044,.176,.022,.003,.012,INK,'lacquer',.001)
    m.box(.005,-.046,.176,.015,.002,.003,GOLD,'metal',.0005)
    m.drum(0,0,.273,.09,.08,.015,dark,'lacquer')
    m.drum(0,0,.279,.091,.081,.005,GOLD,'metal')
    # The long lever is mortised in the back of the coat and pivots at the ears.
    m.box(0,.051,.25,.032,.022,.144,color,'lacquer',.004,(-8,0,0))
    _form(m,'guard_braid',(0,0,228),(55,87,69),GOLD,'metal')
    for side in (-1,1):
        x = .025*side
        m.drum(x,0,.122,.044,.045,.048,IVORY,'lacquer',.958)
        _form(m,'guard_boot',(x*1000,0,66),(46,47,83),dark,'lacquer')
        _form(m,'guard_sole',(x*1000,-17,29),(46,90,10),INK,'leather')
        m.oval(x,-.022,.043,.046,.082,.033,dark,'lacquer')
        for z,h,w in ((.1,.007,.047),(.056,.004,.04)):
            m.drum(x,0,z,w,w+.001,h,GOLD,'metal')
        m.box(x,-.027,.052,.016,.008,.008,GOLD,'metal',.0015)
        # Sleeves, epaulettes and gloves.
        u = .064*side
        _form(m,'guard_sleeve',(u*1000,0,219),(36,37,95),color,'lacquer')
        m.drum(u,0,.181,.036,.037,.02,dark,'lacquer')
        for z in (.173,.19):
            m.drum(u,0,z,.037,.038,.004,GOLD,'metal')
        m.oval(u,0,.157,.033,.036,.04,peach,'lacquer')
        m.oval(u-side*.011,-.014,.16,.014,.018,.021,peach,'lacquer',(0,-26*side,0))
        m.oval(u,0,.264,.046,.05,.024,GOLD,'metal')
        m.drum(u,0,.26,.046,.048,.007,BRASS,'metal')
        fringes = 18 if m.detail else 7
        for k in range(fringes):
            a = tau*k/fringes
            m.drum(u+.019*cos(a),.021*sin(a),.249,.005,.005,.018,GOLD,'metal',1.18)
        for i in range(4):
            m.oval(x,-(.033+.00145*i),.198+.02*i,.011,.009,.011,GOLD,'metal')
        if m.detail:
            for j in range(4):
                m.drum(x+side*.012,-.016,.061+j*.01,.004,.004,.004,BRASS,'metal',rot=(90,0,0))
            m.rod((u,-.016,.19),(u,-.017,.24),.0024,GOLD,'metal')
            m.rod((u,-.018,.232),(u+side*.013,-.012,.221),.003,GOLD,'metal')
            m.rod((u,-.018,.232),(u-side*.013,-.012,.221),.003,GOLD,'metal')
    # A brass-tipped parade baton rests beside the right boot.
    m.drum(.064,-.018,.122,.007,.007,.206,'#52291a','lacquer')
    for z in (.027,.13,.186,.216):
        m.drum(.064,-.018,z,.01,.01,.009,GOLD,'metal')
    m.oval(.064,-.018,.226,.02,.02,.023,GOLD,'metal')
    _guard_head(m,peach,dark,color,red)


def _guard_head(m,peach,dark,color,red):
    _form(m,'guard_face',(0,0,325),(94,92,96),peach,'lacquer')
    _form(m,'guard_locks',(0,0,309),(123,120,106),IVORY,'felt')
    # A soft backing beneath the curled side locks hides the lever pin.
    for side in (-1,1):
        m.oval(side*.048,.001,.315,.019,.043,.086,'#cbb99d','felt')
    m.box(0,-.036,.301,.04,.011,.036,INK,'lacquer',.002)
    m.box(0,-.041,.29,.035,.01,.022,red,'lacquer',.002)
    for z,y in ((.298,-.047),(.309,-.046)):
        for j in range(6):
            m.box((j-2.5)*.0056,y,z,.0052,.004,.007,IVORY,'lacquer',.0008)
    _form(m,'guard_beard',(0,-48,260),(42,16,52),IVORY,'felt')
    _form(m,'guard_moustache',(0,0,318),(78,110,18),INK,'felt')
    _form(m,'guard_brows',(0,0,351),(69,94,22),INK,'lacquer')
    # Fine painted irises, catchlights and blushed cheeks on the curved face.
    for s in (-1,1):
        m.oval(s*.021,-.04,.337,.024,.0065,.014,IVORY,'lacquer',(0,0,27*s))
        m.oval(s*.019,-.043,.337,.011,.004,.012,'#3e6263','lacquer',(0,0,24*s))
        m.oval(s*.019,-.044,.337,.0065,.004,.008,INK,'lacquer',(0,0,24*s))
        m.oval(s*.019-.0012,-.046,.339,.0023,.002,.0023,'#fffcdf','paint')
        m.oval(s*.031,-.034,.325,.014,.003,.01,'#c86f52','lacquer',(0,0,42*s))
        m.oval(s*.045,-.014,.327,.012,.014,.022,peach,'lacquer')
    m.oval(0,-.049,.328,.016,.023,.027,'#d49166','lacquer',(-18,0,0))
    _form(m,'guard_shako',(0,0,409),(125,121,101),dark,'lacquer')
    m.oval(0,-.041,.36,.106,.06,.009,INK,'lacquer')
    for z,w,h,tint in ((.365,.11,.009,GOLD),(.376,.112,.01,color),
                       (.383,.114,.003,GOLD),(.442,.124,.004,GOLD),
                       (.45,.125,.011,color),(.457,.123,.005,GOLD)):
        m.drum(0,0,z,w,w-.002,h,tint,'metal' if tint==GOLD else 'lacquer')
    _form(m,'guard_chain',(0,0,404),(104,114,33),GOLD,'metal')
    _form(m,'guard_badge',(0,-60,415),(45,8,46),GOLD,'metal')
    m.drum(0,-.064,.415,.02,.02,.005,BRASS,'metal',rot=(90,0,0))
    m.oval(0,-.067,.415,.014,.009,.017,red,'ceramic')
    if m.detail:
        for s in (-1,1):
            m.oval(s*.052,-.027,.416,.011,.011,.011,GOLD,'metal')
        for j in range(28):
            a = j*tau/28
            m.box(.062*sin(a),-.061*cos(a),.45,.005,.002,.005,
                  GOLD,'metal',.0004,(0,45,360*j/28))


# The snowman is a sewn mantel doll. Deform the courses of the felt shell,
# then evaluate the same surface for the thread, buttons and scarf tails.
_SNOW_PROFILE = _soften(((0,114),(9,152),(42,179),(123,197),(191,193),(263,174),
                         (307,133),(322,120),(340,147),(384,158),(447,153),
                         (503,124),(529,98),(536,90),(555,99),(594,116),
                         (641,118),(679,102),(702,74),(721,25)),3)
_SNOW_Z = [p[0] for p in _SNOW_PROFILE]


def _felt(a,z,lift=0):
    i = max(1,min(len(_SNOW_Z)-1,bisect(_SNOW_Z,z)))
    t = (z-_SNOW_Z[i-1])/(_SNOW_Z[i]-_SNOW_Z[i-1])
    r = (1-t)*_SNOW_PROFILE[i-1][1]+t*_SNOW_PROFILE[i][1]
    b = a+z*.00025
    r += (2.5*sin(6*b)+1.8*sin(11*a+.028*z)-3.4*cos(4*b)**10)+lift
    return (r*sin(a)-.04*max(z-327,0),-.96*r*cos(a),z-360.5)


def _doll(draft):
    v,f = [],[]
    n = 48 if draft else 120
    heights = _SNOW_Z[::4]+[_SNOW_Z[-1]] if draft else _SNOW_Z
    _sweep(v,f,[[_felt(i*tau/n,z) for i in range(n)] for z in heights])
    return v,f


def _darts(draft):
    v,f = [],[]
    for j in range(8):
        for z in range(14,688,14 if draft else 10):
            a = pi/4*j-z*.00025
            path = [(*_felt(a+u*.021,z+u*1.9,.85),1.32) for u in (-1,0,1)]
            _cord(v,f,path,3 if draft else 5)
    return v,f


def _muffler(name,draft):
    v,f = [],[]
    n = 36 if draft else 100
    stripes = name=='muffler_stripes'
    if not stripes:
        rows = []
        for z,r in ((-33,114),(-29,128),(-22,136),(-6,132),(5,135),
                    (13,127),(28,129),(37,119),(38,111),(32,103),(-19,96)):
            row = []
            for i in range(n):
                a = tau*i/n
                radius = r+1.8*cos(8*a+.16*z)
                row.append((radius*sin(a)-8,-.975*radius*cos(a),
                            z+8*sin(a-.04*z)+3*cos(4*a)))
            rows.append(row)
        _sweep(v,f,rows,True)
    steps = 24 if draft else 72
    for side in (-1,1):
        end = 356 if side>0 else 295
        def point(t,u,lift):
            z = 547+(end-547)*t+6*u*t
            a = -.4-.073*sin(7*t)+.15*side*t+.205*u
            drape = 9+7*cos(6*u+5*t)+(19 if side>0 else 9)*(1-t)+34*(1-t)**8
            x,y,_ = _felt(a,z,drape+lift)
            return x,y,z-542
        if stripes:
            for b,width in ((.776,.026),(.854,.072),(.936,.017)):
                _strip(v,f,[[point(b-t*width,2*j/12-1,6.7)
                             for j in range(13)] for t in (-.5,0,.5)])
        else:
            rows = []
            for j in range(steps+1):
                t = 1-j/steps
                rows.append([point(t,sin(a),5*cos(a)) for a in
                             (k*tau/(n//3) for k in range(n//3))])
            _sweep(v,f,rows)
            for k in range(13):
                x,y,z = point(1,k/6-1,0)
                _cord(v,f,[(x+4*sin(.34*j+k),y-6*sin(.45*j),z-j*(6+sin(k)),2.2) for j in range(6)],
                      4 if draft else 7)
    return v,f


def _brim(draft):
    v,f = [],[]
    rows = []
    for r,z in ((90,-8),(133,-8),(141,-5),(143,0),(141,5),(133,8),(90,8)):
        n = 36 if draft else 124
        rows.append([(r*sin(a),-r*cos(a),z+(r/143)**3*(5+4*sin(a)-8*cos(2*a)))
                     for a in (i*tau/n for i in range(n))])
    _sweep(v,f,rows,True)
    return v,f


def _twigs(draft):
    v,f = [],[]
    for side in (-1,1):
        for points in (((109,1,0,13),(153,8,18,11),(178,12,47,9),(205,14,55,8),
                        (242,8,78,6),(250,9,92,5)),
                       ((202,14,54,6),(206,7,87,5),(201,5,115,3)),
                       ((179,11,47,7),(185,-15,58,5),(183,-32,73,4)),
                       ((228,11,70,5),(244,7,65,4),(259,12,67,3))):
            _cord(v,f,[(x*side,y,z+(12 if side>0 else 0),r)
                       for x,y,z,r in (points if draft else _soften(points,2))],6 if draft else 12)
    return v,f


def snowman(m,kind,color):
    _form(m,'felt_doll',(0,0,360.5),(396,386,721),'#ebe5d7','felt')
    if m.detail:
        _form(m,'doll_stitches',(0,0,360.5),(396,386,721),'#bfb7a8','fabric')
    _form(m,'twig_pair',(0,0,403),(520,60,135),'#633a27','wood')
    _form(m,'muffler',(0,0,542),(285,367,320),color,'knit')
    _form(m,'muffler_stripes',(0,0,542),(285,367,320),IVORY,'knit')
    for a in (-.37,.37):
        x,y,_ = _felt(a,636)
        m.oval(x*.001,y*.001,.636,.017,.016,.02,INK,'lacquer')
    for i in range(-3,4):
        z = 580+1.7*i*i
        x,y,_ = _felt(i*.127,z)
        m.oval(x*.001,y*.001,z*.001,.008,.008,.008,INK,'felt')
    m.rod((-.013,-.099,.611),(.021,-.196,.601),.035,'#c76032','felt',.09)
    for i,z in enumerate((177,259,374,441)):
        x,y,_ = _felt(.137+.036*sin(i),z,4)
        x,y = x*.001,y*.001
        m.drum(x,y,z*.001,.031,.031,.011,'#4e2f22','wood',1,.003,(90,0,8))
        m.drum(x+.0006,y-.005,z*.001,.023,.023,.003,'#785138','wood',rot=(90,0,8))
        if m.detail:
            for side in (-1,1):
                m.rod((x-.005,y-.007,z*.001+side*.005),(x+.005,y-.007,z*.001-side*.005),
                      .0022,IVORY,'knit')
    tilt = (0,-6,0)
    _form(m,'hat_brim',(-16,0,689),(286,286,36),INK,'felt',tilt)
    m.drum(-.023,0,.751,.179,.179,.128,INK,'felt',1.13,.009,tilt)
    m.drum(-.018,0,.712,.188,.188,.033,color,'satin',1.03,.002,tilt)
    if m.detail:
        m.drum(-.019,0,.726,.193,.193,.004,BRASS,'satin',rot=tilt)
    for i in range(3):
        _form(m,'holly',(48,-84,737),(39,14,91),'#30533c','leaf',(-8,63*i-27,9))
        m.oval(.041+.015*cos(i*tau/3),-.09,.716+.014*sin(i*tau/3),.021,.021,.021,
               '#9f1932','ceramic')


SHAPES = (*_LATHE,
          'felt_doll','doll_stitches','muffler','muffler_stripes','twig_pair','hat_brim',
          'guard_badge','guard_chain','guard_braid','guard_locks','guard_beard','guard_brows','guard_moustache',
          'sock_cables','sock_gold','sock_star','sock_loop','sock_patches','gift_loops','gift_foil')


def mesh(shape,size,draft=False):
    w,d,h = (1000*k for k in size)
    if shape == 'felt_doll':
        result = _doll(draft)
    elif shape == 'doll_stitches':
        result = _darts(draft)
    elif shape in ('muffler','muffler_stripes'):
        result = _muffler(shape,draft)
    elif shape == 'twig_pair':
        result = _twigs(draft)
    elif shape == 'hat_brim':
        result = _brim(draft)
    elif shape in _LATHE:
        result = _turned(shape,w,d,h,draft)
    elif shape == 'guard_badge':
        result = _emblem(w,d,h)
    elif shape == 'guard_chain':
        result = _aiguillette(draft)
    elif shape == 'guard_braid':
        result = _frogs(draft)
    elif shape in ('guard_locks','guard_beard'):
        result = _hair(shape,draft)
    elif shape in ('guard_brows','guard_moustache'):
        result = _whiskers(shape,draft)
    elif shape == 'gift_loops':
        result = _bow(w,d,h,draft)
    elif shape == 'gift_foil':
        result = _foil(w,d,h,draft)
    elif shape == 'ribbed_cuff':
        result = _cuff(draft)
    elif shape == 'sock_loop':
        result = _loop(draft)
    elif shape in ('sock_star','sock_cables','sock_gold','sock_patches','stocking'):
        result = _sock(shape,draft)
    else:
        raise KeyError(shape)
    v,f,*extra = result
    return [(x*.001,y*.001,z*.001) for x,y,z in v],f,*extra
