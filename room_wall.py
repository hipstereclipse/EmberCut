"""Mitred picture rails, chalk marks and seasonal wall ornaments."""
from math import cos, hypot, sin, tau

SHAPES = ('silvering', 'ogee', 'chalk', 'holly', 'fir', 'ribbon', 'ribbon_tail', 'marigold',
          'stocking', 'ribbed_cuff', 'lantern', 'tassel', 'ray')


def mesh(shape, size, draft=False):
    if shape == 'ogee':
        return _rail(*size, draft)
    if shape == 'chalk':
        return _chalk(*size, draft)
    if shape == 'holly':
        return _holly(*size, draft)
    if shape == 'fir':
        return _fir(*size, draft)
    if shape in ('ribbon', 'ribbon_tail'):
        return _ribbon(*size, draft, shape == 'ribbon_tail')
    if shape == 'ray':
        return _ray(*size)
    return _rings(shape, *size, draft)


def _rail(w, d, h, draft):
    """Cut both ends at 45 degrees, preserving grain along the rail."""
    profile = ((0,.82), (.024,.934), (.08,.982), (.141,1), (.193,.983),
               (.239,.951), (.26,.916), (.268,.847), (.283,.818),
               (.326,.813), (.345,.77), (.365,.743), (.424,.720),
               (.528,.713), (.647,.728), (.721,.775), (.771,.842),
               (.79,.86), (.82,.867), (.861,.861), (.878,.831),
               (.887,.75), (.972,.74), (1,.718))
    if draft:
        profile = profile[::2]+(profile[-1],)
    vertices, faces = [], []
    for u, v in profile:
        x, z = w/2-u*h, h*(.5-u)
        i = len(vertices)
        vertices.extend((s*x, depth, z) for depth in (d*(.5-v), d/2) for s in (-1,1))
        if i:
            faces.extend(((i-4,i,i+1,i-3), (i-1,i+3,i+2,i-2),
                          (i-2,i+2,i,i-4), (i-3,i+1,i+3,i-1)))
    faces.extend(((0,1,3,2), (i+2,i+3,i+1,i)))
    return vertices, faces, [False]*len(faces)


def _chalk(w, d, h, draft):
    """A lightly erased armillary sketch, drawn with irregular chalk strokes."""
    vertices, faces = [], []

    def line(points, weight=.003):
        before = None
        for i, (x,z) in enumerate(points):
            a,b = points[max(0,i-1)]
            c,e = points[min(len(points)-1,i+1)]
            length = hypot(a-c,b-e)
            n = len(vertices)
            pressure = (.72+.09*cos(43*x+11*z)+.05*sin(n*8.6))*weight
            dx,dz = (e-b)*pressure/length, (a-c)*pressure/length
            x += .0005*sin(n*9)
            z += .0004*cos(n*7)
            vertices.extend(((w*(x+dx),0.,h*(z+dz)), (w*(x-dx),0.,h*(z-dz))))
            if before is not None:
                faces.append((before,n,n+1,before+1))
            before = n

    def ellipse(x,z,a,b,angle=0., weight=.003):
        steps = (40 if draft else 120) if max(a,b)>.06 else (20 if draft else 36)
        points = []
        for j in range(steps+1):
            u,v = a*cos(j*tau/steps), b*sin(j*tau/steps)
            points.append((x+u*cos(angle)-v*sin(angle),z+u*sin(angle)+v*cos(angle)))
        line(points,weight)

    # Celestial sphere and its axis. The right panel shows the lunar phases.
    centre = -.175
    for a,b,tilt in ((.213,.374,0),(.214,.103,.29),(.06,.374,-.145),(.214,.127,-.46)):
        ellipse(centre,0,a,b,tilt)
    line([(centre-.072,-.451),(centre+.072,.451)])
    line([(centre-.252,-.075),(centre+.252,.075)], .0021)
    ellipse(centre,0,.012,.021,weight=.005)
    for x, z in ((-.206,.044),(-.324,.110),(-.362,-.174),(-.13,.203),(-.283,-.217),
                 (-.092,-.166),(-.219,.245),(-.03,.094),(-.278,.212),(-.101,-.247)):
        line([(x-.008,z),(x+.008,z)])
        line([(x,z-.017),(x,z+.017)])
    for j in range(5):
        x, z = .148+.074*j, .24
        ellipse(x,z,.027,.047)
        for k in range(1, 8-2*j):
            a = .027*(k/4-1)
            b = .046*(1-(a/.027)**2)**.5
            line([(x+a,z-b),(x+a,z+b)])
    ellipse(.297,-.137,.118,.21,weight=.0021)
    ellipse(.297,-.137,.03,.053)
    for i in range(4):
        a = i*tau/4
        x,z = .297+.118*cos(a),-.137+.21*sin(a)
        ellipse(x,z,.012,.021)
        line([(.297+.03*cos(a),-.137+.053*sin(a)),(x-.012*cos(a),z-.021*sin(a))],.002)
    return vertices,faces


