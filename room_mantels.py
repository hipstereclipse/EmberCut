"""3D mantel registry, shared firebox and the carved surrounds. Units are metres."""
from math import cos, exp, pi, sin, tau
from random import Random
from pathlib import Path

import room_mantel_linings as linings
import room_mantel_shelves as shelves
import room_mantel_masonry as masonry
import room_mantel_moderne as moderne
import room_mantel_tile as tile
import room_mantel_home as home
import room_mantel_ranch as ranch
from room_seasonal import _sweep
from room_mantel_relief import panel as _panel, part as _part, shade as _shade

SHAPES = ('mantel_bolection', 'mantel_keyblock', 'mantel_flutes', 'mantel_barley',
          'mantel_fold', 'mantel_apron', 'mantel_console_l', 'mantel_console_r',
          'mantel_shell', 'mantel_scroll', 'mantel_coal')
IRON, BRONZE = '#282625', '#94754d'


def _shell(size,draft):
    """Scalloped shell carved in the shallow bow over the fire."""
    w,d,h = size
    n,m = (52,13) if draft else (144,31)
    rows = []
    for j in range(m+1):
        t = j/m
        row = []
        for i in range(n+1):
            u = 2*i/n-1
            a = u*1.18
            rib = cos(11*pi*u+.38*sin(4*pi*u)*t)
            r = (.095+.9*t)*(1+.034*rib*t*t)
            y = .32-.4*sin(pi*t)**.65-.18*t-.13*(1+rib)*t**.55-.24*sin(pi*t**10)**2
            row.append((.517*w*sin(a)*r, d*y, h*(r*(.52+.43*cos(a))-.475)))
        rows.append(row)
    return _panel(rows, .5*d, True)


def _post(size, draft, twisted):
    """A turned shaft with entasis and stopped flutes, or a three-start twist."""
    w,d,h = size
    n = (36 if draft else 80) if twisted else (96 if draft else 192)
    steps = (32 if draft else 66) if twisted else 14
    v,f,rows = [],[],[]
    for j in range(steps+1):
        t = j/steps
        if not twisted:
            t = .5-.5*cos(pi*t)
        fade = min(1, min(t,1-t)*13)
        profile = 1-.095*t+.038*sin(pi*t)
        row = []
        for i in range(n):
            a = tau*i/n
            if twisted:
                flute = (.5+.5*cos(3*a-3.6*tau*t))**1.75
                r = (.496-.108*flute*fade)*(.966+.034*sin(pi*t))
            else:
                flute = max(0, .5+.5*cos(16*a)-.045)**.54
                r = .5*profile*(1-.088*fade*flute)
            row.append((w*r*cos(a),d*r*sin(a),h*(t-.5)))
        rows.append(row)
    _sweep(v,f,rows)
    return v,f,[True]*(len(f)-2*n) + [False]*(2*n)


def _scroll(size,draft):
    """The raised lip spiralling into the eye of an Ionic capital."""
    w,d,h = size
    v,f,rows = [],[],[]
    count,n = (44,7) if draft else (108,16)
    for j in range(count+1):
        t = j/count
        a = pi/2-t*1.72*tau
        radius = .439-.388*t
        ring = []
        for i in range(n):
            b = tau*i/n
            r = radius+.061*(1-.62*t)*cos(b)
            ring.append((w*r*cos(a), -.49*d*sin(b), h*r*sin(a)))
        rows.append(ring)
    _sweep(v,f,rows)
    return v,f


def _bolection(size):
    """Continuous mitred ogee and a broad convex roll around three sides."""
    w,d,h = size
    rows = []
    for step,depth in ((0,.18),(.009,.26),(.012,.27),(.015,.42),(.018,.47),(.023,.49),
                       (.028,.47),(.032,.42),(.037,.31),(.043,.30),(.052,.35),
                       (.064,.38),(.078,.48),(.092,.68),(.105,.83),(.118,.92),
                       (.133,.98),(.148,1),(.161,.99),(.177,.94),(.19,.84),(.199,.71),
                       (.205,.57),(.207,.42),(.209,.39),(.213,.38),(.216,.46),(.223,.50),
                       (.228,.48),(.232,.41),(.234,.30),(.24,.27)):
        x = w/2-.24+step
        z = h/2-.24+step
        y = d*(.5-depth)
        rows.append([(-x,y,-h/2),(-x,y,z),(x,y,z),(x,y,-h/2)])
    return _panel(rows,.5*d)


