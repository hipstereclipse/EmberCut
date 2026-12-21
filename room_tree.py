"""A dressed fir in local metres. Each layer can be changed independently."""
from math import atan2, cos, cosh, degrees, hypot, sin, sqrt, tau
from random import Random

MODELS = {'tree': ('Christmas tree', 'Christmas', 1.46, 1.46, 2.42, '#265540')}
LIGHTS = {'tree': ((0, -.43, 1.25), 6, '#ffd292', .46)}

_GOLD = '#efb94c'
_SILVER = '#d6e6f0'
_RED = '#b81830'
_CREAM = '#ffebc2'
_PALETTES = {
    'Ruby & gold': (_RED, _GOLD, '#df302f', _CREAM),
    'Frost & silver': ('#5889c3', _SILVER, '#9cdbe8', '#eeeef9'),
    'Woodland': ('#975131', '#d79752', '#83944a', _CREAM),
    'Rose & copper': ('#e79889', '#c26542', '#f5d6bb', '#bc5165'),
    'Jewel tones': ('#692d97', '#d21666', '#149b9d', '#2d5acc'),
}
_BULBS = {
    'Warm white': ('#fff0bc',),
    'Candlelight': ('#ffb445',),
    'Ice blue': ('#99eaff',),
    'Multicolor': ('#ff413c', '#52de88', '#ffca46', '#4d98ff', '#fe7ac4'),
}
OPTIONS = {
    'ornaments': ('Ornaments', (*_PALETTES, 'None')),
    'lights': ('Lights', (*_BULBS, 'Off')),
    'garland': ('Garland', ('Gold beads', 'Silver beads', 'Velvet ribbon', 'Popcorn', 'None')),
    'topper': ('Topper', ('Gold star', 'Silver star', 'Bow', 'Finial', 'None')),
    'skirt': ('Tree skirt', ('Crimson', 'Ivory', 'Tartan', 'None')),
    'gifts': ('Gifts', ('Wrapped', 'Kraft paper', 'None')),
}


SHAPES = ('fairy_light', 'festoon_wire', 'festoon_velvet', 'festoon_popcorn',
          'festoon_beads', 'drop_glass', 'ornament_cap', 'gilt_tracery',
          'star_fold', 'tree_skirt', 'skirt_hem', 'plaid_band', 'plaid_line')


def _star(w,d,h):
    """Two stamped metal shells folded on alternating ridges and valleys."""
    verts = [(0,-.5*d,0),(0,.5*d,0)]
    faces = []
    for i in range(10):
        a = i*tau/10
        r = .5 if i%2==0 else .214
        verts.append((w*r*sin(a),0,h*r*cos(a)))
        j,k = 2+i,2+(i+1)%10
        faces.extend(((0,k,j),(1,j,k)))
    return verts,faces,[False]*len(faces)


def _glass(shape,w,d,h,draft):
    from room_furnishings import revolve
    if shape=='fairy_light':
        profile = ((.23,0),(.81,.15),(1,.36),(.96,.63),(.62,.97),(.47,1))
        return revolve(shape,(w,d,h),profile,6 if draft else 12,draft)
    if shape=='drop_glass':
        profile = ((.05,0),(.23,.04),(.21,.118),(.31,.17),(.57,.239),
                   (.83,.31),(.97,.41),(1,.48),(.98,.533),(.85,.642),
                   (.67,.69),(.39,.749),(.29,.815),(.47,.84),(.5,.89),
                   (.41,.94),(.16,.96),(.17,1))
        return revolve(shape,(w,d,h),profile,12 if draft else 48,draft)
    # Scalloped metal crowns with a rolled shoulder, pinched into flutes.
    profile = ((1,0),(.93,.74),(.6,1)) if draft else (
        (1,0),(.936,.43),(.98,.59),(.984,.69),(.933,.725),
        (.917,.85),(.782,.946),(.683,.99),(.48,1))
    n = 12 if draft else 60
    points,faces = revolve(shape,(w,d,h),profile,n,draft)
    for i,(x,y,z) in enumerate(points):
        a = tau*i/n
        r = 1+.055*cos(12*a)
        points[i] = x*r,y*r,z+.113*h*cos(12*a)*max(0,-2*z/h)**3
    # Split the two circular caps into fans. Pairing adjacent sectors
    # across a scallop would invert the short triangles at the rim.
    sides = [(a,b,c) for a,b,c,d in faces[:-n]]+[(a,c,d) for a,b,c,d in faces[:-n]]
    for j in range(n):
        k = (j+1)%n
        base = len(points)-n-2
        sides.append((len(points)-2,k,j))
        sides.append((len(points)-1,base+j,base+k))
    return points,sides


