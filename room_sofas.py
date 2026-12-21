"""Built-in sofas in local metres. +Y is behind the sitter, +Z is up.

The seat rectangle excludes the arms and the loose back pads. On models
with a footrest or chaise it covers the common deck across the whole width.
"""
from functools import lru_cache
from math import cos, dist, exp, hypot, pi, sin, sqrt, tau

MODELS = {
    'sectional': ('Harbor chaise', 'Seating', 2.98, 1.70, .84, '#6b8286'),
    'marea': ('Marea curve', 'Seating', 2.48, 1.16, .84, '#e2d6c0'),
    'chesterfield': ('Chesterfield', 'Seating', 2.46, .98, .84, '#814335'),
    'midcentury': ('Walnut studio', 'Seating', 2.24, .86, .79, '#af793b'),
    'cloud': ('Cloud sofa', 'Seating', 2.68, 1.12, 1.02, '#d9caba'),
    'recliner': ('Cinema recliner', 'Seating', 2.16, 1.52, 1.07, '#424659'),
    'canape': ('Regency settee', 'Seating', 1.94, .83, .98, '#47716c'),
}

# Seat count and clearance at each end.
SEATS = {'sectional': (3,.205), 'marea': (1,.39), 'chesterfield': (3,.266),
         'midcentury': (3,.104), 'cloud': (2,.263), 'recliner': (2,.251),
         'canape': (1,.169)}
# Usable depth, fore/aft centre, height to pillow contact.
DECK = {'sectional': (.609,.181,.436), 'marea': (.51,-.147,.423),
        'chesterfield': (.646,-.143,.454), 'midcentury': (.526,-.15,.436),
        'cloud': (.609,-.22,.447), 'recliner': (.492,.054,.474),
        'canape': (.516,-.124,.462)}
TEXTILES = {'sectional':'fabric', 'marea':'boucle', 'chesterfield':'leather', 'midcentury':'velvet',
            'cloud':'boucle', 'recliner':'leather', 'canape':'velvet'}
THROWS = {
    'sectional': dict(throw='Stripes', drape='Over back', throw_color='#385469', throw_trim='#ded0ac'),
    'midcentury': dict(throw='Chevron', drape='Left arm', throw_color='#244646', throw_trim='#d6cbaa'),
    'cloud': dict(throw='Plain knit', drape='Over back', throw_color='#946454', throw_trim='#e2c6a5'),
    'recliner': dict(throw='Tartan', drape='Across seat', throw_color='#8e3e39', throw_trim='#dba978'),
}
SHAPES = ('sofa_tuft', 'sofa_arc', 'sofa_pebble', 'sofa_puff', 'sofa_crown', 'sofa_flute',
          'sofa_roll')
WALNUT, BRASS, IRON = '#623d29', '#c9a66b', '#302d2c'


def _shade(color, tint):
    return '#' + bytes(min(255,round(v*tint)) for v in bytes.fromhex(color[1:])).hex()


def _form(m, shape, position, size, color, rot=(0,0,0), family='fabric'):
    m.items.append((shape,position,size,color,family,rot,0.,1.))


def _crest(x):
    """A swept camelback with a central crest and two shallower shoulders."""
    return .134*exp(-(x/.336)**2) + .025*exp(-((abs(x)-.71)/.17)**2)


def _tuft(x,z):
    # Diagonal pleats meet in alternating rows of deep button pulls.
    a, b = x/.214, z/.112
    left, right = (a-b*.5+.5)%1-.5, (a+b*.5+.5)%1-.5
    r2 = (left+right)**2 + (left-right)**2
    seam = exp(-86*left**2) + exp(-86*right**2)
    return .029*exp(-6*r2)+.008*seam+.004*seam*cos(16*(left+right))


