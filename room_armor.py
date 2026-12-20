"""Plate harness on its stand, facing -Y.

Dimensions at the forge are millimetres. Each plate is a stack of sections
through an anatomical landmark. The two renderers share these sections. The
placement mesh omits fine chasing and uses fewer points around a section.
"""
from functools import lru_cache
from math import cos, sin, tau


# Combine the pieces of each finish into one part. This keeps hundreds of
# lames, rivets and flutes from becoming hundreds of objects per suit.
_FINISHES = {
    'plate': (None, 'metal'),
    'blued': ('#4b535a', 'metal'),
    'burnished': ('#d3d8da', 'metal'),
    'latten': ('#b18a4c', 'metal'),
    'lining': ('#271e1d', 'fabric'),
    'strap': ('#472e22', 'leather'),
    'enamel': ('#233944', 'ceramic'),
}
SHAPES = tuple(_FINISHES)


class _Forge:
    def __init__(self, draft):
        self.draft = draft
        self.groups = {key: ([], [], []) for key in SHAPES}

    def solid(self, key, rings, smooth=True):
        """Join counterclockwise sections. End caps have flat normals."""
        vertices, faces, flags = self.groups[key]
        first = len(vertices)
        n = len(rings[0])
        for row in rings:
            i = len(vertices)
            vertices.extend(row)
            if i == first:
                continue
            for j in range(n):
                a, b = i+j, i+(j+1)%n
                if self.draft:
                    faces.extend(((a-n, b-n, b), (a-n, b, a)))
                else:
                    faces.append((a-n, b-n, b, a))
                    flags.append(smooth)
        for cap in (tuple(reversed(range(first, first+n))), tuple(range(i, i+n))):
            if self.draft:
                for j in range(2, n):
                    faces.append((cap[0], cap[j-1], cap[j]))
            else:
                faces.append(cap)
                flags.append(False)

    def form(self, key, sections, *, peak=0, fall=0, tilt=0, sides=12, flutes=0):
        """Sections (x, y, z, half-width, half-depth), with a medial ridge,
        dipped front and optional chased channels following the taper.
        """
        n = sides if self.draft else max(12, sides*2, flutes*8)
        rings = []
        for x,y,z,w,d in sections:
            ring = []
            for i in range(n):
                a = tau*i/n
                u,v = sin(a), cos(a)
                front = max(0., v)
                r = 1.
                if flutes and not self.draft:
                    r -= (1-cos(flutes*a))**2*.004
                spine = peak*(1-abs(u))**4 * front
                ring.append((x+w*u*r, y-d*(v*r+spine), z+tilt*u-fall*front**3))
            rings.append(ring)
        self.solid(key, rings)

    def band(self, key, section, height, **shape):
        """Roll a narrow edge around a section without a gap at the back."""
        x,y,z,w,d = section
        self.form(key, [(x,y,z-height/2,w,d),(x,y,z+height/2,w,d)], **shape)

    def stud(self, key, x,y,z, r=4):
        if not self.draft or r >= 8:
            self.form(key, [(x,y,z+r*h,r*w,r*w) for h,w in
                             ((-.82,.55), (0,1), (.82,.55))], sides=6)


