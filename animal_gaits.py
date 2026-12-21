"""Articulated locomotion for Embercut's transparent animal plates.

The route owns world motion. Paws move against that motion at constant speed
during stance. Swing, lift and weight transfer are computed in plate space.
All cycles have an integer frame count on the 24 fps prop clock.
"""
from functools import lru_cache
from math import atan2, cos, degrees, hypot, isfinite, pi, sin, sqrt, tau

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QImage, QPainter, QPainterPath, QLinearGradient,
                           QRadialGradient, QPen, QBrush)
if __package__:
    from . import wildlife
else:
    import wildlife


# Cycle length in frames and travel in multiples of the original plate width.
_CYCLES = {
    'wildlife-deer': (28, .30),
    'wildlife-fox': (21, .33),
    'wildlife-dog': (24, .30),
    'cat': (23, .27),
    'wildlife-rabbit': (16, .44),
    'wildlife-squirrel': (13, .40),
    'wildlife-robin': (12, .39),
    'wildlife-owl': (18, .25),
    'wildlife-mallard': (36, .43),
}
PERIODS = {k: frames/24 for k, (frames, _) in _CYCLES.items()}
STRIDES = {k: amount for k, (_, amount) in _CYCLES.items()}


def facing(key):
    if key not in PERIODS:
        raise KeyError(key)
    return -1


@lru_cache(maxsize=10)
def _source(species):
    if species == 'cat':
        image = QImage(str(wildlife.ART.parent/'library'/'animals'/'breathing.png'))
        if image.isNull():
            raise ValueError('Missing ginger cat plate.')
        return image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    return wildlife._plate('wildlife-'+species)


def _polygon(points):
    shape = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        shape.lineTo(*point)
    shape.closeSubpath()
    return shape


@lru_cache(maxsize=96)
def _tile(species, points, shade):
    mask = _polygon(points)
    rect = mask.boundingRect().toAlignedRect()
    tile = QImage(rect.size(), QImage.Format_ARGB32_Premultiplied)
    tile.fill(Qt.transparent)
    with QPainter(tile) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(-rect.x(),-rect.y())
        p.setClipPath(mask)
        p.drawImage(0,0,_source(species))
        if shade:
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.fillRect(rect, QColor(33,19,11,shade))
    return rect.topLeft(), tile


def _draw(p, species, points, shade=0):
    at, tile = _tile(species, points, shade)
    p.drawImage(at, tile)


def _joint(p, pivot, angle):
    x,y = pivot
    p.translate(x,y)
    p.rotate(angle)
    p.translate(-x,-y)


def _segment(p, species, points, bind_start, bind_end, start, end, shade=0):
    """Attach the original fur to a bone with overlapping joint margins."""
    ax, ay = bind_end[0]-bind_start[0], bind_end[1]-bind_start[1]
    bx, by = end[0]-start[0], end[1]-start[1]
    p.save()
    p.translate(*start)
    p.rotate(degrees(atan2(by,bx)))
    p.scale(hypot(bx,by)/hypot(ax,ay),1)
    p.rotate(-degrees(atan2(ay,ax)))
    p.translate(-bind_start[0], -bind_start[1])
    _draw(p, species, points, shade)
    p.restore()


def _foot(phase, stride, height, stance=.62):
    """Stance tracks ground. The swing arc leaves and meets it tangentially."""
    u = phase % 1.
    swing = max(0., (u-stance)/(1-stance))
    contact = u - swing*swing*(3.-2.*swing)
    lift = sin(pi*swing)**2
    return stride*(contact-stance*.5), height*lift, swing


def _knee(root, ankle, upper, lower, bend):
    """Two-link inverse kinematics with a softly extended reach at contact."""
    x, y = root
    dx, dy = ankle[0]-x, ankle[1]-y
    reach = max(.001, hypot(dx,dy))
    along = (upper*upper - lower*lower + reach*reach) / (2*reach)
    normal = sqrt(max(0.,upper*upper - along*along))
    return x + (dx*along+dy*normal*bend)/reach, y + (dy*along-dx*normal*bend)/reach


# Shared paths overlap where a joint flexes. The original grazing head lifts
# at the base of the neck, independently of the four-beat lateral walk.
_DEER_HEAD = ((0,0),(430,0),(495,166),(465,243),(435,282),(405,303),(324,440),
              (302,556),(0,556))
