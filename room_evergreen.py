"""Fresh-cut evergreen sprays, cones, berry clusters and gathered bows.

Dimensions are in metres. The wall decorations and the table wreath use
the same small botanical meshes, with flat backs where wire meets a wall.
"""
from math import atan2, cos, cosh, degrees, hypot, sin, sinh, tau
from random import Random

GILT = '#d5a14b'
CLARET = '#9e1628'
FIR = '#285639'
SHAPES = ('spruce', 'cone_scales', 'ilex_fruit', 'knot_fold', 'ribbon_edge', 'wreath_core', 'ilex_ribs')


def _spruce(w,d,h,draft):
    """A cut twig, small forks and a brush of individually inclined needles."""
    verts,faces = [],[]
    rng = Random(187)
    def blade(a,b,rx,rz):
        x,y,z = a
        u,v,t = b
        k = len(verts)
        verts.extend(((x-rx,y,z-rz),(x+rx,y,z+rz)))
        if draft:
            verts.append(b)
            faces.append((k,k+1,k+2))
        else:
            verts.extend(((.49*x+.51*u-rx,.49*y+.51*v-.045*d,.49*z+.51*t-rz),
                          (.49*x+.51*u+rx,.49*y+.51*v-.045*d,.49*z+.51*t+rz),
                          (u-.19*rx,v,t-.19*rz),(u+.19*rx,v,t+.19*rz)))
            faces.extend(((k,k+1,k+3),(k,k+3,k+2),(k+2,k+3,k+5),(k+2,k+5,k+4)))

    def shoot(z0,dx,dy,dz,n):
        axis = (0,0,z0)
        length = hypot(dx,dz)
        ux,uz = dz/length,-dx/length
        blade(axis,(dx,dy,z0+dz),.002*ux,.002*uz)
        for i in range(n):
            t = (i+.42)/n
            root = dx*t,dy*t,z0+dz*t
            side = (-1)**i
            angle = rng.uniform(-1,1)
            span = w*(.204 if draft else .167)*rng.uniform(.76,1.27)*(1-.47*t)
            reach = span*side*cos(angle)
            thick = .0054 if draft else .00089
            # The blade's width lies along the shoot for a broad fan.
            tip = (root[0]+ux*reach-uz*.75*span,root[1]+sin(angle)*span,
                   root[2]+uz*reach+ux*.75*span)
            blade(root,tip,thick*uz,-thick*ux)
    shoot(-h/2,0,0,h,18 if draft else 104)
    for i in range(3 if draft else 5):
        for side in (-1,1):
            t = .08+.63*i/(2 if draft else 4)+rng.uniform(-.036,.036)
            shoot(h*(t-.5),w*side*(.43-.30*t),d*rng.uniform(-.41,.43),
                  min(.95-t,.34)*h,9 if draft else 47)
    return verts,faces,[not draft]*len(faces)


def _cone(w,d,h,draft):
    """Shingled woody scales on a tapered, double-spiral seed cone."""
    verts,faces = [],[]
    count = 34 if draft else 94
    for i in range(count):
        t = (i+.3)/count
        angle = i*2.39996+.06*cos(i)
        a,b = cos(angle),sin(angle)
        width = (.145 if draft else .104)*(.58+.42*sin(3.14*t))
        for j in range(3 if draft else 7):
            u = j/(2 if draft else 6)
            across = 2 if draft else 5
            for k in range(across+1):
                v = k*2/across-1
                x = (.32+.15*sin(u*1.78)-.035*v*v)*(.21+.79*sin(t*tau/2)**.53)
                y = width*v*(.44+.56*sin(2.5*u))
                z = -.49+.799*t+u*(.206-.062*v*v)+.012*sin(angle)
                n = len(verts)
                verts.append((w*(a*x-b*y),d*(b*x+a*y),z*h))
                if j and k:
                    faces.append((n-across-2,n-across-1,n,n-1))
    return verts,faces


def _ribs(w,d,h,draft):
    """Trace a tapering midrib and lateral veins on the cupped holly leaf."""
    from room_wall import mesh as leaf
    surface,_ = leaf('holly',(w,d,h),draft)
    verts,faces = [],[]
    n = 3 if draft else 7
    count = len(surface)//n
    centre = n//2
    for i in range(count):
        x,y,z = surface[i*n+centre]
        r = .00078*(1-.92*i/count)
        k = len(verts)
        verts.extend(((x-r,y+.00015,z),(x,y-.00034,z),(x+r,y+.00015,z)))
        if i:
            faces.extend(((k-3,k-2,k+1,k),(k-2,k-1,k+2,k+1)))
    if not draft:
        for j in (8,16,24,32):
            for side in (-1,1):
                for i in range(4):
                    x,y,z = surface[(j-3+i)*n+centre+i*side]
                    k = len(verts)
                    r = .00036*(1-.29*i)
                    verts.extend(((x,y-.00018,z-r),(x,y-.00018,z+r)))
                    if i:
                        faces.append((k-2,k-1,k+1,k))
    return verts,faces


