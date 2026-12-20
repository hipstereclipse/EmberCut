"""Stairs in local metres. All flights exit towards +Y at the back edge.

The model height includes the finials. Rebuild the rise and step spacing
when it changes so the handrails, treads and carpet keep their thickness.
"""
from functools import lru_cache
from math import ceil, cos, degrees, pi, sin, tau

import room_rails

GUARD = 1.10
RISE = 2.88
MODELS = {
    'spiral':      ('Spiral stair', 'Staircases', 2.60, 2.60, RISE+GUARD, '#84482a'),
    'well_spiral': ('Open spiral', 'Staircases', 3.60, 3.60, RISE+GUARD, '#775035'),
    'imperial':    ('Grand foyer', 'Staircases', 7.20, 5.16, 3.24+GUARD, '#754028'),
    'horseshoe':   ('Estate horseshoe', 'Staircases', 9.60, 4.50, 3.24+GUARD, '#653825'),
    'palace':      ('Palace staircase', 'Staircases', 7.70, 7.20, 3.60+GUARD, '#522b20'),
    'sweep':       ('Sweeping stair', 'Staircases', 3.52, 3.52, RISE+GUARD, '#8b4f32'),
    'manor':       ('Manor stair', 'Staircases', 1.30, 4.48, RISE+GUARD, '#7f4126'),
    'grand':       ('Grand flare', 'Staircases', 2.64, 4.80, RISE+GUARD, '#743824'),
    'quarter':     ('L-shaped stair', 'Staircases', 3.45, 3.45, RISE+GUARD, '#88532d'),
    'switchback':  ('Switchback', 'Staircases', 2.64, 3.45, RISE+GUARD, '#865438'),
    'floating':    ('Floating stair', 'Staircases', 1.22, 4.32, RISE+GUARD, '#b78249'),
}
SPIRALS = ('spiral','well_spiral')
TURNS = (*SPIRALS, 'sweep', 'quarter', 'switchback')
TWIN = ('imperial','palace')
EXIT_WIDTH = {'spiral':1.30,'well_spiral':1.26,'sweep':1.30,'quarter':1.22,
              'switchback':1.22,'grand':1.80,'imperial':1.40,'horseshoe':1.90,
              'palace':1.90}
PALACE_ENTRY = 3.20
COLORS = {'runner_color':'#952234', 'runner_trim':'#e6ba69'}
BRASS, IRON = '#c89850', '#373435'


def choices(kind):
    """Put each model's factory options first, also used on older saves."""
    styles = room_rails.RAIL[1]
    rails = 'Modern steel' if kind=='floating' else (
        'Turned wood' if kind in ('manor','quarter','grand') else 'Wrought iron')
    treads = ('Wood','Carrara marble','Black marble')
    if kind=='palace':
        rails = 'Carved marble'
        treads = ('Carrara marble','Black marble','Wood')
    carpet = ('Medallion','Double border','Plain velvet','None')
    if kind in ('floating','well_spiral','switchback'):
        carpet = ('None',*carpet[:-1])
    elif kind in ('sweep','quarter','horseshoe'):
        carpet = ('Double border','Medallion','Plain velvet','None')
    risers = ('Matching','Ivory','Open')
    if kind in ('floating','well_spiral'):
        risers = ('Open','Matching','Ivory')
    elif kind in ('manor','imperial','horseshoe'):
        risers = ('Ivory','Matching','Open')
    options = {
        'railing': ('Railing',(rails,*(s for s in styles if s!=rails))),
        'treads': ('Treads',treads),
        'risers': ('Risers',risers),
        'runner': ('Carpet runner',carpet),
        'runner_width': ('Runner width',('Standard','Narrow','Wide')),
    }
    if kind in TURNS:
        options['turn'] = ('Turn',('Left','Right'))
    return options


OPTIONS = {kind:choices(kind) for kind in MODELS}