_DEER_BODY = ((432,0),(920,0),(920,282),(805,279),(758,238),(720,222),(690,233),
              (656,256),(628,266),(583,276),(552,261),(523,257),(477,277),(449,281),
              (412,285),(391,252),(382,213),(387,162),(402,115))
# Upper, lower and hoof are each driven from a separate pivot.
_DEER_FRONT = (
    ((476,226),(496,196),(529,200),(547,219),(552,245),(537,344),
     (514,377),(496,379),(480,339),(480,315),(490,268)),
    ((487,350),(506,341),(517,352),(521,482),(486,492),(477,486)),
    ((484,473),(498,467),(508,473),(512,531),(450,531),(450,493)),
    ((520,244),(502,362),(493,484)))
_DEER_REAR = (
    ((665,188),(725,148),(784,172),(792,242),(810,293),(815,314),(809,338),
     (802,347),(778,350),(769,338),(756,317),(734,298),(714,278),(695,259),(676,235)),
    ((775,312),(804,312),(813,322),(812,466),(806,481),(776,489),(766,363)),
    ((780,458),(798,458),(810,466),(815,524),(747,526),(747,490)),
    ((735,210),(792,333),(793,475)))


def _deer_leg(p, u, rear, far, bounce):
    phase = u + (.5 if far else 0.) - (0 if rear else .24)
    dx, lift, swing = _foot(phase, 276, 52 if rear else 61)
    upper, lower, hoof, (a,b,c) = _DEER_REAR if rear else _DEER_FRONT
    x = (716 if rear else 493) + (-22 if far else 14)
    root = (x, (218 if rear else 243) + bounce)
    ankle = (x + (20 if rear else -24) + dx, (478 if rear else 486) - lift - (6 if far else 0))
    knee = _knee(root, ankle, 132 if rear else 115, 150 if rear else 135, .83 if rear else -.63)
    shade = 68 if far else 0
    _segment(p,'deer',upper,a,b,root,knee,shade)
    _segment(p,'deer',lower,b,c,knee,ankle,shade)
    p.save()
    p.translate(*ankle)
    # The toe rolls after push-off before unfolding ahead of the body.
    p.rotate(-34*sin(tau*swing)*sin(pi*swing))
    p.translate(-c[0],-c[1])
    _draw(p,'deer',hoof,shade)
    p.restore()


def _deer(p, u):
    bounce = 5*cos(2*tau*u)
    for rear in (True,False):
        _deer_leg(p,u,rear,True,bounce)
    p.save()
    p.translate(0,bounce)
    _draw(p,'deer',_DEER_BODY)
    _joint(p,(432,194),30+2.2*sin(2*tau*u-.3))
    _draw(p,'deer',_DEER_HEAD)
    p.restore()
    for rear in (True,False):
        _deer_leg(p,u,rear,False,bounce)


def _hop(u, stride, height, stance=.38):
    """Contact, spring, ballistic flight and a soft landing."""
    phase = u % 1.
    air = max(0.,(phase-stance)/(1-stance))
    lift = 4*air*(1-air)
    compression = sin(pi*min(1.,phase/stance))**2
    return stride*(phase - air - .5*stance), height*lift, compression, air