def _rings(shape, w, d, h, draft):
    """Loft horizontal sections. The stocking heel shifts the section centre."""
    n = 20 if draft else 88
    if shape == 'silvering':
        # Extra rings on either side keep reflections undistorted on the flat.
        n = 60 if draft else 160
        profile = ((1,0),(1,.29),(.998,.345),(.969,.985),(.967,1),(.96,1))
    elif shape == 'stocking':
        # Height, left and right silhouette and thickness, in millimetres.
        seam = ((0,-95,34,.22),(5,-119,68,.52),(22,-136,95,.85),
                (55,-140,119,.99),(85,-132,122,1),(103,-111,120,.98),
                (125,-56,117,.93),(141,-36,116,.91),(159,-33,118,.89),
                (187,-34,119,.91),(297,-39,123,.96),(382,-40,125,.89))
        for _ in range(1 if draft else 3):
            seam = (seam[0], *(tuple((3*x+y)*.25 for x,y in zip(s,t))
                               for a,b in zip(seam,seam[1:]) for s,t in ((a,b),(b,a))), seam[-1])
        profile = [(r,z/382) for z,left,right,r in seam]
    elif shape == 'ribbed_cuff':
        n = 60 if draft else 180
        profile = ((.79,.02),(.92,0),(.99,.05),(1,.12),(1,.89),(.98,.966),
                   (.93,1),(.85,.99),(.808,.94),(.789,.83),(.766,.26))
    elif shape == 'tassel':
        n = 40 if draft else 120
        profile = ((.96,.02),(1,.09),(.64,.7),(.47,.896),(.49,.98),(.4,1))
    elif shape == 'lantern':
        n, rows = (36, 32) if draft else (144, 90)
        profile = [(.474+.526*sin(tau*i/rows/2)**.72, i/rows) for i in range(rows+1)]
    else:  # tightly bunched marigold florets
        n, rows = (20, 12) if draft else (84, 38)
        profile = [(cos(t),.5+.5*sin(t)) for t in (2.94*(i/rows-.5) for i in range(rows+1))]
    vertices, faces = [], []
    for j,(r,z) in enumerate(profile):
        for i in range(n):
            a = tau*i/n
            x,y,z1 = .5*r*cos(a), .5*r*sin(a), z
            if shape == 'stocking':
                _,left,right,_ = seam[j]
                x = (left+right + (right-left)*cos(a))/532
                wave = sin(12*a+27*z)+.6*cos(24*a-33*z)
                y *= 1+.029*wave
                x += .004*wave
            elif shape == 'ribbed_cuff':
                ripple = .971+.029*cos(30*a+.3*z)
                x,y = x*ripple,y*ripple
            elif shape == 'tassel':
                ripple = .924+.076*cos(20*a+.9*z)
                x,y = x*ripple+.027*z,y*ripple
                z1 += .016*sin(13*a)*(1-z)
            elif shape == 'lantern':
                pleat = .97+.012*cos(18*a)+.016*cos(16*tau*z)
                x,y = x*pleat,y*pleat
            elif shape == 'marigold':
                ripple = .88+.067*cos(7*a+10*z)+.048*sin(30*z+9*a)
                if not draft:
                    ripple += .039*cos(29*a+7*z)*cos(63*z)
                x,y = x*ripple,y*ripple
                z1 = .5+(z-.5)*(.881+(ripple-.881)*r**.6)
            vertices.append((x*w,y*d,(z1-.5)*h))
            if j:
                k,l = j*n+i,j*n+(i+1)%n
                faces.extend(((k-n,l-n,l),(k-n,l,k)))
    for start in (0,len(vertices)-n):
        centre = len(vertices)
        vertices.append(tuple(sum(p)/n for p in zip(*vertices[start:start+n])))
        # A triangle fan also closes deeply fluted hems and cuffs.
        for i in range(n):
            face = (centre,start+i,start+(i+1)%n)
            faces.append(face if start else face[::-1])
    return vertices, faces