def _roll(size, draft):
    """Turn the diamond pattern around the scroll, easing off at both cuffs."""
    w,d,h = size
    steps, sides = (54,40) if draft else (144,112)
    points, faces = [], []
    for i in range(steps+1):
        y = d*(i/steps-.5)
        edge = min(i,steps-i)*d/steps
        cuff = .005*exp(-(edge/.011)**2) + .002*exp(-((edge-.023)/.005)**2)
        for j in range(sides):
            angle = tau*j/sides
            # The underside joins the fixed arm panel along a plain strip.
            roll = (angle+pi/2)%tau-pi
            pull = .46*_tuft(y,roll*w/2)*min(1.,edge/.051)*max(0.,1-(roll/2.)**6)
            ripple = .0015*cos(31*angle+17*y)*exp(-edge/.09)*min(1.,edge/.024)
            radius = w/2-cuff-pull+ripple
            k = len(points)
            points.append((radius*cos(angle),y,radius*sin(angle)*h/w))
            if i:
                other = i*sides+(j+1)%sides
                faces.append((k-sides,k,other,other-sides))
    for j in range(1,sides-2,2):
        cap = (0,j,j+1,j+2)
        faces.extend((cap,tuple(steps*sides+k for k in reversed(cap))))
    return points, faces


def _welt(vertices, faces, ring, radius):
    """Run a round cloth cord along the deformed seam, including the corners."""
    # The panel grid becomes very dense at its corners. Skip any samples
    # closer than the diameter to keep the inside of a turn from folding.
    path = [ring[0]]
    for p,inside in ring[1:]:
        if dist(p,path[-1][0])>2*radius:
            path.append((p,inside))
    if dist(path[0][0],path[-1][0])<2*radius:
        path.pop()
    ring = path
    def unit(v):
        length = max(hypot(*v),1.e-12)
        return tuple(x/length for x in v)
    def cross(a,b):
        x,y,z = a
        u,v,w = b
        return (y*w-z*v,z*u-x*w,x*v-y*u)
    start = len(vertices)
    sides = 7
    for i,(p,inside) in enumerate(ring):
        prev,after = ring[i-1][0],ring[(i+1)%len(ring)][0]
        tangent = unit(tuple(a-b for a,b in zip(after,prev)))
        # The guide follows the bend of the shell on the Marea.
        a = unit(cross(tangent,tuple(u-v for u,v in zip(p,inside))))
        b = cross(tangent,a)
        for j in range(sides):
            angle = tau*j/sides
            r,s = radius*cos(angle),radius*sin(angle)
            vertices.append(tuple(x+r*u+s*v for x,u,v in zip(p,a,b)))
            k = start+i*sides
            other = start+((i+1)%len(ring))*sides
            nxt = (j+1)%sides
            faces.append((k+j,k+nxt,other+nxt,other+j))


def _pleat(edge, along, phase):
    """Taper narrow gathered folds into a broad, lightly rumpled panel."""
    depth = 1-abs(edge)
    if depth>.54:
        return 0.
    thread = along+depth*(.18*sin(6*along+phase)-.16*along)
    wrinkle = 37*thread+phase+1.7*sin(13*thread+3*depth)
    return (.002*cos(.47*wrinkle)-.008*max(0.,cos(wrinkle))**3)*exp(-7*depth)