def _tracery(w,d,h,draft):
    """Fine gilded bands and a festoon pressed against the glass."""
    verts,faces = [],[]
    n = 80 if draft else 216
    for j in range(1 if draft else 4):
        for i in range(n+1):
            a = tau*i/n
            z = (.066*cos(9*a),.128,-.128,-.066*cos(9*a))[j]
            for side in (-1,1):
                t = z+side*(.014 if draft else .009)
                r = sqrt(.25-t*t)+.003
                verts.append((w*r*cos(a),d*r*sin(a),h*t))
            k = len(verts)
            if i:
                faces.append((k-4,k-2,k-1,k-3))
    return verts,faces


def _strand(radius,loops,sag,t):
    # Individual spans are clipped at different heights and vary slightly
    # in arc length. The catenary turns sharply only where it is supported.
    a = tau*t
    a += (tau/loops)*(.092*sin(2*a)+.061*sin(3*a))
    u = (t*loops)%1
    dip = (cosh(1.25)-cosh(1.25*(2*u-1)))/(cosh(1.25)-1)
    r = radius*(.941+.088*dip+.027*cos(3*a))
    slack = sag*(.95+.12*cos(3*a)+.047*sin(5*a))
    return r*cos(a),r*sin(a),-.016*sin(2*a)-.008*sin(5*a)-slack*dip


def _festoon(shape,w,d,h,draft):
    """One continuous drape per tier. Wire, ribbon, beads and lamp sockets
    use the identical 3D centreline, including the offsets between loops."""
    from room_seasonal import _sweep
    radius = w/2
    loops = round(3+radius*8)
    verts,faces,rows = [],[],[]
    if shape in ('festoon_beads','festoon_popcorn'):
        popped = shape=='festoon_popcorn'
        n = 5 if draft else 10
        count = round((tau*radius+.70*loops*h)/(.024 if popped else .019))
        size = .015 if popped else .009
        # Interpolate by arc length so downhill beads stay in contact.
        path = [_strand(radius,loops,h,i/(count*3)) for i in range(3*count+1)]
        lengths = [0.]
        for p,q in zip(path,path[1:]):
            lengths.append(lengths[-1]+hypot(*(b-a for a,b in zip(p,q))))
        k = 0
        for i in range(count):
            distance = i*lengths[-1]/count
            while lengths[k+1]<distance:
                k += 1
            t = (distance-lengths[k])/(lengths[k+1]-lengths[k])
            x,y,z = _strand(radius,loops,h,(k+t)/(count*3))
            rows = []
            m = 3 if draft else 6
            for j in range(m):
                angle = (j/(m-1)-.5)*2.55
                row = []
                for p in range(n):
                    a = tau*p/n
                    r = size*(1+.22*cos(3*a+2*j+i)) if popped else size
                    row.append((x+r*cos(a)*cos(angle),y+r*sin(a)*cos(angle),z+r*sin(angle)))
                rows.append(row)
            _sweep(verts,faces,rows)
    else:
        ribbon = shape=='festoon_velvet'
        n = loops*(12 if draft else 36)
        for i in range(n):
            t = i/n
            x,y,z = _strand(radius,loops,h,t)
            a = atan2(y,x)
            if ribbon:
                twist = .28*sin(3*a)+.17*sin(17*a)
                profile = ((-.001,-.022),(.001,-.022),(.001,.022),(-.001,.022))
                section = ((r*cos(twist)+u*sin(twist),u*cos(twist)-r*sin(twist)) for r,u in profile)
            else:
                count = 4 if draft else 7
                section = ((.0019*cos(j*tau/count),.0019*sin(j*tau/count)) for j in range(count))
            rows.append([(x+r*cos(a),y+r*sin(a),z+u) for r,u in section][::-1])
        _sweep(verts,faces,rows,True)
    return verts,faces


