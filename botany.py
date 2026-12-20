"""Seasonal botanical actors. One six-second wind cycle, with articulated sprays."""
from contextlib import contextmanager
from functools import lru_cache
from math import atan2, cos, sin, pi, hypot
from pathlib import Path
from random import Random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPicture, QPolygonF, QRadialGradient)


ART = Path(__file__).resolve().parent / 'botany'
SEASONS = dict(spring='Spring', summer='Summer', autumn='Autumn', winter='Winter')
ITEMS = {
    'botany-' + key: dict(name=name, group=group, kind='plant', w=w, aspect=aspect,
                          tags='foliage spring summer autumn fall winter ' + tags)
    for key, name, group, w, aspect, tags in (
        ('maple', 'Sugar maple', 'Tree', .32, 1.16, 'forest woodland scarlet leaves'),
        ('cherry', 'Flowering cherry', 'Tree', .34, 1.00, 'sakura pink blossom garden'),
        ('birch', 'Silver birch', 'Tree', .22, 1.90, 'white bark woodland gold'),
        ('willow', 'Weeping willow', 'Tree', .35, 1.05, 'pond river lake drooping'),
        ('spruce', 'Blue spruce', 'Tree', .23, 1.85, 'evergreen pine christmas snowy fir'),
        ('lemon', 'Lemon in terracotta', 'Plant', .17, 1.54, 'pot citrus fruit tree'),
        ('fern', 'Boston fern', 'Plant', .19, .93, 'pot fronds indoor houseplant'),
        ('bonsai', 'Japanese maple bonsai', 'Plant', .18, 1.02, 'pot miniature tree moss'),
        ('lavender', 'Potted lavender', 'Plant', .14, 1.22, 'pot flowers purple herbs'),
    )
}


def asset(key):
    return ART / (key.removeprefix('botany-') + '.png')


def states(key):
    options = dict(calm='Gentle air', gust='Passing gust', rustle='Rustling leaves')
    if ITEMS[key]['group']=='Tree':
        options['shed'] = 'Seasonal drift'
    return dict(options, still='Hold still')


def frame(key, state, seconds, width=480, season='summer'):
    """Return a transparent frame. The root stays at (.5, .965) in every pose."""
    width = max(1, min(4096, int(width)))
    height = max(1, round(width * ITEMS[key]['aspect']))
    image = QImage(width, height, QImage.Format_RGBA8888_Premultiplied)
    image.fill(0)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.scale(width / 400, width / 400)
        if season not in SEASONS:
            season = 'summer'
        phase = (seconds % 6) * pi / 3 if state != 'still' else 0.
        plant, sx, sy = _model(key, season)
        p.translate(200, ITEMS[key]['aspect'] * 386)
        _contact(p, key)
        p.save()
        p.scale(sx, sy)
        plant.draw(p, state, phase)
        p.restore()
        if state == 'shed' and ITEMS[key]['group']=='Tree':
            _shed(p, key, season, phase/(2*pi))
    return image.convertToFormat(QImage.Format_RGBA8888)


def _contact(p, key):
    # Keep shadows level as the canopy leans. Bonsai bowls are wider than a pot.
    radius = {'botany-bonsai':103, 'botany-spruce':34, 'botany-birch':37}.get(key, 61)
    p.save()
    p.scale(1, .09)
    shadow = QRadialGradient(0, 0, radius)
    for position, alpha in ((0,156),(.44,98),(.77,28),(1,0)):
        shadow.setColorAt(position, QColor(19,13,9,alpha))
    _dot(p,0,0,radius,radius,shadow)
    p.restore()


def _shed(p, key, season, t):
    """Loose leaves tumble independently, with time to start and settle in one cue."""
    r = Random(127)
    height = 355*ITEMS[key]['aspect']
    snow = season == 'winter'
    cherry = key == 'botany-cherry'
    needles = key == 'botany-spruce'
    palette = {
        'spring': 'f6bec4 fff3ea d78898' if cherry else 'e3c75b dddeb5 fffff2',
        'summer': '74903b 657930 abc04b',
        'autumn': 'b7591a cb3816 ec9d12',
        'winter': 'fffdf6 dcebf4 b5d1e5',
    }[season].split()
    count = 24 if snow or season in ('spring','autumn') else 9
    p.setRenderHint(QPainter.Antialiasing)
    for i in range(count):
        start = r.uniform(.01,.46)
        u = (t-start)/r.uniform(.32,.53)
        y0 = r.uniform(.47,.84)
        x0 = r.uniform(-121,121)*(1.32-y0 if needles else 1)
        color = _color(r.choice(palette),r.uniform(.84,1.05))
        size = r.uniform(1.6,3.3) if snow else r.uniform(4.2,9.8)
        if not 0 < u < 1:
            continue
        color.setAlphaF(min(1.,u*12,(1-u)*8))
        rotation = i*1.4+u*14
        x = x0+sin(rotation)*13+28*sin(pi*u)
        y = -height*y0*(1-u**1.3)
        if snow:
            _dot(p,x,y,size,size*.91,color)
        elif season=='spring':
            _dot(p,x,y,size*.36,size*.22,color)
        else:
            blade = 'maple' if key=='botany-maple' else 'blade'
            _leaf(p,x,y,size,rotation,.1 if needles else .38,color,blade)