@lru_cache(maxsize=28)
def mesh(shape, size, draft=False):
    """Sew six panels together, rounding the common edges before sculpting.

    Quads share vertices at every seam. Sample the face of the buttoned
    back more densely than its short ends to resolve the diagonal folds.
    """
    w,d,h = size
    if shape=='sofa_roll':
        return _roll(size,draft)
    tuft = shape=='sofa_tuft'
    puff = shape=='sofa_puff'
    arc = shape=='sofa_arc'
    pebble = shape=='sofa_pebble'
    radius = min(.45*min(size), .051 if shape=='sofa_crown' else .124)
    step = (.017 if tuft else .041) if draft else (.007 if tuft else .012 if puff else .015)
    seam_axis = 2 if pebble or (puff and d>h) else 1
    phase = 24*w+47*d+33*h
    # Bias the samples towards the turnover at each side.
    def axis(length):
        n = max(4,round(length/step))
        return [length*.5*sin((i/n-.5)*pi) for i in range(n+1)]
    axes = [axis(length) for length in size]
    ends = [len(axis)-1 for axis in axes]
    limits = tuple(dim/2-radius for dim in size)
    vertices, faces, shared = [], [], {}
    def point(indices):
        key = tuple(indices)
        if key in shared:
            return shared[key]
        raw = [axis[i] for axis,i in zip(axes,indices)]
        core = [max(-r,min(r,v)) for r,v in zip(limits,raw)]
        delta = [v-c for v,c in zip(raw,core)]
        scale = radius/hypot(*delta)
        x,y,z = [c+v*scale for c,v in zip(core,delta)]
        u,v,t = 2*x/w,2*y/d,2*z/h
        if tuft and y<0:
            y += _tuft(x,z)*v**4
        elif shape=='sofa_crown':
            z += _crest(x) * (1 if h<.2 else .5+.5*t)
            if h>.2 and v<0:
                y += .006*v**4*cos(42*x)
        elif shape=='sofa_flute' and v<0:
            y += .016*v**4*(.5+.5*cos(5*pi*u))**6
        elif puff:
            # Broad crown, a pinched welt at the sides and fine gathers.
            upright = h>d
            along,face = (t,v) if upright else (v,t)
            fullness = .026*(1-u*u)*(1-along*along)
            gathers = .009*(abs(along)**5*sin(27*u+4*along+6*face)
                           +abs(u)**6*cos(22*along+6*u+5*face))
            swell = (fullness + gathers)*face
            if upright:
                y += swell
                z += .011*sin(6*u+2*v)*t**4 - .027*exp(-((u-.24)/.25)**2)*max(0,t)**4
                z -= .008*max(0,t)
            else:
                z += swell
            x += (.005*sin(9*along)-.01*exp(-(face/.124)**2))*u**5
        elif pebble:
            # An elliptical front edge, fuller at the shoulders than an oval.
            x,y = x*sqrt(1-.49*v*v), y*sqrt(1-.49*u*u)
        elif arc:
            # Wrap the backrest around the ends as a continuous pair of arms.
            angle = 1.96*u
            x = (1.084+y)*sin(angle)
            y = (.557+y)*cos(angle)-.142
            z -= .241*abs(u)**2.7*(.5+.5*t)
        if not draft and (puff or pebble or arc or shape=='sofa_flute' or
                          (shape=='sofa_crown' and h>.2)):
            along,face = (v,t) if seam_axis==2 else (t,v)
            folds = _pleat(u,along,phase+face)+_pleat(along,u,phase-2*face)
            rise = (folds+.0012*sin(14*u+phase)*cos(11*along-2*u))*face**3
            if seam_axis==2:
                z += rise
            elif arc:
                x += rise*sin(angle)
                y += rise*cos(angle)
            else:
                y += rise
        index = shared[key] = len(vertices)
        vertices.append((x,y,z))
        return index
    for normal in range(3):
        a,b = (normal+1)%3,(normal+2)%3
        for end in (0,ends[normal]):
            pos = [0,0,0]
            pos[normal] = end
            last = []
            for j in range(ends[b]+1):
                pos[b] = j
                row = []
                for i in range(ends[a]+1):
                    pos[a] = i
                    row.append(point(pos))
                    if i and j:
                        quad = (last[i-1],last[i],row[i],row[i-1])
                        faces.append(quad if end else quad[::-1])
                last = row
    if not draft and (shape!='sofa_crown' or h>.2):
        # Pick a ring at each turnover. Use its inner neighbour as the
        # local normal guide so the piping never floats above a deep fold.
        a,b = (seam_axis+1)%3,(seam_axis+2)%3
        na,nb = ends[a],ends[b]
        rim = ([(i,0) for i in range(na)] + [(na,i) for i in range(nb)] +
               [(na-i,nb) for i in range(na)] + [(0,nb-i) for i in range(nb)])
        inset = max(1,round(.22*ends[seam_axis]))
        for edge,step_in in ((inset,1),(ends[seam_axis]-inset,-1)):
            ring = []
            for i,j in rim:
                pos = [0,0,0]
                pos[a],pos[b],pos[seam_axis] = i,j,edge
                p = vertices[shared[tuple(pos)]]
                pos[seam_axis] += step_in
                ring.append((p, vertices[shared[tuple(pos)]]))
            _welt(vertices,faces,ring,.0037 if puff else .0031)
    return vertices,faces


