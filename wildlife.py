"""Articulated animals for the stage and distant scenery.

Each action is a six-second phrase that settles back to its neutral pose.
Coordinates are in the original artwork, keeping the same joint positions at
every render size. Feet are at .93 of the plate, water at .84 on the mallard.
"""
from functools import lru_cache
from math import pi, sin, cos, isfinite
from pathlib import Path

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QColor, QLinearGradient, QRadialGradient

ART = Path(__file__).resolve().parent / 'wildlife'
# x, y, width, height, default fraction of the frame, display name, behaviors
_SPECIES = {
    'dog': (0, 64, 820, 360, .25, 'Sleeping golden retriever',
            dict(breathe='Sleep', dream='Dream', tail='Tail thump')),
    'fox': (786, -4, 760, 460, .18, 'Red fox',
            dict(rest='Rest', listen='Prick ears', sniff='Scent the air')),
    'rabbit': (70, 424, 700, 600, .10, 'Cottontail rabbit',
               dict(sniff='Twitch nose', listen='Turn ears', forage='Forage')),
    'squirrel': (845, 427, 700, 600, .10, 'Red squirrel',
                 dict(nibble='Nibble', tail='Flick tail', listen='Look up')),
    'deer': (-136, -45, 920, 560, .24, 'White-tailed doe',
             dict(graze='Graze', lift='Raise head', **{'ear-flick': 'Twitch ears'})),
    'robin': (816, -56, 720, 580, .074, 'European robin',
              dict(perch='Look around', sing='Sing', tail='Flick tail')),
    'owl': (172, 455, 412, 600, .092, 'Tawny owl',
            dict(watch='Keep watch', tilt='Tilt head', hoot='Hoot')),
    'mallard': (645, 446, 1000, 600, .12, 'Mallard',
                dict(bob='Float', drink='Dip bill', ruffle='Ruffle feathers')),
}
ITEMS = {'wildlife-'+key: dict(name=title, group='Animal', kind='wildlife', aspect=h/w, w=size,
                                ground=.84 if key == 'mallard' else .93)
         for key, (_, _, w, h, size, title, _) in _SPECIES.items()}


def _species(key):
    if key not in ITEMS:
        raise KeyError(key)
    return key.removeprefix('wildlife-')


def enabled(clip):
    return clip.get('layer', 'prop') == 'prop' and clip.get('prop') in ITEMS


def asset(key):
    return ART / (_species(key) + '.png')


def states(key):
    return dict(_SPECIES[_species(key)][-1], still='Hold still')


def natural(key):
    first, second, third, _ = states(key)
    return [dict(state=state, cycles=n, effect='rest', amount=40) for state, n in
            ((first, 3), (second, 1), (first, 2), (third, 1), (first, 4), (second, 1))]


def catalog():
    for key, item in ITEMS.items():
        path = str(asset(key))
        anchor = item['ground']
        y = (.77 if anchor == .84 else .93) - (anchor-.5)*item['w']*item['aspect']*16/9
        yield dict(item, id=key, path=path, thumbnail=path, preview=path,
                   animations=list(states(key).values())[:-1], x=.5, y=round(y, 4))


@lru_cache(maxsize=8)
def _plate(key):
    source = QImage(str(asset(key)))
    if source.isNull():
        raise ValueError('Missing animal plate: ' + key)
    return source.convertToFormat(QImage.Format_ARGB32_Premultiplied)


