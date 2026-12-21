"""Architectural ornaments, arms and hand-built wooden furniture in local metres.

The placement view uses the principal silhouettes. Fine carving, mouldings
and metal fittings are reserved for the high-resolution render.
"""
from math import cos, sin, tau

from room_table_mesh import profile

GOLD = '#bf9555'
BRONZE = '#83613c'
IRON = '#343330'
WALNUT = '#55311e'
IVORY = '#dfcfa8'
GREEN = '#34524a'

MODELS = {
    'pillar': ('Fluted pillar', 'Structure', .74, .74, 3., '#d3c4aa'),
    'armor': ('Knight’s armor', 'Heritage', 1.07, .74, 2.05, '#a8b1bb'),
}
SURFACES = {}


def _pillar(m, color):
    m.box(0, 0, .058, .74, .74, .116, color, 'stone', .012)
    m.box(0, 0, .137, .673, .673, .05, color, 'stone', .012)
    m.drum(0, 0, .186, .647, .647, .063, color, 'stone', bevel=.027)
    m.drum(0, 0, .24, .548, .548, .086, color, 'stone', .839, .018)
    m.drum(0, 0, .298, .531, .531, .072, color, 'stone', bevel=.032)
    m.drum(0, 0, 1.405, .424, .424, 2.17, color, 'stone', .88, .009)
    m.drum(0, 0, 2.474, .476, .476, .072, color, 'stone', bevel=.022)
    m.drum(0, 0, 2.65, .421, .421, .329, color, 'stone', 1.38, .016)
    m.drum(0, 0, 2.823, .635, .635, .078, color, 'stone', bevel=.021)
    m.box(0, 0, 2.874, .661, .661, .066, color, 'stone', .018)
    m.box(0, 0, 2.949, .74, .74, .102, color, 'stone', .011)
    # Tapering reeds follow the shaft to the necking. Two offset rows of
    # carved leaves open out beneath the four pairs of scrolls.
    for i in range(24):
        a = tau*i/24
        m.rod((.199*cos(a), .199*sin(a), .333), (.175*cos(a), .175*sin(a), 2.448),
              .055, color, 'stone', .88)
        if m.detail:
            b = tau*(i+.5)/24
            m.oval(.235*cos(b), .235*sin(b), 2.53, .05, .05, .06, color, 'stone')
    if not m.detail:
        return
    for row in (0,1):
        for i in range(12):
            angle = 30*i+15*row
            a = tau*angle/360
            r = .251+.027*row
            z = 2.606+.103*row
            m.oval(r*cos(a), r*sin(a), z, .077, .124, .197, color, 'stone', (0, 29, angle))
            m.oval((r+.034)*cos(a), (r+.034)*sin(a), z, .028, .033, .166, color, 'stone',
                   (0, 27, angle))
    for i in range(4):
        a = tau*i/4
        for side in (-1,1):
            for r, width, length in ((.274, .124, .097), (.327, .091, .021), (.343, .048, .017)):
                m.drum(r*cos(a)-side*.24*sin(a), r*sin(a)+side*.24*cos(a), 2.79,
                       width, width, length, color, 'stone', bevel=.005, rot=(0, 90, i*90))
    for z, diameter in ((.158,.661), (.222,.556), (.344,.471), (2.422,.435), (2.841,.646)):
        m.drum(0, 0, z, diameter, diameter, .017, color, 'stone', bevel=.006)


def _armor(m, color):
    import room_armor
    room_armor.build(m, color)


def _moulding(m, w, d, h, finish, oval=False):
    """A rounded lip, fine bead and recessed fillet below the top."""
    if oval:
        profile(m, 'oval_top', 0, 0, h-.022, w, d, .044, finish)
        m.drum(0, 0, h-.047, w*.9, d*.9, .009, finish, bevel=.003)
    else:
        m.box(0, 0, h-.016, w, d, .032, finish, bevel=.005)
        m.box(0, 0, h-.036, w-.021, d-.021, .009, finish, bevel=.004)
        m.box(0, 0, h-.046, w-.047, d-.047, .012, finish, bevel=.002)
    if m.detail:
        shape = m.drum if oval else m.box
        shape(0, 0, h-.053, w*.89 if oval else w-.056, d*.89 if oval else d-.056,
              .009, finish, bevel=.004)


def _drawers(m, x, y, z, w, h, color):
    """Drawers on either face with hinged bail pulls and key plates."""
    sign = 1 if y > 0 else -1
    m.box(x, y, z, w, .026, h, color, bevel=.0035)
    face = y+sign*.016
    width = min(.137, w*.33)
    if not m.detail:
        m.box(x, face, z, width, .019, .019, GOLD, 'metal')
        return
    m.box(x, face, z, w-.033, .01, h-.024, color, bevel=.004)
    for s in (-1,1):
        px = x+s*width/2
        m.drum(px,face+sign*.006,z+.007,.024,.024,.004,GOLD,'metal',rot=(90,0,0))
        m.rod((px,face,z+.007), (px,face+sign*.022,z+.007), .01, BRONZE, 'metal')
        m.oval(px,face+sign*.022,z+.007,.013,.012,.012,GOLD,'metal')
    profile(m,'bail',x,face+sign*.022,z-.01,width+.007,.007,.034,GOLD,surface='metal')
    m.oval(x,face+sign*.005,z+.01,.022,.006,.027,BRONZE,'metal')
    m.oval(x,face+sign*.008,z+.011,.006,.003,.012,IRON,'metal')