def _head(f):
    # Close helmet. The ocular slit sits in a dark recess between the
    # overhanging brow of the visor and the projecting upper bevor.
    f.form('lining', [(0,4,1718,83,87), (0,-4,1830,108,123),
                       (0,-6,1909,117,129), (0,10,1939,105,110)])
    f.form('plate', [(0,24,1761,77,93), (0,30,1846,115,125),
                     (0,23,1923,121,139), (0,23,1967,112,129),
                     (0,22,2002,88,102), (0,22,2022,51,62), (0,21,2029,18,23)],
           sides=24)
    # Forged comb following the skull from brow to nape.
    f.form('blued', [(0,119,1866,7,46), (0,49,1932,11,120), (0,20,1971,11,142),
                     (0,20,2011,9,113), (0,21,2038,7,71), (0,21,2050,5,22)])
    f.form('plate', [(0,-15,1902,130,144), (0,-16,1909,130,145),
                     (0,-4,1922,126,139), (0,12,1949,118,128),
                     (0,16,1969,112,124)], peak=.14, fall=5, sides=24)
    f.form('blued', [(0,-15,1898,129,143), (0,-15,1902,131,145)], peak=.14, fall=5, sides=24)
    f.form('plate', [(0,-4,1749,89,101), (0,-8,1763,99,121),
                     (0,-16,1790,109,133), (0,-23,1850,119,143),
                     (0,-22,1878,122,138)], peak=.16, sides=24)
    f.band('burnished', (0,-22,1879,123,139), 4, peak=.16, sides=24)
    # Bevor seam, visor pivots and the two banks of narrow breathing slots.
    f.band('blued', (0,-16,1792,110,134), 6, peak=.16, sides=24)
    for s in (-1, 1):
        for j in range(5):
            a = .18+j*.162
            u,v = sin(a),cos(a)
            depth = v+.16*v*(1-u)**4
            f.form('lining', [(s*w*u,y-d*depth,z,r,r) for w,d,y,z,r in
                    ((113,137,-19,1811,1.5), (114,138,-20,1816,3.8),
                     (119,143,-23,1850,3.8), (120,142,-23,1855,1.5))], sides=4)
        f.form('blued', [(s*118,-12,1875,6,11), (s*125,-12,1902,11,24),
                         (s*116,-12,1928,8,13)], sides=8)
        f.stud('latten',s*130,-12,1902,9)
        for j in range(6):
            a = .15 + j*.23
            u,v = sin(a), cos(a)
            f.stud('latten',s*109*u,-15-132*v*(1+.16*(1-u)**4),1787,3)


def _cuirass(f):
    # A swept waist and a central arris, broad across the upper chest with
    # scooped arm openings. Flutes follow the changing circumference.
    f.form('plate', [(0,10,1240,161,127), (0,8,1283,160,133),
                     (0,7,1320,167,142), (0,7,1416,196,165),
                     (0,5,1480,211,175), (0,7,1532,216,164),
                     (0,11,1610,208,138), (0,14,1668,201,118),
                     (0,14,1693,153,109)], peak=.11, fall=21, sides=24, flutes=32)
    # The gorget's nesting lames rise to a close-fitting neck.
    for i in range(3):
        z, w, d = 1660+i*29, (190,149,116)[i], (147,126,109)[i]
        f.form('plate', [(0,5,z,w,d), (0,5,z+37,w-(37-10*i),d-16)],
               fall=32-i*10, peak=.065, sides=20)
        f.band('blued', (0,5,z,w+1,d+1), 6, fall=32-i*10, peak=.065, sides=20)
        if not f.draft:
            f.band('latten', (0,5,z+6,w-4,d-1), 3, fall=32-i*10, peak=.065, sides=20)
    # Articulated fauld and a narrow leather girdle at the natural waist.
    f.form('lining', [(0,15,1018,208,130), (0,15,1160,204,138), (0,9,1267,153,121)])
    for i in range(3):
        z, w, d = 1125+i*41, 222-19*i, 169-12*i
        f.form('plate', [(0,5,z,w,d), (0,6,z+51,w-24,d-18)], peak=.06, fall=11, sides=20)
        f.band('blued', (0,5,z,w+1,d+1), 7, peak=.06, fall=11, sides=20)
    f.band('strap', (0,7,1250,171,144), 36, peak=.08, sides=20)
    for i in range(7):
        a = .225+i*.193
        for s in (-1, 1):
            f.stud('latten', s*171*sin(a),7-144*cos(a)*(1+.08*(1-sin(a))**4),1250)