def frame(key, state, seconds, width=512):
    species = _species(key)
    x, y, w, h, *_ = _SPECIES[species]
    width = min(4096, max(1, int(width)))
    out = QImage(width, max(1, round(width*h/w)), QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    t = float(seconds) % 6. if isfinite(seconds) else 0.
    with QPainter(out) as p:
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setWindow(x, y, w, h)
        if state not in states(key):
            state = next(iter(states(key)))
        if state == 'still':
            p.drawImage(x, y, _plate(key))
        else:
            _DRAW[species](p, t, state)
    return out.convertToFormat(QImage.Format_RGBA8888)



# Clip at a natural seam in the fur or plumage. The root and moving piece
# overlap inside the joint. This keeps the silhouette intact at full travel.
@lru_cache(maxsize=96)
def _shape(points):
    path = QPainterPath(QPointF(*points[0]))
    for xy in points[1:]:
        path.lineTo(*xy)
    path.closeSubpath()
    return path


@lru_cache(maxsize=96)
def _part(key, region, cut, fade):
    x, y, w, h, *_ = _SPECIES[key]
    source = _plate('wildlife-'+key)
    if region is None and not cut:
        return x, y, source
    mask = QPainterPath()
    mask.addRect(x, y, w, h)
    if region:
        mask = mask.intersected(_shape(region))
    for polygon in cut:
        mask = mask.subtracted(_shape(polygon))
    rect = mask.boundingRect().toAlignedRect()
    tile = QImage(rect.size(), QImage.Format_ARGB32_Premultiplied)
    tile.fill(Qt.transparent)
    with QPainter(tile) as brush:
        brush.setRenderHint(QPainter.Antialiasing)
        brush.translate(-rect.x(), -rect.y())
        brush.setClipPath(mask)
        brush.drawImage(x, y, source)
        if fade:
            brush.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            gradient = QLinearGradient(*fade)
            gradient.setColorAt(0., Qt.white)
            gradient.setColorAt(1., Qt.transparent)
            brush.fillRect(rect, gradient)
    return rect.x(), rect.y(), tile


def _draw(p, key, region=None, *cut, fade=None):
    x, y, tile = _part(key, region, cut, fade)
    p.drawImage(x, y, tile)


def _joint(p, x, y, angle):
    p.translate(x, y)
    p.rotate(angle)
    p.translate(-x, -y)


def _pulse(t, start, end):
    return sin(pi*(t-start)/(end-start))**2 if start < t < end else 0.


def _breath(t, count=2):
    return .5 - .5*cos(count*t*pi/3)


def _blink(p, x, y, r, amount, color):
    if amount <= .001:
        return
    p.save()
    p.translate(x, y)
    p.scale(r/20, r/20)
    rim = QPainterPath()
    rim.addEllipse(QRectF(-21, -18, 42, 36))
    p.setClipPath(rim)
    lid = QPainterPath(QPointF(-23, -23))
    lid.lineTo(-23, -15+18*amount)
    lid.quadTo(0, -22+35*amount, 23, -15+18*amount)
    lid.lineTo(23, -23)
    lid.closeSubpath()
    lower = QPainterPath(QPointF(-23, 23))
    lower.lineTo(-23, 17-15*amount)
    lower.quadTo(0, 21-11*amount, 23, 17-15*amount)
    lower.lineTo(23, 23)
    lower.closeSubpath()
    pattern = QRadialGradient(QPointF(-2, -6), 22)
    for pos, value in ((.0, 115), (.68, 89), (1., 40)):
        pattern.setColorAt(pos, QColor(color).lighter(value))
    p.fillPath(lower, pattern)
    p.fillPath(lid, pattern)
    p.setPen(QPen(QColor('#38211c'), 2))
    p.drawPath(lid)
    p.restore()


def _deer(p, t, state):
    # Keep the foreleg rooted as the shoulder, atlas joint and ear move.
    back = ((-149,-50),(334,-50),(273,65),(247,112),(242,143),(248,176),(261,206),(286,244),(276,268),(178,376),(180,508),(-149,508))
    neck = ((-149,-50),(295,-50),(355,122),(321,201),(299,238),(272,255),(191,371),(173,501),(-149,501))
    ear = ((58,199),(129,216),(134,301),(110,334),(66,314))
    _draw(p, 'deer', None, back)
    rise = _pulse(t, .33, 5.5) if state == 'lift' else 0.
    graze = 4.8*_breath(t, 3) if state == 'graze' else 1.8*_breath(t)
    turn = 22*rise + graze
    _joint(p, 296, 149, turn)
    p.save()
    twitch = _pulse(t, .45, .95) + .7*_pulse(t, 1., 1.35) + _pulse(t, 3.25, 3.71)
    _joint(p, 116, 319, (28 if state == 'ear-flick' else 6)*twitch)
    _draw(p, 'deer', ear)
    p.restore()
    _draw(p, 'deer', neck, ((55,199),(132,214),(131,297),(95,321),(69,310)))
    _blink(p, 114, 396, 11, _pulse(t, 2.08, 2.37), '#936e4b')


def _fox(p, t, state):
    head = ((808,0),(1117,0),(1147,189),(1120,291),(1079,325),(923,304),(811,304))
    rear_ear = ((906,-15),(1018,-15),(1021,97),(931,125))
    front_ear = ((1015,13),(1105,13),(1105,137),(1039,150),(1004,103),(1016,73))
    _draw(p, 'fox', None, ((788,-4),(1115,-4),(1139,187),(1086,248),(998,287),(788,266)))
    sniff = _pulse(t, .22, 3.51) + .47*_pulse(t, 3.57, 5.9)
    lift = (11*sniff + .9*sin(t*14)*sniff if state == 'sniff' else 1.5*_breath(t))
    _joint(p, 1060, 263, lift)
    flick = _pulse(t, .33, 1.19) + .62*_pulse(t, 1.34, 2.05) + _pulse(t, 3.53, 4.29)
    flick *= 1 if state == 'listen' else .21
    p.save()
    _joint(p, 984, 103, -16*flick)
    _draw(p, 'fox', rear_ear)
    p.restore()
    _draw(p, 'fox', head, ((905,-4),(1111,-4),(1101,94),(1040,105),(1013,76),(943,109)))
    p.save()
    _joint(p, 1048, 128, 14*flick)
    _draw(p, 'fox', front_ear)
    p.restore()
    _blink(p, 982, 173, 11, _pulse(t, 2.17, 2.56) + _pulse(t, 4.73, 5.01), '#ba713a')


def _rabbit(p, t, state):
    head = ((95,420),(432,420),(320,668),(316,731),(270,785),(120,761))
    ears = ((216,420),(431,420),(432,616),(315,637),(261,608),(223,600))
    near = ((259,612),(275,560),(296,525),(319,502),(325,460),(405,466),(395,622),(291,662))
    far = ((212,469),(314,460),(309,536),(283,619),(246,629),(218,599))
    _draw(p, 'rabbit', None, ((76,411),(455,411),(408,615),(315,677),(255,738),(128,767)))
    forage = _pulse(t, .35, 5.34) if state == 'forage' else 0.
    sniff = _breath(t, 7)*(_pulse(t,.05,2.51)+_pulse(t,3.04,5.61))
    turn = -22*forage - (2.3*sniff if state == 'sniff' else 0.) + 1.2*_breath(t, 3)
    _joint(p, 274, 695, turn)
    flick = (_pulse(t,.24,1.26) + .76*_pulse(t,1.53,2.14) + _pulse(t,3.47,4.91))
    flick *= 1 if state == 'listen' else .2
    p.save()
    _joint(p, 260, 604, -15*flick+11*forage)
    _draw(p, 'rabbit', far)
    p.restore()
    _draw(p, 'rabbit', head, ears)
    p.save()
    _joint(p, 286, 619, 18*flick+9*forage)
    _draw(p, 'rabbit', near)
    p.restore()
    _blink(p, 224, 673, 17, _pulse(t, 2.3, 2.53)+_pulse(t, 5.52, 5.76), '#996f52')


def _squirrel(p, t, state):
    tail = ((1139,475),(1544,475),(1544,1019),(1203,971),(1228,832),(1160,751))
    skull = ((846,430),(1101,430),(1114,668),(1040,746),(956,750),(845,722))
    back = ((1158,428),(1550,428),(1550,1020),(1203,968),(1264,902),(1252,783),(1202,698),(1173,663))
    neck = ((843,432),(1120,431),(1076,616),(1009,719),(951,741),(838,714))
    p.save()
    beat = _pulse(t,.22,1.5) + _pulse(t,1.71,2.74) + _pulse(t,3.6,5.51)
    angle = (-7.8*beat + 1.3*sin(2*pi*t)) if state == 'tail' else -2*_breath(t)
    _joint(p, 1241, 910, angle)
    _draw(p, 'squirrel', tail)
    p.restore()
    _draw(p, 'squirrel', None, back, neck)
    look = 13*_pulse(t,.32,4.22) if state == 'listen' else 0.
    nibble = _breath(t, 15)*(_pulse(t,0,2.75)+_pulse(t,3.08,5.98))
    _joint(p, 1044, 673, look - (3.2 if state == 'nibble' else .6)*nibble + _breath(t,3))
    _draw(p, 'squirrel', skull)
    _blink(p, 986, 669, 14, _pulse(t, 2.58, 2.89)+_pulse(t, 4.71, 4.94), '#9f6641')



def _dog(p, t, state):
    # The ribs lift under the near shoulder. The cheek and front paws stay planted.
    spine = ((92,64),(587,64),(571,158),(540,209),(415,251),(270,233),(154,185))
    ear = ((178,216),(242,220),(293,275),(276,323),(265,352),(246,364),(222,354),
           (209,333),(210,290),(202,244))
    tail = ((497,376),(535,349),(570,325),(586,303),(616,284),(669,289),
            (709,282),(761,306),(816,315),(819,415),(488,415))
    tail_cut = ((492,381),(551,349),(598,316),(683,298),(765,314),(818,319),(818,419),(488,419))
    p.save()
    inhale = _breath(t, 3 if state == "dream" else 2)
    _joint(p, 575, 141, 1.1*inhale)
    _draw(p, 'dog', spine, fade=(0,146,0,201))
    p.restore()
    _draw(p, 'dog', None, ((181,62),(604,61),(540,142),(378,153),(254,138)), tail_cut)
    p.save()
    if state == 'tail':
        wag = _pulse(t,.37,1.3) + .56*_pulse(t,1.32,1.91) + .8*_pulse(t,3.04,4.17)
        _joint(p, 715, 321, 6.2*wag)
    _draw(p, 'dog', tail)
    p.restore()
    if state == 'dream':
        twitch = _pulse(t,.52,1.1) + .54*_pulse(t,1.25,1.69) + _pulse(t,3.28,3.99)
        _joint(p, 228, 245, -6.7*twitch)
        _draw(p, 'dog', ear)


def _owl(p, t, state):
    head = ((175,478),(585,478),(523,620),(505,676),(455,721),(310,724),(252,677),(240,652),(226,617))
    neck = ((186,475),(556,469),(528,578),(460,620),(381,645),(294,629),(222,595))
    _draw(p, 'owl', None, neck)
    tilt = (_pulse(t,.25,2.46) - .81*_pulse(t,2.96,5.83))
    call = _pulse(t,.64,1.8) + .84*_pulse(t,2.45,3.55) + .72*_pulse(t,3.73,4.38)
    p.translate(0, -(14*call if state == 'hoot' else 2.5*_breath(t)))
    _joint(p, 385, 610, (12 if state == 'tilt' else 2.1)*tilt)
    _draw(p, 'owl', head, fade=(0,670,0,706))
    close = _pulse(t,.83,1.27) + _pulse(t, 3.41,3.8) + .9*_pulse(t,4.03,4.37)
    _blink(p, 342, 604, 19, close, '#915d3e')
    _blink(p, 426, 602, 19, close, '#8e5935')
    if state == 'hoot' and call:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#351c0c'))
        p.drawEllipse(QPointF(386,664), 6.5*call, 9.5*call)
        _draw(p, 'owl', ((376,626),(396,626),(392,650),(387,670),(382,665)))


def _robin(p, t, state):
    head = ((836,-44),(1085,-41),(1173,132),(1108,178),(1052,214),(918,218),(820,157))
    neck = ((835,-56),(1105,-56),(1141,110),(1088,138),(905,129),(820,122))
    tail = ((1281,245),(1337,245),(1510,211),(1520,379),(1339,344),(1298,294))
    tip = ((1297,239),(1476,207),(1501,391),(1350,353),(1324,294))
    p.save()
    tick = _pulse(t,.32,1.32) + .72*_pulse(t,1.34,2.06)+_pulse(t,3.21,4.48)
    _joint(p,1304,274, -(15 if state == 'tail' else 2.1)*tick)
    _draw(p, 'robin', tail)
    p.restore()
    _draw(p, 'robin', None, neck, tip)
    phrase = _pulse(t,.18,2.33) + _pulse(t,3.13,5.68)
    look = 7*_pulse(t,.16,1.95) - 6*_pulse(t,2.06,2.88) + 9*_pulse(t,3.65,5.35)
    _joint(p,1047,145, (11*phrase if state == 'sing' else look))
    _draw(p, 'robin', head, fade=(0,165,0,211))
    _blink(p, 1021, 91, 14, _pulse(t,1.97,2.21)+_pulse(t,4.82,5.12), '#805436')
    if state == 'sing':
        gape = phrase*(.26+.74*sin(13*t)**2)
        # Hinge the lower mandible below the dark upper edge of the bill.
        hinge = (982,103)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#5d2e18'))
        p.drawPolygon([QPointF(*hinge), QPointF(908,96), QPointF(908,96+18*gape)])
        _joint(p,*hinge,-14*gape)
        _draw(p,'robin', ((904,94),(977,100),(981,109),(948,107),(912,100)))


def _mallard(p, t, state):
    head = ((720,499),(1089,499),(1074,690),(1054,711),(1044,755),(1019,785),(925,765),(862,737),(716,728))
    neck = ((722,475),(1084,475),(1075,687),(1054,723),(1041,757),(993,764),(930,748),(902,733),(719,718))
    wing = ((1039,790),(1099,748),(1218,729),(1347,740),(1434,753),(1394,815),(1282,844),(1130,832))
    dip = _pulse(t, .62, 4.84) if state == 'drink' else 0.
    bob = 5*sin(2*pi*t/3) + 2*sin(pi*t)
    # A short broken reflection just below the breast, fading into the water.
    p.save()
    _, _, water = _part('mallard', None, (), None)
    for i in range(11):
        shimmer = sin(i*1.61 + t*pi)
        strip = QRectF(645+6*shimmer, 938+9*i, 1000, 9)
        p.setOpacity(.38*(1-i/11)**1.6)
        p.drawImage(strip, water, QRectF(0, 484-15*i, 1000, 15))
    p.restore()
    p.save()
    p.translate(0,bob)
    _joint(p, 1160, 886, (-3.5*dip+.59*sin(pi*t)))
    _draw(p, 'mallard', None, neck)
    if dip > 0:
        # Brown neck feathers fill the gap behind the white collar on extension.
        p.save()
        p.translate(55, -55)
        p.setOpacity(min(1., dip*6))
        _draw(p,'mallard', ((859,801),(883,787),(915,779),(963,776),(982,773),(997,774),(1007,779),(991,816),
                           (977,846),(952,881),(901,895),(855,841)), fade=(905,824,919,883))
        p.restore()
    if state == 'ruffle':
        lift = _pulse(t,.47,2.4)+_pulse(t,3.16,4.7)
        p.save()
        _joint(p, 1108, 766, -4*lift*(.82+.18*sin(15*t)))
        _draw(p, 'mallard', wing, fade=(1245,780,1245,735))
        p.restore()
    # Extension at the neck precedes the turn so the bill clears the breast.
    p.translate(-58*dip, 21*dip)
    _joint(p, 953, 749, -70*dip+1.4*_breath(t, 2))
    _draw(p, 'mallard', head)
    _blink(p, 947, 606, 14, _pulse(t,1.25,1.48)+_pulse(t,4.65,4.98), '#21483a')
    p.restore()
    # A wake stays tied to the waterline while the bird bobs above it.
    p.setBrush(Qt.NoBrush)
    for i in range(3):
        phase = (t/2+i/3)%1.
        p.setPen(QPen(QColor(224,235,237,round(139*sin(pi*phase))), 3.4))
        p.drawArc(QRectF(829-102*phase, 894-22*phase, 621+204*phase, 77+44*phase), 189*16, 161*16)


_DRAW = dict(deer=_deer, fox=_fox, rabbit=_rabbit, squirrel=_squirrel,
             dog=_dog, owl=_owl, robin=_robin, mallard=_mallard)