def _holly(w,d,h,draft):
    """Glossy scalloped leaves, with a crease through the midrib."""
    rows = (.07,.33,.81,.61,1,.68,.94,.52,.7,.26,.02)
    vertices, faces = [], []
    across = 2 if draft else 6
    count = len(rows)-1 if draft else 4*(len(rows)-1)
    for i in range(count+1):
        t = i/count
        p = t*(len(rows)-1)
        j = min(int(p), len(rows)-2)
        width = rows[j]+(rows[j+1]-rows[j])*(p-j)
        for k in range(across+1):
            u = k*2/across-1
            curve = -.29*sin(t*tau/2)+width*(.52*abs(u)+.21*u*cos(9*t))
            vertices.append((u*width*w*.5,d*curve,h*(t-.5)))
            if k and i:
                index = len(vertices)-1
                faces.append((index-across-2,index-across-1,index,index-1))
    return vertices, faces


def _fir(w,d,h,draft):
    """Opposed sprays of needles curved back from a twig."""
    vertices, faces = [], []

    def strip(x, y, z, dx, dy, dz, thick):
        n = len(vertices)
        length = hypot(dx,dz)
        for t in ((0,1) if draft else (0,.45,.8,1)):
            s = thick*(1.07-t*t)/length
            for side in (-1,1):
                vertices.append((x+dx*t+side*s*dz,y+t*dy-d*.13*sin(t*tau/2),z+dz*t-side*s*dx))
            if t:
                faces.append((n,n+1,n+3,n+2))
                n += 2
    strip(0,0,-h/2,0,0,h,.012*w)
    count = 11 if draft else 28
    for i in range(count):
        for side in (-1,1):
            t = .79*(i+.3+.17*side)/count
            a = .38+.1*cos(42*t+side)
            strip(0,-d*.13*sin(t*tau/2),(t-.5)*h, side*w*a*(1-.84*t*t),
                  .43*d*sin(74*t+side),h*(.138+.05*sin(51*t)), w*(.047 if draft else .015))
    return vertices,faces


def _ribbon(w,d,h,draft,tail):
    """A folded satin loop or a trailing ribbon with a notched end."""
    rows, columns = (12,4) if draft else (48,12)
    vertices,faces = [],[]
    for i in range(rows+1):
        t = i/rows
        for j in range(columns+1):
            u = 2*j/columns-1
            if tail:
                x = .45*u+.048*sin(7*t)
                y = .29*sin(7*t)+.084*cos(4*u+5*t)
                z = .5-t+.21*(1-abs(u))*t**5
            else:
                a = tau*t
                x = -.5+.49*(1-cos(a))
                y = -.36*sin(a)+.084*cos(5*u+3*a)
                z = .5*u*(.44+.56*(x+.5))
            vertices.append((x*w,y*d,z*h))
            if i and j:
                n = len(vertices)-1
                faces.append((n-columns-2,n-columns-1,n,n-1))
    return vertices,faces


def _ray(w,d,h):
    """Folded metal ray with a raised front ridge."""
    points = [(0,0,-h/2),(0,0,h/2),(-w/2,0,-h*.28),(0,-d/2,-h*.28),
              (w/2,0,-h*.28),(0,d/2,-h*.28)]
    faces = []
    for i in range(4):
        j,k = i+2,(i+1)%4+2
        faces.extend(((0,k,j),(1,j,k)))
    return points, faces, [False]*len(faces)