def _turned(m, x, y, low, high, diameter, color):
    shape = 'baluster' if diameter > .1 else 'spindle'
    profile(m,shape,x,y,(low+high)/2,diameter,diameter,high-low,color)


def _planks(m, w, d, h, color, n):
    # End boards run across the grain. Alternate the long boards to avoid
    # repeating the same grain knots down the width of the tabletop.
    for i in range(n):
        m.box(0, ((i+.5)/n-.5)*d, h-.026, w-.204, d/n, .052,
              color, bevel=.0015, rot=(0,0,180*(i%2)))
    for side in (-1, 1):
        m.box(side*(w/2-.051), 0, h-.026, .102, d, .052, color, bevel=.002)
        if m.detail:
            for i in range(5):
                m.drum(side*(w/2-.064), d*(i-2)/5, h-.00295, .011, .011, .006, WALNUT,
                       bevel=.0002)


def _hall_table(m, kind, color, w, d, h):
    refectory = kind == 'refectory'
    _planks(m,w,d,h,color,6 if refectory else 5)
    span = w/2-.31
    rail_z = .187 if refectory else .38
    m.box(0,0,rail_z,span*2+.31,.074,.092,color,bevel=.004)
    for sign in (-1,1):
        x = sign*span
        m.box(x,0,h-.09,.151,d-.132,.077,color,bevel=.006)
        m.box(x,0,.068,.156,d-.125,.085,color,bevel=.007)
        m.box(0,sign*(d/2-.145),h-.083,2*span-.15,.037,.063,color)
        for side in (-1,1):
            m.box(x,side*(d/2-.144),.016,.162,.159,.032,color,bevel=.005)
        if refectory:
            m.box(x,0,.17,.185,.199,.132,color,bevel=.005)
            _turned(m,x,0,.223,h-.119,.221,color)
            for side in (-1,1):
                m.rod((x, .326*side, .082), (x, .042*side, .361), .065, color, taper=.78)
        else:
            # The paired half-lap braces are cut flush into both rails.
            for side in (-1,1):
                m.box(x+side*.032,0,.383,.064,.089,.862,color,
                      rot=(side*45,0,0),bevel=.005)
        # Visible through-tenon and contrasting tusk pin at each end.
        m.box(x+sign*.119,0,rail_z,.028,.036,.165,WALNUT,bevel=.003,rot=(0,sign*5,0))
        if m.detail:
            for side in (-1,1):
                m.drum(x,side*.306,h-.094,.018,.018,.154,WALNUT,rot=(0,90,0))
                m.drum(x,side*.306,.069,.018,.018,.159,WALNUT,rot=(0,90,0))


def _console(m, color, w, d, h):
    _moulding(m,w,d,h,color)
    m.box(0,0,h-.099,w-.119,d-.118,.103,color,bevel=.007)
    m.box(0,0,h-.151,w-.128,d-.131,.011,GOLD,'metal',.004)
    for side in (-1,1):
        for sign in (-1,1):
            # The broad knee and the slender ankle share one carved blank.
            x, y = side*(w/2-.132), sign*(d/2-.105)
            angle = sign*(34 if side>0 else 146)
            profile(m,'cabriole',x,y,.368,.179,.094,.72,color,angle)
            m.drum(x+side*.01,y+sign*.007,.007,.06,.06,.014,BRONZE,'metal',bevel=.004)
    # Gilt scallop shell and trailing acanthus on the frieze.
    y = -d/2+.055
    for i in range(-5,6):
        m.oval(.012*i,y-.005,h-.147,.024,.027,.112,
               GOLD,'metal',rot=(0,i*10,0))
    m.oval(0,y-.007,h-.196,.072,.031,.027,BRONZE,'metal')
    for s in (-1,1):
        m.box(s*.376,y,h-.126,.509,.009,.005,GOLD,'metal',.002)
        m.drum(s*.706,y,h-.11,.057,.057,.016,BRONZE,'metal',rot=(90,0,0))
        if m.detail:
            for i in range(11):
                m.oval(s*(.129+.046*i),y-.003,h-.107,
                       .016,.014,.063,GOLD,'metal',rot=(0,s*52,0))
            for i in range(8):
                a = i*tau/8
                m.oval(s*.706+.029*cos(a),y-.002,h-.11+.029*sin(a),
                       .014,.013,.031,GOLD,'metal',rot=(0,90-i*45,0))
            m.oval(s*.706,y-.009,h-.11,.023,.018,.023,GOLD,'metal')


def _pedestal(m, x, color, radius, top):
    # Mirrored tripods let both pedestals of a reading table point outward.
    for i in range(3):
        angle = 120*i+(180 if x<0 else 0)
        u,v = radius*cos(angle*tau/360), radius*sin(angle*tau/360)
        profile(m,'saber_foot',x+u*.5,v*.5,.111,radius,.103,.2,color,angle)
        m.drum(x+u*.887,v*.887,.006,.05,.056,.012,BRONZE,'metal',rot=(0,0,angle))
    m.drum(x,0,.181,.145,.145,.084,color,bevel=.009)
    _turned(m,x,0,.215,top-.038,.157,color)
    m.drum(x,0,top-.029,.154,.154,.058,color,taper=1.56,bevel=.006)
    if m.detail:
        for z, diameter in ((.15,.151), (.216,.145), (top-.049,.185)):
            m.drum(x,0,z,diameter,diameter,.008,BRONZE,'metal',bevel=.003)


