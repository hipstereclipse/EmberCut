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


def _blossom(p, variant):
    """A silk-like petal with a notched tip, or an intact five-petalled flower."""
    flower = variant>=8
    petal = QPainterPath(QPointF(0,.76))
    petal.cubicTo(-.28,.34,-.82,-.35,-.35,-.74)
    petal.quadTo(-.19,-.86,-.02,-.58)
    petal.quadTo(.10,-.93,.34,-.78)
    petal.cubicTo(.79,-.5,.43,.39,0,.76)
    grad = QLinearGradient(-.3,-.73,.12,.69)
    pink = QColor(('#ffb9d8','#f9c7d9','#ef80ab','#ffacc4','#ffeff3')[variant%5])
    grad.setColorAt(0,QColor('#fff6fb'))
    grad.setColorAt(.42,pink)
    grad.setColorAt(1,QColor('#bd365f'))
    for i in range(5 if flower else 1):
        p.save()
        if flower:
            p.rotate(72*i)
            p.scale(.74,.55)
            p.translate(0,-.72)
        p.fillPath(petal,grad)
        p.setPen(QPen(QColor(255,248,253,143),.026))
        p.drawLine(QPointF(-.29,-.41),QPointF(-.04,.46))
        p.restore()
    if flower:
        for i in range(10):
            p.rotate(36)
            pt=QPointF(0,.15+.062*(i%2))
            p.setPen(QPen(QColor('#fff0bd'),.022))
            p.drawLine(QPointF(),pt)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#ffcf51'))
            p.drawEllipse(pt,.038,.038)


@lru_cache(maxsize=32)
def _sprite(kind, variant):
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
            _blossom(p,variant)
        else:
            _leaf(p,variant)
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


def _drift(p, kind, amount, phase, size):
    insects = kind=='Fireflies'
    gale = kind=='Hurricane'
    pink = kind=='Cherry blossoms'
    for i,(near,u,v,seed,density,variant) in enumerate(_particles(kind)):
        if density>=amount:
            continue
        alpha = min(1.,(amount-density)*12)
        a = tau*(seed+phase*(1+i%3))
        if insects:
            x = u+.024*sin(a)+.011*sin(tau*(phase+v))
            y = .26+.56*v+.024*cos(a)+.008*cos(a*2)
            bright = (.5+.5*cos(a))**3
            alpha *= .12+.88*bright
            radius = (.006+near*.02)*(.87+.32*bright)
            yaw,fold = 0,1
        else:
            # Each particle makes an integer number of trips. Both the travel
            # and the flutter match when the six-second loop starts over.
            if gale:
                x = u+(2+i%3)*phase+.053*sin(a)
                y = v+phase+.044*sin(tau*(u+phase*2))
                radius = .0017+.009*near
                yaw = 68+30*cos(a)
                fold = .23+.29*abs(sin(a))
                alpha *= .73
            else:
                travel = phase*(1+int(near>.89))
                fall = (v+travel)%1
                gust = tau*(fall+u+.1*sin(a))
                y = fall+.012*sin(a)+.009*cos(gust)
                x = u+(.22+.16*near)*fall+.033*sin(gust)+.012*cos(a)
                # Hide the return at the poles, where azimuth is ambiguous.
                alpha *= min(1.,fall*18,(1-fall)*18)*(.54+.46*near**.5)
                radius = (.0021+.014*near if pink else .0027+.020*near)*(.78+.46*seed)
                if pink and variant>=8:
                    if i%3:
                        variant %= 8
                    else:
                        radius *= 1.62
                yaw = 360*(seed+phase*(1 if i%2 else -1))+38*sin(gust)
                fold = .22+.78*abs(sin(a+.9*gust))
        radius *= size
        x,y = (x%1)*size,(y%1)*size
        level = min(4,max(0,round(2*radius).bit_length()-3))
        particle = _sprite(kind,0 if insects else variant)[level]
        p.setOpacity(alpha)
        for left in _wrap(x,radius,size):
            p.save()
            p.translate(left,y)
            p.rotate(yaw)
            p.drawImage(QRectF(-radius*fold,-radius,2*radius*fold,2*radius),particle)
            p.restore()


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
            tint,veil = {'Cherry blossoms':('#ffd1dc',.075),'Falling leaves':('#ffaf52',.061),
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