def _leg(f, s):
    # Weight on the right leg, left foot stepped slightly forward, with
    # the toes turned out independently of the shin.
    y = 15-26*s
    x = s*(144+13*s)
    def foot(z, dy, w, d):
        return x-s*dy*.24,y+dy,z,w,d
    # Build the sole along the foot's long axis. A lateral shift on each
    # station keeps the instep and articulated toes on the same line.
    def sole(z, width):
        ring = []
        for i in range(20):
            a = i*tau/20
            dy = -69-155*cos(a)
            ring.append((x-s*dy*.24+width*sin(a), y+dy, z))
        return ring
    f.solid('strap', [sole(160,59),sole(169,60),sole(179,60)])
    f.form('plate', [foot(175,-3,60,88),foot(221,1,57,77),foot(269,1,49,67)])
    for i in range(5):
        w, h = (48,59,63,63,59)[i], 202+5*i+i*i*2
        dy = -181+i*34
        f.form('plate', [foot(176,dy,w,47),foot(h,dy,w*.96,48),
                         foot(h+8,dy+5,w*.75,43)], fall=7, sides=12)
        f.band('blued',foot(h,dy,w*.97,49),4,fall=7)
    # Narrow ankle, asymmetric calf swell, flared lip below the knee.
    f.form('plate', [(x,y,242,56,74), (x,y,283,49,62), (x,y+4,339,48,57),
                     (s*139,y+11,420,58,68), (s*130,y+10,512,73,87),
                     (s*126,y+6,565,71,87), (s*125,y,625,66,77)], peak=.13, sides=16)
    f.band('blued',(x,y,245,57,75),9,peak=.13,sides=16)
    # Poleyn, overlapping knee lames and the fan protecting the outer tendon.
    f.form('lining', [(s*125,y,595,65,74), (s*120,y,705,69,80), (s*118,y,791,66,78)])
    for z,w,d in ((600,73,86),(639,79,91),(725,82,93),(759,83,95)):
        f.form('plate', [(s*122,y-5,z,w,d), (s*122,y-5,z+32,w-4,d-5)], peak=.1, fall=12)
        f.band('blued',(s*122,y-5,z,w,d),6,peak=.1,fall=12)
    f.form('plate', [(s*122,y-30,635,64,66), (s*122,y-25,672,82,87),
                     (s*122,y-23,700,85,83), (s*122,y-21,735,73,72)], peak=.13, fall=7)
    f.form('plate', [(s*185,y+2,607,7,37), (s*196,y+5,656,13,88),
                     (s*194,y+3,700,17,97), (s*187,y+7,764,8,52)], tilt=s*10)
    f.stud('latten',s*210,y-19,678,7)
    if not f.draft:
        f.band('latten',(s*122,y-5,605,73,86),3,peak=.1,fall=12)
        f.band('latten',(s*122,y-5,764,83,95),3,peak=.1,fall=12)
    # Cuisse and the separate tasset suspended in front of it.
    f.form('plate', [(s*120,y,775,76,87), (s*115,y+3,843,82,98),
                     (s*105,10,960,96,111), (s*99,11,1090,99,117)], peak=.09, flutes=16)
    for i in range(5):
        z, w = 922+i*41,115-i*4
        x, dy = s*(119-i*4),-119-2*i
        f.form('plate',[(x,dy,z,w,40), (x,dy+3,z+53,w-3,34)], peak=.14, fall=17, tilt=s*11)
        f.band('blued',(x,dy,z,w,41),7,peak=.14,fall=17,tilt=s*11)
        if not f.draft and not i:
            f.band('latten',(x,dy,z+6,w,40),3,peak=.14,fall=17,tilt=s*11)
        for j in (-1,1):
            f.stud('latten',x+j*w*.82,dy-23,z+10+j*s*9)