def _berry(w,d,h,draft):
    """Indented blossom end, with a dimple for the dried stigma."""
    from room_furnishings import revolve
    profile = ((.22,0),(.66,.13),(.92,.29),(1,.51),(.91,.74),(.66,.87),(.28,.98)) if draft else (
        (.13,.04),(.22,.006),(.53,.07),(.8,.193),(.99,.411),
        (1,.52),(.94,.679),(.74,.84),(.46,.956),(.22,.99),(.106,.958))
    return revolve('ilex_fruit',(w,d,h),profile,10 if draft else 22,draft)


def _knot(w,d,h,draft):
    """Silk folded tightly over the centre of the bow."""
    verts, faces = [],[]
    n,rows = (10,4) if draft else (48,30)
    for j in range(rows+1):
        t = j/rows
        for i in range(n):
            a = tau*i/n
            radius = .475+.042*cos(a+16*t)+.021*sin(4*a-34*t)
            k = len(verts)
            verts.append((w*(t-.5+.05*cos(2*a)),d*radius*cos(a),h*radius*sin(a)))
            if j:
                l = j*n+(i+1)%n
                faces.append((k-n,l-n,l,k))
    return verts,faces


def _edge(w,d,h,draft):
    """Fine metallic selvage that follows both folds of the velvet loop."""
    verts,faces = [],[]
    for side in (-1,1):
        n = 12 if draft else 48
        for j in range(n+1):
            a = tau*j/n
            x = -.5+.49*(1-cos(a))
            for s in (.88,.96):
                u = side*s
                y = -.36*sin(a)+.084*cos(5*u+3*a)-.013
                z = .5*u*(.44+.56*(x+.5))
                verts.append((x*w,y*d,z*h))
            k = len(verts)
            if j:
                faces.append((k-4,k-3,k-1,k-2))
    return verts,faces


def _core(w,d,h,draft):
    """Tightly bound basal stems carry the greenery and support candle cups."""
    from room_seasonal import _sweep
    n = 56 if draft else 176
    ring = 8 if draft else 20
    rows = []
    verts,faces = [],[]
    for j in range(n):
        a = tau*j/n
        row = []
        for i in range(ring):
            b = tau*i/ring
            r = .5*h*(.97+.03*sin(16*a+5*b))
            row.append(((.5*w+r*cos(b))*cos(a),(.5*d+r*cos(b))*sin(a),r*sin(b)))
        rows.append(row[::-1])
    _sweep(verts,faces,rows,True)
    return verts,faces


def mesh(shape,size,draft=False):
    function = {'spruce':_spruce,'cone_scales':_cone,'ilex_fruit':_berry,
                'knot_fold':_knot,'wreath_core':_core,'ilex_ribs':_ribs,'ribbon_edge':_edge}[shape]
    return function(*size,draft)


def bow(m,x,y,z,color,scale=1.):
    from room_models import _form
    s = scale
    for side in (-1,1):
        _form(m,'ribbon_tail',(x+.029*side*s,y+.002*s,z-.056*s),
              (.051*s,.029*s,(.139+.009*side)*s),color,'velvet',(0,-24*side,side*8))
        for j in range(2 if m.detail else 1):
            length = (.096-.025*j)*s
            pos = x+side*length*.47,y-.012*j*s,z+(.016-.019*j)*s
            angle = 19-26*j+4*side
            rot = 8*side,-angle if side==1 else 180+angle,side*5
            size = length,.041*s,(.077-.028*j)*s
            _form(m,'ribbon',pos,size,color,'velvet',rot)
            if m.detail and j==0:
                _form(m,'ribbon_edge',pos,size,GILT,'metal',rot)
    _form(m,'knot_fold',(x,y-.006*s,z),(.036*s,.042*s,.044*s),color,'velvet',(0,5,0))


def _cluster(m,x,y,z,angle,color,table=False):
    from room_models import _form
    for j in range(5 if m.detail else 3):
        a = angle+j*2.4
        r = .015 if j<3 else .021
        u,v = r*cos(a),r*sin(a)
        depth = .008*sin(1.4*j)
        w = .022+.003*sin(j)
        centre = (x+u,y+v,z+depth) if table else (x+u,y+depth,z+v)
        rot = (0,0,0) if table else (90,0,0)
        _form(m,'ilex_fruit',centre,(w,w,w*1.05),color if j%3 else '#d52a25','bauble',rot)
        if m.detail:
            p,q,s = centre
            stem = (x,y,z-.035) if table else (x,y+.038,z)
            end = (p,q,s+w*.48) if table else (p,q-w*.48,s)
            m.rod(stem,centre,.0019,'#5f4b29','wood')
            m.drum(*end,.0041,.0041,.0016,'#532b20','wood',.75,rot=rot)


