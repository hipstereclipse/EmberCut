"""Seasonal props for the room builder. All geometry is local, in metres."""
from math import cos, degrees, hypot, sin, sqrt, tau


# Group the palette by use. Holiday tags can overlap across those groups.
MODELS = {
    'wreath': ('Holly wreath', 'Christmas', .74, .18, .74, '#a1202f'),
    'stocking': ('Knit stocking', 'Christmas', .29, .10, .46, '#ab2832'),
    'garland': ('Fir garland', 'Christmas', 1.60, .16, .36, '#21503a'),
    'gifts': ('Wrapped presents', 'Christmas', .73, .49, .44, '#a02232'),
    'snowman': ('Felt snowman', 'Christmas', .52, .40, .82, '#be3437'),
    'nutcracker': ('Nutcracker', 'Christmas', .17, .15, .46, '#a72c36'),
    'advent': ('Advent wreath', 'Christmas', .42, .42, .24, '#694177'),
    'jackolantern': ('Jack-o’-lantern', 'Harvest', .39, .39, .34, '#ef7a1e'),
    'ghost': ('Porcelain ghost', 'Harvest', .28, .25, .40, '#eee9d7'),
    'witchhat': ('Witch hat', 'Harvest', .43, .43, .35, '#3b3052'),
    'pumpkin': ('Heirloom pumpkin', 'Harvest', .37, .37, .30, '#d4712a'),
    'wheat': ('Wheat sheaf', 'Harvest', .34, .25, .58, '#d6a353'),
    'harvest': ('Harvest basket', 'Harvest', .46, .34, .25, '#99613c'),
    'pie': ('Lattice pie', 'Harvest', .31, .31, .08, '#a62f43'),
    'menorah': ('Hanukkah menorah', 'Festival lights', .56, .15, .40, '#c49b59'),
    'dreidel': ('Wooden dreidel', 'Celebrations', .12, .12, .19, '#32649c'),
    'kinara': ('Kwanzaa kinara', 'Festival lights', .50, .14, .32, '#643722'),
    'diya': ('Clay diya', 'Festival lights', .15, .11, .10, '#bc5431'),
    'rangoli': ('Lotus rangoli', 'Celebrations', 1., 1., .02, '#bb3061'),
    'marigold': ('Marigold garland', 'Celebrations', 1.60, .15, .36, '#fb8c16'),
    'redlantern': ('Tassel lantern', 'Festival lights', .32, .32, .65, '#dc3027'),
    'mandarins': ('Lucky mandarins', 'Celebrations', .33, .33, .24, '#ab2624'),
    'envelopes': ('Red envelopes', 'Celebrations', .22, .16, .03, '#b3161a'),
    'fanous': ('Fanous lantern', 'Festival lights', .21, .21, .43, '#358783'),
    'crescent': ('Moon & star', 'Celebrations', .36, .16, .43, '#d0a250'),
    'dates': ('Platter of dates', 'Celebrations', .31, .22, .09, '#19767b'),
    'eggbasket': ('Easter egg basket', 'Celebrations', .36, .29, .33, '#ba86bf'),
    'bunny': ('Porcelain bunny', 'Celebrations', .17, .18, .34, '#e0ddd2'),
    'tulips': ('Spring tulips', 'Flowers', .28, .28, .42, '#e88bac'),
    'heart': ('Heart chocolates', 'Celebrations', .31, .24, .11, '#b71937'),
    'roses': ('Garden roses', 'Flowers', .26, .26, .35, '#b82637'),
    'balloons': ('Foil balloons', 'Celebrations', .68, .65, 1.72, '#d7a249'),
    'partyhat': ('Party hat', 'Celebrations', .20, .20, .29, '#2e7182'),
    'starburst': ('Firework star', 'Celebrations', .75, .14, .75, '#ecc779'),
    'shamrock': ('Potted shamrocks', 'Flowers', .23, .23, .25, '#30834e'),
    'wildflowers': ('Meadow daisies', 'Flowers', .29, .29, .42, '#fff3da'),
}

_OCCASIONS = {
    'Christmas': 'wreath stocking garland gifts snowman nutcracker advent',
    'Halloween': 'jackolantern ghost witchhat pumpkin',
    'Thanksgiving': 'pumpkin wheat harvest pie',
    'Hanukkah': 'menorah dreidel',
    'Kwanzaa': 'kinara harvest',
    'Diwali': 'diya rangoli marigold',
    'Lunar New Year': 'redlantern mandarins envelopes',
    'Ramadan': 'fanous crescent dates',
    'Eid': 'fanous crescent dates',
    'Easter': 'eggbasket bunny tulips',
    "Valentine's Day": 'heart roses',
    "New Year's Eve": 'balloons partyhat starburst',
    "St Patrick's Day": 'shamrock',
    'Midsummer': 'wildflowers wheat',
    'Birthday': 'gifts balloons partyhat starburst',
}
HOLIDAYS = {kind: tuple(name for name, items in _OCCASIONS.items() if kind in items.split())
            for kind in MODELS}
ELEVATIONS = {'wreath': 1.55, 'stocking': .83, 'garland': 1.30, 'marigold': 1.30,
              'redlantern': 1.90, 'starburst': 1.55}

GOLD = '#dfaf56'
GREEN = '#255438'
SAGE = '#508052'
RED = '#b32b30'
CREAM = '#f6e8cc'
INK = '#25212c'
FIRE = '#ffb448'
LIGHTS = {
    'advent': ((0, 0, .22), 6., FIRE, .12),
    'jackolantern': ((0, -.19, .13), 2., '#ff8128', .09),
    'menorah': ((0, 0, .37), 12., FIRE, .19),
    'kinara': ((0, 0, .30), 10., FIRE, .16),
    'diya': ((.052, 0, .08), 1.7, FIRE, .02),
    'redlantern': ((0, 0, .34), 6., '#ff6927', .12),
    'fanous': ((0, 0, .19), 5., FIRE, .06),
}