class _Joint:
    """A locally pivoting twig, stem or anchored trunk. Children inherit its bend."""
    def __init__(self, x=0, y=0, bend=0, delay=0):
        self.x, self.y = x, y
        self.bend, self.delay = bend, delay
        self.children = []
        self.rect = QRectF()
        self.image = None

    def fork(self, x=0, y=0, bend=0, delay=0):
        joint = _Joint(x, y, bend, delay)
        self.children.append(joint)
        return joint

    @contextmanager
    def paint(self):
        # Rasterize local brushwork just once, respecting each joint's own bounds.
        picture = QPicture()
        with QPainter(picture) as p:
            p.setPen(Qt.NoPen)
            yield p
        self.rect = QRectF(picture.boundingRect().adjusted(-2, -2, 2, 2))
        self.image = QImage(round(self.rect.width()*2), round(self.rect.height()*2),
                            QImage.Format_ARGB32_Premultiplied)
        self.image.fill(0)
        with QPainter(self.image) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(2, 2)
            p.translate(-self.rect.topLeft())
            p.drawPicture(0, 0, picture)

    def bounds(self):
        rect = self.rect
        for item in self.children:
            rect = rect.united(item.bounds())
        return rect

    def draw(self, p, state, t):
        if self.bend and t:
            # The gust travels across the crown. Every mode shares a neutral
            # rest pose and velocity at both ends so six-second actions can join.
            wave = sin(t*.5)**2
            d = self.delay
            flutter = sin(5*t+d) + .45*sin(9*t-2*d)
            if state == 'gust':
                breeze = 2.4*wave + .78*sin(3*t-d*.3) + .55*flutter
            elif state == 'rustle':
                breeze = .55*sin(2*t-d*.25) + .93*flutter
            else:
                breeze = .8*sin(t-d*.35) + .56*sin(2*t+d*.18) + .12*flutter
            angle = self.bend * wave * breeze
            p.save()
            p.translate(self.x, self.y)
            p.rotate(angle)
            p.translate(-self.x, -self.y)
        if self.image is not None:
            p.drawImage(self.rect, self.image)
        for joint in self.children:
            joint.draw(p, state, t)
        if self.bend and t:
            p.restore()


def _color(hexcode, f=1):
    return QColor(*(min(255, round(int(hexcode[i:i+2], 16)*f)) for i in (0, 2, 4)))


def _dot(p, x, y, rx, ry, color):
    p.setBrush(color)
    p.drawEllipse(QPointF(x, y), rx, ry)


def _poly(p, pts, color):
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(*v) for v in pts]))


def _stroke(p, pts, width, color):
    pen = QPen(color, width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(*v) for v in pts]))
    p.setPen(Qt.NoPen)


def _quadratic(a, b, c, t):
    return tuple(x*(1-t)**2 + 2*y*t*(1-t) + z*t*t for x, y, z in zip(a, b, c))