def _apron(size,draft):
    """A shallow serpentine arch with two carved fillets following the soffit."""
    w,d,h = size
    n = 60 if draft else 144
    rows = []
    for level,depth in ((0,.41),(.009,.59),(.015,.79),(.023,.84),(.03,.80),(.036,.61),
                        (.042,.49),(.048,.45),(.056,.47),(.062,.58),(.067,.61),(.072,.58),
                        (.078,.43),(.088,.38),(.122,.395),(None,.48)):
        row = []
        for i in range(n+1):
            u = i*2/n-1
            rise = .135*(1-u*u)-.015*sin(2*pi*u)**2
            z = h/2 if level is None else -.5*h+rise+level
            row.append((u*w/2, d*(.5-depth-.12*cos(pi*u/2)), z))
        rows.append(row)
    return _panel(rows,d*.5,True)


def _console(size,draft,side):
    """Swept French jamb. The re-entrant waist opens out at toe and shoulder."""
    w,d,h = size
    n = 36 if draft else 84
    rows = []
    for j in range(n+1):
        t = j/n
        foot = exp(-((t-.07)/.13)**2)
        bow = exp(-((t-.88)/.175)**2)
        width = .80+.15*foot+.20*bow
        front = .36+.21*foot+.51*bow
        row = []
        for u,bead in ((0,.02),(.02,.15),(.053,.22),(.105,.26),(.15,.235),
                       (.197,.17),(.232,.08),(.25,.06),(.282,.06),(.309,.12),(.35,.14),
                       (.414,.09),(.49,.05),(.55,.05),(.72,.085),(.753,.17),
                       (.81,.22),(.88,.23),(.951,.17),(1,0)):
            x = side*w*(.5*(width-1)+.046*(bow-foot)+width*(u-.5))
            row.append((x,d*(.5-front-bead),h*(t-.5)))
        rows.append(row[::side])
    return _panel(rows,.5*d,True)


def _coal(size,draft):
    """Uneven fractured chunks of partly burned wood, low enough to lie in ash."""
    w,d,h = size
    rng=Random(round(w*13709+h*8141))
    n = 7 if draft else 11
    rows = []
    for height,radius in ((-.45,.63),(-.24,1),(.16,.925),(.43,.646)):
        ring = []
        for i in range(n):
            a = tau*i/n
            r = radius*rng.uniform(.35,.52)
            ring.append((w*r*cos(a),d*r*sin(a),h*(height+rng.uniform(-.055,.055))))
        rows.append(ring)
    v,f = [],[]
    _sweep(v,f,rows)
    return v,f,[False]*len(f)


def mesh(shape,size,draft=False):
    if shape=='mantel_coal':
        return _coal(size,draft)
    if shape=='mantel_bolection':
        return _bolection(size)
    if shape in ('mantel_flutes','mantel_barley'):
        return _post(size,draft,shape=='mantel_barley')
    if shape=='mantel_shell':
        return _shell(size,draft)
    if shape=='mantel_apron':
        return _apron(size,draft)
    if shape=='mantel_scroll':
        return _scroll(size,draft)
    if shape in ('mantel_console_l','mantel_console_r'):
        return _console(size,draft,1 if shape.endswith('_r') else -1)
    w,d,h = size
    rows = []
    if shape=='mantel_keyblock':
        for t,depth in ((0,.48),(.04,.69),(.12,.72),(.19,.77),(.29,.81),(.44,.82),
                        (.58,.84),(.7,.91),(.79,.96),(.87,1.),(.94,.99),(1.,.93)):
            rows.append([(u*w*(.34+.16*t), d*(.5-depth+inset),h*(t-.5))
                         for u,inset in ((-1,.12),(-.89,0),(-.78,0),(-.73,.025),
                                         (.73,.025),(.78,0),(.89,0),(1,.12))])
    else:
        # Linenfold panels, with the ridges turning over at either end.
        n = 32 if draft else 72
        for j in range(19):
            t = j/18
            row = []
            for i in range(n+1):
                u = 2*i/n-1
                f = cos(4*pi*u)
                ridge = cos(4*pi*u+.31*sin(4*pi*u))
                end = min(t,1-t)
                fold = (.53-.44*ridge)*min(1.,12*end)
                z = (t-.5)*(1-(.035+.032*f)*(1-2*end)**4)
                row.append((.5*w*u,d*(.46-fold),h*z))
            rows.append(row)
    return _panel(rows,d*.5)


