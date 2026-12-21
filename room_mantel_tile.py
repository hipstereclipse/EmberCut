"""Relief tiles, leaded panels and radiating faience around the room firebox."""
from math import cos, pi, sin, sqrt
from random import Random

SHAPES = ('mantel_leaf', 'mantel_console', 'mantel_star', 'mantel_cross',
          'mantel_ogee', 'mantel_inner', 'mantel_outer', 'mantel_lip',
          'mantel_fan0', 'mantel_fan1', 'mantel_fan2')

BRONZE = '#77532f'
GOLD = '#ab854e'
IRON = '#292628'
ARCH = 1.638
SPANDREL = 1.722


def _sweep(out, rows, curved=()):
    """Close a series of convex rings, ordered anticlockwise looking back along the path."""
    v, f, smooth = out
    start = len(v)
    n = len(rows[0])
    for j,row in enumerate(rows):
        end = len(v)
        v.extend(row)
        if j:
            for i in range(n):
                a,b = end+i, end+(i+1)%n
                f.extend(((a-n,b-n,b), (a-n,b,a)))
                smooth.extend((i in curved,)*2)
    for i in range(1,n-1):
        f.extend(((start,start+i+1,start+i), (end,end+i,end+i+1)))
        smooth.extend((False,False))


def _zellige(out, size, star):
    """A pair of interlocking eight-point tiles. Small bevels catch the glaze."""
    w,d,h = size
    v,f,smooth = out
    a = sqrt(.125)
    b = .5-a
    quadrant = ((.5,0), (a,b), (a,a), (b,a)) if star else (
               (.5,0), (a,b), (b,b), (b,a))
    outline = []
    for _ in range(4):
        outline.extend(quadrant)
        quadrant = [(-z,x) for x,z in quadrant]
    n = len(outline)
    for j,(r,y) in enumerate(((.99,.5),(1,-.22),(.967,-.45),(.91,-.50))):
        offset = len(v)
        v.extend((x*w*r,y*d,z*h*r) for x,z in outline)
        if j:
            for i in range(n):
                p,q = offset+i,offset+(i+1)%n
                f.extend(((p-n,q-n,q),(p-n,q,p)))
                smooth.extend((False,False))
    for i in range(n):
        k = (i+1)%n
        f.extend(((4*n,k,i), (4*n+1,offset+i,offset+k)))
        smooth.extend((False,False))
    v.extend(((0,.5*d,0),(0,-.5*d,0)))


def _arch(out, shape, size, draft):
    # Each ring springs from the same joint as the last pair of wall tiles.
    # Map the grout as well as the crowns onto the curve so there are no
    # rectangular overlaps between neighbours on the steeper haunches.
    w,d,h = size
    span = w*ARCH/SPANDREL if shape=='mantel_ogee' else w

    def rib(t,r):
        u = abs(t)
        rise = .4*(1-u)**5 + .6*(1-u**3)
        x = .5*span*t*(.644+.356*r)
        z = h*((.584+.416*r)*rise-.5)
        return x,z

    def band(left,right,lo,hi,n):
        rows = []
        for i in range(n+1):
            t = left + (right-left)*i/n
            x,z = rib(t,lo)
            X,Z = rib(t,hi) if hi is not None else (x,.5*h)
            rows.append(((x,-d/2,z),(x,d/2,z),(X,d/2,Z),(X,-d/2,Z)))
        if hi is None:
            # Run the stone facing out to both edges in one piece.
            rows.insert(0,[(-w/2,y,z) for _,y,z in rows[0]])
            rows.append([(w/2,y,z) for _,y,z in rows[-1]])
        _sweep(out,rows,(0,2))

    if shape.startswith('mantel_fan'):
        # Roll the front face over each edge of the cut ceramic. The inset
        # and slight cupping vary independently from the joints in the arch.
        n = 3 if draft else 9
        for j in range(int(shape[-1]),24,3):
            rows = []
            stations = (0,.03,*(.083+.834*i/n for i in range(n+1)),.97,1)
            for k in stations:
                t = (j-11.98+.96*k)/12
                x,z = rib(t,.095)
                X,Z = rib(t,.868)
                face = -.483 + .017*cos(j*7.3) + .046*(2*k-1)**24
                rows.append([(x+(X-x)*u, y*d, z+(Z-z)*u) for u,y in (
                    (0,face+.055),(0,.5),(1,.5),(1,face+.055),
                    (.995,face+.018),(.981,face+.004),(.5,face),
                    (.019,face+.004),(.005,face+.018))])
            _sweep(out,rows,(0,2,3,4,5,6,7,8))
    else:
        lo,hi = {'mantel_ogee':(0,None),'mantel_inner':(.015,.075),
                 'mantel_outer':(.89,1.),'mantel_lip':(.92,.945)}[shape]
        band(-1,1,lo,hi,72 if draft else 216)