def _wood(p, r, points, size, bark='644533', end=.17, snow=False):
    """Taper a crooked limb in lit and shaded planes, with bark ridges."""
    x0, y0 = points[0]
    x1, y1 = points[-1]
    length = max(.1, hypot(x1-x0, y1-y0))
    nx, ny = (y0-y1)/length, (x1-x0)/length
    count = 9 if size>3 else 4
    spine = []
    for i in range(count+1):
        t = i/count
        x, y = _quadratic(*points, t)
        jitter = r.uniform(-.024,.024)*min(length,size*8) if i and i<count else 0
        w = size*(1-t*(1-end))*.5
        spine.append((x+jitter*nx,y+jitter*ny,w))
    def edge(pos):
        return [(x+nx*w*pos,y+ny*w*pos) for x,y,w in spine]
    _poly(p,edge(-1)+edge(1)[::-1],_color(bark,.68))
    if size>1.8:
        _poly(p,edge(-1)+edge(.33)[::-1],_color(bark))
        _poly(p,edge(-.85)+edge(-.44)[::-1],_color(bark,1.28))
        if size>4:
            for j in range(round(length*.62)):
                k = r.randrange(count)
                x,y,w = spine[k]
                xx,yy,ww = spine[k+1]
                t,u = r.random(), r.uniform(-.97,.97)
                a,b = x+(xx-x)*t+u*nx*w, y+(yy-y)*t+u*ny*w
                if bark == 'c5bbae':
                    dx,dy = -u*w*nx, -u*w*ny
                    ink = QColor(39,32,32,r.randrange(28,190))
                else:
                    dx,dy = (xx-x)*.58,(yy-y)*.58
                    ink = QColor(27,18,15,r.randrange(30,98))
                _stroke(p,[(a,b),(a+dx,b+dy)],r.uniform(.24,1.12),ink)
    if snow:
        for (a,b,aw),(x,y,w) in zip(spine,spine[1:]):
            if r.random()<.74 and abs(ny)>.18:
                points = [(a,b-aw*.74),(x,y-w*.74)]
                _stroke(p,points,max(.8,aw*.53),_color('cedce6', r.uniform(.84,1.06)))
                _stroke(p,[(a,b-aw*.89),(x,y-w*.89)],max(.55,aw*.21),QColor('#eaf2f7'))


def _leaf(p, x, y, length, angle, width, tint, shape='blade'):
    """Draw an asymmetric folded blade with one sunlit face and a fine midrib."""
    u, v = length*cos(angle), length*sin(angle)
    ax, ay = -v*width, u*width
    a, b = x+u, y+v
    if shape=='maple':
        tips = [(0,0),(.12,.94),(.27,.61),(.54,1.26),(.56,.43),(1,0),
                (.61,-.37),(.59,-1.19),(.30,-.58),(.16,-.89)]
        _poly(p,[(x+u*i+ax*j,y+v*i+ay*j) for i,j in tips],tint)
    else:
        path = QPainterPath(QPointF(x,y))
        path.cubicTo(x+.19*u+ax,y+.19*v+ay,x+.65*u+ax,y+.65*v+ay,a,b)
        path.cubicTo(x+.57*u-ax*.78,y+.57*v-ay*.78,x-ax*.78,y-ay*.78,x,y)
        p.fillPath(path,tint)
    if length>5:
        _poly(p,[(x,y),(x+.37*u+.54*ax,y+.37*v+.54*ay),(a,b)],QColor(239,222,139,round(tint.alpha()*.17)))
    if length>12:
        _stroke(p,[(x,y),(a,b)],.56,QColor(227,217,154,128))
        for t in (.22,.42,.6):
            for s in (-.46,.59):
                _stroke(p,[(x+u*t,y+v*t),(x+u*(t+.19)+ax*s,y+v*(t+.19)+ay*s)],
                        .32,QColor(211,204,145,75))


def _flower(p, x, y, radius, r):
    tilt = r.random()
    for i in range(5):
        a = 2*pi*i/5 + tilt
        _dot(p,x+cos(a)*radius*.56,y+sin(a)*radius*.54,radius*.59,radius*.51,
             _color(r.choice(('ffebdf','fac7ca','ef9fae','fff4ed')),r.uniform(.89,1.)))
    _dot(p,x,y,.3*radius,.3*radius,QColor('#bd5464'))
    _dot(p,x-.11*radius,y-.08*radius,.17*radius,.12*radius,QColor('#ffda82'))


# Shade, local green and edge light for each species. Winter crowns are bare.
_PALETTES = {
    'maple': ('658238 92ac46 c5cf66','334e23 536c2b 85963b','9d2d12 d94816 f7811b'),
    'cherry': ('9d545b e59298 eac5c1','2c5128 486428 829445','a33a10 c9671d e69b27'),
    'birch': ('659238 96b53a c6cb68','3c5625 698235 a4af42','b2731d d49b1e f5cb4a'),
    'bonsai': ('8b5522 ab7032 d19b42','4c661e 6c802c 99a33d','972013 d92215 f45413'),
    'lemon': ('326234 517f37 85a843','214524 3a6728 678132','335626 506c31 8f9040','2f492e 475c2e 738138'),
}