def _rabbit(p,u):
    dx,h,squash,air = _hop(u,308,56,.32)
    p.translate(dx,0)
    bob = -h + 15*squash
    # Hind legs push off last and tuck well forward before landing.
    fore = sin(pi*air)**2
    hip = (470,392+bob)
    hock = (494+31*fore,513-h-30*fore)
    toe = (348+30*sin(tau*air),549-h-18*fore)
    front = (271,407+bob)
    wrist = (245-63*fore,536-h+17*fore)
    for far in (True,False):
        shade = 52 if far else 0
        p.save()
        if far:
            p.translate(-24,-5)
        _segment(p,'rabbit',((300,530),(330,513),(380,511),(450,489),(486,487),(511,507),(519,533),(503,558),(290,565),(285,549)),
                 (495,517),(343,551),hock,toe,shade)
        _segment(p,'rabbit',((374,329),(430,272),(490,272),(548,308),(568,375),(561,433),(542,478),(514,518),(493,531),(464,531),(405,483),(377,435),(364,385)),
                 (470,385),(491,517),hip,hock,shade)
        _segment(p,'rabbit',((233,400),(274,381),(311,412),(307,455),(287,488),(268,538),(245,549),(223,544),(242,474)),
                 (271,421),(245,534),front,wrist,shade)
        p.save()
        p.translate(wrist[0]-245,wrist[1]-536)
        _joint(p,(245,536),-20*sin(tau*air)*fore)
        _draw(p,'rabbit',((186,541),(206,531),(229,529),(250,511),(268,518),(263,550),(246,561),(176,564),(178,550)),shade)
        p.restore()
        p.restore()
        if far:
            p.save()
            p.translate(0,bob)
            _joint(p,(360,369),4*sin(tau*air))
            _draw(p,'rabbit',((123,306),(202,234),(350,194),(569,199),(663,392),
                              (659,562),(548,552),(523,536),(509,516),(470,478),(387,514),
                              (327,505),(282,477),(251,467),(236,476),(212,483),
                              (193,476),(141,451),(126,392)))
            _joint(p,(246,275),4*fore-4*squash)
            _draw(p,'rabbit',((12,0),(354,0),(301,202),(280,286),(254,339),(151,385),(12,359)))
            p.restore()


def _robin(p,u):
    dx,h,squash,air = _hop(u,280,65,.36)
    p.translate(dx,0)
    body = -h+20*squash
    for x,foot,leg,paw in (
        (290,227,((261,374),(307,383),(248,502),(202,506)),
         ((145,499),(222,474),(295,484),(293,539),(141,540))),
        (359,322,((334,375),(380,377),(335,519),(298,521)),
         ((253,522),(316,491),(387,496),(401,552),(250,551)))):
        lift = sin(pi*air)**2
        joint = (foot + 46*sin(tau*air), 506-h-30*lift)
        _segment(p,'robin',leg,(x,399),(foot,502),(x,399+body),joint)
        p.save()
        p.translate(joint[0]-foot,joint[1]-502)
        _joint(p,(foot,502),-34*lift)
        _draw(p,'robin',paw)
        p.restore()
    p.translate(0,body)
    _joint(p,(337,333),4*sin(tau*air))
    p.save()
    _joint(p,(480,312),-8*sin(pi*air))
    _draw(p,'robin',((446,261),(692,289),(690,443),(540,435),(471,350)))
    p.restore()
    _draw(p,'robin',((40,30),(456,32),(521,309),(488,365),(389,390),
                     (353,404),(334,421),(303,418),(241,406),(78,370)))


def _mallard(p,u):
    p.translate(-645,-446)
    wildlife._mallard(p,6*u,'bob')
    p.setBrush(Qt.NoBrush)
    for i in range(4):
        age = (u*2+i/4)%1.
        p.setPen(QPen(QColor(225,240,250,round(120*sin(pi*age))),3))
        x,y = 1370+173*age,936+13*age
        p.drawLine(QPointF(x-70,y+11),QPointF(x+53,y+29))


def _owl(p,u):
    dx,h,squash,air = _hop(u,103,45,.46)
    p.translate(dx,0)
    bob = -h+10*squash
    for x in (153,254):
        p.save()
        p.translate(0,-h-4*sin(pi*air))
        _joint(p,(x,502),6*sin(tau*air))
        _draw(p,'owl',((x-29,466),(x+37,475),(x+47,506),(x+52,530),(x+46,562),(x-50,561),(x-49,508)))
        p.restore()
    p.translate(0,bob)
    _joint(p,(205,434),2.2*sin(tau*u))
    _draw(p,'owl',((0,203),(400,202),(407,511),(336,521),(268,501),(230,528),(191,526),
                   (150,497),(115,512),(58,533),(11,460)))
    _joint(p,(203,191),-4*sin(tau*u))
    _draw(p,'owl',((2,0),(405,0),(333,217),(285,263),(123,265),(68,204)))


