"""Two tiers of cast branches, candle lamps and strings of cut crystal.

The origin is the point of the bottom pendant. Changing the drop only
alters the suspension above the crown, so the fittings retain their scale.
"""
from functools import lru_cache
from math import cos, hypot, sin, tau

from room_furnishings import revolve

MODELS = {'chandelier': ('Crystal chandelier', 'Lighting', 1.45, 1.45, 2.20, '#c9964f')}
LIGHTS = {'chandelier': ((0,0,.77), 176, '#ffd599', .54)}
MIN_DROP = 1.52

_PROFILES = {
    'fixture_canopy': ((.10,0),(.25,.05),(.25,.14),(.18,.16),(.21,.21),
                       (.58,.36),(.75,.61),(.73,.70),(.91,.75),(.94,.86),
                       (.88,.9),(1,.94),(.99,1)),
    'fixture_stem': ((.07,0),(.22,.025),(.24,.048),(.20,.054),(.30,.065),
                     (.74,.091),(.88,.115),(.90,.14),(.97,.143),(.97,.154),
                     (.56,.17),(.54,.199),(.62,.208),(.62,.235),(.51,.252),
                     (.34,.271),(.39,.287),(.25,.30),(.16,.428),(.25,.445),
                     (.38,.449),(.40,.46),(.36,.468),(.55,.482),(.56,.499),
                     (.48,.523),(.30,.53),(.18,.56),(.13,.63),(.20,.651),
                     (.29,.658),(.31,.67),(.18,.689),(.14,.802),(.18,.84),
                     (.32,.86),(.65,.886),(.87,.892),(.90,.908),(1,.914),
                     (1,.931),(.87,.934),(.65,.94),(.46,.967),(.19,.979),
                     (.17,.988),(.21,.991),(.22,1)),
    'fixture_cup': ((.18,0),(.31,.056),(.32,.157),(.25,.18),(.43,.26),
                    (.72,.34),(.92,.5),(.93,.55),(1,.58),(1,.66),(.94,.69),
                    (.55,.617),(.39,.65),(.42,.75),(.365,.81),(.39,.97),(.37,1)),
    'fixture_bulb': ((.28,0),(.47,.055),(.52,.14),(.77,.226),(.99,.339),
                     (1,.448),(.93,.55),(.73,.665),(.42,.794),(.16,.91),(.06,1)),
}
SHAPES = (*_PROFILES, 'fixture_arm', 'fixture_chain', 'fixture_drop',
          'fixture_swag', 'fixture_fall', 'fixture_swag_wire', 'fixture_fall_wire')


@lru_cache(maxsize=64)
def mesh(shape, size, draft=False):
    if shape in _PROFILES:
        profile = _PROFILES[shape]
        count = 24 if shape in ('fixture_stem','fixture_canopy') else 12
        if draft:
            profile = (*profile[:-1:2],profile[-1])
        return revolve(shape,size,profile,count if draft else count*3,draft)
    if shape == 'fixture_arm':
        return _arm(*size,draft)
    if shape == 'fixture_chain':
        return _chain(*size,draft)
    if shape == 'fixture_drop':
        n = 8 if draft else 12
        profile = ((.04,0),(.85,.24),(1,.36),(.93,.49),(.23,.95),(.12,1))
        vertices,faces = revolve(shape,size,profile,n,True)
        return vertices,faces,[False]*len(faces)
    return _strand(shape,*size,draft)


def _tube(vertices, faces, path, radius, n, loop=False, cross=False):
    """Bend round stock in the XZ plane, rotating alternate chain links."""
    off = len(vertices)
    for i,(x,z) in enumerate(path):
        a,b = path[i-1 if loop else max(0,i-1)],path[(i+1)%len(path) if loop else min(i+1,len(path)-1)]
        dx,dz = b[0]-a[0],b[1]-a[1]
        for j in range(n):
            u = radius*cos(j*tau/n)/hypot(dx,dz)
            px,py = x+u*dz,radius*sin(j*tau/n)
            vertices.append((-py,px,z-u*dx) if cross else (px,py,z-u*dx))
        if i or loop:
            p,q = off+(i-1)%len(path)*n,off+i*n
            for j in range(n):
                k = (j+1)%n
                faces.append((p+j,p+k,q+k,q+j))
    if not loop:
        for row,start in ((0,off),(-1,len(vertices)-n)):
            if n==4:
                ring = tuple(range(start,start+4))
                faces.append(ring if row else ring[::-1])
                continue
            centre = len(vertices)
            vertices.append((path[row][0],0.,path[row][1]))
            for j in range(0,n,2):
                f = (centre,start+j,start+j+1,start+(j+2)%n)
                faces.append(f if row else f[::-1])


def _arm(w,d,h,draft):
    # An S bend with a rising vertical tangent at the candle socket.
    control = ((-.5,-.12),(-.18,.31),(-.05,-.44),(.216,-.44),
               (.42,-.44),(.5,-.11),(.5,.5))
    segments = 6 if draft else 24
    path = []
    for j in (0,3):
        for i in range(0 if not j else 1,segments+1):
            t = i/segments
            coeffs = ((1-t)**3,3*t*(1-t)**2,3*t*t*(1-t),t**3)
            path.append(tuple(scale*sum(c*p[k] for c,p in zip(coeffs,control[j:j+4]))
                              for k,scale in enumerate((w,h))))
    vertices,faces = [],[]
    _tube(vertices,faces,path,d/2,8 if draft else 20)
    return vertices,faces