def _canopy(joint, start, tip, spread, family, season, seed, light):
    r = Random(seed)
    index = list(SEASONS).index(season)
    snow = index==3 and family not in ('bonsai','lemon')
    bare = index==3 and family!='lemon'
    bark = 'c5bbae' if family=='birch' else ('47342c' if family=='cherry' else '624632')
    palette = _PALETTES[family][min(index,len(_PALETTES[family])-1)].split()
    x,y = start
    tx,ty = tip
    height = spread*(.41 if family in ('cherry','bonsai') else .88)
    with joint.paint() as p:
        _wood(p,r,[start,((x+tx)*.5+r.uniform(-12,12),(y+ty)*.5+r.uniform(-9,15)),tip],
              5 if family=='lemon' else 9, bark, .32, snow)
    for i in range(6):
        branch = Random(seed*50+i)
        a = pi*(i/5-.5)+branch.uniform(-.19,.19)
        ex = tx+spread*sin(a)*branch.uniform(.64,1.09)
        ey = ty-height*(cos(a)+branch.uniform(-.28,.28))
        sprig = joint.fork(tx,ty,branch.uniform(1.1,2.2),branch.uniform(-3.1,3.1))
        with sprig.paint() as p:
            _wood(p,branch,[tip,((ex+tx)*.5,(ey+ty)*.5+branch.uniform(-7,9)),(ex,ey)],
                  2.7, '504032', .34, snow)
            twigs = 3 if family=='lemon' else 9
            for k in range(twigs):
                twig = Random(173*(seed*50+i)+k)
                a = twig.uniform(-2.45,2.45)
                length = spread*twig.uniform(.32,.74)
                u,v = ex+length*sin(a),ey-length*cos(a)
                if family=='birch':
                    v += length*.88
                _wood(p,twig,[(ex,ey),(ex*.68+u*.32,ey*.36+v*.64),(u,v)],
                      twig.uniform(.8,1.5),'574438',.15,snow)
                if bare:
                    if snow and twig.random()<.4:
                        _dot(p,u,v-1,twig.uniform(1.5,3.4),.98,QColor('#cedce6'))
                    continue
                for j in range(2 if family=='lemon' else 8):
                    rad = twig.uniform(0,1)*length*.77
                    direction = twig.uniform(0,2*pi)
                    xx,yy = u+rad*cos(direction), v+rad*sin(direction)
                    shade = (.69+.36*light)*min(1.24,1+.35*(ty-yy)/spread)
                    color = _color(twig.choice(palette),shade*twig.uniform(.68,1.21))
                    if rad>4 and family!='lemon':
                        _stroke(p,[(u,v),(xx,yy)],.34,QColor(64,54,29,149))
                    if family=='cherry' and season=='spring':
                        _flower(p,xx,yy,twig.uniform(1.9,4.3),twig)
                    elif family=='lemon':
                        _leaf(p,u,v,twig.uniform(18,37),direction,twig.uniform(.18,.38),color)
                    else:
                        _leaf(p,xx,yy,twig.uniform(4,10),direction,twig.uniform(.24,.57),color,
                              'maple' if family in ('maple','bonsai') else 'blade')
                if family=='lemon':
                    if season=='spring' and twig.random()<.48:
                        _flower(p,u,v,5.5,twig)
                    elif season!='spring' and twig.random()<.11:
                        _lemon(p,u,v,index)