def mesh(shape, size, draft=False):
    w,d,h = size
    out = [],[],[]
    if shape == 'mantel_leaf':
        # A pressed ceramic petal with a lifted central vein.
        rows = []
        steps = 7 if draft else 18
        for i in range(steps+1):
            t = i/steps
            a = .04+.96*sin(pi*t**1.32)**.77
            curl = min(.46,max(0,(h/w-3)*.18))*(1-a)*sin(2*pi*t)
            rows.append([((x*a+curl)*w,d*(.29*(1-a)+a*y),h*(t-.5)) for x,y in
                         ((-.5,.03),(-.32,-.224),(-.06,-.458),(0,-.5),
                          (.06,-.458),(.32,-.224),(.5,.03),(0,.48))])
        _sweep(out,rows,(0,1,4,5))
    elif shape == 'mantel_console':
        rows = []
        steps = 15 if draft else 48
        for i in range(steps+1):
            t = i/steps
            r = .17+.21*t+.62*t**6
            x = w*(.5-.11*sin(pi*t))
            y = d*(.5-r)
            z = h*(t-.5)
            rows.append(((-x+.009,y,z),(x-.009,y,z),(x,y+.009,z),
                         (x,.5*d,z),(-x,.5*d,z),(-x,y+.009,z)))
        _sweep(out,rows,(0,1,2,4,5))
    elif shape in ('mantel_star','mantel_cross'):
        _zellige(out,size,shape=='mantel_star')
    else:
        _arch(out,shape,size,draft)
    return out


def _part(m, shape, pos, size, color, surface='ceramic', angle=0):
    m.items.append((shape,pos,size,color,surface,(0,angle,0),0.,1.))


def _tone(c, factor):
    return '#' + bytes(min(255,round(v*factor)) for v in bytes.fromhex(c[1:])).hex()


def _reveal(m, front, top=.903):
    """A continuous cast iron return from the metal liner to the ceramic jamb."""
    for s in (-1,1):
        m.box(s*.531,(front-.16)/2,.486,.022,-.16-front,.79,IRON,'metal')
        m.box(s*.537,front,.496,.007,.012,.792,BRONZE,'metal',.002)
    m.box(0,(front-.16)/2,(top+.881)/2,1.084,-.16-front,top-.881,IRON,'metal')


def _tulip(m,x,z):
    # The stem runs across two tiles. The broad leaves, inner shoots and
    # petals overlap by a millimetre or two like applied slip on a mould.
    m.box(x,-.242,z-.026,.004,.005,.203,'#697857','ceramic',.002)
    for side in (-1,1):
        for dx,dz,length,angle,glaze in ((.024,-.058,.137,20,'#698675'),
                                         (.013,-.014,.097,15,'#849165')):
            _part(m,'mantel_leaf',(x+side*dx,-.243,z+dz),
                  (.019,.009,length),glaze,angle=side*angle)
        _part(m,'mantel_leaf',(x+side*.019,-.243,z+.077),
              (.027,.011,.083),'#b8a576',angle=side*28)
        _part(m,'mantel_leaf',(x+side*.023,-.243,z+.038),
              (.013,.009,.061),'#7d8a61',angle=side*45)
    _part(m,'mantel_leaf',(x,-.244,z+.084),(.028,.011,.088),'#a57c4d')
    _part(m,'mantel_leaf',(x,-.246,z+.047),(.036,.01,.024),'#708359')


def _rosette(m,x,z):
    # A second, slightly darker ring lies under the tips of the petals.
    for j in range(8):
        a = j*pi/4
        radius = .024 if j%2 else .031
        _part(m,'mantel_leaf',(x+radius*sin(a),-.2425-j%2*.001,z+radius*cos(a)),
              (.025,.009,.044 if j%2 else .05),'#a3a27b' if j%2 else '#738972',angle=45*j)
    m.drum(x,-.246,z,.031,.026,.012,'#a47a49','ceramic',rot=(90,0,0))
    m.oval(x,-.252,z,.016,.006,.016,'#c0995c','ceramic')


