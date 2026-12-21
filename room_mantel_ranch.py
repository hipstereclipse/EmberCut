"""Low Roman-brick chimney breast with a recessed, half-height wood store."""
from math import ceil, cos, floor, radians, sin, tau
from random import Random

from room_mantel_relief import part, shade


SHAPES = ('mantel_bark','mantel_endgrain','mantel_growth')
_IRON = '#363534'


def _growth(w,d,h,phase,n):
    """Eccentric annual rings across the split sapwood."""
    v,f = [],[]
    for radius in (.084,.136,.184,.227):
        start = len(v)
        for i in range(n):
            a = tau*i/n
            r = radius*(1+.065*sin(3*a+phase)+.031*cos(5*a-phase))
            for t,y in ((-.004,-.5),(.004,-.5),(.004,.5),(-.004,.5)):
                v.append((w*((r+t)*cos(a)-.021),d*y,h*((r+t)*sin(a)-.015)))
            for j in range(4):
                u,v1 = start+4*i+j,start+4*i+(j+1)%4
                k = 4 if i<n-1 else 4-4*n
                f.append((u,v1,v1+k,u+k))
    return v,f,[False]*len(f)


def mesh(shape,size,draft=False):
    """Turn a checked billet and its sawn face from one irregular section.
    In local space the axis of the billet is Y and the saw cut faces -Y.
    """
    w,d,h = size
    phase = w*893+h*438
    n = 20 if draft else 52
    if shape=='mantel_growth':
        return _growth(w,d,h,phase,n)
    bark = shape=='mantel_bark'
    # Some pieces are quartered, others have a single broad split face.
    split = .37+.09*sin(2*phase)
    other = .41+.1*cos(phase)
    points,faces = [],[]
    for ring in range(5 if bark else 2):
        t = ring/(4 if bark else 1)
        for i in range(n):
            a = tau*i/n
            r = .465+.023*sin(3*a+phase)+.013*cos(5*a-phase)+.015*cos(11*a-2*t)
            r = min(r, split/max(.01,sin(a)),other/max(.01,cos(a)))
            if not bark:
                # The gap exposes the dark split beneath the sapwood.
                r -= .19*max(0,cos(a-phase))**740+.144*max(0,cos(a+phase+2))**500
                r *= .91
            points.append((w*r*cos(a),d*(t-.5),h*r*sin(a)))
            if ring:
                j,k = ring*n+i,ring*n+(i+1)%n
                faces.extend(((j-n,j,k),(j-n,k,k-n)))
    smooth = [bark]*len(faces)
    for start,front in ((0,True),(len(points)-n,False)):
        centre = len(points)
        points.append((0,-d/2 if front else d/2,0))
        for i in range(n):
            face = (centre,start+i,start+(i+1)%n)
            faces.append(face if front else face[::-1])
            smooth.append(False)
    return points,faces,smooth


def _rest(pile, target, width, height, angle):
    """Lower each log onto a millimetre profile of the stack. Let it roll
    up to 18 mm each way to settle into a neighbouring hollow."""
    points = mesh('mantel_bark',(width,.4,height),True)[0][:20]
    ca,sa = cos(radians(angle)),sin(radians(angle))
    edge = [(1000*(x*ca+z*sa),z*ca-x*sa) for x,y,z in points]
    bottom,top = {},{}
    for (x,z),(u,v) in zip(edge,edge[1:]+edge[:1]):
        if u==x:
            continue
        for t in range(ceil(min(u,x)),floor(max(u,x))+1):
            h = z+(v-z)*(t-x)/(u-x)
            bottom[t] = min(bottom.get(t,h),h)
            top[t] = max(top.get(t,h),h)
    centre = round(target*1000)
    low = max(815-min(bottom),centre-18)
    high = min(1288-max(bottom),centre+18)
    z,_,x = min((max(pile[j+t]-y for t,y in bottom.items()),abs(j-centre),j)
                for j in range(low,high+1))
    if z+max(top.values())>.807:
        return None
    for t,y in top.items():
        pile[x+t] = z+y
    return x/1000,z