def _ring(n, offset=0):
    for i in range(n):
        angle = offset + i*tau/n
        yield i, cos(angle), sin(angle), degrees(angle)


def _flame(m, x, y, z):
    from room_models import _form
    m.drum(x,y,z-.002,.0028,.0028,.024,INK,'paint')
    # Amber body and a cooler, drawn-out tip share the same light control.
    m.oval(x,y,z+.011,.012,.012,.016,FIRE,'flame')
    _form(m,'wick_flame',(x,y,z+.021),(.013,.013,.032),'#ffda7a','flame')


def _taper(m,x,y,top,width,height,color):
    from room_models import _form
    _form(m,'taper',(x,y,top-height/2),(width,width,height),color,'wax')
    if m.detail:
        for a,length in ((-.85,.016),(-2,.027),(1.8,.012)):
            m.oval(x+width*.491*cos(a),y+width*.491*sin(a),top-length/2-.002,
                   .004,.004,length,color,'wax')
    _flame(m,x,y,top)


def _bow(m, x, y, z, color, scale=1.):
    s = scale
    for side in (-1, 1):
        m.oval(x+side*.038*s, y, z+.012*s, .082*s, .036*s, .045*s,
               color, 'fabric', (0, -side*21, 0))
        if m.detail:
            m.box(x+side*.025*s, y+.01*s, z-.037*s, .03*s, .005*s, .086*s,
                  color, 'fabric', rot=(0, -side*28, 0))
    m.oval(x, y-.01*s, z, .048*s, .041*s, .041*s, color, 'fabric')


def _ribbon(m, x, y, z, color, scale):
    from room_models import _form
    for side in (-1,1):
        _form(m, 'ribbon', (x+side*.045*scale,y,z+.013*scale),
              (.096*scale,.047*scale,.073*scale), color,'velvet',
              (0,-17 if side>0 else 197,0))
        _form(m, 'ribbon_tail', (x+side*.026*scale,y+.008,z-.058*scale),
              (.046*scale,.033*scale,.133*scale), color,'velvet',(0,-side*22,0))
    m.oval(x,y-.005,z,.044*scale,.046*scale,.049*scale,color,'velvet')


def _spray(m, x, z, angle, i, color, length):
    """Overlap bent fir tips and scalloped holly leaves along a woody core."""
    from room_models import _form
    a,b = cos(angle),sin(angle)
    tilt = -degrees(angle)
    core = '#193a29'
    m.oval(x,.019,z,.109,.114,.17,core,'leaf',(0,tilt,0))
    for side in (-1,1):
        u = side*.027
        _form(m,'fir',(x+u*a,-.024,z+u*b),(.084,.042,length),color if i%2 else '#3b6547',
              'leaf',(8*sin(i),tilt+side*(22+6*cos(i)),0))
        _form(m,'holly',(x+.76*u*a,-.042,z+.76*u*b),(.06,.021,.111),
              (color,'#467246','#255c37','#285239')[(i+side)%4],
              'leaf',(13*sin(i+side),tilt+side*29,side*12))
        if m.detail:
            _form(m,'fir',(x+u*a,.014,z+u*b),(.075,.051,length), '#42674a','leaf',
                  (side*33,tilt+side*19,0))
            _form(m,'holly',(x+u*a,-.011,z+u*b),(.048,.034,.129),color,'leaf',
                  (18*cos(i),tilt+side*36,side*27))


def _berries(m, x, z, i, color):
    for j,a,b,_ in _ring(3,i):
        u, v = x+.017*a,z+.017*b
        m.oval(u,-.064,v,.032,.033,.032,color if j else '#b41e2e','ceramic')
        if m.detail:
            m.oval(u,-.08,v,.006,.003,.006,'#592e25','wood')


def _wreath(m, kind, color):
    for i, a, b, angle in _ring(30):
        x, z = .301*a, .37+.301*b
        _spray(m,x,z,i*tau/30,i,GREEN,.148)
        if i%3==0 and b < .93:
            _berries(m,x,z,i,color)
        if m.detail and i%5==1 and b < .93:
            m.oval(x,-.053,z,.048,.048,.048,GOLD,'metal')
            m.drum(x,-.053,z+.024,.012,.012,.008,GOLD,'metal')
    _ribbon(m, 0,-.055,.648,color,1.36)


def _stocking(m, kind, color):
    from room_models import _form
    _form(m,'stocking',(0,0,.191),(.266,.088,.382),color,'weave')
    _form(m,'ribbed_cuff',(.043,0,.374),(.183,.1,.088),CREAM,'boucle')
    m.oval(-.1,0,.06,.089,.089,.115,CREAM,'boucle',(0,-13,0))
    m.oval(.084,0,.078,.087,.088,.116,CREAM,'boucle',(0,21,0))
    m.rod((.102,0,.402),(.128,0,.455),.01,color,'weave')
    m.rod((.127,0,.402),(.128,0,.455),.01,color,'weave')
    # Stitched snowflake on the curved field of the stocking.
    for i, a, b, _ in _ring(6,tau/12):
        def stitch(t, v=0.):
            x = .054*t*a-v*b
            return .043+x, -.042*sqrt(1-(x/.079)**2), .226+.054*t*b+v*a
        m.rod(stitch(0),stitch(.6),.007,CREAM,'fabric')
        m.rod(stitch(.6),stitch(1),.007,CREAM,'fabric')
        for sign in (-1,1):
            m.rod(stitch(.54),stitch(.8,sign*.012),.006,CREAM,'fabric')
        if m.detail:
            m.oval(*stitch(1),.009,.009,.009,CREAM,'fabric')
    if m.detail:
        for z in (.144,.305):
            for j in range(15):
                a = (j-7)*.169
                m.oval(.043+.077*sin(a),-.040*cos(a),z+.004*(j%2),
                       .005,.005,.008,CREAM,'fabric')