def _plinth(m, w, d, x=0., y=0., height=.071):
    m.box(x,y,height/2,w-.17,d-.144,height,IRON,'metal',.017)
    m.box(x,y,height-.012,w-.136,d-.11,.012,WALNUT,bevel=.004)


def _sectional(m, w, d, h, c):
    # Three independent box frames. The right module continues into a chaise.
    arm = SEATS['sectional'][1]
    span = (w-2*arm)/3
    for i in range(3):
        x = (i-1)*span
        offset = (i-1)*arm/2
        width = span+abs(i-1)*arm
        depth = d if i==2 else 1.
        y = (d-depth)/2
        _plinth(m,width,depth,x+offset,y)
        m.box(x+offset,y,.162,width-.004,depth-.025,.197,c,'fabric',.042)
        m.box(x+offset,.753,.463,width-.005,.192,.582,c,'fabric',.059)
        m.cushion(x+max(0,offset),y-.143,.35,span-.007+max(0,offset)*2,depth-.285,.182,c)
        _form(m,'sofa_puff',(x,.638,.612),(span-.006,.261,.452),c,(-12,0,0))
    for side in (-1,1):
        x=side*(w-arm)/2
        m.box(x,.294,.406,arm,.853,.417,c,'fabric',.053)
        m.cushion(x,.291,.612,arm,.852,.1,c)
        m.piping(x,.291,.559,arm,.852,.054,_shade(c,.84))


def _marea(m, w, d, h, c):
    m.drum(0,0,.046,2.09,.974,.092,WALNUT,taper=1.03,bevel=.014)
    m.drum(0,0,.065,2.111,.997,.013,BRASS,'metal')
    _form(m,'sofa_pebble',(0,0,.205),(2.396,1.16,.269),_shade(c,.96))
    _form(m,'sofa_pebble',(0,-.064,.338),(2.304,1.034,.178),c)
    _form(m,'sofa_arc',(0,0,.531),(3.96,.308,.618),c)


def _bun(m,x,y,c=WALNUT):
    m.drum(x,y,.018,.083,.083,.036,c,taper=.92)
    m.oval(x,y,.068,.106,.106,.088,c,'wood')
    m.drum(x,y,.091,.102,.102,.012,BRASS,'metal')
    m.drum(x,y,.109,.079,.079,.028,c,taper=1.26)


def _chesterfield(m,w,d,h,c):
    dark = _shade(c,.71)
    for side in (-1,1):
        for y in (-.384,.384):
            _bun(m,side*1.072,y)
    m.box(0,0,.2,w-.049,d-.038,.186,dark,'fabric',.034)
    m.box(0,-.463,.218,w-.118,.052,.119,c,'fabric',.025)
    m.box(0,.374,.521,w-.09,.212,.474,c,'fabric',.058)
    _form(m,'sofa_tuft',(0,.282,.587),(2.056,.196,.436),c,(-6,0,0))
    # Set each covered button at the bottom of a pull in the diamond grid.
    for row in (-1,0,1):
        for col in range(-4,5):
            x = (col+.5*(row%2))*.214
            if abs(x)>.921:
                continue
            z=row*.112
            m.oval(x,.228+.1045*z,.593+.9945*z,.023,.015,.023,dark,'fabric')
    m.drum(0,.36,.748,.184,.184,2.212,c,'fabric',rot=(0,90,0))
    for side in (-1,1):
        x=side*1.097
        m.box(x,-.019,.461,.196,.902,.614,c,'fabric',.056)
        _form(m,'sofa_roll',(x,-.005,.705),(.266,.947,.266),c)
        for row in (-1,0,1):
            angle = pi/2+row*.112/.133
            for col in range(-2,3):
                y = (col+.5*(row%2))*.214
                if abs(y)<.40:
                    m.oval(x+.11*cos(angle),y-.005,.705+.11*sin(angle),
                           .018,.018,.018,dark,'fabric')
        m.drum(x,-.472,.705,.227,.227,.029,dark,'fabric',rot=(90,0,0))
        m.drum(x,-.483,.705,.19,.19,.023,c,'fabric',rot=(90,0,0))
        for i in range(16):
            a=tau*i/16
            m.oval(x+.105*cos(a),-.489,.705+.105*sin(a),.012,.012,.012,BRASS,'metal')
        for i in range(8):
            m.oval(x+side*.079,-.473,.235+.046*i,.012,.012,.012,BRASS,'metal')
    for i in (-1,0,1):
        m.cushion(i*.655,-.139,.367,.647,.698,.187,c)
    if m.detail:
        for i in range(-20,21):
            m.oval(i*.047,-.488,.214,.009,.008,.009,BRASS,'metal')


