"""Interchangeable two-bay bookshelves and deterministic row arrangements.

The vertical grid is shared with room_models.shelf_levels and the attachment
editor. Geometry lives in a common 1.32 × .38 × 2.24 m frame, then the room
renderer scales the whole module to its instance dimensions.
"""
from math import cos, radians, sin, tau
from random import Random

from room_shelf_mesh import SERIES


MODELS = {
    'gothic': ('Gothic library', 'Storage', 1.32, .38, 2.24, '#49291f'),
    'barrister': ('Glazed barrister', 'Storage', 1.32, .38, 2.24, '#72402a'),
    'openrack': ('Iron & oak rack', 'Storage', 1.32, .38, 2.24, '#ac7141'),
    'fluted': ('Fluted bookcase', 'Storage', 1.32, .38, 2.24, '#eadbbd'),
    'shoji': ('Lattice bookcase', 'Storage', 1.32, .38, 2.24, '#a45d34'),
}

ARRANGEMENTS = {
    'books': 'Collected books',
    'empty': 'Empty',
    'tomes': 'Gilt antique volumes',
    'archive': 'Archive boxes & files',
    'instruments': 'Brass instruments',
    'alchemy': 'Apothecary bottles',
    'ceramics': 'Studio pottery',
    'plants': 'Potted herbs',
    'scrolls': 'Rolled manuscripts',
    'folios': 'Atlases & folios',
    'curios': 'Globe & specimens',
    'records': 'Vinyl & sleeves',
}

_GOLD = '#c49b54'
_INK = '#29282b'
_PAPER = '#e5cf9e'
_OAK = '#804829'
_CLOTH = ('#334d49', '#853f32', '#435168', '#897243', '#bc9f77', '#65534d')
_POTS = ('#244f5a', '#bb6b48', '#ebe3c8', '#64847d', '#3d5477', '#b99963')
_BAYS = (-.311, .311)


def build(m, kind, color, shelves, stocked, empty, rows, seed):
    from room_models import shelf_levels, _library

    levels = shelf_levels(shelves)
    scale = min(1., 6/len(levels))
    styles = [rows[i] if i < len(rows) else 'books' for i in range(len(levels))]
    if any(style not in ARRANGEMENTS for style in styles):
        raise ValueError('Unknown shelf arrangement.')
    legacy = kind == 'shelf' and not seed
    if kind == 'shelf':
        # Preserve the seeded arrangements in older rooms.
        hidden = set(empty) | {i for i, style in enumerate(styles) if style != 'books'}
        _library(m, color, shelves, stocked and legacy, hidden)
    else:
        _frame(m, kind, color, levels, scale)
    if not stocked:
        return
    for i, z in enumerate(levels):
        style = styles[i]
        if i in empty or style == 'empty' or (legacy and style == 'books'):
            continue
        for side, x in enumerate(_BAYS):
            # A button changing one row must not rearrange neighboring ones.
            rng = Random(f'{kind}/{seed}/{i}/{side}/{style}')
            _contents(m, style, x, z, scale, side, rng)