def _garland(m, kind, color):
    from math import atan2
    from room_models import _form
    marigolds = kind == 'marigold'
    count = 26 if marigolds else 24
    for i in range(count+1):
        a = i*tau/count
        x, z = 1.42*(i/count-.5), .073+.216*cos(a)**2
        if marigolds:
            tint = color if i%8<5 else '#ffd84f'
            _form(m, 'marigold', (x,0,z), (.153,.146,.155),tint,'leaf',
                  (i*23,i*31,0))
            if m.detail:
                _form(m,'marigold',(x,-.043,z+.026*sin(3*i)),(.069,.065,.074),tint,
                      'leaf',(i*31,0,0))
        else:
            _spray(m,x,z,atan2(-.216*tau*sin(2*a),1.42)-tau/4,i,color,.14)
            if i%4==2:
                _berries(m,x,z,i,RED)
    if not marigolds:
        for x in (-.67, 0, .67):
            _ribbon(m,x,-.055,.264,RED,1.06)


def _gifts(m, kind, color):
    from room_models import _form
    for x,y,w,d,h,wrap,ribbon in ((-.17, .067, .38, .34, .385, color, GOLD),
                                  (.20, .054, .32, .31, .253, GREEN, CREAM),
                                  (-.021, -.18, .292, .117, .155, CREAM, color)):
        m.box(x, y, h/2, w, d, h, wrap, 'paint')
        m.box(x, y, h-.026, w+.008, d+.008, .052, wrap, 'paint', bevel=.003)
        m.box(x, y, h/2+.001, .043, d+.011, h+.003, ribbon, 'fabric')
        m.box(x, y, h/2+.001, w+.011, .043, h+.004, ribbon, 'fabric')
        # Two pairs of satin loops cross over a pinched knot.
        for i,a,b,angle in _ring(4,.3):
            span = .092 if i%2==0 else min(.081,d*.43)
            _form(m,'ribbon',(x+span*.48*a,y+span*.48*b,h+.026),
                  (span,.048,.049),ribbon,'velvet',(90,-8,angle))
        m.oval(x,y,h+.026,.048,.042,.044,ribbon,'velvet')
        for side in (-1,1):
            m.box(x+.017*side,y,h+.003,.002,d+.011,.001,GOLD,'metal')
            m.box(x+.017*side,y-d/2-.006,h/2,.002,.001,h,GOLD,'metal')

        if m.detail:
            m.box(x+.071, y-d/2-.007, h-.058, .054, .003, .089, CREAM, 'fabric', rot=(0,-18,0))
            m.rod((x,y-d/2-.007,h), (x+.063,y-d/2-.008,h-.036), .004, ribbon, 'fabric')


def _snowman(m, kind, color):
    for z,d in ((.201,.402), (.434,.322), (.622,.235)):
        m.oval(0, 0, z, d, d, d, '#f0f3f5', 'fabric')
    for side in (-1,1):
        m.rod((side*.108,0,.411), (side*.253,0,.517), .017, '#65422f', 'wood', .73)
        m.oval(side*.041, -.109, .652, .023, .021, .023, INK, 'ceramic')
        if m.detail:
            m.rod((side*.207,0,.484), (side*.201,0,.534), .012, '#65422f', 'wood')
    m.rod((0,-.106,.617), (0,-.20,.61), .037, '#ff8029', 'ceramic', .04)
    m.drum(0, 0, .70, .277, .277, .021, INK, 'fabric')
    m.drum(0, 0, .76, .182, .182, .12, INK, 'fabric', 1.09)
    m.drum(0, 0, .734, .19, .19, .036, color, 'fabric')
    m.drum(0, 0, .545, .265, .26, .063, color, 'fabric', .86, .02)
    m.box(.067, -.142, .456, .06, .028, .21, color, 'fabric', .012, (-13,-14,0))
    for z in (.384,.451,.506):
        m.oval(0, -.153, z, .027, .027, .027, INK, 'ceramic')
    if m.detail:
        for i in range(-2,3):
            m.oval(.02*i, -.104, .574+.003*i*i, .013, .013, .013, INK, 'ceramic')


def _nutcracker(m, kind, color):
    m.drum(0, 0, .014, .15, .15, .028, color)
    m.drum(0,0,.024,.151,.151,.005,GOLD,'metal')
    m.drum(0,0,.005,.151,.151,.007,INK,'paint')
    m.drum(0, 0, .208, .108, .085, .143, color, taper=.91)
    m.drum(0, 0, .168, .108, .088, .025, INK)
    m.box(0, -.045, .168, .028, .006, .019, GOLD, 'metal')
    m.box(0,-.048,.168,.02,.004,.011,INK,'paint')
    m.drum(0,0,.277,.105,.09,.012,GOLD,'metal')
    m.box(0,.052,.247,.027,.029,.14,color,rot=(-8,0,0))
    m.oval(0,-.042,.282,.05,.029,.061,CREAM,'boucle')
    m.drum(0, 0, .321, .096, .093, .084, '#e6b993')
    m.box(0, -.045, .307, .036, .009, .021, INK)
    m.oval(0, -.051, .326, .018, .021, .026, '#cf8a64', 'wood')
    m.drum(0, 0, .406, .115, .114, .108, INK, 'fabric', 1.15)
    m.drum(0, 0, .365, .119, .119, .016, GOLD, 'metal')
    m.oval(0, -.062, .41, .033, .012, .041, GOLD, 'metal')
    m.drum(0,0,.454,.133,.133,.009,GOLD,'metal')
    m.oval(0,-.068,.41,.018,.007,.023,color,'ceramic')
    for s in (-1, 1):
        x = s*.026
        m.drum(x, 0, .085, .046, .046, .116, INK)
        m.oval(x, -.015, .044, .049, .09, .034, INK, 'wood')
        m.drum(s*.065, 0, .222, .038, .039, .108, color)
        m.drum(s*.065, 0, .269, .045, .046, .023, GOLD, 'metal')
        m.oval(s*.065, 0, .153, .036, .037, .043, '#e6b993', 'wood')
        m.oval(x*.79, -.043, .339, .012, .01, .012, INK, 'paint')
        m.oval(x*.87, -.052, .316, .05, .015, .014, INK, 'fabric', (0,-16*s,0))
        m.drum(s*.065,0,.184,.04,.041,.016,INK,'paint')
        m.drum(s*.065,0,.176,.041,.042,.006,GOLD,'metal')
        m.oval(x*.79,-.048,.341,.004,.003,.004,CREAM,'paint')
        m.oval(x*.87,-.042,.349,.03,.008,.006,INK,'paint',(0,-s*12,0))
        m.oval(x*.67,-.04,.329,.013,.009,.009,'#d6785b','paint')
        if m.detail:
            for k in range(5):
                m.drum(s*(.049+.008*k),-.014,.249,.004,.004,.021,GOLD,'metal')
            m.oval(x,-.006,.052,.053,.084,.032,INK,'leather')
        m.drum(x, 0, .107, .048, .048, .012, GOLD, 'metal')
        m.oval(s*.052, .004, .31, .027, .068, .103, CREAM, 'fabric')
        for z in (.2,.224,.248):
            m.oval(x, -.038, z, .012, .014, .012, GOLD, 'metal')
            m.rod((x,-.038,z), (0,-.046,z-.008), .005, GOLD, 'metal')
        for z in (.30,.312):
            m.box(x*.34, -.05, z, .015, .003, .005, CREAM, 'paint')