def _cloth(shape,w,d,h,draft):
    """Soft radial pleats, a rolled hem and tartan bands sewn onto the folds."""
    verts,faces = [],[]
    def height(x,y):
        a = atan2(y,x)
        r = hypot(x,y)
        waves = .007*(.38+.62*r)*sin(18*a+5*r)**2+.003*sin(11*a+r*3)
        return .009+waves*min(1.,r/.16)+.038*max(0,1-r/.27)**2
    def strip(rows):
        for j,row in enumerate(rows):
            k = len(verts)
            n = len(row)
            verts.extend(row)
            if j:
                for i in range(k,k+n-1):
                    faces.append((i-n,i-n+1,i+1,i))
    if shape in ('tree_skirt','skirt_hem'):
        hem = shape=='skirt_hem'
        n = 96 if draft else 288
        path = []
        for j in range(n+1):
            a = j*tau/n
            c,s = cos(a),sin(a)
            edge = w/2-.009*sin(7*a)**2
            if hem:
                profile = ((edge-.023,.001),(edge-.018,.005),(edge,.004),(edge+.002,0),(edge,-.006))
            else:
                profile = [(.12+(edge-.12)*t,0) for t in (0,.072,.18,.3,.5,.7,.9,1)]
            path.append([(c*r,s*r,height(c*r,s*r)+z-h/2) for r,z in profile])
        strip(path)
    else:
        thread = shape=='plaid_line'
        for side in (False,True):
            for j in range(-5,6):
                width = .0022 if thread else .021
                x = .12*j
                reach = sqrt(.68**2-(abs(x)+width)**2)
                rows = []
                n = 64 if draft else 136
                for i in range(n+1):
                    y = (2*i/n-1)*reach
                    row = []
                    for u in (-width,0,width):
                        p,q = (y,-x-u) if side else (x+u,y)
                        offset = (.0032 if thread else .001)+.00075*side
                        row.append((p,q,height(p,q)+offset-h/2))
                    rows.append(row)
                strip(rows)
    return verts,faces


def mesh(shape,size,draft=False):
    if shape=='star_fold':
        return _star(*size)
    if shape=='gilt_tracery':
        return _tracery(*size,draft)
    if shape.startswith('festoon_'):
        return _festoon(shape,*size,draft)
    if shape in ('tree_skirt','skirt_hem','plaid_band','plaid_line'):
        return _cloth(shape,*size,draft)
    return _glass(shape,*size,draft)