def _squirrel(p,u):
    dx,h,squash,air = _hop(u,280,46,.32)
    bob = -h + 14*squash
    p.translate(dx,0)
    p.save()
    p.translate(0,bob)
    _joint(p,(388,497),6*sin(tau*u-.75)+1.5*sin(pi*air))
    _draw(p,'squirrel',((304,18),(663,18),(671,482),(519,554),(383,557),
                        (346,538),(377,410),(340,303),(318,249)))
    p.restore()
    for far in (True, False):
        shade = 52 if far else 0
        x = 228 if far else 316
        launch = sin(tau*air)
        toe = (x-95+50*launch, 549-h-16*sin(pi*air))
        hock = (x+10+34*sin(pi*air),532-h)
        _segment(p,'squirrel',((223,547),(237,537),(251,532),(279,531),(319,514),(340,528),(343,544),(328,557),(212,561)),
                 (328,535),(221,552),hock,toe,shade)
        _segment(p,'squirrel',((275,362),(311,343),(360,355),(389,387),(396,445),(382,508),(336,541),(306,539),(284,521),(264,478),(257,412)),
                 (329,380),(328,535),(x,384+bob),hock,shade)
        if far:
            p.save()
            p.translate(0,bob)
            _joint(p,(297,414),5*sin(tau*air)-5*sin(pi*air))
            _draw(p,'squirrel',((32,213),(282,216),(372,277),(403,368),(366,477),
                                (350,498),(279,518),(228,517),(130,481),(35,390)))
            _joint(p,(167,277),4*sin(pi*air))
            _draw(p,'squirrel',((16,18),(260,33),(290,232),(236,285),(163,307),(57,319)))
            p.restore()


_COAT = {'cat': (326,94,177,80), 'fox': (351,208,114,62), 'dog': (315,110,118,96)}
_TINT = {'cat':(187,92,33), 'dog':(222,158,94), 'fox':(195,94,34)}