def _writing_pad(m,w,d,h,oval=False):
    """Flush leather inlay with two fine, concentric gilt rules."""
    shape = m.drum if oval else m.box
    shape(0,0,h-.0016,w,d,.002,GREEN,'leather',bevel=.0002)
    shape(0,0,h-.00095,w-.021,d-.021,.001,GOLD,'metal',bevel=.0001)
    if m.detail:
        shape(0,0,h-.0008,w-.026,d-.026,.001,GREEN,'leather',bevel=.0001)
        shape(0,0,h-.00065,w-.035,d-.035,.001,GOLD,'metal',bevel=.0001)
    shape(0,0,h-.0005,w-.038,d-.038,.001,GREEN,'leather',bevel=.0001)


def _round(m, kind, color, w, d, h):
    # Keep objects at the rim and the centre on the same placement plane.
    top = h-.0008 if kind in ('gueridon','librarytable') else h
    _moulding(m,w,d,top,color,True)
    if kind == 'gueridon':
        _pedestal(m,0,color,.288,top-.049)
        m.drum(0,0,h-.0029,.616,.616,.005,BRONZE,'metal',bevel=.0004)
        profile(m,'round_top',0,0,h-.005,.606,.606,.01,IVORY,surface='marble')
    elif kind == 'endtable':
        m.drum(0,0,.014,.369,.369,.028,color,bevel=.008)
        m.drum(0,0,.045,.362,.362,.036,color,taper=.77,bevel=.006)
        m.drum(0,0,.068,.27,.27,.012,BRONZE,'metal')
        profile(m,'spiral_post',0,0,.261,.248,.248,.376,color)
        m.drum(0,0,.456,.241,.241,.019,color,bevel=.006)
        m.drum(0,0,.49,.224,.224,.059,color,taper=1.51,bevel=.006)
        m.drum(0,0,.517,.365,.365,.013,color,bevel=.005)
        if m.detail:
            m.drum(0,0,.45,.244,.244,.004,GOLD,'metal')
            m.drum(0,0,.032,.359,.359,.007,BRONZE,'metal')
    elif kind == 'gateleg':
        for x in (-.43,.43):
            m.box(x,0,.13,.038,.609,.046,color)
            m.box(x,0,h-.087,.038,.62,.079,color)
            for y in (-.29,.29):
                _turned(m,x,y,.136,h-.112,.084,color)
                m.box(x,y,.077,.062,.062,.154,color)
                m.box(x,y,h-.093,.062,.062,.09,color)
        for s in (-1,1):
            m.box(0,s*.29,.13,.866,.038,.046,color)
            m.box(0,s*.29,h-.092,.866,.038,.085,color)
            _turned(m,s*.615,0,.125,h-.1,.083,color)
            m.box(s*.615,0,.076,.063,.063,.152,color)
            m.box(s*.615,0,h-.092,.063,.063,.086,color)
            for z in (.13,h-.092):
                m.box(s*.5225,-s*.145,z,.343,.038,.044,color,rot=(0,0,57.46))
            m.box(s*.461,0,h-.00045,.002,.767,.001,WALNUT,bevel=.0002)
            if m.detail:
                for y in (-.216,.216):
                    m.box(s*.461,y,h-.051,.097,.069,.007,BRONZE,'metal')
                    m.rod((s*.461,y-.038,h-.056),(s*.461,y+.038,h-.056),.011,GOLD,'metal')
    else:
        for x in (-.6,.6):
            _pedestal(m,x,color,.416,top-.05)
        m.box(0,0,.187,1.2,.061,.059,color,bevel=.005)
        _writing_pad(m,w-.16,d-.14,h,True)


def _desk(m, kind, color, w, d, h):
    _moulding(m,w,d,h-.0008,color)
    m.box(0,0,h-.106,w-.159,d-.15,.113,color,bevel=.004)
    if kind == 'partners':
        for s in (-1,1):
            x = s*.636
            m.box(x,0,.031,.525,d-.115,.062,color,bevel=.006)
            m.box(x,0,.348,.478,d-.181,.581,color,bevel=.005)
            m.box(x,0,.07,.501,d-.139,.023,color,bevel=.004)
            for side in (-1,1):
                # Both working faces have real drawer stacks.
                for i in range(3):
                    _drawers(m,x,side*(d/2-.083),.171+i*.181,.407,.174,color)
                m.box(x+side*.244,0,.352,.017,d-.207,.547,color)
                m.box(x+side*.255,0,.352,.017,d-.311,.449,color)
                if m.detail:
                    for face in (-1,1):
                        m.drum(x+side*.224,face*(d/2-.085),.353,.036,.036,.546,color)
                else:
                    m.box(x+side*.224,-d/2+.085,.353,.036,.036,.546,color)
            _drawers(m,0,s*(d/2-.078),h-.109,.748,.094,color)
    else:
        for s in (-1,1):
            for sign in (-1,1):
                x, y = s*(w/2-.126), sign*(d/2-.11)
                m.box(x,y,h-.133,.088,.086,.143,color,bevel=.004)
                if kind == 'parquetdesk':
                    px, py = x+s*.051, y+sign*.043
                    m.rod((px,py,.041),(x,y,h-.186),.033,color,taper=2.18)
                    m.drum(px,py,.023,.036,.036,.046,GOLD,'metal',taper=1.05)
                else:
                    _turned(m,x,y,.03,h-.193,.093,color)
                    m.drum(x,y,.017,.055,.055,.034,BRONZE,'metal')
                if m.detail:
                    m.box(x,y,h-.2,.09,.088,.007,GOLD,'metal',.001)
        pitch = (w-.198)/3
        for i in (-1,0,1):
            _drawers(m,i*pitch,-d/2+.065,h-.109,pitch-.006,.094,color)
    if kind == 'parquetdesk':
        field = WALNUT if m.detail else '#995936'
        m.box(0,0,h-.0024,w-.164,d-.144,.004,field,bevel=.0004)
        # A basketweave field with the grain following each strip.
        for row in range(6):
            for col in range(12):
                x,y = (col-5.5)*.105,(row-2.5)*.105
                vertical = (col+row)%2
                tint = color if vertical else '#995936'
                if m.detail:
                    for strip in (-1,0,1):
                        m.box(x+.035*strip*vertical,y+.035*strip*(1-vertical),h-.0005,
                              .035 if vertical else .105,.105 if vertical else .035,.001,
                              tint,bevel=.00018,rot=(0,0,180*(strip%2)))
                elif vertical:
                    m.box(x,y,h-.0005,.105,.105,.001,tint)
    else:
        _writing_pad(m,w-.147,d-.138,h)