def _broad_tree(root, family, season):
    snow = season=='winter'
    r = Random(10)
    birch = family=='birch'
    cherry = family=='cherry'
    bark = 'c5bbae' if birch else ('47342c' if cherry else '624632')
    if birch:
        # Two leaders with high narrow crowns and pendent sprays.
        trunks = [((0,0),(-52,-201),(-46,-358),15), ((4,0),(19,-205),(53,-450),18)]
        arms = [((-44,-291),(-83,-333),30), ((-42,-232),(-96,-227),27),
                ((-42,-325),(-44,-391),37), ((-43,-285),(-14,-313),32),
                ((31,-293),(80,-333),38), ((24,-230),(63,-231),31),
                ((32,-356),(-5,-393),31), ((50,-401),(76,-432),34),
                ((53,-450),(40,-488),36),((29,-315),(3,-297),36)]
    elif cherry:
        trunks = [((0,0),(-17,-42),(10,-122),31),((10,-122),(-56,-193),(-96,-219),19),
                  ((10,-122),(34,-207),(17,-264),22),((7,-102),(71,-133),(111,-192),16)]
        arms = [((7,-111),(-64,-147),36), ((-42,-167),(-122,-181),39),
                ((-67,-198),(-92,-245),43),((15,-202),(-33,-256),36),
                ((17,-260),(25,-288),44),((21,-224),(83,-247),42),
                ((93,-165),(126,-194),41), ((7,-123),(66,-163),44),
                ((26,-201),(27,-210),44), ((-41,-178),(-35,-184),32)]
    else:
        trunks = [((0,0),(-13,-95),(2,-164),35), ((2,-164),(27,-239),(5,-329),21),
                  ((-2,-128),(-58,-182),(-66,-230),19), ((0,-150),(70,-182),(88,-241),17)]
        arms = [((-48,-199),(-108,-204),38), ((-66,-230),(-110,-268),41),
                ((9,-213),(-52,-303),43),((7,-299),(-24,-356),41),
                ((5,-329),(41,-341),38), ((6,-276),(86,-302),36),
                ((88,-241),(126,-239),38), ((63,-202),(101,-173),34),
                ((13,-249),(38,-245),39), ((-18,-145),(-42,-180),37),
                ((-64,-221),(-31,-267),35), ((2,-164),(21,-173),39)]
    def limb(n):
        start,tip,spread = arms[n]
        start = min((_quadratic(a,b,c,k/50) for a,b,c,w in trunks for k in range(51)),
                    key=lambda point:hypot(point[0]-start[0],point[1]-start[1]))
        arm = root.fork(*start, .57, tip[0]*.015)
        _canopy(arm,start,tip,spread,family,season,n+309, (n%3)/3+.24)
    for i in range(2):
        limb(i)
    with root.fork().paint() as p:
        for a,b,c,w in trunks:
            _wood(p,r,[a,b,c],w,bark,.18 if birch else .46,snow)
        for i in (-1,1):
            _wood(p,r,[(0,-21),(i*7,-4),(i*(21 if birch else 38),-1)],10,bark)
    for i in range(2,len(arms)):
        limb(i)


def _willow(root, season):
    r = Random(953)
    snow = season == 'winter'
    palette = {'spring':'8c9d38 acb946 c5c95c', 'summer':'496224 718538 95a948',
               'autumn':'906b2d af9134 d3ad47'}.get(season, '').split()
    with root.fork().paint() as p:
        _wood(p,r,[(0,0),(-16,-73),(10,-139)],39,'50432f',.81)
        _wood(p,r,[(10,-139),(5,-208),(-41,-243)],28,'50432f',.46)
        _wood(p,r,[(5,-117),(28,-173),(88,-230)],23,'50432f',.25)
        for sign in (-1,1):
            _wood(p,r,[(2,-32),(sign*16,-4),(sign*55,-2)],17,'50432f')
    for i, (x,y,tx,ty) in enumerate((
            (5,-113,-120,-167), (25,-154,136,-165), (-41,-243,-123,-228),
            (83,-226,129,-218), (-40,-243,-66,-267), (8,-141,56,-255),
            (-15,-216,-8,-293), (10,-140,-66,-202), (5,-170,43,-220))):
        arm = root.fork(x,y,.45,i*.73)
        with arm.paint() as p:
            _wood(p,r,[(x,y),(tx*.85,ty-47),(tx,ty)],14,'53442f',.22,snow)
        for j in range(13):
            rnd = Random(900+i*13+j)
            xx, yy = tx+rnd.uniform(-37,37), ty+rnd.uniform(-22,28)
            depth = rnd.uniform(.30,.89)*-yy
            if i>6:
                depth *= .62
            stream = arm.fork(tx,ty,rnd.uniform(.55,1.15),sin(tx)*2+j*.6)
            with stream.paint() as p:
                _wood(p,rnd,[(tx,ty),(xx,yy-46),(xx,yy)],2.7,'635533',.48,snow)
                if not snow:
                    for k in range(12):
                        x0,y0 = _quadratic((tx,ty),(xx,yy-46),(xx,yy),k/12)
                        _leaf(p,x0,y0,rnd.uniform(9,20),rnd.uniform(-2.4,2.5),.18,
                              _color(rnd.choice(palette),rnd.uniform(.71,1.12)))
                shift = rnd.uniform(-14,14)
                line = [(xx + k*shift/24 + 2.3*sin(k*.44+i), yy+k*depth/24)
                        for k in range(25)]
                _stroke(p,line,.7 if snow else 1.1,QColor('#776044' if snow else '#706735'))
                for k,(u,v) in enumerate(line):
                    if snow:
                        if rnd.random()<.16:
                            _dot(p,u,v,1,.9,QColor('#cecfd7'))
                    else:
                        angle = pi*.5+(-1)**k*rnd.uniform(.12,.98)
                        tint = _color(rnd.choice(palette),rnd.uniform(.68,1.2)*(1.07-.32*k/25))
                        _leaf(p,u,v,rnd.uniform(7,16),angle,rnd.uniform(.10,.23),tint)