def automatic_steps(rise):
    return max(8,min(28,round(rise/.18)))


def exit_edge(obj):
    """Signed centre offset and width in scaled metres. Twin exits are mirrored."""
    kind, w = obj['kind'], obj['w']
    width = EXIT_WIDTH.get(kind, MODELS[kind][2])
    width *= w / MODELS[kind][2]
    offset = (w-width)/2 if kind in (*TURNS,*TWIN) else 0
    return (-offset if obj.get('turn')=='Right' else offset), width


# A sector stores its radial width, arc length at the middle and thickness.
# This keeps the stock dimensions useful for grain and the pitch deterministic
# in both renderers, even for a very narrow border on a winding carpet.
_SWEEPS = {'spiral':tau*11/12, 'well_spiral':tau*.75, 'sweep':tau*.25}
_ANGLES = {f'winder_{k}_{n}':a/n for k,a in _SWEEPS.items() for n in range(4 if k=='sweep' else 7,29)}
_STRINGERS = {(part,shape,sign):f'{part}_{shape}_{sign}' for part in ('skirt','inlay')
              for shape in (None,*_ANGLES) for sign in (-1,1)}
_PROFILE = {name:(part,shape,sign) for (part,shape,sign),name in _STRINGERS.items()}
SHAPES = (*_ANGLES, *_PROFILE, 'runner_flower', 'landing_arch', 'arch_moulding')


def _arch(w,d,h,moulding,draft):
    """Elliptical opening with a level top, or the projecting band around it."""
    vertices, faces, smooth = [], [], []
    count = 20 if draft else 72
    for i in range(count+1):
        a = pi*(i/count-.5)
        x, rise = .5*w*sin(a), h*cos(a)
        inner = x,.78*rise-h/2
        outer = (1.107*x,.90*rise-h/2) if moulding else (x,h/2)
        k = len(vertices)
        for (u,z),v in ((inner,-d/2),(inner,d/2),(outer,d/2),(outer,-d/2)):
            vertices.append((u,v,z))
        if k:
            for j in range(4):
                p,q = k+j,k+(j+1)%4
                faces.append((p-4,q-4,q,p))
                smooth.append(j==0 or (moulding and j==2))
    faces.extend([(3,2,1,0),(k,k+1,k+2,k+3)])
    return vertices,faces,smooth+[False,False]


@lru_cache(maxsize=96)
def mesh(shape, size, draft=False):
    w,d,h = size
    if shape in ('landing_arch','arch_moulding'):
        return _arch(w,d,h,shape=='arch_moulding',draft)
    if shape=='runner_flower':
        # An eight-petal woven arabesque, with a lozenge at each compass point.
        vertices, faces = [], []
        for j in range(8):
            t = tau*j/8
            for r,dr,b in ((.231,.156,.067),(.431,.052,.029)):
                if j%2 and r>.4:
                    continue
                i = len(vertices)
                for u,v in ((r+dr,0),(r,b),(r-dr,0),(r,-b)):
                    vertices.append((w*(u*cos(t)-v*sin(t)),d*(u*sin(t)+v*cos(t)),0.))
                faces.append((i,i+1,i+2,i+3))
        return vertices,faces,[False]*len(faces)

    part,sector,sign = _PROFILE.get(shape,('step',shape,1))
    arc = _ANGLES[sector] if sector else 0
    radius = d/arc if arc else 0
    divisions = max(3,ceil(arc*(12 if draft else 40))) if arc else 1
    # Loft an eased bullnose around the two circular edges. The end grain
    # stays flat at each radial cut, where a separate nosing meets the riser.
    lip = min(.006,h*.33,w*.16)
    profile = [(0,-h/2),(0,h/2)] if draft else [
        (lip,-h/2),(.29*lip,-h/2+.29*lip),(0,-h/2+lip),
        (0,h/2-lip),(.29*lip,h/2-.29*lip),(lip,h/2)]
    vertices, faces, smooth = [], [], []
    for i in range(divisions+1):
        t = i/divisions-.5
        a = t*arc
        levels = profile
        if part!='step':
            # Horizontal seat below the tread, continuous pitched soffit.
            # Mirrored winders are turned 180 degrees around their own Z.
            low = -h/2+(sign*t+.5)*h/1.5
            levels = [(0,low),(0,h/2)] if part=='skirt' else [(0,low+.036*h),(0,low+.076*h)]
        for inset,z in levels:
            for s in (-1,1):
                u = s*(w/2-inset)
                r = radius+u
                vertices.append((r*cos(a)-radius,r*sin(a) if arc else t*d,z))
        stride = 2*len(levels)
        first, last = i*stride, (i+1)*stride-2
        if i:
            outline = [first,*range(first+1,last+2,2),*range(last,first,-2)]
            for j,k in zip(outline,outline[1:]+outline[:1]):
                faces.append((j-stride,j,k,k-stride))
                smooth.append(bool(arc and abs(j-k)==2))
        if i==0 or i==divisions:
            for j in range(first,last,2):
                face = (j,j+1,j+3,j+2)
                faces.append(face if i==0 else face[::-1])
                smooth.append(False)
    return vertices,faces,smooth