def _case(m,c,mat,front,half,top,head=.9):
    for side in (-1,1):
        m.box((half+.533)*.5*side,(.375+front)*.5,(head+.09)*.5,
              half-.533,.375-front,head-.09,c,mat,.003)
    m.box(0,(.375+front)*.5,(head+top)*.5,2*half,.375-front,top-head,c,mat,.004)


def _course(m,z,w,front,h,c,mat,bevel=.004):
    m.box(0,(.376+front)/2,z,w,.376-front,h,c,mat,bevel)


def _fillet(m,x,y,z,gauge,c,mat):
    """A slim, three-sided reveal, mitred against the edge of the liner."""
    m.box(0,y,z,2*x+gauge,.032,gauge,c,mat,.0015)
    for side in (-1,1):
        m.box(side*x,y,(.098+z-gauge/2)*.5,gauge,.032,z-.098-gauge/2,c,mat,.0015)


def _marble(m,c):
    """Early Georgian bolection with a projecting key and dark inner slip."""
    slip = '#4d5050'
    _case(m,c,'marble',-.189,.811,1.173)
    _fillet(m,.554,-.196,.91,.056,slip,'marble')
    _fillet(m,.537,-.21,.895,.006,BRONZE,'metal')
    _part(m,'mantel_bolection',(0,-.23,.677),(1.622,.113,.992),c,'marble')
    for side in (-1,1):
        x = side*.694
        m.box(x,.036,.137,.277,.679,.094,c,'marble',.005)
        m.box(x,.031,.185,.286,.691,.014,_shade(c,.94),'marble')
        m.box(x,.041,.103,.293,.67,.026,slip,'marble')
    _course(m,1.182,1.652,-.24,.024,c,'marble')
    _course(m,1.207,1.662,-.226,.03,slip,'marble')
    _course(m,1.231,1.71,-.257,.022,c,'marble',.008)
    _course(m,1.249,1.764,-.286,.019,c,'marble')
    _part(m,'mantel_keyblock',(0,-.266,1.069),(.21,.165,.292),c,'marble')
    m.box(0,-.262,1.221,.218,.174,.026,c,'marble',.006)
    return c,'marble'


def _pilaster(m,x,c,turned):
    """Plinth, torus mouldings, shaft and capital, all under the same abacus."""
    mat = 'wood' if turned else 'limestone'
    y = -.216
    m.box(x,-.163,.16,.282,.345,.14,c,mat,.004)
    m.box(x,-.165,.112,.296,.359,.044,c,mat,.005)
    m.box(x,-.165,.229,.286,.349,.023,c,mat,.007)
    for z,r,h,b in ((.25,.254,.029,.011),(.269,.216,.017,.006),
                    (.284,.229,.021,.009),(.305,.205,.027,.005),
                    (.788,.192,.017,.007),(.816,.18,.044,.002),
                    (.841,.206,.017,.006),(.861,.244,.027,.01)):
        m.drum(x,y,z,r,r,h,c,mat,bevel=b)
    _part(m,'mantel_barley' if turned else 'mantel_flutes',
          (x,y,.546),(.195,.195,.48),c,mat)
    if not turned:
        for sign in (-1,1):
            # Left and right volutes curl toward their common abacus.
            xx = x+.097*sign
            m.drum(xx,y,.87,.091,.091,.233,c,mat,rot=(90,0,0),bevel=.007)
            _part(m,'mantel_scroll',(xx,-.334,.87),(.094,.014,.094),c,mat,
                  (0,0,180 if sign<0 else 0))
            m.drum(xx,-.336,.87,.015,.015,.012,c,mat,rot=(90,0,0))
    m.box(x,-.174,.915,.299,.35,.046,c,mat,.006)