def _spruce(root, season):
    r = Random(130)
    palette = {'spring':'265046 416f56 7daf68', 'summer':'1e3f3b 306050 537961',
               'autumn':'243e36 53664a 74814c', 'winter':'1c3837 364b4c 495f5c'}[season].split()
    with root.fork().paint() as p:
        _wood(p,r,[(0,0),(-2,-229),(0,-497)],21,'5c4234',.035)
        for side in (-1,1):
            _wood(p,r,[(0,-13),(side*7,-2),(side*22,-1)],8,'533d32')
            for k in range(12):
                y = -495+k*2
                _stroke(p,[(0,y),(side*(4+.4*k),y-5)],1.6,_color(palette[k%3]))
    for i in range(22):
        height = 85 + i*19.4
        for side in (-1,1,1 if i%2 else -1,-1 if i%2 else 1):
            rnd = Random(1140+i*97+len(root.children))
            y = -height+rnd.uniform(-8,7)
            reach = 143*(1-i/23)*rnd.uniform(.81,1.15)
            if len(root.children)%4 in (0,3):
                reach *= .48
                y += 5
            tip = (side*reach, y+reach*rnd.uniform(.12,.37)-15)
            arm = root.fork(0,y,rnd.uniform(.43,1.07),rnd.uniform(-3,3))
            with arm.paint() as p:
                arc = ((0,y),(side*reach*.54,y+reach*.39),tip)
                _wood(p,rnd,arc,3.1,'413c2b')
                for j in range(15):
                    t = .08+.92*j/14
                    x,b = _quadratic(*arc,t)
                    # Tips lift toward the sun. Earlier sprays drape below the bough.
                    direction = rnd.uniform(-1.1,.57) if j%2 else rnd.uniform(.35,1.26)
                    direction -= .54*t
                    length = (9+reach*.19)*rnd.uniform(.68,1.28)
                    tx,ty = x+side*length*cos(direction), b+length*sin(direction)
                    tone = rnd.choice(palette)
                    light = (.65 if j%2==0 else .89)+.27*t
                    _stroke(p,[(x,b),(tx,ty)],1.4,_color(tone,.76))
                    for k in range(17):
                        f = k/17
                        a = direction+(-1)**k*rnd.uniform(.33,1.22)
                        size = rnd.uniform(5,12)*(1-f*.42)
                        u,v = x+(tx-x)*f,b+(ty-b)*f
                        color = _color(tone,light*rnd.uniform(.68,1.38))
                        _poly(p,[(u,v),(u+side*2.8,v+1.8),(u+side*cos(a)*size,v+sin(a)*size)],color)
                    if season=='spring':
                        _dot(p,tx,ty,2.3,1.6,_color('91b75f',rnd.uniform(.79,1.12)))
                    if season=='autumn' and j%2==0 and rnd.random()<.065:
                        _dot(p,tx,ty+3,2.1,4.2,QColor('#7c482b'))
                        _dot(p,tx-.6,ty+1.9,1.35,2.7,QColor('#b97f51'))
                    if season=='winter' and j%2 and rnd.random()>.08:
                        for k in range(8):
                            f = k/8
                            u,v = x+(tx-x)*f,b+(ty-b)*f
                            w = rnd.uniform(2.7,6.2)
                            _dot(p,u,v-1,w,w*.66,QColor('#a3b2c4'))
                            _dot(p,u,v-2.5,w*.96,w*.60,_color('e4edf5',rnd.uniform(.93,1.04)))


def _lemon(p, x, y, season):
    shadow, tint = {1:('#406328','#9bb94d'),2:('#b98312','#f5ce34'),3:('#be760e','#ffb72c')}[season]
    light = QRadialGradient(x-4,y+5,16)
    light.setColorAt(0,QColor('#fff291'))
    light.setColorAt(.37,QColor(tint))
    light.setColorAt(1,QColor(shadow))
    _dot(p,x,y+9,8.9,11.9,light)
    _dot(p,x-.4,y+20.2,1.65,1.91,QColor(shadow))
    _dot(p,x-3.7,y+4.1,1.4,2.8,QColor(255,252,161,115))