def _advent(m, kind, color):
    from room_models import _form
    for i,a,b,angle in _ring(16):
        m.oval(.157*a,.157*b,.033,.089,.149,.066,'#193728','leaf',(0,0,angle))
        _form(m,'holly',(.201*a,.201*b,.042),(.064,.018,.112),
              '#286244' if i%3 else SAGE,'leaf', (90,76,angle))
        _form(m,'fir',(.185*a,.185*b,.053),(.079,.035,.132),
              '#387544','leaf',(84,64,angle+14))
        for side in (-1,1):
            r = .158+.019*side
            _form(m,'holly',(r*a,r*b,.073),(.055,.019,.111),
                  SAGE if i%3==0 else '#316442','leaf',(90,0,angle+23*side))
            if m.detail:
                _form(m,'fir',(r*a,r*b,.066),(.077,.029,.153),GREEN,'leaf',
                      (83,0,angle+32*side))
        if i%4 == 0:
            x,y = .133*a,.133*b
            m.drum(x,y,.078,.072,.072,.017,GOLD,'metal',1.1)
            _taper(m,x,y,.207,.060,.128,'#e59a9d' if i==8 else color)
        else:
            m.oval(.161*a,.161*b,.084,.028,.028,.028,RED if i%2 else GOLD,'ceramic')


def _pumpkin(m, kind, color):
    carved = kind == 'jackolantern'
    h = .259 if carved else .225
    for i,a,b,angle in _ring(10):
        m.oval(.098*a, .098*b, h/2, .176, .135, h, color, 'ceramic', (0,0,angle))
    m.drum(0, 0, h/2, .16, .16, h*.88, color, 'ceramic')
    m.rod((0,0,h-.02), (.027,0,h+.07), .054, '#66432d', 'wood', .68)
    if m.detail:
        m.oval(-.051, 0, h+.005, .121, .075, .021, SAGE, 'leaf', (0,12,-18))
        m.rod((0,0,h+.02), (-.106,.014,h-.005), .005, GREEN, 'leaf', .18)
    if carved:
        # Each inset has a dark rim around the glowing face.
        for side in (-1,1):
            for y,w,tint,mat in ((-.161,.069,INK,'paint'), (-.168,.059,'#ffac38','shade')):
                m.oval(side*.062, y, .166, w, .016, w*.54, tint, mat, (0,-side*27,side*18))
        for i in range(-3,4):
            y = -.168+.0036*i*i
            z = .074+.004*i*i
            m.oval(i*.03, y, z, .053, .026, .046, INK, 'paint')
            m.oval(i*.03, y-.009, z, .04, .024, .023 if i%2 else .033, '#ffac38', 'shade')


def _ghost(m, kind, color):
    m.drum(0, 0, .146, .242, .223, .244, color, 'ceramic', .69, .014)
    m.oval(0, 0, .30, .179, .168, .20, color, 'ceramic')
    for i,a,b,_ in _ring(9):
        m.oval(.097*a, .085*b, .049, .082, .08, .098, color, 'ceramic')
        if m.detail:
            m.rod((.096*a,.086*b,.039), (.061*a,.059*b,.27), .064, color, 'ceramic', .78)
    for side in (-1,1):
        m.oval(side*.095, 0, .216, .062, .063, .152, color, 'ceramic', (0,side*32,0))
        m.oval(side*.035, -.076, .307, .023, .014, .041, INK, 'paint')
    m.oval(0, -.081, .265, .026, .016, .031, INK, 'paint')


def _hat(m, kind, color):
    if kind == 'witchhat':
        m.drum(0, 0, .014, .43, .43, .028, color, 'fabric', .97, .012)
        m.drum(0, 0, .124, .264, .264, .21, color, 'fabric', .46)
        m.rod((0,0,.21), (-.062,0,.309), .129, color, 'fabric', .53)
        m.rod((-.062,0,.304), (-.159,0,.348), .069, color, 'fabric', .05)
        m.drum(0, 0, .063, .26, .26, .062, '#8c4671', 'fabric', .85)
        m.box(0, -.122, .063, .071, .012, .046, GOLD, 'metal')
        if m.detail:
            m.box(0, -.129, .063, .052, .008, .028, INK, 'fabric')
            m.box(0, -.134, .063, .006, .004, .036, GOLD, 'metal')
    else:
        m.drum(0, 0, .128, .20, .20, .256, color, 'fabric', .04)
        m.oval(0, 0, .264, .052, .052, .052, GOLD, 'fabric')
        for i in range(3):
            d = .195-.058*i
            m.drum(0, 0, .026+.077*i, d, d, .027, GOLD, 'metal', 1-.02/d)
            if m.detail:
                for j,a,b,_ in _ring(8, i):
                    r = (d-.054)/2
                    m.oval(a*r, b*r, .065+.077*i, .014, .014, .014, CREAM, 'fabric')