def _small_table(m, kind, color, w, d, h):
    _moulding(m,w,d,h-.0009 if kind=='chess' else h,color)
    if kind == 'chess':
        _pedestal(m,0,color,.319,h-.051)
        m.box(0,0,h-.0011,.623,.623,.001,BRONZE,'metal',.0002)
        m.box(0,0,h-.0008,.614,.614,.001,IVORY,'ceramic',bevel=.0002)
        # The near right square is light, including in the draft.
        for i in range(8):
            for j in range(8):
                if m.detail or (i+j)%2 == 0:
                    m.box((i-3.5)*.075,(j-3.5)*.075,h-.0005,.075,.075,.001,
                          IVORY if (i+j)%2 else WALNUT,'ceramic' if (i+j)%2 else 'wood',bevel=.0001)
    else:
        # Low lacquered stand with a narrow recessed waist, projecting
        # lower lip, continuous apron rails and inset brass foot caps.
        m.box(0,0,h-.064,w-.132,d-.132,.03,color)
        m.box(0,0,h-.081,w-.093,d-.093,.011,color,bevel=.004)
        x,y = w/2-.096,d/2-.096
        for s in (-1,1):
            m.box(0,s*y,h-.111,2*x-.078,.06,.057,color)
            m.box(s*x,0,h-.111,.06,2*y-.078,.057,color)
            for t in (-1,1):
                m.box(s*x,t*y,.146,.093,.093,.257,color,bevel=.006)
                m.box(s*x,t*y,.011,.094,.094,.022,BRONZE,'metal',.004)
                if m.detail:
                    m.box(s*x,t*y,.026,.095,.095,.004,GOLD,'metal',.001)
                    m.box(s*x,t*y,.224,.099,.099,.016,color,bevel=.005)
            if m.detail:
                m.box(0,s*y,h-.138,2*x-.082,.064,.009,color,bevel=.004)
                m.box(s*x,0,h-.138,.064,2*y-.082,.009,color,bevel=.004)


def _tambour(m, wood, w, d, h):
    """A marble disc on a ribbed drum, recessed behind a brass toe kick."""
    profile(m,'round_top',0,0,h-.017,w,d,.034,'#e1d7c8',surface='marble')
    m.drum(0,0,.021,.788,.788,.042,BRONZE,'metal')
    m.drum(0,0,.045,.861,.861,.012,GOLD,'metal')
    m.drum(0,0,.194,.88,.88,.291,WALNUT)
    m.drum(0,0,h-.040,.916,.916,.014,GOLD,'metal')
    for i in range(64):
        a = i*tau/64
        m.drum(.44*cos(a),.44*sin(a),.194,.04,.04,.292,wood,bevel=.003)
    if m.detail:
        for z in (.052,.336):
            m.drum(0,0,z,.924,.924,.008,wood,bevel=.003)


def _sled(m, wood, w, d, h):
    """Breadboard ends, folded black steel and an open rack for magazines."""
    _planks(m,w,d,h,wood,4)
    for sign in (-1,1):
        x = sign*.482
        for z in (.016,h-.066):
            m.box(x,0,z,.081,.555,.032,IRON,'metal')
        for side in (-1,1):
            y = side*.262
            m.box(x,y,.17,.081,.031,.306,IRON,'metal')
            if m.detail:
                for z in (.069,.303):
                    m.drum(x,side*.279,z,.014,.014,.006,BRONZE,'metal',rot=(90,0,0))
        m.box(x,0,.095,.045,.512,.028,IRON,'metal')
    for j in range(-4,5):
        m.box(0,.053*j,.119,1.014,.041,.022,wood,bevel=.004)


def _tulip(m, color, w, d, h):
    """A glazed trumpet foot transitions into a slim neck below a travertine top."""
    profile(m,'oval_top',0,0,h-.015,w,d,.03,'#e7d6b9',surface='stone')
    m.drum(0,0,.006,.328,.328,.012,GOLD,'metal')
    section = ((.011,.342),(.024,.334),(.034,.286),(.05,.205),(.074,.136),
               (.106,.091),(.155,.06),(.22,.046),(.34,.043),(.408,.054),
               (.446,.081),(.472,.144),(.493,.245))
    for (z,a),(top,b) in zip(section,section[1:]):
        m.drum(0,0,(z+top)/2,a,a,top-z,color,'ceramic',taper=b/a,bevel=0)
    m.drum(0,0,.499,.265,.265,.014,GOLD,'metal')
    if m.detail:
        for z,r in ((.018,.344),(.477,.181),(.489,.236)):
            m.drum(0,0,z,r,r,.005,BRONZE,'metal')


