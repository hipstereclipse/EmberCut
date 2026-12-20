"""Shared banisters and balcony guards in local metres."""
from functools import lru_cache
from math import atan2, cos, degrees, hypot, sin, tan, tau

from room_furnishings import revolve

RAIL = ('Railing', ('Wrought iron', 'Turned wood', 'Modern steel', 'Carved marble'))
IRON, BRASS, STEEL = '#393739', '#cea461', '#a9b5b5'
MARBLE = '#e8e1d3'
SHAPES = ('rail_scroll', 'rail_knuckle', 'rail_finial', 'rail_vase',
          'rail_grip_l', 'rail_grip_r', 'rail_wire_l', 'rail_wire_r',
          'rail_tube_l', 'rail_tube_r', 'rail_coping_l', 'rail_coping_r')

_PROFILES = {
    'rail_knuckle': (
        (.5,0),(.66,.025),(.66,.099),(.5,.129),(.49,.20),(.66,.245),(.7,.28),
        (.52,.32),(.61,.36),(1,.5),(.61,.64),(.52,.68),(.7,.72),(.66,.755),
        (.49,.8),(.5,.871),(.66,.901),(.66,.975),(.5,1)),
    'rail_finial': (
        (.67,0),(.8,.039),(.78,.081),(.48,.119),(.43,.154),(.44,.206),(.62,.237),
        (.8,.294),(.97,.389),(1,.488),(.986,.541),(.942,.598),(.72,.713),
        (.48,.819),(.4,.89),(.48,.931),(.42,.957),(.29,.985),(.12,1)),
    # Turned Italian vase baluster. The broad base, bell and capital
    # survive the reduced ring count in the placement view.
    'rail_vase': (
        (1,0),(1,.056),(.90,.066),(.94,.082),(.92,.096),(.73,.115),(.52,.16),
        (.49,.19),(.62,.205),(.59,.222),(.80,.255),(.94,.293),(1,.336),
        (.95,.402),(.85,.445),(.72,.49),(.46,.562),(.35,.627),(.32,.676),
        (.32,.725),(.36,.749),(.53,.763),(.48,.782),(.45,.802),(.53,.85),
        (.64,.88),(.89,.909),(.87,.932),(.85,.946),(.86,.956),(.86,1))
}


@lru_cache(maxsize=128)
def mesh(shape, size, draft=False):
    if shape == 'rail_scroll':
        return _scroll(*size, draft)
    if shape in _PROFILES:
        outline = _PROFILES[shape]
        if draft:
            outline = (*outline[:-1:3], outline[-1])
        return revolve(shape, size, outline, 8 if draft else 32, draft)
    return _handrail(shape, *size, draft)