def _wheat(m, kind, color):
    for i,a,b,_ in _ring(29 if m.detail else 16):
        radius = .146*(1-i%4*.22)
        tip = (a*radius, b*radius*.68, .568-i%5*.018)
        base = (-a*radius*.45, -b*radius*.45, .002)
        ear = (tip[0]*.78, tip[1]*.78, tip[2]-.095)
        m.rod(base, ear, .009, '#b6843b', 'leaf', .72)
        m.rod(ear, tip, .036, color, 'leaf', .21)
        if m.detail:
            for j in range(6):
                x = ear[0]*(1+.048*j)
                y = ear[1]*(1+.048*j)
                z = ear[2]+.014*j
                m.oval(x+.013*(-1)**j, y, z+.014, .016, .016, .048,
                       '#f1cc77', 'leaf', (0,22*(-1)**j,0))
    m.drum(0, 0, .19, .083, .079, .088, RED, 'fabric')
    _bow(m, 0, -.043, .185, RED)


def _basket(m, kind, color):
    eggs = kind == 'eggbasket'
    w,d,h = (.339,.27,.13) if eggs else (.44,.317,.117)
    cane = '#bc8e5d' if eggs else color
    from room_models import _form
    m.drum(0,0,.008,w*.733,d*.733,.016,cane,'wood')
    _form(m,'wicker',(0,0,h/2),(w,d,h),cane,'wood')
    m.drum(0,0,h,w+.01,d+.01,.02,cane,'wood',bevel=.008)
    m.drum(0,0,h+.009,w*.918,d*.918,.004,'#63412b','wood')
    if m.detail:
        for i,a,b,_ in _ring(54):
            m.rod((.477*w*a,.477*d*b,h-.009),(.48*w*a,.48*d*b,h+.01),.005,'#deb579','wood')
    if eggs:
        prev = (-w/2, 0, h)
        for i in range(1, 19):
            t = i*tau/36
            p = (-.5*w*cos(t), 0, h+.19*sin(t))
            m.rod(prev, p, .019, cane, 'wood')
            prev = p
        _bow(m, -.124, -.024, .17, color, .65)
    palette = (color,'#65b3a1','#f8d57d','#88bce0') if eggs else (RED,'#e5a029','#89a349','#e06523')
    for i,a,b,angle in _ring(8):
        x, y = a*w*.328, b*d*.313
        z = .171 if eggs else .16
        m.oval(x, y, z, .081 if eggs else .102, .081 if eggs else .10, .11 if eggs else .097,
               palette[i%4], 'ceramic' if eggs else 'leaf', (0,16,angle))
        if eggs:
            m.drum(x,y,z,.082,.082,.011,CREAM,'paint',rot=(0,16,angle))
        else:
            m.rod((x+.011*a,y+.011*b,z+.04),(x+.019*a,y+.019*b,z+.061),.005,'#68462b')
            m.oval(x-.002*a,y-.002*b,z+.061,.05,.022,.007,GREEN,'leaf',(0,12,angle))
    for s in (-1,1):
        m.oval(s*.044, 0, .195, .097, .105, .11, palette[1+s], 'ceramic' if eggs else 'leaf')


def _pie(m, kind, color):
    m.drum(0, 0, .018, .24, .24, .036, CREAM, 'ceramic', 1.27)
    m.drum(0, 0, .047, .294, .294, .034, '#e2a05b', 'paint', 1.04)
    m.drum(0, 0, .064, .273, .273, .008, color, 'ceramic')
    from room_models import _form
    _form(m,'pastry',(0,0,.073),(.283,.283,.014),'#eab36a','paint')
    _form(m,'pie_crimp',(0,0,.066),(.31,.31,.033),'#cf883e','paint')
    if m.detail:
        for i in range(-2,3):
            for j in range(-2,3):
                x,y = .04245*(i+.5),.04245*(j+.5)
                if hypot(x,y) < .128:
                    m.oval(x,y,.066,.023,.021,.013,color,'ceramic')


def _candles(m, kind, color):
    from room_models import _form
    if kind == 'menorah':
        m.drum(0, 0, .016, .15, .15, .032, color, 'metal', .69)
        m.drum(0, 0, .153, .031, .031, .252, color, 'metal', .68)
        for z,d in ((.032,.115),(.042,.071),(.052,.045),(.147,.036),(.252,.031)):
            m.drum(0,0,z,d,d,.011,color,'metal',bevel=.004)
        # Four matched pairs on the same level, plus a raised shamash.
        for n in range(-4,5):
            x = n*.063
            z = .277 if n==0 else .23
            if n:
                bottom = .159-.023*abs(n)
                _form(m,'candelabrum',(x/2,0,(bottom+.183)/2),(abs(x),.014,.183-bottom),
                      color,'metal',(0,0,180 if n<0 else 0))
                m.drum(x, 0, .206, .014, .014, .06, color, 'metal')
            m.drum(x, 0, z, .034, .034, .031, color, 'metal', 1.22)
            m.drum(x,0,z+.014,.044,.044,.005,GOLD,'metal')
            _taper(m,x,0,z+.087,.024,.078,'#7ba8d2' if n%2 else CREAM)
            if m.detail:
                m.oval(x, 0, z-.024, .023, .023, .03, color, 'metal')
                m.drum(x,0,z-.013,.036,.036,.004,GOLD,'metal')
    else:
        m.box(0, 0, .019, .5, .14, .038, color, bevel=.009)
        m.box(0, 0, .054, .465, .095, .044, color, bevel=.009)
        for n in range(-3,4):
            x = .066*n
            tint = RED if n<0 else GREEN if n>0 else INK
            m.drum(x, 0, .079, .056, .056, .025, GOLD, 'metal')
            m.drum(x,0,.091,.061,.061,.006,GOLD,'metal')
            _taper(m,x,0,.287,.041,.202,tint)
            if m.detail:
                m.box(x, -.048, .055, .024, .005, .024, GOLD, 'metal', rot=(0,45,0))
                m.drum(x, 0, .092, .052, .052, .013, color)


