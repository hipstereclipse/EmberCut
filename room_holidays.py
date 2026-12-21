"""Seasonal props for the room builder. All geometry is local, in metres."""
from math import cos, degrees, hypot, sin, tau

import room_evergreen
import room_keepsakes
import room_halloween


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
    'jackolantern': ((0, -.098, .131), 2., '#ff8128', .045),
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


def _marigold(m, kind, color):
    from room_models import _form
    for i in range(27):
        a = i*tau/26
        x, z = 1.42*(i/26-.5), .073+.216*cos(a)**2
        tint = color if i%8<5 else '#ffd84f'
        _form(m,'marigold',(x,0,z),(.153,.146,.155),tint,'leaf',(i*23,i*31,0))
        if m.detail:
            _form(m,'marigold',(x,-.043,z+.026*sin(3*i)),(.069,.065,.074),tint,
                  'leaf',(i*31,0,0))


def _partyhat(m, kind, color):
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
    'wreath': room_evergreen.wreath, 'garland': room_evergreen.garland, 'advent': room_evergreen.advent,
    'stocking': room_keepsakes.stocking, 'nutcracker': room_keepsakes.nutcracker,
    'gifts': room_keepsakes.gifts, 'snowman': room_keepsakes.snowman,
    'jackolantern': room_halloween.pumpkin, 'pumpkin': room_halloween.pumpkin,
    'ghost': room_halloween.ghost, 'witchhat': room_halloween.hat,
    'wheat': _wheat, 'harvest': _basket,
    'pie': _pie, 'menorah': _candles, 'dreidel': _dreidel, 'kinara': _candles,
    'diya': _diya, 'rangoli': _rangoli, 'marigold': _marigold, 'redlantern': _redlantern,
    'mandarins': _fruit, 'envelopes': _envelopes, 'fanous': _fanous, 'crescent': _crescent,
    'dates': _fruit, 'eggbasket': _basket, 'bunny': _bunny, 'tulips': _flowers,
    'heart': _heart, 'roses': _flowers, 'balloons': _balloons, 'partyhat': _partyhat,
    'starburst': _starburst, 'shamrock': _shamrock, 'wildflowers': _flowers,
}


def build(m, kind, color):
    _BUILD[kind](m, kind, color)