def _regency(m,c):
    """Pale fluted columns framing a restrained green jasperware frieze."""
    stone = 'limestone'
    sage = '#707c72'
    _case(m,_shade(c,.91),stone,-.129,.799,1.164)
    _fillet(m,.548,-.165,.902,.04,'#4c504c','marble')
    _fillet(m,.571,-.169,.925,.012,c,stone)
    m.box(0,-.172,1.03,1.148,.106,.188,sage,'ceramic',.003)
    _part(m,'laurel',(0,-.232,1.024),(.955,.049,.145),c,stone)
    _part(m,'patera',(0,-.243,1.042),(.115,.042,.115),c,stone)
    for side in (-1,1):
        x = .703*side
        _pilaster(m,x,c,False)
        m.box(x,-.172,1.033,.276,.302,.199,c,stone,.006)
        m.box(x,-.32,1.031,.223,.019,.15,sage,'ceramic',.004)
        _part(m,'patera',(x,-.334,1.031),(.111,.03,.111),c,stone)
    for z,front in ((.939,-.248),(1.117,-.242)):
        m.box(0,front+.069,z,1.127,.138,.024,c,stone,.004)
    _course(m,1.144,1.681,-.254,.033,c,stone,.007)
    _course(m,1.178,1.663,-.224,.039,_shade(c,.82),stone)
    for i in range(-16,17):
        m.box(i*.051,-.245,1.178,.031,.049,.039,c,stone,.001)
    _course(m,1.21,1.731,-.281,.029,c,stone,.008)
    _course(m,1.24,1.77,-.295,.036,c,stone,.005)
    return c,stone


def _barley(m,c):
    """Dark Jacobean oak, turned posts and stop-chamfered linenfold panels."""
    mat = 'wood'
    inset = _shade(c,.72)
    _case(m,inset,mat,-.154,.81,1.209)
    _fillet(m,.555,-.181,.91,.057,'#383c3c','slate')
    _fillet(m,.54,-.196,.892,.008,BRONZE,'metal')
    for side in (-1,1):
        x = .704*side
        _pilaster(m,x,c,True)
        m.box(x,-.175,1.054,.278,.32,.239,c,mat,.005)
        m.box(x,-.337,1.056,.22,.022,.174,inset,mat,.006)
        _part(m,'patera',(x,-.349,1.056),(.156,.051,.156),c,mat)
    m.box(0,-.191,1.054,1.146,.1,.257,inset,mat)
    for z in (.946,1.157):
        m.box(0,-.242,z,1.159,.072,.047,c,mat,.006)
        m.box(0,-.278,z,1.159,.015,.012,_shade(c,1.1),mat,.004)
    for i in range(-2,3):
        _part(m,'mantel_fold',(i*.216,-.257,1.052),(.2,.04,.168),c,mat)
    for i in range(-3,3):
        m.box((i+.5)*.216,-.248,1.052,.017,.067,.174,c,mat)
    _course(m,1.189,1.726,-.286,.034,c,mat,.008)
    _course(m,1.219,1.733,-.258,.031,inset,mat)
    _course(m,1.244,1.766,-.31,.031,c,mat,.009)
    return c,mat


def _provence(m,c):
    """Soft buff stone, curved cheeks and a recessed arch below the coquille."""
    stone = 'limestone'
    shade = _shade(c,.94)
    _case(m,shade,stone,-.14,.777,1.2,.995)
    # A blackened cast throat recedes behind the actual arch.
    m.box(0,-.134,.959,1.093,.06,.155,'#35322f','slate')
    _part(m,'mantel_apron',(0,-.201,1.043),(1.195,.162,.322),c,stone)
    for side in (-1,1):
        x = .687*side
        name = 'mantel_console_l' if side<0 else 'mantel_console_r'
        _part(m,name,(x,-.199,.677),(.293,.203,1.046),c,stone)
        m.box(.674*side,.024,.133,.288,.695,.086,shade,stone,.009)
        m.box(.674*side,.028,.183,.294,.682,.025,c,stone,.008)
        m.box(.688*side,.017,1.174,.312,.703,.054,c,stone,.009)
        m.box(.688*side,.021,1.206,.326,.71,.025,c,stone,.007)
    _part(m,'mantel_shell',(0,-.245,1.126),(.257,.091,.166),c,stone)
    _course(m,1.214,1.652,-.245,.028,c,stone,.007)
    _course(m,1.241,1.719,-.286,.036,c,stone,.014)
    return c,stone


