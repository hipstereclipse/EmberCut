"""Hand-set stone, riveted ironwork and gauged brickwork for the 3D fireplaces."""
from math import asin, cos, degrees, sin, sqrt
from random import Random

from room_mantel_relief import part


def _weather(color, factor, dust):
    # Mortar bloom and ash cool the colour of a fired brick or split stone.
    channels = bytes.fromhex(color[1:])
    gray = sum(channels)/3
    return '#' + bytes(min(255, round(((1-dust)*v+dust*gray)*factor)) for v in channels).hex()


def _beds():
    """Split stones along shared sloping beds. Each tuple gives the inner and
    outer heights of a joint and, optionally, the cut to the next course."""
    left = ((.09,.09), (.242,.218,.36,.58), (.348,.412), (.493,.526,.69,.52),
            (.61,.588), (.721,.804,.44,.32), (.896,.896))
    right = ((.09,.09,.48,.32), (.226,.273), (.371,.345,.43,.61), (.532,.489),
             (.605,.61,.38,.55), (.789,.726), (.896,.896))
    for side, beds in ((-1,left),(1,right)):
        def point(edge, t):
            return (side*(.525+.343*t), edge[0]+(edge[1]-edge[0])*t)
        for low, high in zip(beds, beds[1:]):
            cuts = [(0,0), low[2:], (1,1)] if len(low)>2 else [(0,0),(1,1)]
            for (a,b),(c,d) in zip(cuts,cuts[1:]):
                if side < 0:
                    a,b,c,d = c,d,a,b
                yield (point(low,a), point(low,c), point(high,d), point(high,b))
    # Split lintel. Wedge faces lean towards the central locking stone.
    edges = ((-.868,-.868),(-.568,-.61),(-.34,-.398),(-.104,-.156),
             (.104,.156),(.306,.361),(.582,.648),(.868,.868))
    for (x1,a),(x2,b) in zip(edges,edges[1:]):
        yield ((x1,.896),(x2,.896),(b,1.102),(a,1.102))


_ROCKS = {f'mantel_rubble_{i}': corners for i,corners in enumerate(_beds())}
# The short, cut bricks in the two spandrels are clipped to the same arch.
_CLOSERS = {f'mantel_closer_{side}_{i}': (side*a,side*b,low,high)
            for side in (-1,1)
            for i,(a,b,low,high) in enumerate(((.077,.188,1.105,1.173),
                                               (.194,.389,1.105,1.173),
                                               (.395,.53,1.105,1.173),
                                               (.431,.53,1.032,1.099)))}
SHAPES = (*_ROCKS, *_CLOSERS, 'mantel_stock', 'mantel_split', 'mantel_beam', 'mantel_gauged',
          'mantel_key', 'mantel_arch_bed', 'mantel_arch_trim')


def _bounds(corners):
    xs,zs = zip(*corners)
    return ((min(xs)+max(xs))/2, (min(zs)+max(zs))/2, max(xs)-min(xs), max(zs)-min(zs))