def _dreidel(m, kind, color):
    m.drum(0, 0, .023, .011, .011, .046, '#ac7546', 'wood', 10.6, .001)
    m.box(0, 0, .095, .12, .12, .10, color, 'paint', .009)
    m.drum(0, 0, .166, .026, .026, .048, '#ac7546', 'wood')
    # Nun, gimel, he and shin, starting at the front.
    strokes = (
        ((-.24,1,.45,1),(.45,1,.45,-1),(.45,-1,-1,-1)),
        ((-.42,1,.26,1),(.26,1,.68,-1),(.47,-.24,-.75,-1)),
        ((-1,1,1,1),(1,1,1,-1),(-1,.18,-1,-1)),
        ((-1,1,-.5,-1),(-.5,-1,.5,-1),(.5,-1,1,1),(0,1,0,-1)),
    )
    for i,a,b,_ in _ring(4):
        for x,z,u,v in strokes[i]:
            m.rod((.061*b+.026*x*a, -.061*a+.026*x*b, .095+.027*z),
                  (.061*b+.026*u*a, -.061*a+.026*u*b, .095+.027*v), .009, CREAM, 'paint')
    if m.detail:
        for z in (.053,.137):
            m.box(0, 0, z, .121, .121, .004, GOLD, 'metal')


def _diya(m, kind, color):
    m.drum(-.012, 0, .023, .061, .058, .046, color, 'ceramic', 1.87)
    m.oval(.03, 0, .035, .091, .056, .032, color, 'ceramic', (0,-16,0))
    m.oval(-.012, 0, .046, .106, .098, .006, '#ce7623', 'ceramic')
    m.rod((.003,0,.046), (.052,0,.063), .009, CREAM, 'fabric')
    _flame(m, .052, 0, .063)
    if m.detail:
        for i,a,b,_ in _ring(15):
            m.oval(-.012+.053*a, .05*b, .041, .009, .009, .009, GOLD, 'metal')


def _rangoli(m, kind, color):
    m.drum(0, 0, .002, .706, .706, .004, '#2d706d', 'fabric')
    for i,a,b,angle in _ring(12):
        m.oval(.334*a, .334*b, .005, .328, .168, .009, color, 'fabric', (0,0,angle))
        m.oval(.323*a, .323*b, .009, .216, .106, .007, '#ff9f22', 'fabric', (0,0,angle))
        m.oval(.173*a, .173*b, .012, .195, .079, .008, CREAM, 'fabric', (0,0,angle+12))
        if m.detail:
            for j in range(6):
                r = .15+j*.056
                m.oval(r*a, r*b, .015, .027, .027, .009, color if j<2 else CREAM, 'fabric')
    m.drum(0, 0, .01, .219, .219, .009, color, 'fabric')
    m.drum(0, 0, .015, .135, .135, .008, '#ffd459', 'fabric')


def _redlantern(m, kind, color):
    from room_models import _form
    _form(m, 'tassel',(0,0,.061),(.068,.068,.122),GOLD,'weave')
    m.rod((0,0,.108), (0,0,.18), .014, '#9b3931', 'fabric')
    m.rod((0,0,.517), (0,0,.65), .014, '#9b3931', 'fabric')
    m.oval(0, 0, .145, .036, .036, .039, RED, 'ceramic')
    _form(m, 'lantern',(0,0,.354),(.313,.313,.322),color,'shade')
    for z in (.187,.521):
        m.drum(0, 0, z, .157, .157, .038, GOLD, 'metal')
        m.drum(0, 0, z, .161, .161, .02, '#7e281e', 'paint')
        if m.detail:
            for i,a,b,angle in _ring(18):
                m.drum(.08*a,.08*b,z,.009,.009,.003,GOLD,'metal',rot=(0,90,angle))
    # Enamel bands at the folds. Only draft uses solid disks to avoid
    # occluding the light in Cycles.
    for j in range(2,16,2):
        t = j/16
        r = .1565*(.474+.526*sin(t*tau/2)**.72)
        z = .193+.322*t
        if m.detail:
            previous = (r,0,z)
            for _,a,b,_ in _ring(36,tau/36):
                end = (r*a,r*b,z)
                m.rod(previous,end,.0026,'#a43023','fabric')
                previous = end
        else:
            m.drum(0,0,z,r*2,r*2,.003,'#ac3220','fabric')
    # Gold meridians follow the crests of the pleated lantern shell.
    if m.detail:
        for i,a,b,_ in _ring(18):
            prev = (.074*a,.074*b,.193)
            for j in range(1,17):
                r = .1565*(.474+.526*sin(tau*j/32)**.72)
                point = (r*a,r*b,.193+j*.322/16)
                m.rod(prev, point, .002, GOLD, 'fabric')
                prev = point


def _fanous(m, kind, color):
    m.drum(0, 0, .024, .21, .21, .048, color, 'metal', .79)
    m.drum(0, 0, .158, .125, .125, .225, '#ffbc53', 'shade', 1.38)
    m.drum(0, 0, .321, .207, .207, .104, color, 'metal', .23)
    for z,d in ((.046,.179), (.265,.21), (.367,.065)):
        m.drum(0, 0, z, d, d, .016, GOLD, 'metal')
    for i,a,b,_ in _ring(8):
        m.rod((.071*a,.071*b,.05), (.096*a,.096*b,.26), .013, color, 'metal')
        m.rod((.102*a,.102*b,.27), (.028*a,.028*b,.365), .006, GOLD, 'metal')
        if m.detail:
            m.rod((.055*a-.025*b,.055*b+.025*a,.308), (.088*a,.088*b,.272), .007, GOLD, 'metal')
            for s in (-1,1):
                m.rod((.074*a,.074*b,.061), (.084*a+.035*b*s,.084*b-.035*a*s,.154), .006, GOLD, 'metal')
                m.rod((.097*a,.097*b,.254), (.084*a+.035*b*s,.084*b-.035*a*s,.154), .006, GOLD, 'metal')
    prev = (0,0,.375)
    for i,a,b,_ in _ring(12,-tau/4):
        point = (.026*a,0,.401+.026*b)
        if i:
            m.rod(prev, point, .007, GOLD, 'metal')
        prev = point
    m.rod(prev, (0,0,.375), .007, GOLD, 'metal')