def _branches(m,color,top):
    """Stagger arched whorls up to a short upright leader, retaining actual
    endpoints so hooks meet the tips even when their pitch changes."""
    from room_models import _form
    rng = Random(83)
    rgb = bytes.fromhex(color[1:])
    tones = ['#'+bytes(min(255,round(c*f)) for c in rgb).hex()
             for f in (.68,.87,1.,1.16,1.33)]
    m.drum(0,0,top/2,.105,.105,top,'#624229','wood',.086)
    _form(m,'bough',(0,0,top-.124),(.04,.072,.204),tones[2],'leaf',(0,0,55))
    for i in range(17):
        a = tau*i*.382
        r = .163-.0079*i
        lift = .024+.004*i
        z = top-.375+.018*i
        _form(m,'bough',(.5*r*cos(a),.5*r*sin(a),z+.5*lift),
              (.056,.117,hypot(r,lift)),tones[2+i%2],'leaf',
              (0,degrees(atan2(r,lift)),degrees(a)))
    for level in range(13):
        t = level/12
        radius = .654-.546*t**1.18
        z = .412+(top-.625)*t
        count = 17-level
        tips = []
        for i in range(count):
            a = 2.408*level+tau*(i+rng.uniform(-.21,.21))/count
            # Two lengths per whorl allow instancing across the whole tree.
            length = radius*(.936 if i%3==1 else 1.035)
            pitch = .31-.31*t*t+rng.uniform(-.12,.11)
            r = length*cos(pitch)
            slope = length*sin(pitch)
            height = z+rng.uniform(-.048,.057)
            x,y = r*cos(a),r*sin(a)
            size = (.047+.211*length,.097+.49*length,length)
            rot = (0,90+degrees(pitch),degrees(a))
            _form(m,'bough',(x/2,y/2,height+slope/2),size,
                  tones[rng.choice((1,2,2,3,4))],'leaf',rot)
            tips.append((x,y,height))
        yield level,radius,z,tips