def _frame(m, kind, wood, levels, scale):
    """Keep the frame clear of both .57 m wide, .3154 m deep usable bays."""
    posts = (-.621,0,.621)
    rack = kind == 'openrack'
    classical = kind in ('shelf','gothic','fluted')
    if rack:
        for x in posts:
            for y in (-.157,.157):
                m.box(x,y,1.12,.032,.032,2.24,_INK,'metal')
                for z in (.012,2.228):
                    m.box(x,y,z,.044,.044,.024,_GOLD,'metal')
        for sign in (-1,1):
            m.rod((-.62*sign,.173,.097),(.62*sign,.173,2.191),.015,_INK,'metal')
        m.box(0,0,2.21,1.32,.37,.06,wood,bevel=.008)
        if m.detail:
            # Central rivet through the rear diagonal braces.
            m.drum(0,.172,1.144,.052,.052,.034,_GOLD,'metal',rot=(90,0,0))
    else:
        back = '#dfcea4' if kind == 'shoji' else '#536969' if kind == 'fluted' else wood
        m.box(0,.179,1.12,1.273,.022,2.157,back,'fabric' if kind == 'shoji' else 'wood')
        m.box(0,0,.043,1.268,.341,.086,wood)
        # A projecting plinth and a recessed line where the cornice returns.
        m.box(0,0,.019,1.309,.379,.038,wood,bevel=.006)
        m.box(0,0,.07,1.297,.372,.021,wood)
        m.box(0,0,2.195,1.295,.367,.03,wood)
        m.box(0,0,2.222,1.32,.38,.036,wood,bevel=.006)
        if m.detail:
            m.box(0,0,.041,1.293,.359,.011,wood)
            m.box(0,0,2.206,1.313,.375,.012,wood,bevel=.003)
        for x in posts:
            m.box(x,0,1.13,.037,.344,2.12,wood)
        for sign in (-1,1):
            # Raised end panels are framed on four sides, visible from the aisle.
            for y in (-.144,.144):
                m.box(sign*.644,y,1.13,.016,.052,2.10,wood)
            for z in (.118,2.139):
                m.box(sign*.644,0,z,.016,.239,.081,wood)
            if m.detail and classical:
                m.box(sign*.641,0,1.13,.011,.212,1.926,wood)
        if kind == 'gothic':
            _lancets(m,wood)
        elif kind == 'shoji':
            for i in range(-6,7):
                m.box(i*.089,.165,1.135,.013,.014,2.07,wood)
                if i in (-6,-1,1,6) and m.detail:
                    m.box(i*.089+.018,.165,1.135,.006,.014,2.07,wood)
            for x in posts:
                m.box(x,-.176,1.13,.046,.025,2.10,wood)
        elif kind == 'fluted':
            for x in posts:
                m.box(x,-.169,1.132,.067,.019,2.089,wood)
                for dx in range(-2,3):
                    m.drum(x+dx*.012,-.18,1.125,.011,.018,2.075,wood)
                _capital(m,x,wood)
        elif kind == 'shelf':
            for x in posts:
                m.box(x,-.173,1.132,.057,.024,2.091,wood)
                m.box(x,-.182,1.13,.037,.014,2.03,wood)
                if m.detail:
                    for dx in (-.024,.024):
                        m.box(x+dx,-.185,1.13,.004,.007,2.03,wood)
                _capital(m,x,wood)
        else:
            for x in posts:
                m.box(x,-.172,1.13,.027,.029,2.10,wood)

    for row,z in enumerate(levels):
        thick = .036*(scale if row else 1.)
        mid = z-thick/2
        # Preserve original shelf-top elevations, including the bottom board.
        m.box(0,-.002,mid,1.209,.359,thick,wood)
        top = levels[row+1]-.036*scale if row+1<len(levels) else 2.18
        if kind == 'barrister':
            _glazed_doors(m,z,top,scale,wood)
        elif kind == 'shoji':
            for j in (.33,.67):
                m.box(0,.165,z+j*(top-z),1.202,.014,.013*scale,wood)
            m.box(0,-.179,mid,1.311,.018,thick,'#442f28')
            for x in posts:
                m.box(x,-.186,mid,.026,.007,.44*thick,_INK,'metal')
        elif rack:
            for y in (-.176,.158):
                m.box(0,y,mid-.12*thick,1.31,.019,thick*.56,_INK,'metal')
            for x in posts:
                m.box(x,-.172,mid,.043,.028,thick*1.14,_INK,'metal')
                if m.detail:
                    m.drum(x,-.187,mid,.011*scale,.011*scale,.006,_GOLD,'metal',rot=(90,0,0))
        else:
            for x in _BAYS:
                m.box(x,-.18,mid,.575,.015,thick*.72,wood)
                if m.detail:
                    m.box(x,-.187,mid,.568,.005,.003*scale,_GOLD,'metal',.0005)