def _split(shape, size, draft):
    """Ring the face with chipped arrises, then turn the same edge around
    the block. Vary the split depth independently of the bedding planes."""
    w,d,h = size
    rng = Random(round(w*1e5)+317*round(d*1e6)+round(h*1e4))
    rough = {'mantel_beam':.006, 'mantel_stock':.004}.get(shape,min(.018, .17*h, .16*w))
    if shape in _ROCKS:
        outline = _ROCKS[shape]
        cx, cz, width, height = _bounds(outline)
        quad = [((x-cx)*w/width,(z-cz)*h/height) for x,z in outline]
    else:
        quad = [(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)]
    rim = []
    for (x,z),(x2,z2) in zip(quad,quad[1:]+quad[:1]):
        length = max(abs(x2-x),abs(z2-z))
        n = max(2,round(length/(.055 if draft else .028)))
        cut = min(.21,rough/length)
        for j in range(n+1):
            t = cut+(1-2*cut)*j/n
            if j in (0,n):
                t += rng.uniform(-.28,.28)*cut
            rim.append((x+(x2-x)*t, z+(z2-z)*t))
    v,f = [(0,-d/2,0)], []
    count = len(rim)
    # Keep the ridge on the same point of the arris along its length.
    # Independent offsets on neighbouring rings could fold over one another.
    chips = [rng.uniform(.5,1.26) for _ in rim]
    # Front relief, chisel bevels, dressed sides and a small back chamfer.
    for radius, inset, depth, jitter in ((.35,0,.21,.18),(.62,0,.26,.25),
                                        (1,.63,.47,.28),(1,.22,.83,.28),
                                        (1,0,1.48,.33),(1,0,2.18,0),
                                        (1,.22,2.56,0)):
        start = len(v)
        for i,(x,z) in enumerate(rim):
            edge = inset*rough*chips[i]
            y = -d/2 + rough*(depth+jitter*rng.uniform(-1,1))
            if depth>2:
                y = d/2 - rough*(2.6-depth)
            v.append((x*radius*(1-2*edge/w), y, z*radius*(1-2*edge/h)))
            a,b = start+i,start+(i+1)%count
            if start == 1:
                f.append((0,a,b))
            else:
                f.extend(((a-count,a,b),(a-count,b,b-count)))
    v.append((0,d/2,0))
    for i in range(count):
        f.append((len(v)-1,start+(i+1)%count,start+i))
    # Keep long return faces and the back planar for grazing firelight.
    return v,f,[True]*(9*count)+[False]*(5*count)


# Radial bricks, mortar and stone string all spring from the same circle.
_SPAN, _RISE = .535,.134
_RADIUS = (_SPAN**2+_RISE**2)/(2*_RISE)
_CENTER = .89+_RISE-_RADIUS
_HALF = asin(_SPAN/_RADIUS)


def _arch(shape,size,draft):
    w,d,h = size
    v,f = [],[]
    closer = _CLOSERS.get(shape)
    n = 5 if closer else 36 if draft else 104
    for i in range(n+1):
        x = w*(i/n-.5)
        if closer:
            a,b,low,high = closer
            cut = _CENTER+sqrt((_RADIUS+.147)**2-((a+b)/2+x)**2)
            bottom = min(high-.001,max(cut,low))-(low+high)/2
            top = h/2
        elif shape == 'mantel_arch_trim':
            bottom = sqrt((_RADIUS+.134)**2-x*x)-(_RADIUS+.134)-h/2
            top = bottom+h
        else:
            top = h/2
            bottom = sqrt(_RADIUS**2-x*x)-_RADIUS+_RISE-h/2
        v.extend((x,y,z) for y,z in ((-d/2,bottom),(d/2,bottom),(d/2,top),(-d/2,top)))
        if i:
            for j in range(4):
                a,b = 4*i+j,4*i+(j+1)%4
                f.append((a-4,b-4,b,a))
    f.extend(((3,2,1,0),tuple(range(n*4,n*4+4))))
    return v,f,[False]*len(f)


def mesh(shape,size,draft=False):
    if shape in _CLOSERS or shape in ('mantel_arch_bed','mantel_arch_trim'):
        return _arch(shape,size,draft)
    if shape in ('mantel_gauged','mantel_key'):
        # A wedge with a small chamfer on all four front edges.
        w,d,h = size
        v,f = [],[]
        bevel = .008 if shape=='mantel_key' else .0025
        for y,inset in ((-d/2,bevel),(-d/2+bevel,0),(d/2,0)):
            for side,sign in ((-1,-1),(1,-1),(1,1),(-1,1)):
                z = sign*(h/2-inset)
                v.append((side*(w/2*(1+z/(_RADIUS+.066))-inset),y,z))
        for start in (0,4):
            for j in range(4):
                a,b = start+j,start+(j+1)%4
                f.append((a,a+4,b+4,b))
        f.extend(((0,1,2,3),(11,10,9,8)))
        return v,f,[False]*len(f)
    return _split(shape,size,draft)