def _chain(w,d,h,draft):
    vertices,faces = [],[]
    count = max(1,min(80,round((h-2*d)/.062)))
    pitch = (h-2*d)/count
    n = 12 if draft else 32
    for i in range(count):
        z = (i+.5-count/2)*pitch
        path = [((w-d)*.5*cos(j*tau/n),z+(pitch+d)*.5*sin(j*tau/n)) for j in range(n)]
        _tube(vertices,faces,path,d/2,4 if draft else 10,loop=True,cross=i%2)
    return vertices,faces


def _strand(shape,w,d,h,draft):
    # Arched swags between the cups and diagonal falls from the crown.
    # The cord and the faceted beads trace the same curve at both resolutions.
    swag = 'swag' in shape
    count = (16 if swag else 24) if draft else (22 if swag else 32)
    path = []
    for i in range(count+1):
        t = i/count
        z = .5-4*t*(1-t) if swag else .5-t-.23*sin(tau*.5*t)
        path.append((w*(t-.5),h*z))
    vertices,faces = [],[]
    if shape.endswith('_wire'):
        _tube(vertices,faces,path,.0023,4 if draft else 8)
        return vertices,faces
    # Graduated beads strung along the local slope. Each pair of flat
    # facets catches a different part of the room or the luminous bulbs.
    n = 6 if draft else 10
    for i,((x,z),(u,v)) in enumerate(zip(path,path[1:])):
        length = hypot(u-x,v-z)
        c,s = (u-x)/length,(v-z)/length
        diameter = d*(1.13 if i%3==1 else .92)
        profile = ((.24,0),(1,.5),(.24,1)) if draft else (
            (.22,0),(.95,.32),(1,.5),(.95,.68),(.22,1))
        verts,quads = revolve(shape,(diameter,diameter,.93*length),profile,n,True)
        k = len(vertices)
        for a,b,q in verts:
            vertices.append(((x+u)/2+s*a+c*q,b,(z+v)/2-c*a+s*q))
        faces.extend(tuple(k+j for j in face) for face in quads)
    return vertices,faces,[False]*len(faces)


def build(m,kind,color,options):
    drop = options.get('drop',MODELS[kind][4])
    silver = '#d9edf5'

    def part(shape, pos, size, angle=0, tint=color, mat='metal'):
        m.items.append(('fixture_'+shape,pos,size,tint,mat,(0,0,360*angle/tau),0.,1.))

    def crystal(x,y,top,width,height,angle):
        pos = (x,y,top-height/2)
        part('drop',pos,(width,width,height),angle,silver,'glass')
        # A smaller, mirrored cut returns the room inside the transparent shell.
        part('drop',pos,(width*.61,width*.61,height*.86),angle+.2,silver)
        if m.detail:
            m.drum(x,y,top-.004,.012,.012,.016,color,'metal')

    part('canopy',(0,0,drop-.052),(.232,.232,.104))
    # Limit the number of links in a hall with an exceptionally high ceiling.
    start = 1.342
    end = min(start+4.8,drop-.095)
    part('chain',(0,0,(start+end)/2),(.044,.007,end-start))
    if end<drop-.095:
        m.drum(0,0,(end+drop-.095)/2,.024,.024,drop-.095-end,color,'metal')
    part('stem',(0,0,.744),(.36,.36,1.21))
    crystal(0,0,.144,.109,.144,0)
    for z,w,h in ((.566,.135,.192),(1.043,.106,.202)):
        part('drop',(0,0,z),(w,w,h),0,silver,'glass')

    for tier in (0,1):
        count = 4 if tier else 8
        reach = .404 if tier else .65
        rise = .232 if tier else .276
        root = .042 if tier else .064
        base = .869 if tier else .558
        cup = .118 if tier else .15
        for i in range(count):
            a = tau*i/count + (tau/16 if tier else 0)
            def at(r,z,angle=a):
                return r*cos(angle),r*sin(angle),z

            part('arm',at((reach+root)/2,base-rise/2),(reach-root,.025,rise),a)
            part('cup',at(reach,base+.034),(cup,cup,.08))
            m.drum(*at(reach,base+.13),.042,.042,.118,'#efe4d2','wax')
            part('bulb',at(reach,base+.233),(.057,.057,.099),a,'#ffe3ab','shade')
            if m.detail:
                for v in (.074,.181):
                    m.drum(*at(reach,base+v),.046,.046,.008,color,'metal')
                for side in (-1,1):
                    x,y,z = at(reach,base+.039)
                    crystal(x-side*.42*cup*sin(a),y+side*.42*cup*cos(a),z,.023,.091,a)
            crystal(*at(root+.716*(reach-root),base-.94*rise),.053,.143 if not tier else .107,a)
            if tier:
                continue

            # Swags join neighbouring candle cups. The diagonal drops stop
            # at the inner lip, leaving each candle clear of the chain.
            mid = a+tau/16
            span = 2*reach*sin(tau/16)
            for suffix,tint,mat in (('',silver,'glass'),('_wire',color,'metal')):
                part('swag'+suffix,at(reach*cos(tau/16),.546,mid),
                     (span,.033,.108),mid+tau/4,tint,mat)
                part('fall'+suffix,at(.37,.922),(.438,.030,.65),a,tint,mat)
            crystal(*at(reach*cos(tau/16),.495,mid),.047,.124,mid)
            crystal(*at(.141,.29,mid),.043,.152,mid)