def _capital(m, x, wood):
    for z,sign in ((.084,1),(2.18,-1)):
        m.box(x,-.175,z+.024*sign,.076,.029,.048,wood)
        m.box(x,-.174,z+.051*sign,.072,.031,.01,wood)
        if m.detail:
            m.box(x,-.175,z+.059*sign,.067,.029,.006,_GOLD,'metal')
            m.drum(x,-.188,z+.023*sign,.015,.015,.004,_GOLD,'metal',rot=(90,0,0))


def _glazed_doors(m, z, top, scale, wood):
    rail = .031*scale
    mid = (z+top)/2
    for x in _BAYS:
        for edge in (z+rail/2,top-rail/2):
            m.box(x,-.17,edge,.587,.019,rail,wood)
        for dx in (-.282,.282):
            m.box(x+dx,-.17,mid,.023,.019,top-z-2*rail,wood)
        # Recess the pane behind the bevelled inner edge of its surround.
        if m.detail:
            m.box(x,-.162,mid,.553,.002,top-z-rail,'#d9e6eb','glass',0.)
            for edge in (z+rail,top-rail):
                m.box(x,-.172,edge,.55,.012,.013*scale,wood)
            for dx in (-.27,.27):
                m.box(x+dx,-.172,mid,.012,.012,top-z-2*rail,wood)
            for dx in (-.208,.208):
                m.box(x+dx,-.181,top-.5*rail,.041,.005,.012*scale,_GOLD,'metal')
                m.box(x+dx,-.184,top-.5*rail,.031,.005,.005*scale,_GOLD,'metal')
        # A drop handle pivots from two round brass escutcheons.
        for dx in (-.043,.043):
            if m.detail:
                m.drum(x+dx,-.181,z+.63*rail,.017,.017*scale,.01,_GOLD,'metal',rot=(90,0,0))
            else:
                m.box(x+dx,-.181,z+.44*rail,.011,.012,.017*scale,_GOLD,'metal')
        if m.detail:
            m.items.append(('bail',(x,-.186,z+.425*rail),(.092,.007,.016*scale),
                            _GOLD,'metal',(0,0,0),0.,1.))
        else:
            m.box(x,-.185,z+.25*rail,.093,.009,.007*scale,_GOLD,'metal')


def _lancets(m, wood):
    for x in (-.621,0,.621):
        m.drum(x,-.165,1.033,.05,.05,1.856,wood)
        for z in (.116,1.929):
            m.box(x,-.174,z,.076,.031,.064,wood)
            m.drum(x,-.174,z+.027,.061,.031,.019,_GOLD,'metal')
            if m.detail:
                m.drum(x,-.174,z-.027,.061,.031,.009,_GOLD,'metal')
        if m.detail:
            for side in (-1,1):
                m.drum(x+side*.022,-.175,1.024,.018,.018,1.762,wood)
    for x in _BAYS:
        m.items.append(('shelf_lancet',(x,-.174,2.06),(.658,.031,.26),
                        wood,'wood',(0,0,0),0.,1.))
        m.box(x,-.176,2.152,.041,.028,.041,_GOLD,'metal',rot=(0,45,0))
        if m.detail:
            m.box(x,-.186,2.152,.024,.007,.024,wood,rot=(0,45,0))
            m.drum(x,-.188,2.152,.014,.014,.004,_GOLD,'metal',rot=(90,0,0))
    if m.detail:
        for j in range(-14,15):
            m.box(j*.043,-.181,2.195,.021,.017,.024,wood)