def fieldstone(m,c):
    """Coursed rubble and a massive, adze-cut smoked oak beam."""
    rng = Random(418)
    mortar = _weather(c,.55,.36)
    palette = [_weather(c,t,dust) for t,dust in ((.65,.48),(.73,.42),(.8,.38),(.83,.25),
                                              (.88,.52),(.9,.44),(.96,.22))]
    for side in (-1,1):
        m.box(side*.692,.061,.498,.314,.623,.816,mortar,'concrete')
    # Wrap the broken courses around each corner. The front quoins reach
    # back into the wall on alternating courses, tying both faces together.
    returns = {}
    for corners in _ROCKS.values():
        left,right,top_right,top_left = corners
        for side,(lo,hi) in ((-1,(left,top_left)),(1,(right,top_right))):
            if abs(lo[0]-side*.868) > .0001:
                continue
            end = rng.uniform(-.078,-.028) if len(returns)%2 else rng.uniform(-.149,-.121)
            returns[corners] = end
            height = hi[1]-lo[1]
            y = end
            for frac in ((.62,.38) if end>-.1 else (.34,.41,.25)):
                dy = (.374-end)*frac
                depth = rng.uniform(.171,.188)
                dims = (dy-.004,depth,height-.004)
                pos = (side*(.697+depth/2),y+dy/2,lo[1]+height/2)
                part(m,'mantel_split',pos,dims,rng.choice(palette),'fieldstone',(0,0,side*90))
                y += dy
    m.box(0,.061,.999,1.698,.623,.206,mortar,'concrete')
    m.box(0,-.206,.891,1.124,.119,.018,'#3b3430','metal')
    for name,corners in _ROCKS.items():
        x,z,w,h = _bounds(corners)
        front = -.316 if abs(x)<.01 else rng.uniform(-.303,-.272)
        end = returns.get(corners,-.124)
        part(m,name,(x,(front+end)/2,z),(w-.004,end-front,h-.004),rng.choice(palette),'fieldstone')
    timber = '#604530'
    part(m,'mantel_beam',(0,.024,1.18),(1.80,.689,.156),timber,'wood')
    for side in (-1,1):
        x = .708*side
        # Tusks of the timber corbels and a pair of flush oak pegs.
        m.box(x,-.25,1.071,.122,.173,.075,'#533926','wood',.007)
        m.box(x,-.252,1.003,.098,.146,.065,'#533926','wood',.006,rot=(-43,0,0))
        for dx in (-.036,.036):
            m.drum(x+dx,-.316,1.172,.018,.018,.014,'#412f24','wood',rot=(90,0,0))
    return timber,'wood'


def _stock(m, x, y, z, width, depth, height, dye, tilt=0, side=0):
    # Cast faces have chipped corners and a slight bow from firing. Turn
    # the same clay face outwards on the two returns.
    dims = (depth,width,height) if side else (width,depth,height)
    part(m,'mantel_stock',(x,y,z),dims,dye,'fireclay',(0,tilt,90*side))


def _courses(m,c,london):
    """Handmade headers and stretchers. Continue the bond around each corner."""
    rng = Random(16 if london else 127)
    mortar = '#897960' if london else '#807364'
    brick = [_weather(c,s,gray) for s,gray in ((.66,.46),(.78,.30),(.82,.33),(.86,.2),
                                              (.91,.27),(.92,.37),(.98,.3),(1.02,.33))]
    for side in (-1,1):
        m.box(side*.691,.069,.49,.324,.6,.8,mortar,'concrete')
        h = .073 if london else .0727
        rows = range(1,10) if london else range(11)
        for row in rows:
            z = .09+h*(row+.5)
            x = .527
            header = (row+(side==1))%2
            bond = (.111,.219) if header else (.219,.111)
            for dx in bond:
                # The narrow face is the end of a whole brick turned into the wall.
                finish = rng.uniform(-.25,-.238)
                end = -.026 if dx==.111 else -.136
                _stock(m,side*(x+dx/2),(finish+end)/2,z,dx-.006,end-finish,h-.007,
                       rng.choice(brick),rng.uniform(-.6,.6))
                x += dx
            y = end
            for length in ((.21,.103,.198) if header else (.206,.195)):
                _stock(m,side*.765,y+length/2,z,.185,length-.006,h-.007,rng.choice(brick),side=side)
                y += length
    return rng,brick


def _rivet(m,x,y,z):
    m.drum(x,y,z,.025,.025,.009,'#302c26','metal',rot=(90,0,0))
    m.oval(x,y-.004,z,.019,.016,.019,'#80705e','metal')