def _arm(f,s):
    # Upper cannons disappear under nested shoulder lames. A high medial
    # edge on each pauldron slopes out towards the elbow.
    f.form('lining',[(s*300,16,1267,55,61), (s*271,12,1514,64,79),
                     (s*204,10,1660,68,91)])
    f.form('plate',[(s*304,19,1315,67,80), (s*289,18,1412,73,84),
                    (s*267,13,1513,81,88)], tilt=-s*8,flutes=14)
    for i in range(4):
        x, z = s*(286-9*i),1442+i*39
        w, d = 83+11*i,101+11*i
        f.form('plate', [(x,13,z,w,d), (x-s*9,13,z+54,w-2,d-2)], tilt=-s*23, fall=17)
        f.band('blued', (x,13,z,w,d), 7, tilt=-s*23, fall=17)
        f.stud('latten', x+s*w*.79,-.63*d+13,z-12)
    f.form('plate', [(s*251,9,1590,124,152), (s*236,9,1647,119,146),
                     (s*217,12,1682,98,127), (s*208,12,1708,67,96),
                     (s*205,10,1718,28,43)], tilt=-s*13,fall=8,sides=16,flutes=20)
    f.band('blued', (s*251,9,1590,124,152), 9, tilt=-s*13,fall=8,sides=16)
    f.band('latten',(s*250,9,1597,124,152), 4, tilt=-s*13,fall=8,sides=16)
    # Elbow cop and vambrace sloping forward to a flared cuff.
    f.form('blued',[(s*310,5,1228,56,67), (s*306,12,1304,72,79), (s*298,19,1367,63,75)])
    f.form('plate',[(s*327,4,1208,47,62), (s*332,16,1262,71,95),
                    (s*329,18,1301,73,99), (s*321,16,1374,44,59)],tilt=s*9,peak=.12)
    f.stud('latten',s*399,11,1291,8)
    grip = s*(260 if s<0 else 294)
    f.form('plate',[(grip,-195,1112,44,66), (grip,-165,1141,46,71),
                    (s*296,-91,1205,64,95), (s*306,-39,1262,65,84),
                    (s*308,-31,1301,60,63)],peak=.09,flutes=16)
    f.form('plate',[(grip,-203,1080,49,58), (grip,-166,1125,50,59),
                    (grip,-113,1187,69,78)], peak=.1)
    f.band('blued',(grip,-113,1187,69,78),8,peak=.1)
    if not f.draft:
        f.band('latten',(grip,-119,1180,68,78),4,peak=.1)
    f.form('lining',[(grip,-220,1024,38,47),(grip,-219,1090,48,55), (grip,-211,1126,37,44)])
    for i in range(4):
        z = 1029+i*21
        f.form('plate',[(grip,-241,z,43,48), (grip,-244,z+10,46,50),
                        (grip,-241,z+19,44,47)], sides=8)
        f.stud('latten',grip+s*32,-278,z+10,3)
    f.form('plate',[(grip-s*37,-270,1061,13,15),(grip-s*31,-284,1091,18,16),
                    (grip-s*18,-253,1122,14,18)], sides=8)


def _sword(f):
    # A two-edged sword with a shallow fuller. Its point meets the stand.
    rings = []
    for z,half,thick in ((161,.8,.4),(296,12,3),(817,24,5),(1000,28,6)):
        rings.append([(-260+u*half,-250+v*thick,z) for u,v in
                      ((0,-.65),(.19,-1.),(1,0),(.19,1),(0,.65),(-.19,1),(-1,0),(-.19,-1))])
    f.solid('burnished',rings,False)
    f.band('strap', (-260,-250,1090,16,16),180)
    f.form('latten',[(-260,-250,1168,16,16),(-260,-250,1187,32,24),
                     (-260,-250,1208,28,21),(-260,-250,1226,11,12)])
    # The quillons turn down slightly toward the blade.
    rings=[]
    for i in range(-5,6):
        z = 997-i*i*1.24
        h = 8 + 12*(1-abs(i)/5)**4 + 5*(abs(i)/5)**6
        rings.append([(-260+i*27,-250+12*cos(j*tau/8),z+h*sin(j*tau/8)) for j in range(8)])
    f.solid('latten',rings)