class _Bay:
    """Row-local millwork. A fractionally shorter tier scales the Z axis only."""
    def __init__(self, model, x, z, scale):
        self.m = model
        self.x, self.z, self.s = x, z, scale
        self.detail = model.detail

    def box(self, x,y,z,w,d,h,color, surface='wood', yaw=0):
        self.m.box(self.x+x,y,self.z+z*self.s,w,d,h*self.s,color,surface,.002,(0,0,yaw))

    def oval(self, x,y,z,w,d,h,color, surface='ceramic'):
        self.m.oval(self.x+x,y,self.z+z*self.s,w,d,h*self.s,color,surface)

    def drum(self, x,y,z,w,h,color, surface='ceramic', taper=1):
        self.m.drum(self.x+x,y,self.z+z*self.s,w,w,h*self.s,color,surface,taper)

    def disc(self, x,y,z,diameter,length,color, surface='metal'):
        self.m.drum(self.x+x,y,self.z+z*self.s,diameter,diameter*self.s,length,
                    color,surface,rot=(90,0,0))

    def rod(self, a,b,size,color, surface='metal'):
        def point(p):
            return self.x+p[0],p[1],self.z+p[2]*self.s
        self.m.rod(point(a),point(b),size*self.s,color,surface)

    def vessel(self, shape, x, y, z, diameter, height, glaze):
        self.m.items.append((shape,(self.x+x,y,self.z+(z+height/2)*self.s),
                             (diameter,diameter,height*self.s),glaze,'ceramic',(0,0,0),0.,1.))

    def book(self, x, y, w, d, h, color, design, lean=0, stack=None):
        """All layers take the same transform. Place the lowest edge on its support."""
        if stack is None:
            a = radians(lean)
            z = .5*(h*self.s*cos(a)+w*abs(sin(a)))
            size,rot = (w,d,h*self.s),(0,lean,0)
        else:
            base,yaw = stack
            z = (base+w/2)*self.s
            size,rot = (h,d,w*self.s),(0,0,yaw)
        pos = (self.x+x,y,self.z+z)
        gilt = design == 'spine_gilt' or design in SERIES
        binding = 'leather' if gilt or design=='spine_star' else 'fabric'
        foil = _GOLD if gilt else '#f1dba6' if color not in ('#bc9f77','#ebe1ce') else '#53352c'
        prefix = '' if stack is None else 'folio_'
        parts = self.m.items
        parts.append((prefix+'hardcover',pos,size,color,binding,rot,0.,1.))
        parts.append((prefix+'shelf_pages',pos,size,_PAPER if gilt else '#e7d9bd','paper',rot,0.,1.))
        if gilt:
            label = '#35231e' if color != '#412929' else '#713628'
            parts.append((prefix+'spine_label',pos,size,label,'leather',rot,0.,1.))
        if design:
            parts.append((prefix+design,pos,size,foil,'metal' if gilt else 'fabric',rot,0.,1.))


def _contents(m, style, x, z, scale, side, rng):
    b = _Bay(m,x+rng.uniform(-.007,.007),z,scale)
    _DRESS[style](b, side, rng)


def _books(b, side, rng):
    # Runs of matching editions, broken up by thinner, differently bound titles.
    direction = rng.choice((-1,1))
    lean = rng.choice((0,0,11,17)) if b.s>.65 else 0
    edge = -.275
    previous_height = .3
    end = .275
    while edge < end-.047:
        w = rng.choice((.025,.032,.038,.045,.054))
        h = rng.choice((.19,.219,.241,.252,.269,.294))
        depth = .196 if h<.22 else .223 if h<.26 else .243
        color = rng.choice(_CLOTH)
        design = rng.choice(('spine_gilt','spine_lozenge','spine_star',None))
        n = rng.choice((1,1,1,2,3,4))
        for _ in range(n):
            if edge+w>end:
                break
            a = -direction*lean if edge+.12>end and h<=previous_height else 0
            span = w*cos(radians(a))+h*b.s*abs(sin(radians(a)))
            if edge+span>end:
                span,a = w,0
            b.book(direction*(edge+span/2),rng.uniform(-.015,.005),w,depth,h,color,design,a)
            previous_height = h
            edge += span+.001
            if a:
                return
        if edge+w>end:
            break


def _tomes(b, side, rng):
    leather = ('#66382b','#412929','#29423b','#57342b','#7b482a','#6d2f28')
    x = -.274
    while x<.21:
        h = rng.choice((.207,.231,.268,.299))
        cover = rng.choice(leather)
        w = rng.choice((.047,.053,.064))
        for j in range(rng.choice((1,2,3))):
            if x+w>.278:
                return
            b.book(x+w/2,rng.uniform(-.02,.008),w,.226,h,cover,SERIES[j])
            x += w+.0015