def _woodpile(m):
    """Staggered courses of seasoned hardwood rest on a raised steel tray."""
    rng = Random(713)
    pile = {x:.156 for x in range(815,1289)}
    for count in (4,3,4,3,4,3,4):
        for col in range(count):
            target = 1.052 + (col-(count-1)/2)*.119
            front = rng.uniform(-.234,-.151)
            length = rng.uniform(.387,.44)
            angle = rng.uniform(-175,175)
            width = rng.uniform(.105,.121)
            height = rng.uniform(.105,.119)
            rest = _rest(pile,target,width,height,angle)
            if rest is None:
                continue
            x,z = rest
            rot = (0,angle,0)
            bark = rng.choice(('#493a2e','#4f4037','#443326','#654e3a','#4e3d2d'))
            wood = rng.choice(('#ad8152','#b48e67','#946b40','#aa8355','#c29b6b'))
            part(m,'mantel_bark',(x,front+length/2,z),(width,length,height),bark,'wood',rot)
            # Use a fine, non-directional pore texture between the annual rings.
            part(m,'mantel_endgrain',(x,front+.001,z),(width,.004,height),wood,'concrete',rot)
            part(m,'mantel_growth',(x,front-.001,z),(width,.0006,height),shade(wood,.8),'concrete',rot)


def _brickwork(m,c):
    """Recess the horizontal rake joints. Wrap the long thin courses
    around both ends of the chimney and the outside of the log store."""
    rng = Random(576)
    clay = [shade(c,s) for s in (.78,.85,.89,.95,.97,1.02,1.06)]
    pitch = (1.258-.09)/22
    mortar = '#776050'
    for a,b in ((-.874,-.539),(.539,.799)):
        m.box((a+b)/2,.072,.493,b-a,.602,.806,mortar,'concrete')
    m.box(-.037,.072,1.074,1.673,.602,.368,mortar,'concrete')
    m.box(1.35,.072,.463,.094,.602,.746,mortar,'concrete')
    for i in range(22):
        z = .09+pitch*(i+.5)
        # First and last returns meet the turned header of the same course.
        seam = -.091 if i%2 else -.171
        for side,x in ((-1,-.825),(1,.75),(1,1.35)):
            if x>1 and i>=14:
                continue
            mid = seam+(.311 if i%2 else .23)
            for a,b in ((seam,mid),(mid,.375)):
                part(m,'mantel_stock',(x,(a+b)/2,z),(b-a-.003,.108,pitch-.007),
                     rng.choice(clay),'fireclay',(0,0,side*90))
        if i<15:
            runs = [(-.878,-.539),(.539,.804)]
            if i<14:
                runs.append((1.299,1.404))
        else:
            runs = [(-.878,.804)]
        for a,b in runs:
            x = a
            while x<b-.001:
                length = .184 if x==a and i%2 else .366
                if b-x<length+.084:
                    length = b-x
                front = rng.uniform(-.25,-.241)
                part(m,'mantel_stock',(x+length/2,(front+seam)/2,z),
                     (length-.003,seam-front,pitch-.007),rng.choice(clay),'fireclay')
                x += length


def ranch(m,c):
    """A cantilevered walnut shelf over a blackened steel firebox. The
    lower hearth extends to a built-in log bin capped by a honed stone seat.
    """
    _brickwork(m,c)
    # A narrow folded return catches sidelight along the dark jambs.
    for side in (-1,1):
        m.box(side*.553,-.212,.513,.061,.112,.843,_IRON,'metal',.003)
        m.box(side*.533,-.26,.51,.016,.047,.836,'#494641','metal',.002)
    m.box(0,-.212,.909,1.166,.113,.052,_IRON,'metal',.003)
    m.box(0,-.262,.892,1.082,.042,.018,'#494641','metal',.002)
    m.box(-.038,-.245,1.246,1.688,.062,.024,_IRON,'metal',.003)
    # Continuous recessed liner, open to the room at the front.
    m.box(1.051,.342,.488,.516,.061,.7,'#262321','slate')
    for x in (.805,1.298):
        m.box(x,.038,.49,.014,.59,.694,_IRON,'metal',.002)
    m.box(1.051,.036,.123,.51,.619,.066,_IRON,'metal',.004)
    m.box(1.051,.048,.829,.508,.623,.028,_IRON,'metal',.002)
    m.box(1.107,.036,.868,.614,.672,.062,'#867f73','limestone',.005)
    _woodpile(m)
    return '#694b35','wood'