def _crescent(m, kind, color):
    m.drum(0, 0, .018, .31, .16, .036, color, 'metal', .87)
    m.drum(-.067, 0, .061, .045, .045, .066, color, 'metal')
    # The moon tapers from its broad centre to a point at each horn.
    steps = 32 if m.detail else 18
    for i in range(steps+1):
        t = (i/steps-.5)*tau*.712
        r = .172-.046*cos(t)
        p = (-r*cos(t), 0, .237+r*sin(t))
        diameter = .09*sin(tau*.5*i/steps)+.002
        if i:
            m.rod(prev, p, last, color, 'metal', diameter/last)
            m.oval(*p, diameter, diameter, diameter, color, 'metal')
        prev,last = p,diameter
    m.rod((.122,0,.394), (.122,0,.29), .003, color, 'metal')
    for i,a,b,_ in _ring(5, tau/4):
        m.rod((.122,0,.235), (.122+.056*a,0,.235+.056*b), .039, GOLD, 'metal', .03)
    if m.detail:
        m.oval(.122, -.016, .235, .029, .015, .029, '#247376', 'ceramic')
        m.drum(0, 0, .013, .308, .157, .006, GOLD, 'metal')


def _fruit(m, kind, color):
    if kind == 'dates':
        m.drum(0, 0, .015, .271, .178, .03, color, 'ceramic', 1.14)
        m.drum(0, 0, .03, .308, .203, .004, GOLD, 'metal')
        m.drum(0, 0, .033, .29, .19, .004, CREAM, 'ceramic')
        for i,a,b,angle in _ring(16):
            r = .74 if i%2 else 1.
            x,y = .113*r*a,.074*r*b
            m.oval(x, y, .051, .06, .032, .032, '#813c26' if i%2 else '#73301e', 'ceramic', (0,0,angle))
            if m.detail:
                m.oval(x, y, .065, .05, .006, .005, '#582714', 'ceramic', (0,0,angle))
        for i,a,b,angle in _ring(5):
            m.oval(.051*a, .038*b, .074, .063, .035, .031, '#914328', 'ceramic', (0,0,angle+90))
    else:
        m.drum(0, 0, .041, .157, .157, .082, color, 'ceramic', 2.06)
        m.drum(0, 0, .081, .33, .33, .008, GOLD, 'metal')
        for n,r,z in ((8,.106,.112), (4,.057,.175), (1,0,.201)):
            for i,a,b,angle in _ring(n,.29*n):
                m.oval(r*a, r*b, z, .092, .092, .079, '#f69b26' if i%2 else '#e7770f', 'leaf')
                if m.detail:
                    m.oval(r*a+.018*a, r*b+.018*b, z+.039, .051, .021, .005, GREEN, 'leaf', (0,14,angle))


def _envelopes(m, kind, color):
    for i in range(4):
        x,y,z = -.015+.01*i,-.01+.008*i,.0035+.007*i
        m.box(x, y, z, .177, .098, .007, color, 'fabric', .002, (0,0,14-i*6))
    m.oval(x+.042, y, z+.004, .043, .043, .002, GOLD, 'metal')
    for s in (-1,1):
        m.rod((x+.085,y+.045*s,z+.004), (x+.042,y,z+.004), .002, GOLD, 'metal')
    if m.detail:
        for i in range(5):
            m.box(x-.066+.017*i, y, z+.004, .01, .01, .001, GOLD, 'metal', rot=(0,0,41))


def _bunny(m, kind, color):
    m.oval(0, .012, .085, .151, .134, .169, color, 'ceramic')
    m.oval(0, -.021, .182, .136, .133, .122, color, 'ceramic')
    m.oval(0, .074, .064, .05, .05, .05, CREAM, 'fabric')
    for s in (-1,1):
        m.oval(.044*s, -.047, .024, .069, .096, .048, color, 'ceramic')
        m.oval(.04*s, -.009, .269, .047, .039, .143, color, 'ceramic', (0,14*s,0))
        m.oval(.042*s, -.024, .274, .026, .015, .1, '#f4b7ae', 'ceramic', (0,14*s,0))
        m.oval(.028*s, -.08, .192, .011, .01, .012, INK, 'ceramic')
        if m.detail:
            m.oval(.019*s, -.081, .163, .041, .021, .03, CREAM, 'ceramic')
            m.oval(.049*s, -.046, .104, .038, .035, .073, color, 'ceramic', (0,s*19,0))
    m.oval(0, -.09, .171, .017, .012, .011, '#8f534c', 'ceramic')