def _archive(b, side, rng):
    if side:
        for i in range(7):
            x = (i-3)*.071
            color = rng.choice(('#356061','#956643','#d9b48b','#6a5146'))
            h = rng.choice((.227,.252,.272))
            b.box(x,0,h/2,.068,.228,h,color,'fabric')
            b.box(x,-.115,h*.711,.049,.004,.094,_OAK,'leather')
            b.box(x,-.117,h*.711,.042,.003,.086,_PAPER,'fabric')
            b.disc(x,-.116,.044,.026,.004,_GOLD)
            if b.detail:
                b.disc(x,-.119,.044,.019,.005,_INK)
                for j in range(4):
                    b.box(x,-.119,h*.711+(j-1)*.011,.021+.007*(j%2),.002,.002,_INK,'fabric')
                b.box(x,0,h,.057,.207,.001,_PAPER,'fabric')
        return
    for i in range(2):
        x = (i-.5)*.258
        for j in range(2):
            low = j*.132
            color = rng.choice(('#b48b5e','#435958','#38505f','#946455'))
            b.box(x,0,low+.059,.245,.252,.118,color,'fabric')
            b.box(x,0,low+.121,.253,.261,.022,color,'fabric')
            b.box(x,-.128,low+.057,.098,.008,.042,_GOLD,'metal')
            b.box(x,-.133,low+.057,.086,.003,.029,_PAPER,'fabric')
            if b.detail:
                b.box(x,-.135,low+.058,.049,.002,.004,_INK,'fabric')
                for dx in (-.108,.108):
                    b.box(x+dx,-.129,low+.011,.028,.006,.018,_GOLD,'metal')


def _instruments(b, side, rng):
    # Each bay contains a standing dial, paired with a telescope or hourglass.
    x = -.129
    b.drum(x,0,.011,.186,.022,_OAK,'wood')
    b.drum(x,0,.061,.034,.085,_GOLD,'metal')
    b.disc(x,0,.178,.21,.077,_GOLD)
    b.disc(x,-.039,.178,.178,.008,_PAPER,'ceramic')
    angle = rng.uniform(.15,5.8)
    b.rod((x,-.048,.178),(x+.069*cos(angle),-.048,.178+.069*sin(angle)),.007,_INK)
    b.disc(x,-.052,.178,.019,.009,_GOLD)
    for i in range(12):
        a = tau*i/12
        b.box(x+.077*cos(a),-.044,.178+.077*sin(a),.006,.003,.006,_INK,'metal')
    if b.detail:
        for i in range(24):
            a = tau*(i+.5)/24
            b.rod((x+.079*cos(a),-.044,.178+.079*sin(a)),
                  (x+.084*cos(a),-.044,.178+.084*sin(a)),.0015,_INK)
        b.drum(x,0,.025,.16,.009,_GOLD,'metal')
    x = .139
    if side:
        for z in (.014,.253):
            b.drum(x,0,z,.169,.028,_OAK,'wood')
        for dx in (-.066,.066):
            b.drum(x+dx,0,.129,.015,.225,_GOLD,'metal')
        for z in (.079,.184):
            b.oval(x,0,z,.097,.097,.116,_PAPER if z<.1 else '#b8b698')
        b.drum(x,0,.132,.036,.022,_GOLD,'metal')
    else:
        for u,v in ((-.079,-.077),(.097,-.067),(0,.1)):
            b.rod((x+u,v,.011),(x,0,.166),.018,_OAK,'wood')
            b.drum(x+u,v,.006,.026,.012,_GOLD,'metal')
        b.rod((x-.097,0,.201),(x+.097,0,.14),.048,_GOLD)
        for i in (-1,1):
            b.rod((x+i*.083,0,.17-i*.026),(x+i*.115,0,.17-i*.036),.059,_INK)