def _form(m, shape, pos, size, tint, material, yaw):
    m.items.append((shape,pos,size,tint,material,(0,0,yaw),0.,1.))


class _Stair:
    def __init__(self,m,kind,color,options):
        self.m, self.kind, self.color = m, kind, color
        self.w, self.d = MODELS[kind][2:4]
        self.opts = {k:options.get(k,v[0]) for k,(_,v) in OPTIONS[kind].items()}
        self.sign = -1 if self.opts.get('turn')=='Right' else 1
        self.rail = self.opts['railing']
        self.top = options.get('rise',MODELS[kind][4]-GUARD)
        self.n = options.get('steps',automatic_steps(self.top))
        self.dz = self.top/self.n
        self.cap = min(.055,self.dz*.34)
        self.tread = {'Wood':(color,'wood'), 'Carrara marble':('#e7e1d6','marble'),
                      'Black marble':('#454446','marble')}[self.opts['treads']]
        self.skirt = (IRON,'metal') if self.rail!='Turned wood' else (color,'wood')
        if kind in ('imperial','grand') and self.rail!='Modern steel':
            self.skirt = (color,'wood')
        if kind in ('horseshoe','palace'):
            self.skirt = self.tread
        self.carpet = self.opts['runner']
        self.dye, self.trim = (options.get(k,v) for k,v in COLORS.items())
        self.cloth = 'velvet' if self.carpet=='Plain velvet' else 'weave'

    def step(self, center, angle, width, depth, z, arc_shape=None, landing=False):
        """Dress one tread in a local frame. X follows the grain across it."""
        m = self.m
        arc = _ANGLES[arc_shape] if arc_shape else 0
        radius = depth/arc if arc else 0
        x,y = center
        yaw = degrees(angle)
        def point(u,v,h):
            return x+u*cos(angle)-v*sin(angle), y+u*sin(angle)+v*cos(angle), h
        def panel(offset,span,level,height,tint,mat,edge):
            pos = point(offset,0,level-height/2)
            if arc:
                dims = (span,depth+self.sign*offset*arc,height)
                _form(m,arc_shape,pos,dims,tint,mat,yaw+(180 if self.sign<0 else 0))
            else:
                m.box(*pos,span,depth,height,tint,mat,edge,rot=(0,0,yaw))
        front = angle-self.sign*arc/2
        du,dv = self.sign*radius*(cos(arc/2)-1), -radius*sin(arc/2) if arc else -depth/2
        fx,fy,_ = point(du,dv,z)
        def lip(u,v,h):
            return fx+u*cos(front)-v*sin(front), fy+u*sin(front)+v*cos(front), h
        def band(offset,span,base,height,y,thick,dye,family):
            m.box(*lip(offset,y,base+height/2),span,thick,height,dye,family,
                  min(.004,thick*.33),rot=(0,0,degrees(front)))
        def rod(span,forward,level,diameter,tint,mat):
            m.rod(lip(-span/2,forward,level),lip(span/2,forward,level),diameter,tint,mat)

        cap = self.cap
        panel(0,width,z,cap,*self.tread,.008)
        if not landing:
            # House the supports in the underside of each tread. A central
            # steel spine carries the cantilevered steps on the open flight.
            span = width if arc else {'grand':1.80,'imperial':2.28}.get(self.kind,width)
            if self.kind=='palace':
                span = min(span,PALACE_ENTRY)
            offsets = (0,) if self.kind=='floating' else ((self.sign*(span/2-.098),)
                      if self.kind=='spiral' else (-span/2+.098,span/2-.098))
            if span>=PALACE_ENTRY:
                offsets = (*offsets,0)
            for u in offsets:
                thickness = .19 if self.kind=='floating' else .094
                if z < self.dz*1.5:
                    panel(u,thickness,z-cap,z-cap,*self.skirt,.003)
                    continue
                height = 1.5*self.dz
                pos = point(u,0,z-cap-height/2)
                dims = thickness,depth+self.sign*u*arc,height
                sign = self.sign if arc else 1
                direction = yaw+(180 if sign<0 else 0)
                _form(m,_STRINGERS['skirt',arc_shape,sign],pos,dims,*self.skirt,direction)
                if m.detail and self.rail!='Modern steel':
                    _form(m,_STRINGERS['inlay',arc_shape,sign],pos,
                          (thickness+.004,*dims[1:]),BRASS,'metal',direction)
        closed = self.opts['risers']!='Open' or landing
        if closed:
            material = ('#e5d9c3','paint') if self.opts['risers']=='Ivory' else self.tread
            band(0,width-.024,z-self.dz,self.dz-cap,.019,.036,*material)
        # A rounded leading edge and a fine brass reveal just below it.
        rod(width-.014,.001,z-cap*.38,cap*.75,*self.tread)
        if m.detail and self.rail!='Modern steel':
            rod(width-.018,-.003,z-cap*.79,.0065,BRASS,'metal')
        if self.carpet=='None':
            return
        rug = min(width-.23,width*{'Standard':.62,'Wide':.78,'Narrow':.45}[self.opts['runner_width']])
        pile = min(.011,self.dz*.11)
        drop = self.dz if closed else cap
        panel(0,rug,z+pile,pile+.001,self.dye,self.cloth,.003)
        # Wrap the nose and return down the riser to a brass retaining rod.
        bottom = z-drop
        band(0,rug,bottom,drop+pile,-cap*.205,cap*.58,self.dye,self.cloth)
        if self.carpet!='Plain velvet':
            for s in (-1,1):
                for inset,span in ((.033,.023),(.065,.008)) if m.detail else ((.034,.024),):
                    offset = s*(rug/2-inset)
                    panel(offset,span,z+pile+.0015,.002,self.trim,'weave',.0006)
                    band(offset,span,bottom,drop+pile+.001,-cap*.50,.003,self.trim,'weave')
            if self.carpet=='Medallion':
                diameter = min(.192,depth*.73,rug*.35)
                _form(m,'runner_flower',point(0,0,z+pile+.001), (diameter,diameter,.001),
                      self.trim,'weave',yaw)
                if m.detail:
                    for s in (-1,1):
                        _form(m,'runner_flower',point(s*rug*.303,0,z+pile+.001),
                              (.082,.082,.001),self.trim,'weave',yaw)
        if closed and self.rail!='Modern steel':
            level = bottom+min(.026,self.dz*.37)
            rod(rug+.074,-cap*.63,level,.014,BRASS,'metal')
            if m.detail:
                for s in (-1,1):
                    m.oval(*lip(s*(rug/2+.034),-cap*.63,level),.032,.031,.031,BRASS,'metal')

    def guard(self,points):
        room_rails.rail(self.m,points,self.color,self.rail,landing=self.kind in SPIRALS)

    def level_rail(self,a,b,z,start=True,end=True):
        dx,dy = b[0]-a[0],b[1]-a[1]
        count = max(1,ceil((dx*dx+dy*dy)**.5/.155))
        points = [(a[0]+dx*i/count,a[1]+dy*i/count,z) for i in range(count+1)]
        room_rails.rail(self.m,points,self.color,self.rail,start=start,end=end)

    def straight(self,origin,angle,width,length,start,count,flare=0):
        depth = length/count
        rails = [[],[]]
        for i in range(count):
            z = (start+i+1)*self.dz
            span = width+flare*((count-1-i)/(count-1))**3
            v = (i+.5)*depth
            x,y = origin[0]-v*sin(angle),origin[1]+v*cos(angle)
            self.step((x,y),angle,span,depth,z)
            for side,rail in zip((-1,1),rails):
                u = side*(span/2-(.145 if flare and i==0 else .078))
                rail.append((x+u*cos(angle),y+u*sin(angle),z))
        for rail in rails:
            if self.kind=='palace':
                # Share the four corner newels with the terrace guards.
                if start:
                    rail.insert(0,(rail[0][0],origin[1]-.078,start*self.dz))
                else:
                    rail.append((rail[-1][0],origin[1]+length+.078,count*self.dz))
            self.guard(rail)
            if flare and self.rail!='Modern steel':
                self.pedestal(*rail[0])

    def pedestal(self,x,y,z):
        """Broad plinths, applied fluting and turned gilt caps at the foot."""
        m = self.m
        base_finish = self.tread if self.kind in ('horseshoe','palace') else (self.color,'wood')
        m.box(x,y,z+.37,.154,.154,.74,*base_finish,.008)
        for base,width,height,metal in ((0,.239,.083,False),(.083,.205,.022,True),
                                        (.105,.188,.092,False),(.197,.174,.016,True),
                                        (.705,.177,.018,True),(.723,.197,.072,False),
                                        (.795,.225,.047,False),(.842,.199,.014,True)):
            finish = (BRASS,'metal') if metal else base_finish
            m.box(x,y,z+base+height/2,width,width,height,*finish,.006)
        if m.detail:
            for side in (-1,1):
                for u in (-.048,-.024,0,.024,.048):
                    m.drum(x+u,y+side*.077,z+.46,.012,.012,.49,*base_finish)
                    m.drum(x+side*.077,y+u,z+.46,.012,.012,.49,*base_finish)
        m.oval(x,y,z+1.054,.118,.118,.092,BRASS,'metal')

    def arc_flight(self,cx,cy,R,inside,start,count,approach=0):
        kind = 'sweep' if self.kind in ('imperial','horseshoe') else self.kind
        s = self.sign
        spiral = kind in SPIRALS
        center = (R+inside)*.5
        n = count
        shape = f'winder_{kind}_{n}'
        arc = _ANGLES[shape]
        def polar(r,t,z):
            return cx+s*r*cos(t),cy+r*sin(t),z
        # An inward sweep starts on the X axis, one quarter-turn before
        # reaching the bridge. Two straight treads lead into its curve.
        offset = 0 if approach else -n
        if approach:
            for i in range(start):
                y = cy-approach*(1-(i+.5)/start)
                self.step((cx+s*center,y),0,R-inside,approach/start,(i+1)*self.dz)
        for i in range(n):
            t = (i+.5+offset)*arc
            z = (start+i+1)*self.dz
            self.step(polar(center,t,z)[:2],s*t,R-inside,center*arc,z,shape)
        for radius in ([R-.078] if kind=='spiral' else [inside+.078,R-.078]):
            points = [polar(radius,(i+.5+offset)*arc,(start+i+1)*self.dz) for i in range(n)]
            if approach:
                for i in range(start):
                    r = radius if i else (inside+.145 if radius<center else R-.145)
                    points.insert(i,(cx+s*r,cy-approach*(1-(i+.5)/start),(i+1)*self.dz))
                if self.rail!='Modern steel':
                    self.pedestal(*points[0])
                points.append(polar(radius,pi/2,self.top))
            if spiral:
                points.append(polar(radius,0,self.top))
            self.guard(points)

    def curved(self):
        kind,s,R = self.kind,self.sign,self.w/2
        if kind=='sweep':
            self.arc_flight(-s*R,R,self.w,self.w-1.30,0,self.n)
            return
        inside = .095 if kind=='spiral' else .54
        self.arc_flight(0,0,R,inside,0,self.n-1)
        # The top quadrant is a real flat landing. A balcony can meet its
        # straight edge without intersecting a tread further down the helix.
        left = inside if kind=='well_spiral' else 0
        self.step((s*(left+R)/2,R/2),0,R-left,R,self.top,landing=True)
        self.m.box(s*(left+R)/2,R/2,self.top-self.cap-.059,R-left,R,.118,*self.skirt)
        for x in (s*(R-.078),s*(left+.078)):
            self.level_rail((x,0),(x,R-.076),self.top,start=False)
        if kind=='spiral':
            self.column()

    def column(self):
        m,z = self.m,self.top
        m.drum(0,0,(z+.97)/2,.21,.21,z+.97,self.color)
        for i in range(self.n+1):
            level = self.dz*i
            m.drum(0,0,level+.016,.236,.236,.032,*self.skirt)
            if m.detail:
                m.drum(0,0,level+.035,.238,.238,.007,BRASS,'metal')
        for h,d,t,color,mat in ((.027,.37,.054,IRON,'metal'),(.066,.321,.024,BRASS,'metal'),
                                 (.109,.286,.066,self.color,'wood'),(z+.92,.246,.054,BRASS,'metal')):
            m.drum(0,0,h,d,d,t,color,mat)
        m.oval(0,0,z+1.016,.168,.168,.168,BRASS,'metal')

    def folded(self):
        """Two rectangular runs with a supported turning landing between."""
        s,w,d = self.sign,self.w,self.d
        span = 1.22
        x,y = s*(w-span)/2,-d/2+span
        count = self.n//2
        switch = self.kind=='switchback'
        if switch:
            self.straight((-x,d/2),pi,span,d-span,0,count)
        else:
            self.straight((-s*w/2,y-span/2),-s*pi/2,span,w-span,0,count)
        self.straight((x,y),0,span,d-span,count,self.n-count)
        z = count*self.dz
        width = w if switch else span
        cx,cy = (0 if switch else x),y-span/2
        self.m.box(cx,cy,z-self.cap/2,width,span,self.cap,*self.tread,.008)
        self.m.box(cx,cy,z-self.cap-.061,width-.024,span-.024,.122,*self.skirt)
        if self.carpet!='None':
            self.m.box(cx,cy,z+.004,width-.338,span-.338,.01,self.dye,self.cloth)
        a,b = cx-s*(width/2-.078),cx+s*(width/2-.078)
        edge = -d/2+.078
        self.level_rail((a,edge),(b,edge),z)
        self.level_rail((b,edge),(b,y-.078),z,start=False)
        if switch:
            self.level_rail((a,edge),(a,y-.078),z,start=False)
        for u in (a,b):
            for v in (edge,y-.078):
                self.m.box(u,v,(z-self.cap)/2,.133,.133,z-self.cap,*self.skirt,.007)
                self.m.box(u,v,.045,.154,.154,.09,*self.skirt)
                self.m.box(u,v,.101,.149,.149,.022,BRASS,'metal')

    def portico(self,x,y,width,depth,height):
        """A barrel vault between two pairs of fluted columns."""
        m = self.m
        spring = min(.82,height*.45)
        shaft = height-spring
        span = width-.38
        _form(m,'landing_arch',(x,y,shaft+spring/2),(span,depth-.32,spring),*self.tread,0)
        for side in (-1,1):
            u = x+side*span/2
            # Spandrels close the ends of the vault over the capitals.
            m.box(u+side*.077,y,shaft+spring/2,.154,depth-.32,spring,*self.tread)
            for front in (-1,1):
                v = y+front*(depth/2-.19)
                m.drum(u,v,shaft/2,.247,.247,shaft,*self.tread,taper=.91)
                if m.detail:
                    for j in range(16):
                        a = j*tau/16
                        m.drum(u+.116*cos(a),v+.116*sin(a),shaft/2,
                               .023,.023,shaft*.78,*self.tread,taper=.91)
                cap = min(.12,shaft*.18)
                for end in (cap/2,shaft-cap/2):
                    m.box(u,v,end,.358,.358,cap,*self.tread,.012)
                for end in (cap,shaft-cap):
                    m.drum(u,v,end,.312,.312,cap*.54,*self.tread)
                    m.drum(u,v,end,.318,.318,cap*.14,BRASS,'metal')
            # Front and back architraves stand proud of the spandrel.
            v = y+side*(depth/2-.16)
            _form(m,'arch_moulding',(x,v,shaft+spring/2),(span,.086,spring),*self.tread,0)
            _form(m,'arch_moulding',(x,v+side*.043,shaft+spring*.48),
                  (span,.012,spring*.96),BRASS,'metal',0)
            m.box(x,v,height-spring*.155,.19,.148,spring*.31,*self.tread,.008)
            m.oval(x,v+side*.074,height-spring*.154,.091,.043,spring*.14,BRASS,'metal')

    def terrace(self,y,z,width,depth):
        """Moulded cornice, dentils and a bordered carpet over the vaults."""
        m = self.m
        m.box(0,y,z-self.cap/2,width,depth,self.cap,*self.tread,.008)
        apron = min(.19,(z-self.cap)*.30)
        base = z-self.cap-apron
        for low,high,inset,metal in ((0,.18,.038,False),(.18,.24,.052,True),
                                      (.24,.78,.118,False),(.78,.88,.035,True),
                                      (.88,1,.014,False)):
            finish = (BRASS,'metal') if metal else self.tread
            m.box(0,y,base+apron*(low+high)/2,width-inset,depth-inset,
                  apron*(high-low),*finish,.005)
        count = round(width/.14)
        for i in range(count):
            x = (i+.5-count/2)*(width-.15)/count
            m.box(x,y-depth/2+.055,base+apron*.51,.081,.083,apron*.54,*self.tread)
        if self.carpet!='None':
            w,d = width-.34,depth-.34
            m.box(0,y,z+.005,w,d,.012,self.dye,self.cloth)
            if self.carpet!='Plain velvet':
                for edge,band in ((.043,.032),(.111,.012)):
                    for s in (-1,1):
                        m.box(0,y+s*(d/2-edge),z+.012,w-2*edge+band,band,.003,self.trim,'weave')
                        m.box(s*(w/2-edge),y,z+.012,band,d-2*edge-band,.003,self.trim,'weave')
                if self.carpet=='Medallion':
                    count = max(1,round(w/d))
                    for i in range(count):
                        x = w*((i+.5)/count-.5)
                        _form(m,'runner_flower',(x,y,z+.012),(.96,.96,.001),self.trim,'weave',0)
        return base

    def horseshoe(self):
        """Paired inward sweeps meet above an open passage at the top."""
        width = EXIT_WIDTH[self.kind]
        half = width/2
        mid = self.d/2-half
        height = self.terrace(mid,self.top,width,width)
        self.portico(0,mid,width,width,height)
        radius = self.w/2-half
        for side in (-1,1):
            self.sign = side
            self.arc_flight(side*half,self.d/2-radius,radius,radius-width,
                            2,self.n-2,approach=self.d-radius)
        front = mid-half+.078
        self.level_rail((-half,front),(half,front),self.top,start=False,end=False)

    def palace(self):
        """The central procession splits across a terrace to two parallel exits."""
        width = EXIT_WIDTH[self.kind]
        run = (self.d-width)/2
        count = self.n//2
        z = count*self.dz
        base = self.terrace(0,z,self.w,width)
        self.straight((0,-self.d/2),0,PALACE_ENTRY,run,0,count,1.60)
        edge = self.w/2-.078
        back = width/2-.078
        inner = self.w/2-width+.078
        self.level_rail((-inner,back),(inner,back),z,start=False,end=False)
        for side in (-1,1):
            bay = (self.w-PALACE_ENTRY)/2
            self.portico(side*(self.w-bay)/2,0,bay,width,base)
            self.level_rail((side*(PALACE_ENTRY/2-.078),-back),(side*edge,-back),z,start=False)
            self.level_rail((side*edge,-back),(side*edge,back),z,start=False,end=False)
            self.straight((side*(self.w-width)/2,width/2),0,width,run,count,self.n-count)

    def imperial(self):
        """A flared entrance, raised half landing and two opposed quarter sweeps."""
        m = self.m
        count = self.n//2
        half = 1.14
        outer = self.w/2-half
        depth = 1.40
        front = self.d/2-outer
        mid = front+depth/2
        z = self.dz*count
        self.straight((0,-self.d/2),0,2*half,self.d-outer,0,count,.82)
        # Panelled half landing, with a picture frame border on the rug.
        m.box(0,mid,z-self.cap/2,2*half,depth,self.cap,*self.tread,.008)
        m.box(0,mid,z-self.cap-.071,2*half-.012,depth-.012,.142,self.color,'wood',.01)
        m.box(0,mid,z-self.cap-.126,2*half,depth,.013,BRASS,'metal')
        if self.carpet!='None':
            m.box(0,mid,z+.005,2*half-.06,depth-.1,.012,self.dye,self.cloth)
            if self.carpet!='Plain velvet':
                for s in (-1,1):
                    m.box(0,mid+s*(depth/2-.119),z+.012,2*half-.196,.024,.003,self.trim,'weave')
                    m.box(s*(half-.098),mid,z+.012,.024,depth-.215,.003,self.trim,'weave')
                if self.carpet=='Medallion':
                    _form(m,'runner_flower',(0,mid,z+.012),(.78,.78,.001),self.trim,'weave',0)
        back = front+depth-.078
        self.level_rail((-half+.078,back),(half-.078,back),z)
        height = z-self.cap-.14
        for side in (-1,1):
            for y in (front+.152,front+depth-.152):
                x = side*(half-.148)
                m.box(x,y,height/2,.193,.193,height,self.color,bevel=.009)
                for base in (0,height-.08):
                    m.box(x,y,base+.04,.26,.26,.08,self.color,bevel=.011)
                m.box(x,y,.092,.223,.223,.024,BRASS,'metal')
                m.box(x,y,height-.092,.223,.223,.024,BRASS,'metal')
            self.sign = side
            self.arc_flight(side*half,self.d/2,outer,outer-depth,count,self.n-count)


def build(m,kind,color,options):
    stair = _Stair(m,kind,color,options)
    if kind in _SWEEPS:
        stair.curved()
    elif kind=='imperial':
        stair.imperial()
    elif kind=='horseshoe':
        stair.horseshoe()
    elif kind=='palace':
        stair.palace()
    elif kind in ('quarter','switchback'):
        stair.folded()
    else:
        width = 1.80 if kind=='grand' else stair.w
        stair.straight((0,-stair.d/2),0,width,stair.d,0,stair.n,stair.w-width)