@lru_cache(maxsize=3)
def _texture(species):
    """Carry the hair detail of the original coat across the standing pose."""
    tile = _source(species).copy(*_COAT[species]).convertToFormat(QImage.Format_RGBA8888)
    width,height = tile.width(),tile.height()
    pixels = np.frombuffer(tile.constBits(),np.uint8).reshape((height,width,4))
    light = pixels[:,:,1].astype(np.float32)
    # Keep individual strands. Remove the original plate's large shadows so
    # they cannot follow a leg across the newly posed torso.
    detail = light - sum(np.roll(light, offset, axis) for offset in (-3,3) for axis in (0,1))*.25
    y,x = np.ogrid[:640,:1024]
    row = y + (9*np.cos(x*.025)).astype(int)
    col = x + (8*np.sin(y*.049)).astype(int)
    hair = .65*detail[row % height, col % width]
    grain = np.random.default_rng(712).standard_normal(hair.shape,dtype=np.float32)
    hair += sum(np.roll(grain,(i,i//3),(0,1)) for i in range(6))*2.8
    hair += np.sin(x*.05 + np.sin(y*.041))*3.3
    if species=='cat':
        stripes = np.cos(.082*x+1.4*np.sin(.018*y+.033*x))
        hair -= (np.maximum(stripes,0)**3*39).astype(np.float32)
    coat = np.empty((640,1024,4), np.uint8)
    for i,tone in enumerate(_TINT[species]):
        coat[:,:,i] = np.clip(hair+tone,0,255)
    coat[:,:,3] = 255
    return QBrush(QImage(coat.data,1024,640,QImage.Format_RGBA8888).copy())


def _fur(p,species,outline,shade=0,leg=False):
    rect = outline.boundingRect()
    p.fillPath(outline,_texture(species))
    light = QLinearGradient(rect.topLeft(),rect.bottomLeft())
    light.setColorAt(0., QColor(255,224,185,0 if leg else 120))
    light.setColorAt(.36, Qt.transparent)
    light.setColorAt(.72, QColor(54,23,14,56))
    light.setColorAt(1., QColor(36,17,9,82))
    p.fillPath(outline,light)
    if shade:
        p.fillPath(outline,QColor(30,16,11,shade))


def _eye(p,x,y,rx,ry,amber=False):
    p.save()
    p.translate(x,y)
    p.scale(rx/12,ry/8)
    iris = QRadialGradient(QPointF(-1,0),12)
    iris.setColorAt(.16,QColor('#0d0608'))
    iris.setColorAt(.52,QColor('#443120' if amber else '#28190f'))
    iris.setColorAt(.77,QColor('#97a16a' if amber else '#935432'))
    iris.setColorAt(1.,QColor('#291606'))
    eye = QPainterPath(QPointF(-14,0))
    eye.cubicTo(-10,-10,7,-13,14,-2)
    eye.cubicTo(9,10,-9,11,-14,0)
    p.setPen(QPen(QColor(43,21,13),1.7))
    p.setBrush(iris)
    p.drawPath(eye)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#100c0a'))
    p.drawEllipse(QPointF(-2,-1),4 if amber else 6,7)
    p.setBrush(QColor(255,251,243,220))
    p.drawEllipse(QPointF(-4,-4),2,1.5)
    p.setBrush(QColor(252,229,201,140))
    p.drawEllipse(QPointF(3,2),1.2,.8)
    p.restore()


def _head(p,species):
    if species=='fox':
        p.translate(185,12)
        p.scale(.9,.9)
        p.translate(-211,-198)
        _draw(p,'fox',((22,0),(317,0),(323,157),(323,192),(310,241),(291,263),
                       (260,282),(222,291),(198,283),(177,269),(164,253),(44,267)))
    elif species=='dog':
        p.translate(186,7)
        p.rotate(22)
        p.scale(.90,.90)
        p.translate(-157,-223)
        _draw(p,'dog',((6,37),(192,53),(234,96),(255,107),(273,134),(279,161),(275,191),(269,216),
                       (282,251),(272,277),(248,300),(217,294),(199,275),(174,277),(145,289),
                       (128,307),(117,317),(99,325),(70,328),(44,322),(6,313)))
        _eye(p,149,226,13,9)
        _eye(p,84,228,8,7)
    else:
        p.translate(215,4)
        p.rotate(12)
        p.scale(.85,.85)
        p.translate(-155,-155)
        _draw(p,'cat',((7,0),(174,0),(217,46),(238,38),(244,68),(255,95),(269,127),(266,174),
                       (254,215),(227,238),(215,251),(179,257),(149,240),(118,234),(85,237),
                       (59,229),(44,216),(31,187),(9,152)))
        _eye(p,152,202,16,10,True)
        _eye(p,219,183,12,9,True)


def _chain(points):
    """A continuous tapered silhouette through the joint radii."""
    result = QPainterPath()
    result.setFillRule(Qt.WindingFill)
    for x,y,r in points:
        result.addEllipse(QPointF(x,y),r,r)
    for (x,y,r),(xx,yy,rr) in zip(points,points[1:]):
        length = hypot(xx-x,yy-y)
        if length<=abs(r-rr):
            continue
        dx,dy = (xx-x)/length,(yy-y)/length
        offset = (r-rr)/length
        perp = sqrt(1-offset*offset)
        ax,ay = dx*offset+dy*perp,dy*offset-dx*perp
        bx,by = dx*offset-dy*perp,dy*offset+dx*perp
        result.addPath(_polygon(((x+r*ax,y+r*ay),(xx+rr*ax,yy+rr*ay),
                                 (xx+rr*bx,yy+rr*by),(x+r*bx,y+r*by))))
    return result


def _leg(p,species,rear,far,u,back,bounce,ground):
    phase = u + (.5 if far else 0.) - (0 if rear else .22)
    key = 'cat' if species=='cat' else 'wildlife-'+species
    dx,lift,swing = _foot(phase,STRIDES[key]*1000,ground*.118,.61)
    phase_lift = sin(pi*swing)
    x = (637 if rear else 320) + (-20 if far else 8)
    toe_x = x+dx+(18 if rear else -20)
    toe_y = ground-12-lift-(6 if far else 0)
    r = .81 if species=='cat' else .87 if species=='fox' else 1.
    if rear:
        # Stifle and hock fold oppositely while the pelvic joint carries weight.
        root = (x,back+bounce,65*r)
        knee = (x-42+.26*dx,back+ground*.218-lift*.24+bounce,39*r)
        ankle = (x+38+.66*dx,ground*.80-lift*.86,21*r)
    else:
        root = (x,back+bounce,52*r)
        knee = (x+10+.35*dx,back+ground*.214-lift*.22+bounce,31*r)
        ankle = (x-9+.78*dx-19*phase_lift,ground*.824-lift,17*r)
    toe_angle = -.44*sin(tau*swing)*phase_lift
    heel = (toe_x+3,toe_y-6,16*r)
    tip = (toe_x-27*cos(toe_angle),toe_y-27*sin(toe_angle),11*r)
    leg = _chain([root,knee,ankle,heel,tip])
    _fur(p,species,leg,93 if far else 0,True)
    dark = QLinearGradient(QPointF(x,back),QPointF(x,ground))
    dark.setColorAt(.4,Qt.transparent)
    dark.setColorAt(.8,QColor(30,15,9,138 if species=='fox' else 15))
    dark.setColorAt(1.,QColor(30,15,9,186 if species=='fox' else 52))
    p.fillPath(leg,dark)
    p.save()
    p.translate(*tip[:2])
    p.rotate(degrees(toe_angle))
    p.setPen(QPen(QColor(42,21,14,149),1.4))
    p.setBrush(Qt.NoBrush)
    for i in range(3):
        p.drawArc(QRectF(-3+i*6,0,11,16),111*16,87*16)
    p.restore()


def _tail(p,species,u,back):
    p.save()
    p.translate(665,back-29)
    p.rotate(6*sin(tau*u))
    if species=='fox':
        p.rotate(21)
        p.scale(-.78,.88)
        p.translate(-672,-337)
        _draw(p,'fox',((687,279),(730,299),(730,460),(278,460),(298,412),
                       (324,383),(348,358),(401,331),(515,305),(630,276)))
    elif species=='dog':
        tail = QPainterPath(QPointF(-23,-4))
        tail.cubicTo(70,-66,160,110,300,57+48*cos(tau*u))
        tail.cubicTo(192,177,116,83,-20,57)
        _fur(p,species,tail)
    else:
        tip = 95+29*sin(tau*u-.8)
        tail = QPainterPath(QPointF(-18,-25))
        tail.cubicTo(80,-60,122,103,226,tip)
        tail.cubicTo(277,tip,260,tip-60,285,tip-58)
        tail.cubicTo(317,tip-57,294,tip+49,218,tip+41)
        tail.cubicTo(110,tip+27,72,12,-18,22)
        _fur(p,species,tail)
    p.restore()


def _quadruped(p,species,u,w,h):
    # Sleeping source poses supply the coat and face. An upright articulated
    # skeleton replaces the folded body, paws and resting eyes.
    p.scale(w/1000,w/1000)
    ground = .93*h*1000/w
    back = ground*(.41 if species!='dog' else .433)
    bounce = .012*ground*cos(2*tau*u)
    _tail(p,species,u,back+bounce)
    for rear in (True,False):
        _leg(p,species,rear,True,u,back,bounce,ground)
    torso = QPainterPath(QPointF(171,-39))
    torso.cubicTo(177,-138,249,-143,316,-105)
    torso.cubicTo(369,-76,427,-83,501,-90)
    torso.cubicTo(632,-104,693,-105,704,-37)
    torso.cubicTo(716,70,582,26,502,75)
    torso.cubicTo(364,103,290,112,250,78)
    torso.cubicTo(218,48,183,19,171,-39)
    torso.translate(0,back+bounce)
    _fur(p,species,torso)
    # The chest catches warm bounce light above the planted foreleg.
    ruff = QRadialGradient(QPointF(243,back+42),121)
    ruff.setColorAt(0.,QColor(253,228,197,148 if species=='fox' else 91))
    ruff.setColorAt(1.,Qt.transparent)
    p.fillPath(torso,ruff)
    for rear in (True,False):
        _leg(p,species,rear,False,u,back,bounce,ground)
    p.translate(0,back-50+.35*bounce)
    _joint(p,(270,10),2.4*sin(2*tau*u-.5))
    _head(p,species)


def frame(key,seconds,width=512):
    """Return straight RGBA for the same canvas and ground line as a resting prop."""
    period = PERIODS[key]
    u = (seconds/period)%1. if isfinite(seconds) else 0.
    species = key.removeprefix('wildlife-')
    w,h = (1000,500) if key=='cat' else wildlife._SPECIES[species][2:4]
    width = max(1,min(4096,int(width)))
    out = QImage(width,max(1,round(width*h/w)),QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    with QPainter(out) as p:
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setWindow(0,0,w,h)
        if species in ('dog','cat','fox'):
            _quadruped(p,species,u,w,h)
        else:
            dict(deer=_deer,rabbit=_rabbit,squirrel=_squirrel,robin=_robin,
                 owl=_owl,mallard=_mallard)[species](p,u)
    return out.convertToFormat(QImage.Format_RGBA8888)