# Names and order are shared by the placement gallery, Swap and saved rooms.
# Each builder returns the finish of its usable shelf.
STYLES = {
    'Marble hearth': ('#d4c4ad', '#756f66', _marble),
    'Slate hearth': ('#495059', '#414345', moderne.slate),
    'Oak & tile hearth': ('#885836', '#49433e', tile.oak),
    'Fieldstone hearth': ('#b8a48b', '#807467', masonry.fieldstone),
    'Regency limestone': ('#d8cdb9', '#a99e89', _regency),
    'Foundry brick': ('#a35338', '#565452', masonry.foundry),
    'Provence arch': ('#dbccb6', '#b5a791', _provence),
    'Deco sunburst': ('#203b39', '#273632', moderne.deco),
    'Prairie walnut': ('#5e3e2b', '#534638', tile.prairie),
    'Reeded travertine': ('#cfbfa5', '#bcae99', moderne.travertine),
    'Barley twist': ('#62402c', '#474443', _barley),
    'Lagoon tile arch': ('#d4c5ad', '#9e9b94', tile.lagoon),
    'London stock': ('#c5986c', '#b2997f', masonry.london),
    'Painted craftsman': ('#ebe7dc', '#999993', home.craftsman),
    'Plaster & oak': ('#e0d5c3', '#c9bda9', home.plaster),
    'Ranch house': ('#975f48', '#514e48', ranch.ranch),
}


# The four slots match PrintSet in the interactive renderer. The height
# image is needed only by Cycles. The editor keeps smaller mipmapped copies.
MAP_DIR = Path(__file__).resolve().parent / 'mantel_materials'
MAPS = ('rock_01','white_marble','oak_veneer_01','walnut_veneer')
WALNUT = ('Ranch house','Prairie walnut','Barley twist','Lagoon tile arch')


def grain_axis(size):
    # On a deep stile or plinth the fibres run along the face, not into the wall.
    return 0 if size[0]>=size[2] else 2


def scan(style, family):
    if family in shelves.WOODS:
        return family
    if family=='marble':
        return 'white_marble'
    if family=='wood':
        return 'walnut_veneer' if style in WALNUT else 'oak_veneer_01'
    if family in ('limestone','travertine','slate','fieldstone','fireclay'):
        return 'rock_01'
    return ''


def textures(obj):
    """The same inventory supplies the placement view and the still cache key."""
    from room_models import parts, decor_options
    style = obj.get('hearth_style','Marble hearth')
    families = {p[4] for p in parts('fireplace',obj['color'],detail=True,decor=decor_options(obj))}
    if obj.get('finish','original')!='original':
        families.discard('wood')
    return {name for family in families if (name:=scan(style,family))}


# Projection beyond the .76 m deep fireplace body. Changing the apron must
# never slide the fire, move shelf contents or rescale the whole chimney.
BASES = {'As designed':0., 'Flush':0., 'Stone slab':.19, 'Deep flagstones':.365,
         'Brick apron':.265, 'Tiled apron':.235, 'Stepped stone':.31}
FLOORS = {
    'Slate hearth':'Stone slab', 'Oak & tile hearth':'Tiled apron',
    'Fieldstone hearth':'Deep flagstones', 'Regency limestone':'Stepped stone',
    'Foundry brick':'Brick apron', 'Provence arch':'Stone slab',
    'Prairie walnut':'Stone slab', 'Lagoon tile arch':'Tiled apron',
    'London stock':'Brick apron', 'Ranch house':'Deep flagstones',
}


def treatment(style, hearth):
    return FLOORS.get(style,'Flush') if hearth=='As designed' else hearth


def bounds(style, hearth='As designed'):
    return -.93, -.38-BASES[treatment(style,hearth)], 1.44 if style=='Ranch house' else .93, .38