def cone(m,x,y,z,rot,scale=1.):
    from room_models import _form
    w,h = .055*scale,.083*scale
    _form(m,'cone_scales',(x,y,z),(w,w,h),'#93522c','wood',rot)
    if m.detail:
        m.oval(x,y,z,.58*w,.58*w,.96*h,'#593321','wood',rot)


# Hooks have slightly different projections and carry unequal lengths of fir.
_HOOKS = ((-.657,.018,.263),(.012,.008,.282),(.659,.022,.254))


def _swag(t):
    """Drape two lengths of wire between the clips, with no horizontal
    shoulders at the anchors. The fir follows the actual hanging tangent."""
    right = t>=.5
    x0,y0,z0 = _HOOKS[right]
    x1,y1,z1 = _HOOKS[right+1]
    v = 2*t-int(right)
    # Place more bundles per horizontal metre along the steep shoulders.
    u = v-.047*sin(tau*v)
    dx = x1-x0
    curvature = 1.41 if right else 1.58
    depth = .157 if right else .188
    phase = curvature*(2*u-1)
    factor = depth/(cosh(curvature)-1)
    dip = factor*(cosh(curvature)-cosh(phase))
    dz = z1-z0+2*curvature*factor*sinh(phase)
    x = x0+dx*u
    y = y0+(y1-y0)*u-.020*dip/depth+.005*sin(2*tau*t)
    z = z0+(z1-z0)*u-dip
    # Reverse the sprays on the left so they fan out from the central clip.
    return x,y,z,(90 if right else -90)-degrees(atan2(dz,dx))


def _anchors(m,color):
    """Bent brass clips take the weight, with loose ends hanging outside."""
    from room_models import _form
    for x,y,z in _HOOKS:
        m.box(x,.053,.313,.021,.067,.006,GILT,'metal',.002)
        m.box(x,.022,(.313+z)/2,.021,.006,.318-z,GILT,'metal',.002)
        m.drum(x,.013,z,.016,.016,.031,GILT,'metal',rot=(90,0,0))
        if m.detail:
            m.oval(x,-.007,z,.023,.016,.023,GILT,'metal')
    for side in (-1,1):
        x,y,z = _HOOKS[0 if side<0 else 2]
        n = 6 if m.detail else 3
        for j in range(n):
            fraction = j/(n-1)
            a = 180-side*(62-52*fraction)
            length = (.152 if side<0 else .174)-.039*fraction
            pos = x+side*(.029+.063*fraction),y+.006,z-.009-length*.41*fraction
            _form(m,'spruce',pos,(.065,.035,length),
                  color if j%2 else '#376442','leaf',(9,a,0))
            if m.detail:
                _form(m,'fir',pos,(.068,.037,length*.89),'#42683e','leaf',(18,a-side*16,0))