def _shield(f):
    # A cambered heater with a narrow rolled rim and a recessed enamel face.
    # The horizontal sections narrow towards the point and wrap around the arm.
    def point(u,z,offset=0):
        return 308+u,-337+61*(u/217)**2+u*.13+offset,z
    profile = [(759,5),(808,68),(888,137),(982,185),(1089,211),(1182,217),
               (1322,217),(1375,209)]
    n = 10 if f.draft else 32
    for key,inset,depth in (('latten',0,0),('enamel',9,-3)):
        rings = []
        for z,width in profile:
            w = max(4,width-inset)
            height = z+inset*(.5-(z-759)/616)*2
            row = [point(w*(2*i/n-1),height,depth) for i in range(n+1)]
            row.extend(point(w*(2*i/n-1),height,depth+17) for i in reversed(range(n+1)))
            rings.append(row)
        f.solid(key,rings)
    rings = []
    for i in range(-n,n+1):
        u = 196*i/n
        z = 1231-abs(u)*.71
        rings.append([point(u,z+h,d) for h,d in ((-14,-7),(-14,0),(14,0),(14,-7))])
    f.solid('latten',rings,False)
    # The hand closes around a leather enarme, riveted through the back.
    f.form('strap', [(294,-325,943,21,18), (294,-216,1016,19,17),
                     (294,-216,1129,19,17), (294,-325,1198,21,18)])
    for s in (-1,1):
        for z,w in profile[1:]:
            f.stud('latten',*point(s*(w-24),z-19,-5))
    for x,z in ((-111,1269),(111,1269),(0,995)):
        # Embossed quatrefoils around a central boss.
        for j in range(4):
            u,v = cos(j*tau/4),sin(j*tau/4)
            f.stud('latten',*point(x+u*19,z+v*19,-4),16)
        f.stud('burnished',*point(x,z,-5),10)


@lru_cache(maxsize=2)
def _harness(draft):
    f = _Forge(draft)
    _head(f)
    _cuirass(f)
    for side in (-1,1):
        _leg(f,side)
        _arm(f,side)
    _sword(f)
    _shield(f)
    # Return centred meshes with their measured extents for the common
    # primitive interface. Scale and rotation are applied by the renderer.
    result = {}
    for key, (points,faces,flags) in f.groups.items():
        bounds = [(min(axis),max(axis)) for axis in zip(*points)]
        centre = tuple((a+b)/2000 for a,b in bounds)
        dimensions = tuple((b-a)/1000 for a,b in bounds)
        vertices = tuple(tuple(v/1000-c for v,c in zip(p,centre)) for p in points)
        surface = (vertices, tuple(faces))
        if not draft:
            surface += (tuple(flags),)
        result[key] = centre, dimensions, surface
    return result


def mesh(shape, size, draft=False):
    # These are groups of a single fitted model. Their dimensions come
    # from the sections above, and instances resize the suit as a whole.
    return _harness(draft)[shape][2]


def build(m, color):
    # Stepped oak display stand with felt pad and recessed brass label.
    m.box(0,0,.03,1.07,.74,.06,'#4d3022',bevel=.011)
    m.box(0,0,.061,1.027,.699,.012,'#2f201c',bevel=.004)
    m.box(0,0,.098,1.005,.677,.069,'#553526',bevel=.009)
    m.box(0,0,.138,1.035,.704,.022,'#68412d',bevel=.007)
    m.box(0,0,.153,1.011,.686,.014,'#352824','fabric',.004)
    m.box(0,-.340,.098,.202,.006,.043,'#a17a45','metal',.002)
    for key, (pos, size, _) in _harness(not m.detail).items():
        paint, family = _FINISHES[key]
        m.items.append((key,pos,size,paint or color,family,(0,0,0),0.,1.))
    for side in (-1,1):
        m.box(side*.029,-.150,1.25,.006,.011,.041,'#b18a4c','metal')
        m.box(0,-.150,1.25+side*.018,.061,.011,.006,'#b18a4c','metal')
        if m.detail:
            m.oval(side*.09,-.344,.098,.006,.003,.006,'#d4b374','metal')
    if m.detail:
        m.rod((-.03,-.155,1.25),(.011,-.154,1.25),.005,'#b18a4c','metal')
        for i in range(5):
            m.drum(-.26,-.25,1.12+i*.011,.035,.035,.004,'#93714b','metal')