def footprint(obj):
    """A rotated plan rectangle for the actual floor, separate from the shelf."""
    from room_surfaces import world
    a,b,c,d = bounds(obj.get('hearth_style'),obj.get('hearth_base','As designed'))
    if a==-c and b==-d:
        return obj
    sx,sy = obj['w']/1.86,obj['d']/.76
    x,y = world(obj,(a+c)*.5*sx,(b+d)*.5*sy)
    return dict(obj,x=x,y=y,w=(c-a)*sx,d=(d-b)*sy)


def base_finish(style, kind):
    if kind=='Brick apron':
        return {'London stock':'#ab7858','Foundry brick':'#844c39',
                'Ranch house':'#965740'}.get(style,'#95563e')
    if kind=='Tiled apron':
        return '#345758' if style=='Lagoon tile arch' else '#484b46'
    return STYLES[style][1]


def _floor(m,style,hearth,base,tint=None):
    """Stone flanks bear on the same 90 mm datum for every edge treatment."""
    base = tint or base
    surface = {'Reeded travertine':'travertine', 'Marble hearth':'marble',
               'Deco sunburst':'marble', 'Provence arch':'limestone',
               'Plaster & oak':'limestone','Regency limestone':'limestone',
               'London stock':'limestone'}.get(style,'slate')
    a,b,c,d = bounds(style,hearth)
    width,x,depth = c-a,(c+a)/2,d-b
    kind = treatment(style,hearth)
    if kind=='Deep flagstones':
        rng = Random(308)
        m.box(x,(b+d)/2,.02,width-.033,depth-.035,.04,_shade(base,.64),'concrete')
        # Large split paving slabs with an offset joint beneath each jamb.
        edges = [a,-.557,.068,.562,c] if c<1 else [a,-.532,.105,.644,c]
        for left,right in zip(edges,edges[1:]):
            m.box((left+right)/2,(b+d)/2,.063,right-left-.004,depth,.054,
                  _shade(base,rng.uniform(.93,1.08)),'fieldstone' if style=='Fieldstone hearth'
                  else surface,.006)
    elif kind=='Stepped stone':
        m.box(x,(b+d)/2,.019,width,depth,.038,_shade(base,.84),surface,.004)
        m.box(x,(b+d+.081)/2,.052,width-.058,depth-.081,.032,_shade(base,.73),surface,.005)
        m.box(x,(b+d+.047)/2,.075,width-.026,depth-.047,.03,base,surface,.01)
    elif kind in ('Brick apron','Tiled apron'):
        brick = kind=='Brick apron'
        count = round(width/(.101 if brick else .156))
        pitch = width/count
        end = -.357
        m.box(x,(d+end)/2,.045,width,d-end,.09,base,surface,.004)
        m.box(x,(b+end)/2,.041,width-.016,end-b-.013,.082,_shade(base,.72),'concrete')
        rng = Random(491)
        tile_color = base_finish(style,kind)
        rows = (b,end) if brick else (b,b+.088,end)
        for j,(lo,hi) in enumerate(zip(rows,rows[1:])):
            for i in range(count):
                color = _shade(tint or tile_color,rng.uniform(.83,1.13) if brick else rng.uniform(.92,1.06))
                m.box(a+(i+.5)*pitch,(lo+hi)/2,.046,pitch-(.006 if brick else .003),
                      hi-lo-.004,.088,color,'fireclay' if brick else 'ceramic',.003)
    else:
        # A slim shadow joint separates the honed slab from its recessed plinth.
        overhang = .038 if kind=='Stone slab' else .014
        m.box(x,(b+d)/2,.022,width-overhang*2,depth-overhang*2,.044,_shade(base,.7),surface)
        m.box(x,(b+d)/2,.066,width,depth,.048,base,surface,.006)