def _cane_table(m, wood, w, d, h):
    """Tapered legs with brass shoes and a framed cane drawer."""
    m.box(0,0,h-.014,w,d,.028,wood,bevel=.009)
    m.box(0,.003,.451,.521,.391,.178,wood,bevel=.009)
    m.box(0,-.195,.45,.449,.015,.134,'#553423')
    for sign in (-1,1):
        m.box(sign*.224,-.204,.45,.022,.018,.15,wood)
        m.box(0,-.204,.45+sign*.067,.44,.018,.022,wood)
        for side in (-1,1):
            x,y = sign*.214, side*.159
            profile(m,'taper_leg',x,y,.194,.057,.057,.342,wood)
            m.box(x,y,.013,.031,.031,.026,BRONZE,'metal')
    # The warp and the weft sit slightly proud of the dark panel.
    for i in range(-17,18):
        m.box(.012*i,-.203,.45,.005,.003,.116,'#ce9d63','fabric',.001)
    for i in range(-4,5):
        m.box(0,-.205,.45+i*.012,.424,.003,.005,'#dbb576','fabric',.001)
    if m.detail:
        for x in range(-15,16):
            for sign in (-1,1):
                m.box(.011*x,-.207,.45,.002,.002,.13,'#bc8952','fabric',.0005,
                      rot=(0,sign*31,0))
    m.drum(0,-.21,.45,.018,.018,.013,BRONZE,'metal',rot=(90,0,0))
    m.drum(0,-.217,.45,.032,.032,.009,GOLD,'metal',rot=(90,0,0))


def _round_dining(m, wood, w, d, h):
    """Four sabre feet, a turned centre column and a flush inlaid rim."""
    profile(m,'oval_top',0,0,h-.0268,w,d,.052,wood)
    m.drum(0,0,h-.067,w-.19,d-.19,.031,wood,taper=1.04,bevel=.006)
    m.drum(0,0,h-.088,w-.196,d-.196,.014,BRONZE,'metal')
    for i in range(4):
        angle = 45+90*i
        x,y = .49*cos(angle*tau/360),.49*sin(angle*tau/360)
        profile(m,'saber_foot',x/2,y/2,.14,.49,.142,.25,wood,angle)
        m.drum(.887*x,.887*y,.009,.083,.091,.018,BRONZE,'metal',rot=(0,0,angle))
    m.drum(0,0,.202,.252,.252,.119,wood,bevel=.018)
    profile(m,'baluster',0,0,.43,.278,.278,.371,wood)
    m.drum(0,0,.644,.265,.265,.089,wood,taper=1.88,bevel=.012)
    for z,r in ((.237,.259),(.595,.263)):
        m.drum(0,0,z,r,r,.009,GOLD,'metal')
    # Never put inlay above the usable plane.
    m.drum(0,0,h-.001,w-.083,d-.083,.0015,BRONZE,'metal',bevel=.0001)
    m.drum(0,0,h-.0005,w-.099,d-.099,.001,wood,bevel=.0001)
    if m.detail:
        for i in range(64):
            a = tau*i/64
            m.drum(.624*cos(a),.624*sin(a),h-.00042,.004,.004,.0008,IVORY,'ceramic',bevel=.0001)


def _cross_dining(m, stone, w, d, h):
    """Paired X frames with a bronze axle below the veined slab."""
    m.box(0,0,h-.024,w,d,.048,stone,'marble',.008)
    m.box(0,0,h-.055,w-.16,d-.12,.016,BRONZE,'metal',.004)
    for side in (-1,1):
        y = .285*side
        for sign in (-1,1):
            m.box(0,y+sign*.037,.352,.115,.074,1.455,IRON,'metal',.005,
                  rot=(0,sign*67,0))
            m.box(sign*.666,y,.026,.219,.158,.052,BRONZE,'metal',.008)
            m.box(sign*.666,y,.68,.219,.158,.044,IRON,'metal',.006)
        m.drum(0,side*.368,.352,.081,.081,.028,GOLD,'metal',rot=(90,0,0))
        if m.detail:
            m.drum(0,side*.383,.352,.046,.046,.009,IRON,'metal',rot=(90,0,0))
            m.box(0,side*.39,.352,.018,.006,.018,BRONZE,'metal',rot=(0,45,0))
    m.drum(0,0,.352,.056,.056,.736,BRONZE,'metal',rot=(90,0,0))


def _nordic_desk(m, wood, w, d, h):
    """Danish ash desk, its upper slab floats above an open cubby and two drawers."""
    m.box(0,0,h-.015,w,d,.03,wood,bevel=.009)
    m.box(0,0,.692,w-.124,d-.14,.021,WALNUT)
    for sign in (-1,1):
        x = .619*sign
        for side in (-1,1):
            y = side*.237
            m.drum(x,y,.713,.034,.034,.025,BRONZE,'metal')
            foot = x+sign*.062,y+side*.057
            m.rod((*foot,.021),(x,y,.694),.031,wood,taper=1.95)
            m.drum(*foot,.013,.033,.033,.026,BRONZE,'metal')
        m.box(x,0,.644,.061,.515,.088,wood)
        m.box(-.363+sign*.201,0,.628,.019,.516,.129,wood)
    m.box(-.363,0,.562,.421,.516,.022,wood)
    m.box(-.363,.249,.625,.393,.016,.11,WALNUT)
    m.box(.373,0,.558,.401,.516,.267,wood,bevel=.009)
    for z in (.492,.62):
        m.box(.373,-.262,z,.37,.021,.119,'#ded4ba','paint',.004)
        m.box(.373,-.279,z+.031,.144,.019,.014,WALNUT)
        if m.detail:
            for side in (-1,1):
                m.drum(.373+side*.056,-.288,z+.031,.007,.007,.004,GOLD,'metal',rot=(90,0,0))