def _wall(m,color,berry,ring):
    from room_models import _form
    rng = Random(34 if ring else 16)
    rgb = bytes.fromhex(color[1:])
    tones = ['#'+bytes(min(255,round(c*f)) for c in rgb).hex() for f in (.65,.86,1.,1.23,1.42)]
    def path(t):
        a = t*tau
        if ring:
            return .282*cos(a),0.,.37+.282*sin(a),-degrees(a)
        return _swag(t)
    n = (34 if m.detail else 21) if ring else (32 if m.detail else 18)
    for i in range(n):
        t = (i+.5)/n
        x,y,z,angle = path(t)
        a,b = cos(-angle*tau/360),sin(-angle*tau/360)
        # Twine cinches the greenery where it is hung. Heavier sprays
        # splay out between supports and depart from the wire under gravity.
        bulk = 1. if ring else (.71+.38*abs(sin(tau*t))+.074*sin(i*4.17))
        # Bundle woody stems behind the foliage. Small rotations break the
        # outline, which is fuller at the shoulders and loose on the front.
        if m.detail:
            p,q,r,_ = path((i+1.51)/n if ring else min(1.,(i+1.51)/n))
            m.rod((x,y+.022,z),(p,q+.022,r),.023*bulk,'#543919')
        for j in range(6 if m.detail else 3):
            r = (-.023,.025,0,.031,-.024,.008)[j]*bulk
            depth = (.012,.006,-.024,.025,.03,-.04)[j]
            size = (.091,.051,.142) if j<2 else (.081,.045,.125)
            tip = 0 if ring else (1 if t>.5 else -1)*(14+6*sin(i))
            _form(m,'spruce',(x+a*r,y+depth,z+b*r),size,rng.choice(tones[:4] if depth>0 else tones[1:]),
                  'leaf',(rng.uniform(-15,22),angle+tip+r*835+rng.uniform(-12,12),rng.uniform(-15,15)))
        _form(m,'fir',(x,y-.027,z),(.093,.055,.152),tones[4 if i%3 else 2],
              'leaf',(9,angle+34*sin(i*7.6),7*cos(i)))
        for j in range(3 if m.detail else 1):
            r = .029*bulk*sin(i*4+j*2)
            pos = x+r*a,y-.043+.009*j,z+r*b
            size = .047,.017,.097
            rotation = 16*cos(i*3+j),angle+1040*r+9*sin(i+j),19*sin(i+j)
            _form(m,'holly',pos,size,('#3b6939','#275034','#42653b')[i%3],'leaf',rotation)
            if m.detail:
                _form(m,'ilex_ribs',pos,size,'#789055','leaf',rotation)
    # Keep the clusters clear of the bows above the two mantel swags
    # and leave a broader opening at the crown of the wreath.
    if ring:
        berries = (.345,.44,.568,.692,.821,.94,1.06,1.155)
        cones = (.395,.628,.879,1.106)
        baubles = (.506,.758,1.001)
    else:
        berries = (.104,.215,.283,.39,.61,.718,.782,.896)
        cones = (.156,.339,.663,.849)
        baubles = (.251,.75)
    for i,t in enumerate(berries):
        x,y,z,_ = path(t)
        _cluster(m,x,y-.055,z,i,berry)
    for t in cones:
        x,y,z,angle = path(t)
        cone(m,x,y-.052,z,(17,angle+21,7),.93)
    if m.detail:
        for t in baubles:
            x,y,z,_ = path(t)
            m.oval(x,y-.049,z,.043,.043,.043,GILT,'bauble')
            m.drum(x,y-.049,z+.021,.011,.011,.007,GILT,'metal')


def wreath(m,kind,color):
    from room_models import _form
    _form(m,'wreath_core',(0,.056,.37),(.564,.564,.068),'#213825','leaf',(90,0,0))
    _wall(m,FIR,color,True)
    bow(m,0,-.056,.641,color,1.37)


def garland(m,kind,color):
    _wall(m,color,CLARET,False)
    _anchors(m,color)
    for i,(x,y,z) in enumerate(_HOOKS):
        bow(m,x,-.056,z,CLARET,(.94,1.08,.91)[i])


def advent(m,kind,color):
    from room_models import _form
    from room_holidays import _taper
    _form(m,'wreath_core',(0,0,.03),(.292,.292,.06),'#213825','leaf')
    n = 16
    for i in range(n):
        a = tau*i/n
        u,v = cos(a),sin(a)
        angle = degrees(a)
        for j in range(6 if m.detail else 3):
            radius = (.15,.132,.161,.142,.164,.124)[j]
            _form(m,'spruce',(radius*u,radius*v,.045+.009*sin(i+j)),
                  (.073,.045,.129),('#254a31','#32603b','#427044')[j%3],
                  'leaf',(87+sin(i+j)*9,0,angle+20*cos(i+2*j)))
        for j in range(3 if m.detail else 2):
            r = .148+.012*(-1)**j
            pos = r*u,r*v,.063+.005*cos(i+j)
            size = .044,.013,.085
            rotation = 88,0,angle+26*(-1)**j
            _form(m,'holly',pos,size,'#284d27' if i%3 else '#54763f','leaf',rotation)
            if m.detail:
                _form(m,'ilex_ribs',pos,size,'#789055','leaf',rotation)
        if i%4==0:
            x,y = .126*u,.126*v
            m.drum(x,y,.071,.078,.078,.025,GILT,'metal',1.14)
            if m.detail:
                m.drum(x,y,.079,.09,.09,.006,'#99662b','metal')
                m.drum(x,y,.084,.070,.070,.014,GILT,'metal',1.02)
            _taper(m,x,y,(.194,.21,.201,.188)[i//4],.059,.139,
                   '#d78982' if i==8 else color)
        elif i%4==2:
            cone(m,.155*u,.155*v,.073,(54,8,angle),.71)
        elif i%4==1:
            _cluster(m,.162*u,.162*v,.077,a,CLARET,True)
        else:
            m.oval(.151*u,.151*v,.077,.03,.03,.03,GILT,'bauble')