def build(m, style, color, hearth='As designed', *, shelf='As designed',
          lining='As designed', shelf_color=None, base_color=None):
    """Keep the fire projection, supported objects and 1.34 m shelf registered."""
    _, base, surround = STYLES[style]
    _floor(m,style,hearth,base,base_color)
    m.box(0, -.042, .093, 1.072, .63, .015, IRON, 'slate', .003)
    m.box(0, .348, .594, 1.07, .063, 1.035, IRON, 'fireclay')
    for side in (-1,1):
        m.box(side*.543, .077, .508, .036, .508, .818, IRON, 'metal')
    m.box(0, .064, .899, 1.105, .48, .037, IRON, 'metal')
    if m.detail:
        linings.build(m,style,lining)
    cap, material = surround(m, color)
    if shelf_color and shelf=='As designed' and material=='wood':
        material = scan(style,material)
    shelves.build(m,shelf,cap,material,shelf_color)


GRATES = ('As designed','Brass andirons','Forged iron','Low basket')
TINTS = ('hearth_shelf_color','hearth_base_color')


def grate_type(style, grate='As designed'):
    if grate!='As designed':
        return grate
    if style in ('Marble hearth','Regency limestone','Barley twist','Provence arch'):
        return 'Brass andirons'
    return 'Low basket' if style in linings.FLUTED else 'Forged iron'


def basket(m,simple):
    """Welded fire basket or forged dogs to suit the width of the fire."""
    dark = '#2e2a28'
    for side in (-1,1):
        x = .35*side
        m.box(x,.011,.181,.029,.382,.036,dark,'metal',.003)
        for y in (-.139,.166):
            m.rod((x,y,.186),(x+side*.018,y*1.24,.109),.023,dark,'metal',1.25)
            m.drum(x+side*.018,y*1.24,.107,.048,.046,.016,dark,'metal')
        if not simple:
            m.drum(x,-.173,.254,.026,.026,.23,dark,'metal')
            m.drum(x,-.173,.341,.048,.048,.024,dark,'metal',.73,.004)
            m.oval(x,-.173,.367,.041,.041,.041,dark,'metal')
    m.box(0,-.166,.181,.756,.027,.034,dark,'metal',.002)
    for x in (-.298,-.18,-.06,.06,.18,.298):
        m.box(x,-.176,.218,.017,.016,.092,dark,'metal',.002,rot=(14,0,0))
    m.box(0,-.187,.254,.759,.018,.018,dark,'metal',.003)


def fuel(m):
    """Scatter split coals and chips on the grate and keep the log bed grounded."""
    rng = Random(39)
    for i in range(-5,6):
        m.box(i*.063,.015,.179,.019,.352,.026,IRON,'metal',.003)
    for i in range(92 if m.detail else 31):
        x = rng.triangular(-.392,.392)
        y = rng.uniform(-.177,.149)
        w = rng.uniform(.023,.09)
        h = rng.uniform(.012,.04)
        hot = abs(x)<.316 and rng.random()<.56
        color = rng.choice(('#d73809','#e1631a','#ad2204','#c84209')) if hot else '#413936'
        _part(m,'mantel_coal',(x,y,.099+h*.38),(w,w*rng.uniform(.42,.94),h),
              color,'flame' if hot else 'charcoal',(0,rng.uniform(-7,7),rng.uniform(0,180)))
    logs = (((-.392,-.044,.255),(.389,-.099,.26),.147),
            ((-.341,.144,.263),(.355,.081,.249),.137),
            ((-.29,-.06,.371),(.327,.045,.343),.127))
    from math import atan2,degrees,hypot
    for start,end,diameter in logs:
        dx,dy,dz = (b-a for a,b in zip(start,end))
        centre = tuple((a+b)*.5 for a,b in zip(start,end))
        _part(m,'split_log',centre,(diameter,diameter,hypot(dx,dy,dz)),'#372921','charcoal',
              (0,degrees(atan2(hypot(dx,dy),dz)),degrees(atan2(dy,dx))))
        if m.detail:
            for i in range(15):
                t = rng.uniform(.06,.94)
                x,y,z = (a+(b-a)*t for a,b in zip(start,end))
                a = rng.uniform(-.93,1.36)
                pos = x,y-diameter*.426*cos(a),z+diameter*.426*sin(a)
                _part(m,'mantel_coal',pos,(rng.uniform(.057,.143),.024,.039),'#3e322a',
                      'charcoal',(-degrees(a),rng.uniform(-6,6),rng.uniform(-6,6)))