def _pot(p, r, width, height, clay):
    """A turned, speckled ceramic pot with an elliptical lip and recessed soil."""
    dark,body,rim,glint = {
        'rust': ('602d1f','a35732','cb8051','f6ba7a'),
        'jade': ('122d28','28544a','417f6c','9abfad'),
        'blue': ('14202c','21384d','416085','89aec4'),
        'cream': ('745846','b99871','e3cea8','fff6e3'),
    }[clay]
    a,b = width*.5,width*.39
    h = -height
    grad = QLinearGradient(-a,0,a,0)
    for pos,code in ((0,body),(.25,rim),(.34,glint),(.46,rim),(.68,body),(.92,dark),(1,body)):
        grad.setColorAt(pos,QColor('#'+code))
    jar = QPainterPath(QPointF(-a,h))
    jar.lineTo(-b,-a*.08)
    jar.cubicTo(-b*.92,a*.03,b*.92,a*.03,b,-a*.08)
    jar.lineTo(a,h)
    jar.closeSubpath()
    p.fillPath(jar,grad)
    p.save()
    p.setClipPath(jar)
    for k in range(630):
        ink = QColor(255,241,213,r.randrange(12,74)) if k%2 else QColor(57,28,14,r.randrange(10,49))
        _dot(p,r.uniform(-a,a),r.uniform(h,0),r.uniform(.25,1.26),r.uniform(.25,.84),ink)
    shade = QLinearGradient(0,h,0,0)
    for pos,alpha in ((0,170),(.22,102),(.32,16),(.79,7),(1,121)):
        shade.setColorAt(pos,QColor(21,11,8,alpha))
    p.fillPath(jar,shade)
    for z in (.28,.34,.84):
        _stroke(p,[(a*t/10,h*(1-z)+a*.075*cos(t*.155)) for t in range(-10,11)],
                1.5, QColor('#'+(glint if z==.34 else dark)))
    p.restore()
    _dot(p,0,h+height*.12,a*1.048,a*.132,grad)
    p.fillRect(QRectF(-a*1.048,h,a*2.096,height*.12),grad)
    _dot(p,0,h,a*1.048,a*.135,QColor('#'+rim))
    _dot(p,0,h,a*.96,a*.103,QColor('#38251d'))
    for j in range(155):
        t,d = r.random()*pi*2,r.random()**.5
        _dot(p,d*cos(t)*a*.92,h+d*sin(t)*a*.082,r.uniform(.5,2.2),r.uniform(.42,1.1),
             _color('533927',r.uniform(.44,1.9)))


def _potted_tree(root, family, season):
    r = Random(40)
    lemon = family=='lemon'
    with root.fork().paint() as p:
        if lemon:
            _pot(p,r,119,102,'rust')
            _wood(p,r,[(0,-100),(-11,-151),(0,-251)],12,'725236',.49)
            arms = [((-5,-172),(-68,-212),22), ((0,-251),(-54,-296),24),
                    ((0,-251),(15,-337),29), ((-2,-221),(74,-273),23),
                    ((-4,-180),(63,-193),18), ((-4,-214),(4,-229),18)]
        else:
            _pot(p,r,231,52,'blue')
            for k in range(130):
                x = r.uniform(-86,85)
                _dot(p,x,-54-12*cos(x*.018)+r.uniform(-3.4,4),r.uniform(3,9),r.uniform(2,6),
                     _color('607032',r.uniform(.62,1.26)))
            _wood(p,r,[(0,-63),(-87,-108),(-23,-147)],40,'634431',.68)
            _wood(p,r,[(-23,-147),(76,-172),(21,-217)],27,'634431',.57)
            _wood(p,r,[(21,-217),(-26,-253),(-2,-282)],15,'634431',.54)
            for k in range(11):
                x = r.uniform(-79,69)
                _wood(p,r,[(-29,-92),(x*.5,-54),(x,-58)],r.uniform(5,12),'62442c')
            arms = [((-38,-126),(-123,-161),30), ((-24,-149),(-84,-214),33),
                    ((-2,-282),(-24,-286),44), ((26,-211),(59,-241),34),
                    ((31,-193),(118,-199),32), ((2,-155),(43,-159),25)]
    for i,(start,tip,spread) in enumerate(arms):
        arm = root.fork(*start, .85, tip[0]*.02)
        _canopy(arm,start,tip,spread,family,season,i+617,.56+.26*(i%2))