def _campaign(m, wood, w, d, h):
    """Folding X-legs, brass bindings and a leather writing pad."""
    m.box(0,0,h-.0188,w,d,.036,wood,bevel=.007)
    _writing_pad(m,w-.122,d-.103,h)
    m.box(0,.009,.659,w-.084,d-.117,.134,wood,bevel=.006)
    for sign in (-1,1):
        x = sign*.535
        _drawers(m,sign*.301,-.303,.657,.58,.12,wood)
        m.drum(x,0,.304,.072,.072,.148,GOLD,'metal',rot=(0,90,0))
        for side in (-1,1):
            m.box(x+side*.025,0,.304,.05,.051,.695,wood,bevel=.005,rot=(side*34,0,0))
            m.box(x+side*.025,side*.194,.015,.051,.065,.03,BRONZE,'metal',.004)
            m.box(sign*.601,.009+side*.31,.658,.049,.029,.123,BRONZE,'metal')
            if m.detail:
                for z in (.62,.696):
                    m.drum(sign*.602,.009+side*.326,z,.009,.009,.004,GOLD,'metal',rot=(90,0,0))
        if m.detail:
            m.drum(sign*.61,0,.304,.043,.043,.012,BRONZE,'metal',rot=(0,90,0))
    m.drum(0,0,.304,.024,.024,1.09,BRONZE,'metal',rot=(0,90,0))


def _brass_console(m, stone, w, d, h):
    """Slim marble inset shelves in a tubular frame with rounded arcades."""
    for z in (.147,h):
        m.box(0,0,z-.014,w,d,.028,stone,'marble',.006)
        m.box(0,0,z-.033,w-.032,d-.032,.013,GOLD,'metal')
    for face in (-1,1):
        y = face*.145
        for x in (-.64,0,.64):
            m.drum(x,y,.4,.032,.032,.8,BRONZE,'metal')
            m.drum(x,y,.012,.047,.047,.024,GOLD,'metal')
            if m.detail:
                for z in (.17,.51,.782):
                    m.drum(x,y,z,.043,.043,.014,GOLD,'metal',bevel=.004)
        steps = 32 if m.detail else 12
        for x in (-.32,.32):
            point = (x+.32,y,.496)
            for i in range(1,steps+1):
                a = tau*i/(2*steps)
                next_point = (x+.32*cos(a),y,.496+.312*sin(a))
                m.rod(point,next_point,.022,GOLD,'metal')
                point = next_point


_JOINERY = {
    'tambourcoffee': _tambour, 'sledcoffee': _sled, 'tulipside': _tulip,
    'caneside': _cane_table, 'rounddining': _round_dining, 'crossdining': _cross_dining,
    'scandidesk': _nordic_desk, 'campaign': _campaign, 'brassconsole': _brass_console,
}


def _furniture(m, kind, color):
    _, _, w, d, h, _ = MODELS[kind]
    if kind in _JOINERY:
        _JOINERY[kind](m, color, w, d, h)
    elif kind in ('trestle','refectory'):
        _hall_table(m,kind,color,w,d,h)
    elif kind=='baroque':
        _console(m,color,w,d,h)
    elif kind in ('endtable','gateleg','gueridon','librarytable'):
        _round(m,kind,color,w,d,h)
    elif kind in ('bureau','partners','parquetdesk'):
        _desk(m,kind,color,w,d,h)
    else:
        _small_table(m,kind,color,w,d,h)


_TABLES = {
    'tambourcoffee': ('Tambour coffee table', 1.04, 1.04, .38, '#97613d'),
    'sledcoffee': ('Sled coffee table', 1.24, .67, .393, '#b47e4c'),
    'tulipside': ('Ceramic tulip table', .49, .49, .535, '#477575'),
    'caneside': ('Cane end table', .56, .45, .554, '#b98853'),
    'rounddining': ('Round pedestal table', 1.34, 1.34, .76, '#8d5834'),
    'crossdining': ('Marble dining table', 2.24, .97, .76, '#d4d0c8'),
    'scandidesk': ('Nordic writing desk', 1.48, .69, .754, '#c39767'),
    'campaign': ('Campaign desk', 1.32, .72, .76, '#6c3828'),
    'brassconsole': ('Arcade console', 1.43, .386, .84, '#37534b'),
    'trestle': ('Cross trestle', 2.16, .96, .79, '#9e623c'),
    'refectory': ('Refectory table', 2.76, 1.06, .79, '#7e492c'),
    'baroque': ('Gilt console', 1.65, .51, .86, '#743b23'),
    'librarytable': ('Reading table', 2.32, 1.12, .785, '#653622'),
    'bureau': ('Writing bureau', 1.48, .79, .79, '#8a5031'),
    'endtable': ('Carved end table', .59, .59, .57, '#975b38'),
    'gueridon': ('Marble guéridon', .65, .65, .71, '#8c5338'),
    'gateleg': ('Gateleg table', 1.6, .97, .76, '#6c3c20'),
    'partners': ('Partners desk', 1.97, .99, .79, '#75452e'),
    'chess': ('Chess table', .75, .75, .74, '#a46b49'),
    'lowtable': ('Lacquer table', 1.34, .72, .356, '#682b27'),
    'parquetdesk': ('Parquet desk', 1.46, .817, .772, '#905030'),
}
for _kind, (_name, _w, _d, _h, _color) in _TABLES.items():
    MODELS[_kind] = (_name, 'Tables', _w, _d, _h, _color)
    SURFACES[_kind] = _h