def _midcentury(m,w,d,h,c):
    m.feet(w/2-.137,d/2-.13,.24,splay=.061,width=.034)
    m.box(0,-.004,.232,w-.092,d-.026,.083,WALNUT,bevel=.019)
    m.box(0,-.003,.258,w-.09,d-.03,.012,BRASS,'metal')
    for i in range(-8,9):
        m.box(.122*i,.331,.492,.06,.044,.503,WALNUT,bevel=.012,rot=(-14,0,0))
    m.box(0,.395,.732,w-.08,.069,.055,WALNUT,bevel=.024)
    for side in (-1,1):
        x=side*1.064
        m.rod((x,-.316,.241),(x,-.216,.534),.046,WALNUT,taper=1.14)
        m.rod((x,.246,.215),(x,.387,.744),.045,WALNUT)
        m.box(x,-.006,.562,.108,.749,.059,WALNUT,bevel=.026,rot=(7,0,0))
        m.box(x,-.236,.52,.114,.22,.048,WALNUT,bevel=.022,rot=(7,0,0))
        m.drum(side*1.078,-.309,.237,.021,.021,.009,BRASS,'metal',rot=(0,90,0))
        if m.detail:
            # Exposed through-tenons, a brass ferrule on the front post
            # and the narrow maple stringing down the centre of the arm.
            for y in (-.329,.312):
                m.box(side*1.076,y,.227,.008,.046,.024,'#9c6841',bevel=.002)
                m.drum(side*1.081,y,.227,.009,.009,.003,BRASS,'metal',rot=(0,90,0))
            m.rod((x,-.237,.472),(x,-.233,.484),.054,BRASS,'metal')
            m.box(x,-.009,.591,.007,.682,.003,'#c79c68',bevel=.001,rot=(7,0,0))
    for i in (-1,0,1):
        m.cushion(.672*i,-.105,.351,.665,.651,.182,c)
        m.cushion(.672*i,.218,.587,.665,.168,.381,c,(-15,0,0))


def _cloud(m,w,d,h,c):
    _plinth(m,w,d,height=.063)
    m.box(0,.009,.173,w-.049,d-.022,.23,c,'fabric',.076)
    m.box(0,.457,.471,w-.056,.197,.622,c,'fabric',.087)
    for side in (-1,1):
        x = side*.539
        _form(m,'sofa_puff',(x,-.152,.35),(1.083,.808,.173),c)
        _form(m,'sofa_puff',(x,.298,.697),(1.083,.295,.61),c,(-13,side*1.7,0))
        _form(m,'sofa_puff',(side*1.2,-.017,.426),(.274,.974,.529),c)
        _form(m,'sofa_puff',(side*1.17,-.095,.677),(.296,.792,.124),c,(0,side*7,0))


