"""A seamless outdoor particle field shared by Draft, Cycles and timeline shots.

One square covers 120 degrees of azimuth and the full range of ray heights.
Build it once per still, independently of the camera or the number of windows.
"""
from functools import lru_cache
from math import ceil, cos, sin, tau
from random import Random

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QRadialGradient, QTransform)


def _image(size):
    image = QImage(size,size,QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    return image


def _leaf(p, variant):
    """Folded maple and willow leaves with a midrib, branching veins and petiole."""
    base = QColor(('#b6330d','#e17114','#ca301c','#efac18','#873019','#e7a324',
                   '#99411c','#c55312','#f3bc32','#a33210')[variant])
    blade = QPainterPath()
    if variant<6:
        side = [(0,-.88),(.105,-.61),(.21,-.68),(.18,-.33),(.29,-.39),
                (.32,-.17),(.57,-.52),(.56,-.32),(.84,-.38),(.72,-.15),
                (.85,-.11),(.42,.2),(.55,.33),(.22,.32),(.045,.45),(0,.37)]
        blade.moveTo(*side[0])
        for x,y in side[1:]:
            blade.lineTo(x,y)
        for x,y in reversed(side[1:-1]):
            blade.lineTo(-x,y)
        blade.closeSubpath()
    else:
        blade.moveTo(.02,.59)
        blade.cubicTo(-.45,.41,-.57,-.12,.12,-.9)
        blade.cubicTo(.08,-.52,.82,.02,.02,.59)
    fold = QLinearGradient(-.6,-.36,.56,-.22)
    for pos, shade in ((0,base.lighter(142)),(.45,base),(.51,base.darker(142)),(1,base.lighter(115))):
        fold.setColorAt(pos,shade)
    p.fillPath(blade,fold)
    p.setPen(QPen(base.darker(157),.035,Qt.SolidLine,Qt.RoundCap))
    stem = QPainterPath(QPointF(0,.34))
    stem.quadTo(-.04,.72,.13,.9)
    p.drawPath(stem)
    p.setClipPath(blade)
    p.setPen(QPen(QColor(255,213,98,145),.018))
    p.drawLine(QPointF(0,.56),QPointF(.0 if variant<6 else .10,-.81))
    for s in (-1,1):
        for x,y,z in ((.68,-.27,.32),(.31,.24,.36),(.19,-.57,-.19),(.33,-.18,.04)):
            p.drawLine(QPointF(0,z),QPointF(s*x,y))


# Somei-yoshino, Oshima and Kanzan petals: a blush at the claw fading to an
# almost white, translucent tip. The underside is paler and a little cooler.
# The renderer lights the field with full daylight, so keep a clear pink.
_PETALS = (('#dc6a8e','#ee9ab4','#f8c6d5'), ('#e47f9f','#f3afc3','#fbd4df'),
           ('#cc4f7b','#e3829f','#f4b6c9'), ('#d9668b','#ec94b0','#f8c3d3'),
           ('#eb97ae','#f6bfcd','#fde3ea'))


def _petal_path():
    """An obovate petal, longer than wide, with a shallow notch at the tip."""
    path = QPainterPath(QPointF(0,.84))
    path.cubicTo(-.11,.63,-.50,.31,-.56,-.17)
    path.cubicTo(-.61,-.55,-.37,-.81,-.15,-.81)
    path.quadTo(-.05,-.81,0,-.67)
    path.quadTo(.05,-.81,.15,-.81)
    path.cubicTo(.37,-.81,.61,-.55,.56,-.17)
    path.cubicTo(.50,.31,.11,.63,0,.84)
    return path


def _petal(p, palette, back):
    blush, mid, tip = map(QColor,palette)
    petal = _petal_path()
    body = QRadialGradient(0,.86,1.72)
    if back:
        blush = blush.lighter(112)
        blush.setAlpha(205)
    for pos,shade,alpha in ((0,blush,255),(.30,mid,248),(.66,tip,236),(1,tip,214)):
        shade = QColor(shade)
        shade.setAlpha(min(shade.alpha(),alpha))
        body.setColorAt(pos,shade)
    p.fillPath(petal,body)
    p.save()
    p.setClipPath(petal)
    # A cupped petal: one flank catches light, the other falls into shade.
    cup = QLinearGradient(-.6,0,.6,0)
    cup.setColorAt(0,QColor(255,246,250,70 if back else 44))
    cup.setColorAt(.42,QColor(255,255,255,0))
    cup.setColorAt(.62,QColor(170,70,105,0))
    cup.setColorAt(1,QColor(150,58,96,52 if back else 38))
    p.fillRect(QRectF(-1,-1,2,2),cup)
    # Thin, translucent margins and fine veins fanning from the claw.
    p.setPen(QPen(QColor(255,232,240,56),.06))
    p.setBrush(Qt.NoBrush)
    p.drawPath(petal)
    vein = QColor(blush).darker(108)
    vein.setAlpha(42 if back else 58)
    p.setPen(QPen(vein,.012,Qt.SolidLine,Qt.RoundCap))
    for x in (-.40,-.25,-.11,0,.11,.25,.40):
        path = QPainterPath(QPointF(0,.78))
        path.quadTo(x*.45,.10,x,-.66+.18*abs(x))
        p.drawPath(path)
    p.restore()


def _blossom(p, variant, back=False):
    """A free petal, or an intact five-petalled flower with its stamens."""
    palette = _PETALS[variant%5]
    if variant<8:
        _petal(p,palette,back)
        return
    for i in range(5):
        p.save()
        p.rotate(72*i)
        p.translate(0,-.46)
        p.scale(.52,.52)
        _petal(p,palette,back)
        p.restore()
    eye = QRadialGradient(0,0,.26)
    eye.setColorAt(0,QColor('#c43c62' if variant==9 else '#e2788f'))
    eye.setColorAt(.6,QColor(226,120,150,120))
    eye.setColorAt(1,QColor(255,220,230,0))
    p.setPen(Qt.NoPen)
    p.setBrush(eye)
    p.drawEllipse(QPointF(),.26,.26)
    if back:
        p.setBrush(QColor('#8fa05a'))
        p.drawEllipse(QPointF(),.07,.07)
        return
    for i in range(18):
        p.rotate(20)
        length = .19+.07*((i*7)%3)/2
        tip = QPointF(0,length)
        p.setPen(QPen(QColor(255,244,236,210),.014))
        p.drawLine(QPointF(),tip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#f2c14e' if i%2 else '#e8a93a'))
        p.drawEllipse(tip,.024,.024)


@lru_cache(maxsize=48)
def _sprite(kind, variant, back=False):
    image = _image(128)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(64,64)
        p.scale(64,64)
        if kind=='Fireflies':
            glow = QRadialGradient(0,0,1)
            for pos,rgba in ((0,(255,255,241,255)),(.074,(255,255,198,255)),(.14,(255,243,91,216)),
                             (.27,(235,255,89,96)),(.54,(213,249,68,28)),(1,(226,247,79,0))):
                glow.setColorAt(pos,QColor(*rgba))
            p.fillRect(QRectF(-1,-1,2,2),glow)
        elif kind=='Cherry blossoms':
            _blossom(p,variant,back)
        else:
            _leaf(p,variant)
            if back:
                # The underside of a leaf is paler and more matte.
                p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
                p.fillRect(QRectF(-1,-1,2,2),QColor(236,224,196,82))
    # Mip levels keep small, tumbling silhouettes from sparkling on and off.
    return tuple(image.scaled(size,size,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                 for size in (8,16,32,64,128))


@lru_cache(maxsize=4)
def _particles(kind):
    rng = Random(3807)
    return sorted((rng.random()**2,rng.random(),rng.random(),rng.random(),
                   rng.random(),rng.randrange(10)) for _ in range(
                       {'Hurricane':215,'Fireflies':630,'Falling leaves':1000,
                        'Cherry blossoms':1710}[kind]))


def _orientation(roll, pitch, yaw):
    """Project a rotated flat sprite orthographically.

    Roll turns the petal about its long axis, pitch about its width, and yaw
    within the picture. Returns the 2D linear map and whether the front faces us.
    """
    ca,sa,cb,sb = cos(roll),sin(roll),cos(pitch),sin(pitch)
    # Never let a petal vanish completely when seen exactly edge-on.
    ca = ca if abs(ca)>.1 else (.1 if ca>=0 else -.1)
    a,b,c,d = ca,0.,sa*sb,cb
    cy,sy = cos(yaw),sin(yaw)
    return (cy*a-sy*c, cy*b-sy*d, sy*a+cy*c, sy*b+cy*d), ca*cb>0


def _drift(p, kind, amount, phase, size):
    insects = kind=='Fireflies'
    gale = kind=='Hurricane'
    pink = kind=='Cherry blossoms'
    for i,(near,u,v,seed,density,variant) in enumerate(_particles(kind)):
        if density>=amount:
            continue
        alpha = min(1.,(amount-density)*12)
        a = tau*(seed+phase*(1+i%3))
        back = False
        if insects:
            x = u+.024*sin(a)+.011*sin(tau*(phase+v))
            y = .26+.56*v+.024*cos(a)+.008*cos(a*2)
            bright = (.5+.5*cos(a))**3
            alpha *= .12+.88*bright
            radius = (.006+near*.02)*(.87+.32*bright)
            matrix = (1.,0.,0.,1.)
        elif gale:
            x = u+(2+i%3)*phase+.053*sin(a)
            y = v+phase+.044*sin(tau*(u+phase*2))
            radius = .0017+.009*near
            yaw = (68+30*cos(a))*tau/360
            fold = .23+.29*abs(sin(a))
            alpha *= .73
            cy,sy = cos(yaw),sin(yaw)
            matrix = (cy*fold,-sy,sy*fold,cy)
        else:
            # Each particle makes an integer number of trips, swings and
            # turns, so every motion matches when the six-second loop restarts.
            travel = phase*(1+int(near>.89))
            fall = (v+travel)%1
            gust = tau*(fall+u+.1*sin(a))
            swings = 3+int(seed*4)
            swing = tau*(swings*phase+7*seed)
            reach = (.0035+.011*near)*(.6+.8*((seed*13)%1))
            # A falling-leaf pendulum: the petal slides from side to side,
            # banking into each pass and briefly rising at the end of a swing.
            y = fall+.012*sin(a)+.009*cos(gust)+.42*reach*cos(2*swing)
            x = (u+(.22+.16*near)*fall+.033*sin(gust)+.012*cos(a)
                 +reach*sin(swing))
            # Hide the return at the poles, where azimuth is ambiguous.
            alpha *= min(1.,fall*18,(1-fall)*18)*(.54+.46*near**.5)
            radius = (.0021+.014*near if pink else .0027+.020*near)*(.78+.46*seed)
            if pink and variant>=8:
                if i%3:
                    variant %= 8
                else:
                    radius *= 1.62
            turn = 1 if i%2 else -1
            if (seed*29)%1<(.38 if pink else .55):
                # Autorotating tumblers spin end over end about the long axis.
                roll = tau*(turn*(2+i%3)*phase+seed)
                pitch = .45*sin(swing+3*seed)
                yaw = tau*(seed+turn*phase)+.4*sin(gust)
            else:
                roll = 1.05*cos(swing)+.25*sin(gust)
                pitch = .55*sin(2*swing+seed*5)+.35
                yaw = tau*seed+.5*sin(swing)+.3*sin(gust)
            matrix,front = _orientation(roll,pitch,yaw)
            back = not front
        radius *= size
        x,y = (x%1)*size,(y%1)*size
        level = min(4,max(0,round(2*radius).bit_length()-3))
        if not insects and not gale and near>.95:
            # Petals closest to the lens fall outside the depth of field.
            level = max(0,level-2)
            alpha *= .82
        particle = _sprite(kind,0 if insects else variant,back)[level]
        p.setOpacity(alpha)
        m11,m21,m12,m22 = matrix
        target = QRectF(-radius,-radius,2*radius,2*radius)
        for left in _wrap(x,radius,size):
            p.setTransform(QTransform(m11,m12,m21,m22,left,y))
            p.drawImage(target,particle)
    p.resetTransform()


def _wrap(x, radius, size):
    yield x
    if x<radius:
        yield x+size
    if x>size-radius:
        yield x-size


_CLOUD_SIZE = 256


@lru_cache(maxsize=1)
def _cloud_bank():
    """Sample the warped spray once at double resolution, including its travel."""
    resolution = 2*_CLOUD_SIZE
    # Horizontal travel wraps. Leave room above for the vertical displacement.
    top = int(.42*resolution)+1
    columns = np.arange(resolution)
    x = columns.astype(np.float32)/resolution
    y = np.arange(-top,resolution,dtype=np.float32)[:,None]/resolution
    grid = np.random.default_rng(3807).random((64,64),dtype=np.float32)

    def band(freq,height,warp=0):
        # The vertical warp never changes the horizontal interpolation.
        # Preblend the two periodic copies on the 64 lattice rows.
        u = x*freq
        a = u.astype(np.int32)
        dx = u-a.astype(np.float32)
        dx = dx*dx*(3-2*dx)
        def row(i):
            return grid[:,i%64]*(1-dx)+grid[:,(i+1)%64]*dx
        strip = row(a)*(1-x)+row(a-freq)*x
        v = y*height+warp
        b = np.floor(v).astype(np.int32)
        dy = v-b.astype(np.float32)
        dy = dy*dy*(3-2*dy)
        return strip[b%64,columns]*(1-dy)+strip[(b+1)%64,columns]*dy

    low = band(5,12)
    cloud = .53*low+.28*band(11,26,2*low)+.19*band(35,98,4*low)
    return np.tile(cloud,(1,2)),top


def _clouds(gale, phase, amount):
    """Advect two layers, restarting each while the other is fully visible."""
    cloud,top = _cloud_bank()
    size = _CLOUD_SIZE
    span = size*2
    def bank(t,off):
        u,v = (off-1.25*t)%1*span,top-.42*t*span
        x,y = int(u),int(v)
        dx,dy = u-x,v-y
        def row(j):
            strip = cloud[j:j+span:2,x:x+span]
            return strip[:,::2]*(1-dx)+strip[:,1::2]*dx
        return row(y)*(1-dy)+row(y+1)*dy
    weight = .5-.5*cos(tau*phase)
    n = bank(phase,0)*weight+bank((phase+.5)%1,.4)*(1-weight)
    veil = np.clip((.54+.53*n)*amount,0,.96)
    hue = (75,55,36) if gale else (230,217,202)
    light = np.clip(.34+1.37*n if gale else .74+.51*n,0,1.7)
    # Duplicate the opposite edges for smooth filtering across the tile seam.
    image = QImage(size+2,size,QImage.Format_ARGB32_Premultiplied)
    pixels = np.frombuffer(image.bits(),np.uint8).reshape(size,size+2,4)
    for i,channel in enumerate(hue):
        pixels[:,1:-1,i] = veil*np.minimum(light*channel,255)
    pixels[:,1:-1,3] = veil*255
    pixels[:,0] = pixels[:,-2]
    pixels[:,-1] = pixels[:,1]
    return image


@lru_cache(maxsize=2)
def _streaks(gale):
    rng = np.random.default_rng(4590)
    return rng.random((4,12000 if gale else 8800))


@lru_cache(maxsize=384)
def _trail(length,width,alpha):
    """Four texels per pixel, with a one-pixel fade across each edge."""
    pad = ceil(2*width)+3
    h,w = 2*pad,4*length+2*pad
    x = (np.arange(w)-(w-1)/2)/4
    y = (np.arange(h)-(h-1)/2)/4
    # Distance to the segment includes the round caps. Evaluate coverage
    # at the destination pixel scale to avoid shimmer as a streak rotates.
    distance = np.hypot(np.maximum(0,np.abs(x)-length/2),y[:,None])
    opacity = np.clip(.5*(width+1)-distance,0,1)*alpha
    image = QImage(w,h,QImage.Format_ARGB32_Premultiplied)
    pixels = np.frombuffer(image.bits(),np.uint8).reshape(h,w,4)
    pixels[:] = opacity[:,:,None]*(np.array([246,231,215,255])/255)+.5
    return image


def _draw_streaks(p,x,y,dx,dy,width,alpha):
    if width<=1:
        p.setPen(QPen(QColor(215,231,246,alpha),width,Qt.SolidLine,Qt.RoundCap))
        p.drawLines(list(map(QLineF,x,y,x+dx,y+dy)))
        return
    # Qt tessellates every stroke wider than a pixel. Reuse the nearest
    # prerendered length, rotating and stretching to the exact endpoints.
    length = np.hypot(dx,dy)
    span = np.maximum(1,np.rint(length).astype(int))
    trails = {n:_trail(int(n),width,alpha) for n in np.unique(span)}
    pad = next(iter(trails.values())).height()/2
    offset = QPointF(-pad,-pad)
    transforms = map(QTransform,dx/(4*span),dy/(4*span),-dy/(4*length),dx/(4*length),x,y)
    p.save()
    p.setRenderHint(QPainter.Antialiasing,False)
    for matrix,n in zip(transforms,span):
        p.setTransform(matrix)
        p.drawImage(offset,trails[n])
    p.restore()


def _squall(p,gale,amount,phase,size):
    # Shutter-length rain slashes and four depth planes of blowing snow.
    pad = size/_CLOUD_SIZE
    p.setCompositionMode(QPainter.CompositionMode_Source)
    p.drawImage(QRectF(-pad,0,size+2*pad,size),_clouds(gale,phase,amount))
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    count = int(_streaks(gale).shape[1]*amount)
    u,v,r,s = _streaks(gale)[:,:count]
    gust = np.sin(tau*(phase*2+v))
    speed = 1+(r*3).astype(int)
    x = (u+speed*phase+.038*gust)%1
    y = (v+phase*(1+(r>.83))+.032*np.sin(tau*(phase+u)))%1
    length = (.003+.036*r**3 if gale else .0008+.008*r**3)*(.6+.8*u)
    dx = size*length
    dy = dx*((.36 if gale else .52)+.12*gust+.15*(s-.5))
    x,y = x*size,y*size
    bins = (r*4).astype(int)
    p.setRenderHint(QPainter.Antialiasing)
    for j in range(4):
        near = (j+.5)/4
        width = size*((.00016+.00062*near**3) if gale else (.00053+.0031*near**4))
        opacity = min(1.,width/.68)*(.11+.23*near if gale else .42+.48*near)
        width = max(.68,width)
        i = np.flatnonzero(bins==j)
        if len(i):
            # Wrap both ends, including the round caps. Only the few
            # streaks crossing a tile edge need a translated copy.
            left = i[x[i]<width]
            right = i[x[i]+dx[i]+width>size]
            start = np.concatenate((x[i],x[left]+size,x[right]-size))
            index = np.concatenate((i,left,right))
            _draw_streaks(p,start,y[index],dx[index],dy[index],width,round(opacity*255))
    if gale:
        _drift(p,'Hurricane',amount,phase,size)


def _paint(kind,amount,size,phase):
    storm = kind in ('Hurricane','Blizzard')
    # The cloud layer replaces every destination pixel, including the alpha.
    image = QImage(size,size,QImage.Format_ARGB32_Premultiplied) if storm else _image(size)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if storm:
            _squall(p,kind=='Hurricane',amount,phase,size)
        else:
            tint,veil = {'Cherry blossoms':('#fff1f4',.025),'Falling leaves':('#ffaf52',.061),
                         'Fireflies':('#0c213d',.63)}[kind]
            color = QColor(tint)
            color.setAlphaF(amount*veil)
            p.fillRect(image.rect(),color)
            _drift(p,kind,amount,phase,size)
    return image


@lru_cache(maxsize=2)
def _still(kind,amount,size):
    return _paint(kind,amount,size,0.)


def field(kind,amount,scale,phase=0.):
    """Limit texture memory for telephoto shots. Never cache frames of a loop."""
    size = 768 if scale<420 else 1536 if scale<900 else 2304 if scale<1500 else 3072
    phase %= 1.
    return _paint(kind,amount,size,phase) if phase else _still(kind,amount,size)