def _clock(m, color):
    # A recessed waist between the stepped plinth and the pediment.
    m.box(0, 0, .057, .636, .361, .114, color, bevel=.017)
    m.box(0, 0, .259, .539, .319, .322, color, bevel=.013)
    m.box(0, -.158, .261, .445, .034, .231, color, bevel=.01)
    m.box(0, 0, .425, .592, .35, .045, color, bevel=.01)
    m.box(0, .12, .967, .434, .061, 1.082, WALNUT)
    m.box(0, 0, 1.727, .54, .321, .538, color, bevel=.017)
    m.box(0, 0, 1.479, .607, .347, .072, color, bevel=.014)
    m.box(0, 0, 2.002, .611, .341, .073, color, bevel=.013)
    for z, w, d in ((.102,.603,.367),(.402,.557,.339),(1.446,.535,.32),(1.978,.569,.338)):
        m.box(0, 0, z, w, d, .012, BRONZE, 'metal')
    for sign in (-1,1):
        m.box(sign*.192, 0, .969, .076, .257, 1.076, color)
        m.box(sign*.134, 0, 2.072, .316, .333, .058, color, rot=(0,sign*18,0))
        m.box(sign*.145, 0, 2.103, .325, .363, .022, color, rot=(0,sign*18,0))
        _turned(m,sign*.235,-.154,1.511,1.975,.045,color)
        m.drum(sign*.202,-.131,.958,.022,.022,1.054,GOLD,'metal')
        m.drum(sign*.09,0,1.092,.043,.043,.273,BRONZE,'metal',bevel=.007)
        m.drum(sign*.09,0,1.327,.006,.006,.252,BRONZE,'metal')
        if m.detail:
            for z in (1.,1.182):
                m.drum(sign*.09,0,z,.045,.045,.008,GOLD,'metal')
            for z in (.489,1.416):
                m.drum(sign*.202,-.131,z,.032,.032,.043,BRONZE,'metal')
            for z in (1.549,1.937):
                m.oval(sign*.18,-.161,z,.053,.014,.053,BRONZE,'metal')
                m.oval(sign*.18,-.17,z,.027,.017,.027,GOLD,'metal')
            m.box(sign*.206,-.175,.261,.006,.004,.199,BRONZE,'metal')
            m.box(0,-.175,.261+sign*.097,.414,.004,.006,BRONZE,'metal')
    # Matching chased medallions at the plinth, dial corners and bob.
    _ring(m,'laurel',0,-.176,.261,.383,.018,.123,BRONZE)
    _ring(m,'patera',0,-.182,.261,.074,.019,.074,GOLD)
    _ring(m,'patera',0,-.084,.669,.109,.019,.109,GOLD)
    for x in (-.181,.181):
        for z in (1.549,1.937):
            _ring(m,'patera',x,-.176,z,.055,.014,.055,GOLD)
    m.drum(0,0,2.163,.052,.052,.072,BRONZE,'metal')
    m.oval(0,0,2.205,.067,.067,.07,GOLD,'metal')
    m.drum(0,-.057,1.043,.017,.017,.909,GOLD,'metal')
    m.drum(0,-.057,.669,.196,.196,.034,GOLD,'metal',rot=(90,0,0))
    m.oval(0,-.072,.669,.15,.031,.15,BRONZE,'metal')
    if m.detail:
        m.box(0,-.121,.935,.318,.003,.982,'#fbf8ef','glass')
        m.drum(.146,-.127,.955,.022,.022,.018,GOLD,'metal',rot=(90,0,0))
        m.oval(.146,-.144,.955,.024,.023,.024,GOLD,'metal')
    # The recessed enamel dial has a printed chapter ring, raised surround,
    # tapered hands, counterweights and a winding hole either side of the arbor.
    m.drum(0,-.166,1.744,.433,.433,.02,BRONZE,'metal',rot=(90,0,0))
    m.drum(0,-.181,1.744,.401,.401,.02,IVORY,'ceramic',rot=(90,0,0))
    _ring(m,'bezel',0,-.185,1.744,.425,.425,.027,GOLD,(90,0,0))
    _ring(m,'fillet',0,-.191,1.744,.235,.235,.003,BRONZE,(90,0,0))
    m.items.append(('chapter',(0,-.191,1.744),(.376,.002,.376),
                    '#282427','paint',(0,0,0),0.,1.))
    for sign in (-1,1):
        m.drum(.065*sign,-.192,1.706,.021,.021,.004,BRONZE,'metal',rot=(90,0,0))
        if m.detail:
            m.drum(.065*sign,-.194,1.706,.013,.013,.002,IRON,'metal',rot=(90,0,0))
    for x, z, width in ((-.105,.073,.016),(.151,.087,.011)):
        m.rod((-.22*x,-.197,1.744-.22*z),(x,-.197,1.744+z),width,IRON,'metal',.13)
        m.oval(.63*x,-.197,1.744+.63*z,width*1.56,.008,width*1.56,IRON,'metal')
    m.oval(0,-.204,1.744,.029,.014,.029,GOLD,'metal')


def _ring(m, shape, x, y, z, w, d, h, tint, angles=(0,0,0)):
    m.items.append((shape,(x,y,z),(w,d,h),tint,'metal',angles,0.,1.))