def _recliner(m,w,d,h,c):
    # A two-place recliner with the left footrest open on a scissor bracket.
    dark = _shade(c,.77)
    for side in (-1,1):
        x=side*.423
        m.box(x,.237,.079,.718,.751,.158,IRON,'metal',.029)
        m.box(x,.235,.222,.836,.912,.194,dark,'fabric',.055)
        m.cushion(x,.094,.391,.838,.644,.182,c)
        m.box(x,.562,.562,.816,.176,.733,c,'fabric',.063,(-16,0,0))
        _form(m,'sofa_flute',(x,.449,.708),(.836,.213,.414),c,(-16,0,0))
        m.cushion(x,.339,.545,.834,.202,.196,c,(-10,0,0))
        _form(m,'sofa_puff',(x,.504,.952),(.793,.245,.179),c,(-13,0,0))
        m.box(side*.955,.232,.289,.231,.863,.471,dark,'fabric',.049)
        m.cushion(side*.951,.201,.562,.25,.837,.148,c)
        m.drum(side*1.075,.003,.406,.071,.071,.012,IRON,'metal',rot=(0,90,0))
        m.drum(side*1.083,.003,.406,.047,.047,.013,BRASS,'metal',rot=(0,90,0))
        if side < 0:
            for u in (x-.253,x+.253):
                m.rod((u,-.122,.122),(u,-.601,.317),.034,IRON,'metal')
                m.rod((u,-.135,.319),(u,-.574,.224),.032,IRON,'metal')
            for i in range(2):
                m.cushion(x,-.354-i*.253,.375-i*.065,.833,.267,.142,c,(14,0,0))
        else:
            m.cushion(x,-.193,.213,.83,.121,.298,c,(-5,0,0))


def _canape(m,w,d,h,c):
    timber = '#79472d'
    for side in (-1,1):
        for y in (-.314,.315):
            x=side*.831
            m.drum(x,y,.111,.05,.05,.222,timber,taper=1.52)
            for z,r in ((.019,.057),(.164,.069),(.211,.089)):
                m.drum(x,y,z,r,r,.015,BRASS,'metal')
            m.oval(x,y,.181,.082,.082,.061,timber,'wood')
    m.box(0,0,.255,w-.144,d-.071,.114,timber,bevel=.027)
    m.box(0,-.378,.26,w-.18,.014,.017,BRASS,'metal')
    m.box(0,-.376,.278,w-.175,.025,.016,timber,bevel=.006)
    _form(m,'sofa_crown',(0,.333,.552),(1.72,.153,.467),c)
    _form(m,'sofa_crown',(0,.329,.806),(1.77,.152,.079),timber,family='wood')
    _form(m,'sofa_crown',(0,.262,.805),(1.756,.027,.019),BRASS,family='metal')
    for side in (-1,1):
        x=side*.872
        m.box(x,.313,.529,.079,.117,.631,timber,bevel=.028)
        m.oval(x,.313,.843,.095,.096,.089,timber,'wood')
        m.rod((x,-.297,.289),(x,-.304,.639),.055,timber,taper=1.29)
        m.oval(x,-.303,.607,.08,.077,.095,timber,'wood')
        m.box(x,.028,.654,.106,.731,.053,timber,bevel=.023,rot=(10,0,0))
        m.cushion(x,.047,.687,.131,.553,.064,c,(10,0,0))
        m.drum(x,-.309,.607,.036,.036,.071,BRASS,'metal',rot=(90,0,0))
        m.drum(x,-.308,.663,.187,.187,.128,c,'fabric',rot=(0,90,0))
        for angle in range(0,360,30):
            a=angle*pi/180
            m.oval(x+.054*cos(a),-.378,.661+.054*sin(a),.012,.012,.012,BRASS,'metal')
    m.cushion(0,-.069,.386,1.646,.692,.162,c)
    for i in range(-2,3):
        m.oval(.028*i,-.395,.244+.004*i*i,.019,.021,.037,BRASS,'metal')


def build(m,kind,color):
    builders={'sectional':_sectional, 'marea':_marea, 'chesterfield':_chesterfield,
              'midcentury':_midcentury, 'cloud':_cloud, 'recliner':_recliner, 'canape':_canape}
    builders[kind](m,*MODELS[kind][2:5],color)