def _flowers(m, kind, color):
    roses = kind == 'roses'
    height = {'roses': .307, 'wildflowers': .397, 'tulips': .381}[kind]
    m.items.append(('stoneware',(0,0,.081),(.134,.134,.162),'#507c7b','ceramic',(0,0,0),0.,1.))
    m.items.append(('binding',(0,0,.158),(.054,.054,.006),GOLD,'metal',(0,0,0),0.,1.))
    for i,a,b,angle in _ring(9):
        r = .089 if i%3 else .033
        x,y = r*a,r*b
        z = height-.017*(i%3)
        # Leaves join the stalk at its base above the narrow neck.
        m.rod((.014*a,.014*b,.15), (x,y,z-.016), .005, GREEN, 'leaf', .73)
        m.items.append(('blade',(.053*a,.053*b,.223),(.043,.017,.141),
                        SAGE if i%2 else GREEN,'leaf',(0,31,angle),0.,1.))
        if kind == 'wildflowers':
            for j,u,v,yaw in _ring(12 if m.detail else 8,i):
                m.items.append(('petal',(x+.021*u,y+.021*v,z+.003),(.016,.009,.035),
                                color,'leaf',(0,79,yaw),0.,1.))
            m.oval(x,y,z+.003,.022,.022,.015,'#e49722','leaf')
            if m.detail:
                for j,u,v,yaw in _ring(8):
                    m.oval(x+.008*u,y+.008*v,z+.009,.004,.004,.004,'#f4bd57','leaf')
        else:
            # The inner petals are furled, outer petals cup the whole bud.
            for j,u,v,yaw in _ring(8 if roses else 6,.63*i):
                for ring in range(3 if m.detail and roses else 2):
                    reach = (.018 if roses else .012)*(.53**ring)
                    tint = color if ring or j%2 else '#962033' if roses else '#e27896'
                    rot = (0, (26 if roses else 18)-ring*12, yaw+ring*31)
                    centre = (x+reach*u, y+reach*v, z+.003*ring)
                    m.items.append(('petal',centre,(.038-.005*ring,.022,.069),
                                    tint,'leaf',rot,0.,1.))
            m.oval(x,y,z-.032,.021,.021,.017,GREEN,'leaf')
            if m.detail:
                for j,u,v,_ in _ring(5):
                    m.rod((x,y,z-.018),(x+.005*u,y+.005*v,z+.017),.002,'#dda542','leaf')


def _shamrock(m, kind, color):
    m.drum(0, 0, .054, .117, .117, .108, CREAM, 'ceramic', 1.23)
    m.drum(0, 0, .101, .152, .152, .021, GOLD, 'metal')
    m.drum(0, 0, .113, .13, .13, .006, '#5b3827', 'wood')
    for i,a,b,_ in _ring(8):
        r = .068 if i%4 else .026
        x,y,z = r*a,r*b,.235-.022*(i%4)
        m.rod((.022*a,.022*b,.115), (x,y,z), .004, SAGE, 'leaf')
        for j,u,v,angle in _ring(3, i):
            m.oval(x+.023*u, y+.023*v, z+.004*v, .05, .042, .009, color, 'leaf', (0,-16,angle))
            if m.detail:
                m.rod((x,y,z), (x+.035*u,y+.035*v,z+.013+.004*v), .002, '#9cc863', 'leaf')


def _heart(m, kind, color):
    # A rounded heart made from a square turned on point and two circular lobes.
    for z,h,tint in ((.034,.068,color), (.067,.008,GOLD)):
        m.box(0, -.011, z, .153, .153, h, tint, 'fabric', rot=(0,0,45))
        for s in (-1,1):
            m.drum(s*.054, .043, z, .153, .153, h, tint, 'fabric')
    for row, count in enumerate((1,3,5,4)):
        for i in range(count):
            x,y = (i-(count-1)/2)*.046,-.071+.044*row
            tint = ('#532e20',CREAM,'#7f4431')[(i+row)%3]
            m.drum(x, y, .078, .042, .042, .014, '#442415', 'fabric', 1.12)
            m.oval(x, y, .091, .039, .039, .036, tint, 'ceramic')
            if m.detail:
                m.oval(x, y, .108, .013, .015, .006, color, 'ceramic')


def _balloons(m, kind, color):
    m.drum(0, 0, .039, .149, .149, .078, color, 'metal', .64)
    for i,a,b,_ in _ring(5):
        x,y,z = .205*a,.19*b,1.553-.153*(i%3)
        tint = (color,'#b3bacb','#83437c',color,'#428b92')[i]
        m.rod((0,0,.076), (x,y,z-.156), .004, GOLD, 'fabric')
        m.oval(x, y, z, .272, .272, .33, tint, 'metal')
        m.drum(x, y, z-.166, .045, .045, .036, tint, 'metal', .25)
        if m.detail:
            for j in range(8):
                m.rod((x,j*.007+y,z-.168-j*.022), (x,y+.007*(j+1),z-.19-j*.022),
                      .007, tint, 'fabric')


def _starburst(m, kind, color):
    from room_models import _form
    m.drum(0,.035,.375,.172,.172,.032,'#72452c','metal',rot=(90,0,0))
    for i,a,b,angle in _ring(32):
        r = (.375,.21,.286,.21)[i%4]
        if i%2:
            m.rod((.061*a,0,.375+.061*b), (r*a,.012,.375+r*b), .008, color, 'metal')
            m.oval(r*a,.012,.375+r*b,.034,.034,.034,CREAM,'ceramic')
        else:
            _form(m,'ray',(a*r/2,0,.375+b*r/2),(.054,.056,r),
                  color if i%4==0 else GOLD,'metal',(0,90-angle,0))
        if m.detail:
            m.oval(.145*a,-.023 if not i%2 else .006,.375+.145*b,.012,.012,.012,GOLD,'metal')
    m.drum(0,-.022,.375,.148,.148,.03,color,'metal',bevel=.011,rot=(90,0,0))
    m.oval(0,-.031,.375,.126,.075,.126,'#eee5c8','ceramic')


_BUILD = {
    'wreath': _wreath, 'stocking': _stocking, 'garland': _garland,
    'gifts': _gifts, 'snowman': _snowman, 'nutcracker': _nutcracker,
    'advent': _advent, 'jackolantern': _pumpkin, 'pumpkin': _pumpkin,
    'ghost': _ghost, 'witchhat': _hat, 'wheat': _wheat, 'harvest': _basket,
    'pie': _pie, 'menorah': _candles, 'dreidel': _dreidel, 'kinara': _candles,
    'diya': _diya, 'rangoli': _rangoli, 'marigold': _garland, 'redlantern': _redlantern,
    'mandarins': _fruit, 'envelopes': _envelopes, 'fanous': _fanous, 'crescent': _crescent,
    'dates': _fruit, 'eggbasket': _basket, 'bunny': _bunny, 'tulips': _flowers,
    'heart': _heart, 'roses': _flowers, 'balloons': _balloons, 'partyhat': _hat,
    'starburst': _starburst, 'shamrock': _shamrock, 'wildflowers': _flowers,
}


def build(m, kind, color):
    _BUILD[kind](m, kind, color)