def _hourglass(m, color):
    for side in (-1,1):
        z = .166+side*.152
        profile(m,'round_top',0,0,z,.186,.186,.028,color)
        _ring(m,'fillet',0,0,z,.189,.189,.005,GOLD)
        _ring(m,'bezel',0,0,z-side*.015,.098,.098,.008,BRONZE)
    for i in range(4):
        a = tau*(i+.5)/4
        x, y = .079*sin(a), .079*cos(a)
        m.drum(x, y, .166, .01, .01, .288, GOLD, 'metal')
        for z in (.042,.29):
            m.oval(x,y,z,.02,.02,.026,BRONZE,'metal')
            if m.detail:
                m.drum(x,y,z,.022,.022,.004,GOLD,'metal')
        if m.detail:
            for z in (.06,.272):
                m.drum(x,y,z,.015,.015,.009,GOLD,'metal')
    # Mirror the two blown bulbs at the throat. Sand follows the inside of
    # the glass, dishing into a funnel above and heaping into a cone below.
    for side in (-1,1):
        m.items.append(('sand_bulb',(0,0,.166+side*.069),(.13,.13,.138),
                        '#e4ece2','glass',(180 if side>0 else 0,0,0),0.,1.))
    profile(m,'upper_sand',0,0,.2095,.115,.115,.087,'#d2ae6a',surface='concrete')
    profile(m,'lower_sand',0,0,.068,.124,.124,.079,'#d2ae6a',surface='concrete')
    m.drum(0,0,.136,.002,.002,.061,'#ddc885','concrete')


def _urn(m, color):
    m.box(0,0,.031,.28,.28,.062,color,'stone',.009)
    m.drum(0,0,.071,.267,.267,.021,color,'stone',bevel=.008)
    m.drum(0,0,.096,.241,.241,.034,color,'stone',.47,.006)
    m.drum(0,0,.127,.111,.111,.044,color,'stone',1.38)
    m.drum(0,0,.119,.141,.141,.012,GOLD,'metal')
    profile(m,'urn_bowl',0,0,.3305,.397,.397,.401,color,surface='stone')
    for z, d, h in ((.142,.166,.012),(.296,.369,.013),(.401,.265,.009),(.507,.381,.008)):
        _ring(m,'bezel',0,0,z,d,d,h,GOLD)
    for side in (-1,1):
        _ring(m,'urn_handle',side*.189,0,.399,.113,.163,.023,GOLD,(90,-side*24,0))
        m.rod((side*.141,0,.324),(side*.218,0,.332),.041,BRONZE,'metal',.64)
        m.rod((side*.128,0,.464),(side*.159,0,.468),.03,GOLD,'metal')
        if m.detail:
            m.oval(side*.184,0,.325,.042,.064,.061,GOLD,'metal')
            m.oval(side*.209,0,.328,.025,.027,.027,BRONZE,'metal')
    if m.detail:
        for z,d in ((.169,.248),(.283,.366),(.31,.369),(.416,.262)):
            _ring(m,'fillet',0,0,z,d,d,.004,BRONZE)


def _armillary(m, color):
    m.drum(0,0,.023,.246,.246,.046,WALNUT,taper=.824,bevel=.011)
    m.drum(0,0,.039,.211,.211,.008,color,'metal')
    profile(m,'baluster',0,0,.104,.129,.129,.124,BRONZE,surface='metal')
    m.drum(0,0,.151,.078,.078,.014,color,'metal')
    m.oval(0,0,.376,.099,.099,.099,color,'metal')
    m.rod((.093,0,.183),(-.093,0,.569),.014,BRONZE,'metal')
    # Turn each graduated hoop about its own line of nodes through the sun.
    # Bearing pins connect adjacent nested rings at their intersections.
    for d, width, pitch, yaw in ((.44,.014,90,0),(.415,.012,0,0),
                                 (.388,.024,26,0),(.34,.009,67,104)):
        _ring(m,'gimbal',0,0,.376,d,d,width,color,(pitch,0,yaw))
    for side in (-1,1):
        m.rod((side*.18,0,.376),(side*.217,0,.376),.013,BRONZE,'metal')
        m.oval(.093*side,0,.376-.193*side,.033,.033,.033,BRONZE,'metal')
        # The inclined inner ring meets the ecliptic on this diagonal.
        m.rod((-.062*side,.134*side,.376+.066*side),
              (-.071*side,.154*side,.376+.075*side),.012,BRONZE,'metal')
    if m.detail:
        for i in range(48):
            a = tau*i/48
            r = .209
            m.box(r*sin(a),-.0072,.376+r*cos(a),.002,.001,.015 if i%4==0 else .008,
                  IRON,'metal',rot=(0,i*7.5,0))
        for side in (-1,1):
            m.oval(-.066*side,.143*side,.376+.07*side,.024,.024,.024,BRONZE,'metal')


MODELS.update({
    'clockcase': ('Longcase clock', 'Heritage', .64, .423, 2.24, '#573120'),
    'urn': ('Palace urn', 'Heritage', .51, .4, .531, '#ccbaa1'),
    'hourglass': ('Hourglass', 'Heritage', .19, .19, .332, '#703d29'),
    'armillary': ('Armillary sphere', 'Heritage', .44, .426, .596, '#bc945b'),
})


_ORNAMENTS = {
    'pillar': _pillar, 'armor': _armor, 'clockcase': _clock,
    'urn': _urn, 'hourglass': _hourglass, 'armillary': _armillary,
}


def build(m, kind, color):
    if kind in _ORNAMENTS:
        _ORNAMENTS[kind](m, color)
    else:
        _furniture(m, kind, color)