def _alchemy(b, side, rng):
    if side:
        for x,h in ((-.169,.086),(0,.112),(.169,.082)):
            glaze = rng.choice(('#91594a','#608977','#42756d','#507783'))
            b.vessel('shelf_flask',x,0,0,.155,.141+h,glaze)
            b.drum(x,0,.152+h,.033,.025,_OAK,'wood',1.2)
            if b.detail:
                b.drum(x,0,.133+h,.057,.007,_GOLD,'metal')
                b.disc(x,-.076,.19*(.141+h),.029,.007,_GOLD)
        return
    for j in range(4):
        x = (j-1.5)*.134
        h = rng.choice((.13,.165,.189))
        color = rng.choice(('#346457','#92501e','#704235','#355061','#436870'))
        b.drum(x,0,h*.45,.102,h*.9,color)
        b.oval(x,0,h*.89,.102,.102,.064,color)
        b.drum(x,0,h+.028,.046,.069,color)
        b.drum(x,0,h+.069,.043,.026,_OAK,'wood',1.1)
        b.box(x,-.05,.44*h,.065,.004,.052,_PAPER,'fabric')
        if b.detail:
            b.drum(x,0,h+.054,.059,.014,_GOLD,'metal')
            for dz in (-.013,0,.013):
                b.box(x,-.053,.44*h+dz,.039,.002,.003,_INK,'fabric')
            b.disc(x,-.055,.44*h+.018,.017,.005,'#a43324','ceramic')


def _ceramics(b, side, rng):
    pot, glaze = rng.sample(_POTS,2)
    sign = 1 if side else -1
    x = sign*.128
    # A footed thrown vase next to a nested set of dipping bowls.
    w,h = rng.choice(((.224,.281),(.243,.214),(.181,.261)))
    b.vessel('shelf_vase',x,0,0,w,h,glaze)
    if b.detail:
        b.drum(x,0,.487*h,w*1.006,.007,pot)
        b.drum(x,0,.523*h,w,.0025,_GOLD,'metal')
    x = -sign*.139
    for j in range(rng.choice((2,3,4))):
        b.vessel('shelf_bowl',x,-.008,.038*j,.234,.097,pot if j%2==0 else glaze)


def _plants(b, side, rng):
    for i in (-1,1):
        x = i*.137
        dye = rng.choice(_POTS)
        b.drum(x,0,.053,.144,.106,dye,taper=1.24)
        b.drum(x,0,.102,.188,.018,dye)
        b.drum(x,0,.112,.166,.006,'#4d3723','stone')
        angle = rng.uniform(0,tau)
        for j in range(17 if b.detail else 11):
            a = angle+j*2.4
            reach,height = ((.101,.077),(.079,.118),(.043,.167))[j%3]
            leaf = ('#477749','#779147','#335945','#628354')[(j+side)%4]
            px,py = cos(a)*reach/2,sin(a)*reach/2
            b.m.items.append(('herb_leaf',(b.x+x+px,py,b.z+(.111+height/2)*b.s),
                              (reach,.048,height*b.s),leaf,'leaf',(0,0,a*360/tau),0.,1.))


def _scrolls(b, side, rng):
    if side:
        for x in (-.126,.126):
            b.drum(x,0,.069,.171,.138,_OAK,'wood',1.16)
            b.drum(x,0,.135,.202,.018,_GOLD,'metal')
            b.drum(x,0,.146,.18,.006,_INK,'wood')
            for i in range(5):
                a = tau*i/5
                u,y = x+.056*cos(a),.056*sin(a)
                length = rng.uniform(.088,.151)
                b.drum(u,y,.148+length/2,.055,length,_PAPER,'fabric')
                b.drum(u,y,.15+length,.042,.005,'#a27246','fabric')
                if b.detail:
                    b.drum(u,y,.173,.058,.021,'#903d36','fabric')
        return
    for j, n in enumerate((5,4,3)):
        for i in range(n):
            x = (i-(n-1)/2)*.093
            z = .047+j*.079
            y = rng.uniform(-.014,.014)
            paper = rng.choice(('#f3d9a5','#d9b578','#ceaf80','#dfcc9e'))
            b.disc(x,y,z,.091,.251,paper,'fabric')
            b.disc(x,y-.13 if b.detail else y-.127,z,.027,.004,'#624539','fabric')
            if b.detail:
                b.disc(x,y-.126,z,.063,.003,'#b3895d','fabric')
                b.disc(x,y-.128,z,.055,.003,paper,'fabric')
                b.disc(x,y-.053,z,.094,.02,'#792d2a','fabric')