def foundry(m,c):
    """Bolted steel channel on red brick piers with projecting bearing plates."""
    rng,brick = _courses(m,c,False)
    steel,edge = '#434242','#5a534c'
    m.box(0,.084,.968,1.724,.578,.161,steel,'metal',.008)
    for z in (.902,1.04):
        m.box(0,.047,z,1.774,.656,.027,edge,'metal',.006)
    for side in (-1,1):
        x = .689*side
        m.box(x,-.233,.972,.298,.078,.121,steel,'metal',.006)
        for dx in (-.107,.107):
            for z in (.94,1.002):
                _rivet(m,x+dx,-.275,z)
        m.box(x,-.246,.817,.069,.042,.153,steel,'metal',.008)
        m.drum(x,-.248,.749,.069,.069,.037,steel,'metal',rot=(90,0,0))
        _rivet(m,x,-.268,.75)
        m.box(x,-.27,.861,.018,.068,.081,edge,'metal',rot=(31,0,0))
    for i in range(-3,4):
        for z in (.934,1.008):
            _rivet(m,i*.146,-.206,z)
    m.box(0,.073,1.129,1.704,.602,.152,'#786957','concrete')
    for j in range(-11,12):
        _stock(m,.075*j,-.192,1.13,.069,rng.uniform(.119,.129),.146,rng.choice(brick))
    for side in (-1,1):
        for i in range(7):
            _stock(m,side*.791,-.093+.072*i,1.13,.134,.066,.146,rng.choice(brick),side=side)
    m.box(0,.045,1.217,1.788,.659,.025,edge,'metal',.005)
    m.box(0,.068,1.243,1.73,.608,.03,steel,'metal')
    return '#694f39','wood'


def london(m,c):
    """Stock brick with rubbed red voussoirs and a projecting stone key."""
    rng,brick = _courses(m,c,True)
    stone = '#c6b89f'
    m.box(0,.063,1.03,1.084,.49,.296,'#292626','metal')
    part(m,'mantel_arch_bed',(0,-.204,1.039),(1.07,.042,.298),'#a88c6f','concrete')
    part(m,'mantel_arch_trim',(0,-.245,1.166),(1.202,.074,.018),'#9a7b58','limestone')
    for side in (-1,1):
        x = .704*side
        m.box(x,.05,.853,.348,.646,.07,stone,'limestone',.008)
        m.box(x,.043,.884,.35,.666,.021,stone,'limestone')
        m.box(x-.011*side,.078,1.026,.312,.59,.308,'#927a60','concrete')
        for row in range(4):
            _stock(m,side*.737,-.16,.932+.073*row,.235,.14,.067,rng.choice(brick))
            for j in range(3):
                _stock(m,side*.743,-.011+.155*j,.932+.073*row,.222,.149,.067,rng.choice(brick),side=side)
            _stock(m,side*.573,-.217,.932+.073*row,.079,.04,.067,rng.choice(brick))
        m.box(x,.047,.127,.353,.645,.074,stone,'limestone',.006)
        m.box(x,.061,.169,.343,.617,.02,stone,'limestone')
    for shape,(a,b,low,high) in _CLOSERS.items():
        part(m,shape,((a+b)/2,-.217,(low+high)/2),
              (abs(a-b),.042,high-low),rng.choice(brick),'fireclay')
    # The stone key occupies two brick pitches at the crown.
    angle = _HALF/11
    clay = [_weather(c,t,.28) for t in (.58,.64,.69,.72,.79)]
    for i in range(-10,11):
        key = i==0
        a = (i+(.5 if i>0 else -.5))*angle if not key else 0.
        radius = _RADIUS+.066
        part(m,'mantel_key' if key else 'mantel_gauged',
              (radius*sin(a),-.251 if key else -.239,_CENTER+radius*cos(a)),
              (radius*angle*(2 if key else 1)-.004,.128 if key else .078,.188 if key else .132),
              stone if key else rng.choice(clay),'limestone' if key else 'fireclay',(0,degrees(a),0))
    m.box(0,.047,1.193,1.732,.644,.032,stone,'limestone',.007)
    m.box(0,.069,1.228,1.72,.61,.039,stone,'limestone')
    for i in range(-13,14):
        m.box(i*.061,-.261,1.228,.036,.071,.04,stone,'limestone')
    m.box(0,.035,1.249,1.794,.68,.018,stone,'limestone')
    return stone,'limestone'