def oak(m,c):
    """Quarter-sawn surround with a run of raised, slip-coloured tulip tiles."""
    _reveal(m,-.242)
    dark = _tone(c,.64)
    glaze = ('#365247','#3a554b','#344d42','#395247')
    for s in (-1,1):
        x = s*.606
        m.box(x,.074,.564,.141,.596,.944,'#928766','limestone')
        for i in range(7):
            m.box(x,-.226,.1575+.135*i,.132,.031,.132,glaze[i%4],'ceramic',.006)
        for z in (.101,.895):
            m.box(x,-.243,z,.109,.006,.003,'#80916c','ceramic',.001)
        for i in range(3):
            _tulip(m,x,.225+.27*i)
        m.box(.675*s,-.244,.563,.009,.023,.942,GOLD,'metal')
        # Wide stiles rise out of a panelled foot, then flare to support the shelf.
        p = .766*s
        m.box(p,.053,.646,.176,.642,.944,c,'wood',.012)
        # A fielded return, seen from the side of the chimney breast.
        m.box(.854*s,.057,.646,.013,.52,.737,dark,'wood',.006)
        m.box(.859*s,.057,.646,.019,.485,.692,c,'wood',.008)
        m.box(p,-.267,.595,.139,.026,.695,dark,'wood',.008)
        m.box(p,-.28,.595,.108,.021,.662,c,'wood',.008)
        for dx in (-.068,.068):
            m.drum(p+dx,-.284,.593,.016,.019,.693,c)
        m.box(p,.034,.154,.21,.678,.128,dark,'wood',.006)
        m.box(p,-.305,.166,.195,.01,.088,c,'wood',.004)
        m.box(p,.033,.239,.217,.684,.047,c,'wood',.012)
        m.box(p,-.273,.929,.181,.069,.056,dark,'wood',.009)
        _part(m,'mantel_console',(p,-.302,1.067),(.15,.11,.282),c,'wood')
        for i in (-1,1):
            m.drum(p+.039*i,-.301,.928,.012,.012,.02,BRONZE,'metal',rot=(90,0,0))
        m.box(p,-.291,1.208,.196,.139,.045,dark,'wood',.008)
    m.box(0,.076,.971,1.072,.598,.136,'#928766','limestone')
    for j in range(-3,4):
        m.box(.1535*j,-.226,.9675,.1505,.031,.132,glaze[j%4],'ceramic',.006)
    for x in (-.606,-.307,0,.307,.606):
        _rosette(m,x,.9675)
    m.box(0,.056,1.115,1.71,.639,.16,c,'wood',.009)
    m.box(0,-.261,1.118,1.324,.031,.094,dark,'wood',.006)
    m.box(0,-.274,1.118,1.293,.028,.068,c,'wood',.006)
    for s in (-1,1):
        m.box(0,-.288,1.118+s*.023,1.269,.005,.004,BRONZE,'metal',.001)
    m.box(0,.046,1.207,1.745,.656,.048,dark,'wood',.008)
    m.box(0,.029,1.242,1.793,.691,.032,c,'wood',.009)
    return c,'wood'


def prairie(m,c):
    """Interlocked walnut beams, burnished copper rails and a leaded glass clerestory."""
    _reveal(m,-.249)
    copper = '#a27450'
    dark = _tone(c,.57)
    tile = ('#535b4c','#4b5449','#596151','#545d50')
    amber,cream,olive = '#ae7946','#b7a882','#747956'
    rng = Random(134)
    for s in (-1,1):
        m.box(.7*s,.082,.56,.316,.581,.86,'#302826','slate')
        for j in range(10):
            m.box(.701*s,.064,.131+j*.081,.326,.61,.078,tile[j%4],'ceramic',.0035)
        p = .779*s
        m.box(p,-.25,.575,.151,.063,.767,dark,'wood',.006)
        m.box(p,-.28,.591,.117,.048,.793,c,'wood',.006)
        for dx in (-.038,.038):
            m.box(p+dx,-.305,.563,.008,.009,.793,copper,'metal',.002)
        m.box(.711*s,.021,.155,.343,.704,.13,c,'wood',.007)
        m.box(.711*s,.018,.222,.349,.713,.018,copper,'metal')
        m.box(.726*s,.028,.932,.351,.68,.064,c,'wood',.007)
        m.box(p,-.278,.898,.183,.097,.145,dark,'wood',.007)
        m.box(p,-.331,.898,.142,.016,.108,copper,'metal',.004)
        for dx in (-.049,.049):
            m.drum(p+dx,-.339,.898,.014,.014,.009,BRONZE,'metal',rot=(90,0,0))
            m.box(p+dx,-.3435,.898,.009,.001,.0017,IRON,'metal',.0004,
                  rot=(0,rng.uniform(-65,65),0))
        m.box(p,-.34,.898,.048,.014,.104,BRONZE,'metal',.003)
        m.box(p,-.347,.898,.027,.006,.082,copper,'metal',.002)
    m.box(0,.059,.932,1.093,.628,.064,dark,'wood',.004)
    # Copper cames rise between pairs of stepped, mirrored pieces of glass.
    m.box(0,.053,1.044,1.692,.643,.177,IRON,'metal')
    for s in (-1,1):
        m.box(.838*s,.034,1.046,.046,.673,.151,dark,'wood',.004)
    for j in range(-4,5):
        x = j*.182
        m.box(x,-.271,1.044,.008,.016,.151,copper,'metal',.001)
        for s in (-1,1):
            for dx,z,w,h,tint in ((.021,1.069,.028,.088,amber),(.021,.999,.028,.04,olive),
                                  (.063,1.076,.043,.074,olive),(.063,1.006,.043,.054,cream)):
                # Millimetre variations in glaze thickness break up reflections.
                m.box(x+dx*s,-.273+rng.uniform(-.001,.001),z,w,.023,h,
                      _tone(tint,rng.uniform(.93,1.06)),'ceramic',.0035,
                      rot=(rng.uniform(-.8,.8),0,rng.uniform(-1.2,1.2)))
            m.box(x+.021*s,-.275,1.022,.03,.016,.004,BRONZE,'metal',.001)
            m.box(x+.063*s,-.275,1.036,.045,.016,.004,BRONZE,'metal',.001)
    for z in (.968,1.127):
        m.box(0,.024,z,1.802,.704,.022,copper,'metal',.004)
    m.box(0,.012,1.166,1.855,.733,.063,c,'wood',.007)
    m.box(0,.056,1.228,1.65,.633,.06,dark,'wood')
    m.box(0,-.264,1.222,1.647,.012,.011,copper,'metal',.002)
    return c,'wood'