def _folios(b, side, rng):
    count = rng.choice((3,4,5))
    for i in range(count):
        x = rng.uniform(-.034,.034)
        color = rng.choice(_CLOTH)
        width = rng.choice((.367,.409,.423))
        # A few fore-edges face the aisle. Fractional turns keep the stack loose.
        turn = (180 if rng.random()<.34 else 0)+rng.uniform(-5,5)
        b.book(x,0,.052,.24,width,color,'spine_gilt',stack=(i*.052,turn))
        if b.detail and i==count-1:
            b.box(x,0,(i+1)*.052,.8*width,.195,.0013,_GOLD,'metal',turn)
            b.box(x,0,(i+1)*.052+.0006,.782*width,.189,.001,color,'leather',turn)


def _curios(b, side, rng):
    if side:
        b.box(0,0,.024,.396,.193,.048,_OAK)
        for i in (-1,0,1):
            x = i*.127
            h = .158 if not i else .111
            stone = rng.choice(('#75908d','#d5bd8d','#41665e','#533e33'))
            b.drum(x,0,.068,.084,.04,_GOLD,'metal',.56)
            b.drum(x,0,h/2+.088,.024,h,_GOLD,'metal')
            b.oval(x,0,h+.064,.101,.096,.142,stone,'marble')
            if b.detail:
                b.box(x,-.098,.023,.066,.006,.028,_GOLD,'metal')
                b.box(x,-.102,.023,.05,.004,.015,_PAPER,'fabric')
        return
    b.drum(-.105,0,.012,.178,.024,_OAK,'wood')
    b.drum(-.105,0,.055,.039,.079,_GOLD,'metal')
    b.oval(-.105,0,.178,.209,.209,.209,'#547b7c','globe')
    b.drum(-.105,0,.286,.026,.015,_GOLD,'metal')
    b.box(.151,0,.018,.208,.184,.036,_OAK)
    for i in range(3):
        height = rng.choice((.087,.113,.159,.181))
        color = rng.choice(('#676182','#905b6b','#526e75','#949188'))
        x = .151+(i-1)*.056
        b.drum(x,0,.036+height/2,.051,height,color,'stone')
        b.drum(x,0,.058+height,.051,.044,color,'stone',.08)
    if b.detail:
        b.drum(.151,0,.148,.172,.221,'#edeee8','glass')
        b.oval(.151,0,.253,.172,.172,.063,'#edeee8','glass')
        b.drum(.151,0,.287,.029,.019,_GOLD,'metal')


def _records(b, side, rng):
    for j in range(7):
        x = -.25+j*.031
        color = rng.choice(_CLOTH)
        b.box(x,0,.141,.029,.27,.282,color,'fabric')
        b.box(x,-.135,.19,.014,.004,.083,_PAPER,'fabric')
        if b.detail:
            b.box(x,-.136,.045,.019,.004,.016,_GOLD,'metal')
    b.box(.097,.012,.124,.244,.019,.248,rng.choice(_CLOTH),'fabric')
    b.disc(.139,-.006,.109,.218,.006,_INK,'ceramic')
    b.disc(.139,-.011,.109,.074,.004,rng.choice(_POTS),'fabric')
    b.disc(.139,-.014,.109,.012,.003,_PAPER)
    if b.detail:
        for x in (-.011,-.001,.009):
            b.box(x,0,.12,.004,.009,.229,_GOLD,'metal')


_DRESS = {'books':_books,'tomes':_tomes,'archive':_archive,'instruments':_instruments,
          'alchemy':_alchemy,'ceramics':_ceramics,'plants':_plants,'scrolls':_scrolls,
          'folios':_folios,'curios':_curios,'records':_records}