def _ornaments(m,tips,level,palette,previous):
    from room_models import _form
    cap = _SILVER if _SILVER in palette else _GOLD
    count = round(len(tips)/2.5)
    # Distribute hooks in the gaps between ornaments on the last whorl.
    # This also keeps long drops away from glass on the branches below.
    selected = []
    for j in range(count):
        candidates = [tips[i] for i in range(j*len(tips)//count,(j+1)*len(tips)//count)]
        def clearance(tip):
            x,y,z = tip
            separation = min((hypot(x-p,y-q) for p,q,_ in previous),default=1.)
            gap = min((hypot(x-p,y-q) for p,q,_ in selected),default=1.)
            return min(separation,.6*gap)+.15*hypot(x,y)
        x,y,z = max(candidates,key=clearance)
        selected.append((x,y,z))
        hook = (x,y,z)
        length = hypot(x,y)
        x += .004*x/length
        y += .004*y/length
        index = level*7+j+level//3
        w = (.082,.073,.087,.081)[index%4]*(1. if level<8 else .74 if level<11 else .54)
        drop = index%5==0 and level>1
        h = w*(1.67 if drop else 1.)
        center = z-.031-h/2
        tint = palette[index%4]
        if drop:
            _form(m,'drop_glass',(x,y,center),(w,w,h),tint,'bauble')
        else:
            m.oval(x,y,center,w,w,h,tint,'bauble')
            if index%3==1:
                _form(m,'gilt_tracery',(x,y,center),(w,w,h),cap,'metal')
        m.rod(hook,(x,y,z-.019),.0034,cap,'metal')
        _form(m,'ornament_cap',(x,y,z-.026),(.021,.021,.014),cap,'metal')
        if m.detail:
            m.drum(x,y,z-.02,.016,.016,.002,cap,'metal')
    return selected


def _swag(m,level,radius,height,garland,lights):
    from room_models import _form
    if garland=='None' and lights=='Off':
        return
    color = {'Gold beads':_GOLD,'Silver beads':_SILVER,'Velvet ribbon':_RED,
             'Popcorn':_CREAM,'None':'#203628'}[garland]
    bulbs = _BULBS.get(lights)
    loops = round(3+radius*8)
    sag = .068+.12*radius
    twist = .83*level
    origin = (0,0,height+.036)
    rot = (0,0,degrees(twist))
    size = (2*radius,2*radius,sag)
    _form(m,'festoon_wire',origin,size,'#233829' if bulbs else color,'fabric',rot)
    if garland!='None':
        shape,family = {'Velvet ribbon':('festoon_velvet','velvet'),
                        'Popcorn':('festoon_popcorn','boucle')}.get(garland,('festoon_beads','metal'))
        _form(m,shape,origin,size,color,family,rot)
    if bulbs:
        count = loops*(2 if garland=='None' else 4)
        for i in range(count):
            x,y,z = _strand(radius,loops,sag,i/count)
            x,y = x*cos(twist)-y*sin(twist),x*sin(twist)+y*cos(twist)
            z += origin[2]
            tint = bulbs[(i+level)%len(bulbs)]
            _form(m,'fairy_light',(x,y,z-.017),(.017,.017,.022),tint,'shade')
            if m.detail:
                m.drum(x,y,z-.004,.011,.011,.012,'#253722','paint',.79)


def _topper(m,style):
    from room_models import _form
    if style=='None':
        return
    tint = _SILVER if style=='Silver star' else _GOLD
    m.drum(0,0,2.176,.037,.037,.128,tint,'metal',.7)
    if style=='Bow':
        from room_evergreen import bow
        bow(m,0,0,2.295,_RED,1.62)
    elif style=='Finial':
        _form(m,'drop_glass',(0,0,2.296),(.144,.144,.248),_RED,'bauble',(180,0,0))
        for z,r in ((2.191,.057),(2.248,.109),(2.339,.108),(2.389,.032)):
            m.drum(0,0,z,r,r,.007,tint,'metal')
    else:
        _form(m,'star_fold',(0,0,2.273),(.293,.079,.293),tint,'metal')
        for i in range(5):
            a = tau*(i+.5)/5
            m.drum(.076*sin(a),0,2.273+.076*cos(a),.016,.014,.081,tint,'metal',
                   .09,.001,(0,degrees(a),0))
        m.oval(0,-.039,2.273,.054,.024,.054,tint,'bauble')
        if m.detail:
            for i in range(5):
                a = tau*i/5
                for j in range(6):
                    r = .033+j*.013
                    m.oval(r*sin(a),-.04*(1-r/.147),2.273+r*cos(a),
                           .007,.007,.007,'#ffdc83','bauble')


def _base(m,skirt,gifts,palette):
    from room_models import _form
    m.drum(0,0,.123,.26,.26,.246,'#695037','wood',1.25)
    for z in (.043,.192):
        m.drum(0,0,z,.27+.27*z,.27+.27*z,.018,'#403730','metal')
    if skirt!='None':
        tint = _CREAM if skirt=='Ivory' else '#922138'
        _form(m,'tree_skirt',(0,0,.025),(1.44,1.44,.05),tint,'velvet')
        _form(m,'skirt_hem',(0,0,.025),(1.44,1.44,.05),palette[1],'satin')
        if skirt=='Tartan':
            for shape,c in (('plaid_band','#1f4942'),('plaid_line',_GOLD)):
                _form(m,shape,(0,0,.025),(1.38,1.38,.05),c,'weave')
    if gifts=='None':
        return
    from room_keepsakes import parcel
    bottom = .016 if skirt!='None' else 0
    for i,(x,y,w,d,h,a) in enumerate(((-.33,-.39,.305,.232,.18,-12),
                                      (.024,-.487,.281,.252,.236,6),
                                      (.371,-.334,.236,.217,.145,23),
                                      (.177,.447,.331,.242,.219,14))):
        paint = '#b88c59' if gifts=='Kraft paper' else palette[i]
        ribbon = palette[0] if i%2 else palette[1]
        parcel(m,x,y,bottom,w,d,h,a,paint,ribbon,i)


def build(m,kind,color,options):
    settings = {key: options.get(key,values[0]) for key,(_,values) in OPTIONS.items()}
    palette = _PALETTES.get(settings['ornaments'])
    _base(m,settings['skirt'],settings['gifts'],palette or _PALETTES['Ruby & gold'])
    _topper(m,settings['topper'])
    top = 2.397 if settings['topper']=='None' else 2.175
    previous = []
    for level,radius,height,tips in _branches(m,color,top):
        if level%2 and level<12:
            _swag(m,level,radius,height,settings['garland'],settings['lights'])
        elif level>0:
            _swag(m,level,radius*.91,height,'None',settings['lights'])
        if palette and level>0:
            previous = _ornaments(m,tips,level,palette,previous)