def _fern(root, season):
    r = Random(14)
    index = list(SEASONS).index(season)
    tones = ('75a43c','3f732f','527132','365738')
    with root.fork().paint() as p:
        _pot(p,r,135,99,'jade')
    for i in range(28):
        r = Random(910+i)
        angle = i*2.4
        a = (r.uniform(-28,28),-99)
        h = r.uniform(129,241)
        b = (143*cos(angle),-99-h)
        c = ((105+h*.38)*cos(angle),-149+sin(angle)*94+r.uniform(-30,26))
        arm = root.fork(*a,r.uniform(1.4,2.44),angle)
        with arm.paint() as p:
            _stroke(p,[_quadratic(a,b,c,k/40) for k in range(41)],1.9,QColor('#59652b'))
            tone = 'ac8139' if season=='autumn' and i%6==1 else tones[index]
            light = r.uniform(.57,1.22)
            for j in range(24):
                t = .11+j*.037
                x,y = _quadratic(a,b,c,t)
                xx,yy = _quadratic(a,b,c,t+.02)
                orient = atan2(yy-y,xx-x)
                for sign in (-1,1):
                    length = (7+21*sin(t*pi))*r.uniform(.82,1.12)
                    shade = light*(.7+.55*t)*r.uniform(.76,1.24)
                    _leaf(p,x,y,length,orient+sign*r.uniform(.88,1.35),r.uniform(.12,.23),
                          _color(tone,shade))
    if season=='spring':
        for sign in (-1,1):
            with root.fork(0,-99,1.8,sign).paint() as p:
                x,y = sign*43,-298+sign*12
                _stroke(p,[(0,-99),(x*.72,-247),(x,y)],2.5,QColor('#91ab37'))
                coil = [(x+9*sign-cos(t/6)*sign*(9-t*.105),y+sin(t/6)*(9-t*.105)) for t in range(54)]
                _stroke(p,coil,3,QColor('#9bb745'))


def _lavender(root, season):
    r = Random(15)
    index = list(SEASONS).index(season)
    with root.fork().paint() as p:
        _pot(p,r,146,112,'cream')
    for i in range(71):
        r = Random(1013+i)
        x,y = r.uniform(-50,50),-112+r.uniform(-4,5)
        tx = r.uniform(-143,143)
        ty = y-r.uniform(87,225)+abs(tx)*.38
        if i%4==0:
            ty += 23
        arc = ((x,y),(x*.74+tx*.26,ty*.66+y*.34),(tx,ty))
        arm = root.fork(x,y,r.uniform(.95,1.96),r.uniform(-3,3))
        with arm.paint() as p:
            stem = _color(('759150','617447','6c7046','6f6e55')[index],r.uniform(.63,1.36))
            _stroke(p,[_quadratic(*arc,k/10) for k in range(11)],1.26,stem)
            for k in range(9):
                u,v = _quadratic(*arc,k*.084)
                _leaf(p,u,v,r.uniform(13,37),-pi*.5+(-1)**k*r.uniform(.28,1.14),r.uniform(.06,.15),
                      _color(('7d985f','778b67','757655','616046')[index],r.uniform(.54,1.19)))
            dx = (tx-x)*.0058
            for j in range(10):
                rad = r.uniform(1.8,4.5)*(1-.05*j)
                u,v = tx+j*dx*2.1+(-1)**j*rad*.69,ty-j*2.71
                tint = r.choice((('715582','a177bf','b399cb'),('65468e','845ba7','a58bc2'),
                                 ('775a70','96756c','a08676'),('73654e','907b61','827058'))[index])
                _dot(p,u,v,rad,rad*1.47,_color(tint,r.uniform(.64,1.26)))
                _dot(p,u-.95,v-1.65,rad*.69,rad*.62,_color(tint,1.34))


# Retain as many distinct models as can be visible in one 3D garden.
@lru_cache(maxsize=16)
def _model(key, season):
    family = key.removeprefix('botany-')
    root = _Joint()
    if family=='spruce':
        _spruce(root, season)
    elif family=='willow':
        _willow(root, season)
    elif family in ('lemon','bonsai'):
        _potted_tree(root, family, season)
    elif family=='lavender':
        _lavender(root, season)
    elif family=='fern':
        _fern(root, season)
    else:
        _broad_tree(root,family,season)
    rect = root.bounds()
    return root, 172/max(-rect.left(),rect.right()), 358*ITEMS[key]['aspect']/-rect.top()