def lagoon(m,c):
    """A pointed arch with radial faience, star-and-cross zellige and cobalt borders."""
    _reveal(m,-.265,.897)
    cobalt = '#25434f'
    glaze = ('#306a6d','#417d78','#35656d')
    rng = Random(325)
    pitch = .091
    for s in (-1,1):
        m.box(.695*s,.077,.686,.33,.597,1.088,c,'limestone',.009)
        m.box(.675*s,-.232,.559,.296,.037,.642,cobalt,'ceramic',.003)
        m.box(.818*s,-.243,.559,.021,.062,.638,cobalt,'ceramic',.005)
        m.box(.818*s,-.274,.559,.004,.009,.641,GOLD,'metal')
        for j in range(7):
            z = .283+j*pitch
            for k in range(3):
                x = s*(.58+k*pitch)
                _part(m,'mantel_star',(x,-.251+rng.uniform(-.001,.001),z),
                      (.089,.015,.089),rng.choice(glaze))
                if j<6 and k<2:
                    _part(m,'mantel_cross',(x+s*pitch/2,-.251,z+pitch/2),
                          (.089,.015,.089),'#2e545c')
        m.box(s*.702,.047,.156,.345,.656,.132,c,'limestone',.012)
        for z in (.224,.873):
            m.box(s*.703,.054,z,.344,.641,.039,c,'limestone',.007)
            m.box(s*.695,-.25,z,.338,.05,.019,cobalt,'ceramic',.004)
            m.box(s*.695,-.275,z,.334,.009,.005,GOLD,'metal')
    m.box(0,.103,1.07,1.1,.54,.321,IRON,'metal')
    # A cast iron canopy lines the arch behind its brass lip.
    m.box(0,-.18,.983,1.047,.05,.201,'#302e2a','metal',.007)
    m.box(0,-.207,.904,1.041,.013,.013,IRON,'metal',.005)
    for x in (-.4,-.2,0,.2,.4):
        m.drum(x,-.206,.923,.013,.013,.008,'#4d453d','metal',rot=(90,0,0))
    height = .325
    for part,y,d,tint,surface in (
        ('ogee',-.19,.069,c,'limestone'),('inner',-.247,.051,GOLD,'metal'),
        ('outer',-.241,.055,cobalt,'ceramic'),('lip',-.269,.009,GOLD,'metal')):
        width = SPANDREL if part=='ogee' else ARCH
        _part(m,'mantel_'+part,(0,y,1.0445),(width,d,height),tint,surface)
    for i,tint in enumerate(glaze):
        _part(m,'mantel_fan'+str(i),(0,-.243,1.0445),(ARCH,.048,height),tint)
    m.box(0,.075,1.23,1.74,.603,.056,c,'limestone',.009)
    m.box(0,-.233,1.237,1.744,.024,.022,cobalt,'ceramic')
    return '#633f2d','wood'