def _sweep(vertices, n, smooth=True, cove=False):
    """Close a strip of rings with a flat cap on each end."""
    faces = []
    for row in range(n, len(vertices), n):
        for i in range(n):
            a, b = row+i, row+(i+1)%n
            faces.append((a-n,b-n,b,a))
    flags = [smooth]*len(faces)
    for start in (0,len(vertices)-n):
        if cove:
            # Bridge across the grip instead of a fan through its undercut.
            for i in range(n//2-1):
                a,b = start+i,start+n-1-i
                face = (a,a+1,b-1,b)
                faces.append(face if start else face[::-1])
        elif n == 4:
            face = tuple(range(start,start+4))
            faces.append(face if start else face[::-1])
        else:
            centre = len(vertices)
            vertices.append(tuple(sum(v[j] for v in vertices[start:start+n])/n for j in range(3)))
            for i in range(0,n,2):
                face = (centre,start+i,start+i+1,start+(i+2)%n)
                faces.append(face if start else face[::-1])
    return vertices, faces, flags + [False]*(len(faces)-len(flags))


def _scroll(w, d, h, draft):
    """Forge an S from flat stock, winding both ends into tapering volutes."""
    length, curl = (3,15) if draft else (12,40)
    path = []
    for i in range(length):
        t = i/length
        path.append((.5*w*sin(t*tau/4), .30*h*t, 1.))
    for i in range(curl+1):
        t = i/curl
        a = t*tau*1.19
        # The radius starts tangent to the shank, then winds inwards.
        r = 1-.81*t*t*(2-t)
        path.append((.5*w*r*cos(a), h*(.30+.23*r*sin(a)), 1-.43*t+.50*t**12))
    path = [(-x,-z,s) for x,z,s in path[:0:-1]] + path
    profile = ((1,-1),(1,1),(-1,1),(-1,-1)) if draft else (
        (.76,-1),(1,-.8),(1,.8),(.76,1),(-.76,1),(-1,.8),(-1,-.8),(-.76,-1))
    vertices = []
    for i,(x,z,scale) in enumerate(path):
        a,b = path[max(0,i-1)],path[min(len(path)-1,i+1)]
        dx,dz = b[0]-a[0],b[1]-a[1]
        r = min(.0065,.038*w)*scale/hypot(dx,dz)
        for u,v in profile:
            vertices.append((x+u*r*dz,v*d/2,z-u*r*dx))
    return _sweep(vertices, len(profile), smooth=not draft)


# Radii in metres. The cove and crown of a wooden grip are cut into one
# section so that the highlight follows the banister around a helix.
_GRIP = ((.024,-.031),(.026,-.029),(.026,-.025),(.021,-.021),(.021,-.015),
         (.026,-.010),(.034,-.006),(.037,.001),(.036,.011),(.032,.018),
         (.024,.025),(.012,.029))
_COPING = ((.045,-.047),(.049,-.044),(.049,-.031),(.043,-.028),(.043,-.017),
           (.047,-.008),(.055,.002),(.057,.012),(.057,.025),(.054,.028),
           (.046,.031),(.044,.047))
_RADII = {'grip':(.037,.031), 'wire':(.005,.005), 'tube':(.025,.025), 'coping':(.057,.047)}


def _handrail(shape, run, depth, height, draft):
    _,section,turn = shape.split('_')
    radius,half = _RADII[section]
    # The part's depth includes the sagitta between adjacent balusters.
    sag = (depth-2*radius)*(1 if turn=='r' else -1)
    rise = height-2*half
    if section == 'coping' or (section == 'grip' and not draft):
        half_profile = _GRIP if section=='grip' else _COPING
        if draft:
            half_profile = (half_profile[0],half_profile[7],half_profile[8],half_profile[-1])
        profile = half_profile + tuple((-u,v) for u,v in reversed(half_profile))
    else:
        count = (6 if section=='wire' else 10) if draft else (12 if section=='wire' else 28)
        profile = tuple((radius*cos(i*tau/count),half*sin(i*tau/count)) for i in range(count))
    cuts = (2 if draft else 10) if abs(sag)>.0001 else 1
    stations = [i/cuts for i in range(cuts+1)]
    if not draft or section != 'wire':
        # Localize the influence of the flat end caps on smooth normals.
        inset = min(.001,.0002/run)
        stations[1:1] = [inset]
        stations.insert(-1,1-inset)
    vertices = []
    for t in stations:
        slope = 4*sag*(1-2*t)/run
        x,y,z = run*(t-.5),4*sag*t*(1-t),rise*(t-.5)
        for u,v in profile:
            offset = u/hypot(1,slope)
            vertices.append((x-offset*slope,y+offset,z+v))
    return _sweep(vertices,len(profile),cove=section=='coping' or (section=='grip' and not draft))


def _part(m, shape, centre, size, color, surface='metal', yaw=0):
    # Dimensional rounding lets all equal bays on a helix share the same
    # generated mesh despite tiny differences in the input coordinates.
    m.items.append((shape,centre,tuple(round(v,8) for v in size),color,surface,(0,0,yaw),0.,1.))


def _post(m, point, angle, style, color):
    x,y,z = point
    rot = (0,0,angle)
    if style == 'Modern steel':
        m.drum(x,y,z+.55,.069,.069,1.1,STEEL,'metal',bevel=.003)
        m.drum(x,y,z+.011,.112,.112,.022,STEEL,'metal')
        if m.detail:
            for v in (.054,1.079):
                m.drum(x,y,z+v,.071,.071,.009,IRON,'metal')
        return
    if style == 'Carved marble':
        m.box(x,y,z+.481,.092,.092,.962,MARBLE,'marble',.006,rot)
        for v,w,h in ((.065,.115,.13),(.166,.104,.068),(.918,.105,.064),(.97,.115,.04)):
            m.box(x,y,z+v,w,w,h,MARBLE,'marble',.004,rot)
        for level in (.132,.201,.89,.99):
            m.box(x,y,z+level,.112,.112,.012,BRASS,'metal',.002,rot)
        _part(m,'rail_finial',(x,y,z+1.048),(.107,.107,.104),BRASS)
        return
    timber = style == 'Turned wood'
    paint,mat = (color,'wood') if timber else (IRON,'metal')
    width = .085 if timber else .060
    m.box(x,y,z+.501,width,width,1.002,paint,mat,.004,rot)
    for mid,h,w in ((.081,.162,width+.016),(.992,.026,width+.024)):
        m.box(x,y,z+mid,w,w,h,paint,mat,.004,rot)
    _part(m,'rail_finial',(x,y,z+1.050),(.087,.087,.10),BRASS)
    if m.detail:
        for v,w,h in ((.015,width+.028,.03),(.163,width+.018,.01),
                      (.911,width+.007,.013),(.973,width+.018,.009)):
            m.box(x,y,z+v,w,w,h,BRASS,'metal',.002,rot)
        if timber:
            # Applied reeds running up each face of the post.
            for i in range(4):
                a = angle*tau/360+i*tau/4
                for u in (-.017,0,.017):
                    px = x+width*.5*cos(a)-u*sin(a)
                    py = y+width*.5*sin(a)+u*cos(a)
                    m.drum(px,py,z+.535,.009,.009,.685,color)
        else:
            _part(m,'rail_knuckle',(x,y,z+.517),(.102,.102,.188),BRASS)


def _baluster(m, point, angle, style, color, height=.964):
    x,y,z = point
    if style == 'Carved marble':
        # Mortise the neck into the raking stone coping below the wooden grip.
        height -= .068
        _part(m,'rail_vase',(x,y,z+height/2),(.108,.108,height),MARBLE,'marble')
        if m.detail:
            for v,w in ((.063,.108),(.205,.069),(.763,.060),(.93,.10)):
                m.drum(x,y,z+v*height,w,w,.011,BRASS,'metal',bevel=.002)
    elif style == 'Turned wood':
        _part(m,'newel',(x,y,z+height/2),(.070,.070,height),color,'wood')
        if m.detail:
            for v,w in ((.095,.074),(.458,.054),(.901,.054)):
                m.drum(x,y,z+v*height/.964,w,w,.009,BRASS,'metal',bevel=.0015)
    elif style == 'Wrought iron':
        rot = (0,0,angle)
        m.box(x,y,z+height/2,.016,.019,height,IRON,'metal',.001,rot)
        m.box(x,y,z+.020,.047,.047,.04,IRON,'metal',.003,rot)
        _part(m,'rail_knuckle',(x,y,z+height/2),(.047,.047,.113),BRASS)
        if m.detail:
            for v,w in ((.049,.038),(.107,.032),(.884,.031),(.936,.043)):
                m.box(x,y,z+v*height/.964,w,w,.018,BRASS,'metal',.002,rot)
    else:
        m.drum(x,y,z+.482,.039,.039,.964,STEEL,'metal')
        m.drum(x,y,z+.009,.072,.072,.018,STEEL,'metal')


def _grip(m, a, b, turn, style, color):
    centre = tuple((u+v)/2 for u,v in zip(a,b))
    run = hypot(b[0]-a[0],b[1]-a[1])
    rise = b[2]-a[2]
    # A parabola through each pair has the same end tangent as the
    # circular arc with this chord and turn. Reverse descending spans.
    sag = run*tan(.5*turn)/4
    yaw = degrees(atan2(b[1]-a[1],b[0]-a[0]))+(180 if rise<0 else 0)
    side = 'l' if (sag>0) != (rise<0) else 'r'

    def span(section, level, paint, material):
        radius,half = _RADII[section]
        dims = (run,2*radius+abs(sag),2*half+abs(rise))
        x,y,z = centre
        _part(m,'rail_'+section+'_'+side,(x,y,z+level),dims,paint,material,yaw)

    if style=='Modern steel':
        span('tube',.97,STEEL,'metal')
        for k in range(6):
            span('wire',.185+.134*k,STEEL,'metal')
    else:
        span('grip',.97,color,'wood')
        if style=='Carved marble':
            span('coping',.902,MARBLE,'marble')
        if m.detail:
            span('wire',.947 if style=='Carved marble' else .937,BRASS,'metal')


def _infill(m, points, i, turn, style, color, landing):
    """Support broad treads with extra spindles under the raking grip."""
    a,b = points[i],points[i+1]
    last = i==len(points)-2
    dx,dy,dz = (v-u for u,v in zip(a,b))
    run = hypot(dx,dy)
    iron = style == 'Wrought iron'
    wide = iron or style=='Carved marble'
    bay = [a]
    if run > (.385 if wide else .26) and abs(dz)<.42 and not (landing and last):
        # Move the middle foot clear of the riser onto the lower tread.
        steps = (.30,.70) if run > (.62 if wide else .41) else (.5-.04/run,)
        for t in steps:
            bend = tan(.5*turn)*t*(1-t)
            x,y = a[0]+dx*t+dy*bend,a[1]+dy*t-dx*bend
            level = b[2] if t>.5 else a[2]
            z = a[2]+dz*t
            _baluster(m,(x,y,level),degrees(atan2(dy,dx)),style,color,.964+z-level)
            bay.append((x,y,z))
    if not iron:
        return
    bay.append(b)
    for j,(p,q) in enumerate(zip(bay,bay[1:])):
        # A newel takes up more of the first and last bay than a picket.
        left = .025 if i==0 and j==0 else .004
        right = .025 if last and j==len(bay)-2 else .004
        dx,dy = q[0]-p[0],q[1]-p[1]
        width = hypot(dx,dy)-left-right
        if width >= .063:
            angle = atan2(dy,dx)
            shift = .5*(left-right)
            x,y,z = ((u+v)/2 for u,v in zip(p,q))
            centre = (x+shift*cos(angle),y+shift*sin(angle),z+.48)
            yaw = degrees(angle)+180*((i*(len(bay)-1)+j)%2)
            _part(m,'rail_scroll',centre,(width,.016,.61),IRON,yaw=yaw)


def rail(m, points, color, style, *, start=True, end=True, landing=False):
    """Uprights start at tread level or on the balcony floor.

    A rail section may curve or climb. Start a new section at a corner
    and omit the shared newel from one of the two sections.
    A spiral ends with a half step from tread centre to landing edge.
    """
    if len(points) < 2:
        return
    angles = [atan2(y2-y1,x2-x1) for (x1,y1,_),(x2,y2,_) in zip(points,points[1:])]
    turns = [atan2(sin(b-a),cos(b-a)) for a,b in zip(angles,angles[1:])] or [0.]
    turns = [turns[0],*turns,turns[-1]]
    if landing:
        turns[-2:] = (turns[-3],0.)
    modern = style == 'Modern steel'
    if start:
        _post(m,points[0],degrees(angles[0]),style,color)
    if end:
        _post(m,points[-1],degrees(angles[-1]),style,color)
    for i,point in enumerate(points[1:-1],1):
        if not modern or i%3 == 0:
            _baluster(m,point,degrees(angles[i-1]+.5*turns[i]),style,color)

    # Run one unbroken grip and set of cables along straight flights.
    rises = [(b[2]-a[2])/hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:])]
    straight = max(map(abs,turns))<1e-6 and max(rises)-min(rises)<1e-6
    if straight:
        _grip(m,points[0],points[-1],0,style,color)
    for i,(a,b) in enumerate(zip(points,points[1:])):
        turn = max(-1.,min(1.,.5*(turns[i]+turns[i+1])))
        if not straight:
            _grip(m,a,b,turn,style,color)
        if not modern:
            _infill(m,points,i,turn,style,color,landing)
