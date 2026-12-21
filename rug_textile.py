"""Finish projected rugs with the room's edge treatment and yarn-scale relief."""
from functools import lru_cache
import numpy as np

# Fractions of the measured rug occupied by loose warp ends rather than
# patterned cloth. Order is left, far, right, near in the original photograph.
# These narrow regions and the shadows beyond them can stay photographic.
ENDS = {
    'ryokan': (.027, 0, .027, .020),
    'riad': (0, .006, 0, .051),
    'hacienda': (.021, 0, .021, 0),
    'desert': (.031, 0, .031, 0),
    'study': (.011, 0, .011, 0),
    'brownstone': (0, .018, 0, .018),
    'cabin': (0, .025, 0, .025),
    'mariner': (0, .047, 0, .047),
    'newsroom': (0, .024, 0, .024),
    'chalet': (0, .019, 0, .019),
    'piano': (0, .009, 0, .009),
}
# Correction to the repaired floor's exposure, measured on the original
# textiles. Pale wood and highly polished floors reflect more than fabric.
EXPOSURE = {
    'jardin':.86, 'chalet':.9, 'noel':.88, 'nordic':.76, 'coast':.94,
    'manor':.83, 'tea':.86, 'shire':.94, 'tower':1.09, 'elven':.83,
    'penthouse':.82, 'brownstone':.81, 'studio':.96, 'piano':1.24,
    'newsroom':1.22, 'desert':.9, 'libraryhall':1.07, 'fjordlodge':.91,
    'aerie':1.25, 'longhall':1.19, 'boathouse':.84, 'riad':.88,
    'parlor':1.17,'room':.91,
}
BRAID = {'sisal','weave_solid','lattice','scene_boathouse','scene_nordic',
         'scene_shire','scene_fjordlodge','scene_loft','scene_studio','scene_tea',
         'scene_coast','scene_ryokan'}
FRINGE = {'tabriz':.018,'atlas':.025,'indigo':.023,'weave_berber':.03,
          'weave_pinstripe':.018,'weave_kilim':.025,'lattice':.033}
BOUND = (0,0,0,0)


def ends(key,design,fitted,runner):
    # Keep the room's own knots on a fitted textile. A new rug placed on a
    # bare floor uses the finish of its design, including on a rotated runner.
    if fitted:
        return ENDS.get(key,BOUND)
    if design.startswith('scene_'):
        room = design[6:]
        left,far,right,near = ENDS.get(room,BOUND)
        if room in ('longhall','newsroom'):
            left,far,right,near = far,right,near,left
    else:
        left = right = FRINGE.get(design,0)
        far = near = 0
    return (near,left,far,right) if runner else (left,far,right,near)


@lru_cache(maxsize=1)
def _thread():
    """Directional yarn, tufts and flecks of dye, stable in textile space."""
    rng = np.random.default_rng(733)
    def noise(h,w):
        return rng.standard_normal((h,w),dtype=np.float32)
    y,x = np.indices((512,512),dtype=np.float32)
    x *= np.pi/2
    y *= np.pi/2
    # Alternating over/under pairs break up the two continuous warp lines.
    warp = np.cos(x+.48*np.sin(.5*y)+.27*noise(1,512))
    weft = np.cos(y+.57*np.sin(.5*x)+.28*noise(512,1))
    loops = .65*warp+.55*weft+.53*warp*weft
    fleck = noise(512,512)
    yarn = noise(256,256).repeat(2,0).repeat(2,1)
    nap = .42*loops+.73*fleck+.47*yarn+.24*noise(1,512)+.29*noise(512,1)
    return nap.clip(-2.6,2.6)


def pile(design, material, u, v, du, dv):
    """Integrate small loops across the pixel footprint at grazing angles."""
    coarse = material=='jute' or material=='original' and design in BRAID
    pitch = 2.35 if coarse else 3.65
    ix = np.floor(u*pitch).astype(np.int32) & 511
    iy = np.floor(v*pitch).astype(np.int32) & 511
    detail = _thread()[iy,ix]
    strength = .116 if coarse else .11 if design.startswith('weave_') else .081
    if material=='silk':
        strength = .065
    # A pixel containing many loops should converge towards their mean.
    detail *= strength / np.sqrt(1+.25*pitch*pitch*(du*du+dv*dv))
    # Slight changes in pile direction across the loom are broad enough to
    # survive downsampling. They must not move with the viewer or the clock.
    variation = .025 * np.sin(.124*u+.7*np.sin(.062*v)) * np.sin(.82*v+.009*u)
    return 1+detail+variation


def _bundles(t, depth, step):
    """Tied bundles fan into finer twisted plies with staggered loose ends."""
    # The same hash drives both sides of each knot. Avoid frame-dependent RNG.
    group = t/2.45+.085*np.sin(1.93*t)+.145*np.cos(.97*t)
    cell = np.floor(group)
    seed = np.sin(cell*37.35)*741.38
    seed -= np.floor(seed)
    lean = .27*np.sin(cell*2.17)+.12*np.cos(cell*.52)
    twist = depth*(lean+.12*np.sin(depth*6+cell))
    x = group-cell-.5+twist
    width = .37+.165*depth+.085*np.sin(6*depth+seed)
    # Keep some gaps between the tied roots, including at thumbnail size.
    aa = np.clip(step/2.45,.045,.4)
    spread = (.5+(width-np.abs(x))/aa).clip(0,1)
    strand = np.cos(27*x+np.sin(8*depth+cell))
    length = .83+.16*seed+.055*strand
    coverage = spread*(.5+(length-depth)*8.5).clip(0,1)
    relief = (1.01-.48*(x/width.clip(.21))**2+.18*strand/(1+step*2)
              +.21*(seed-.5)-.34*np.exp(-depth*12)
              +.10*np.sin(x*11+cell*3+.6*depth))
    return coverage,relief.clip(.32,1.46)


def finish(design,material,ink,edge_color,u,v,a,b,trim,du,dv,uy,vy,aligned,key,fine):
    """Round the binding, roll stitches over its lip and seat it on the floor.

    u and v are relative to the centre of the woven body. du and dv measure
    one projected pixel in those units. Positive uy/vy point down the frame.
    Only the narrow perimeter requires the detailed yarn computations.
    """
    dx,dy = a*.5-np.abs(u), b*.5-np.abs(v)
    dist = np.minimum(dx,dy)
    chunky = material=='jute' or material=='original' and design in BRAID
    radius = min(min(a,b)*.024, 2.55 if chunky else 1.55)
    left,far,right,near = trim
    idx = np.flatnonzero((dist<radius*2.5+2)&(dist>-max(9.,max(trim)+2)))
    alpha = (dist>=0).astype(np.float32)
    shade = np.zeros_like(alpha)
    if not len(idx):
        return alpha,shade
    side = dx[idx] < dy[idx]
    d = dist[idx]
    # Along-edge arclength and across-edge pixel footprint. An overlocked
    # yarn wraps over itself at each corner and catches a narrow highlight.
    t = np.where(side,v[idx],u[idx])
    normal = np.where(side,u[idx],v[idx])
    step = np.where(side,du[idx],dv[idx]).clip(.04,6)
    along = np.where(side,dv[idx],du[idx]).clip(.04,6)
    facing = np.where(side,uy[idx],vy[idx])*np.sign(normal)/step
    loose = np.where(side,np.where(normal<0,left,right),np.where(normal<0,far,near))
    pitch = 1.28 if chunky else .83
    phase = (2*np.pi/pitch)*t + .57*np.sin(2.27*t)+.34*np.cos(4.52*t)
    clarity = 1/(1+(1.4*along/pitch)**2)
    wobble = .066*np.sin(1.77*t)+.047*np.cos(4*t)+.12*clarity*np.sin(phase)
    d = d+radius*wobble
    # The front of a rolled edge presents more of its vertical face.
    size = radius*(.83+.48*facing.clip(0,1))
    z = d/size
    ridge = np.cos(phase+2.65*z+.6*np.sin(5*z))
    ply = np.sin(2*phase+4*z)
    body = (.5+d/step).clip(0,1)
    cover = (.5+(size-d)/step).clip(0,1)
    crown = np.exp(-((z-.61)*2.8)**2)
    gleam = ((.65+.57*crown+.095*np.sin(2.3*t)) +
             clarity*(.29*ridge+.12*ply+.065*np.cos(phase*.43)))
    # A recessed line behind the roll separates it from the deep pile.
    seam = 1-.32*np.exp(-((z-1.08)*5)**2)+.12*np.exp(-((z-1.36)*5)**2)
    field = ink[idx]
    thread = (.74*edge_color+.26*field)*gleam[:,None]
    bound = (field*(1-cover[:,None])+thread*cover[:,None])*seam[:,None]
    if aligned:
        # Carry the selected dye over the existing rolled edge. Keep the
        # measured knots and the dark contact shadow beyond the binding.
        body = (.5+d/step).clip(0,1)
        if fine is not None:
            # Some handmade selvages flare towards the foreground. Distances
            # are relative to the surveyed sides, independent of output size.
            extension = np.zeros_like(d)
            if key in ('riad','boathouse','longhall'):
                along_side = (v[idx]/b+.5).clip(0,1)
                if key=='riad':
                    extension = a*(.004+.006*along_side)*side
                elif key=='boathouse':
                    extension = a*.010*along_side*side*(normal<0)
                else:
                    extension = a*.032*np.sin(along_side*np.pi)*side
            hem = ((d+extension+.6*step)/np.maximum(step,.3*size)).clip(0,1)
            # The overhang stops at the adjoining side, including when the
            # corner is nearly parallel to the view direction.
            other_step = np.where(side,dv[idx],du[idx]).clip(.04,6)
            hem *= (loose==0)*(.5+np.maximum(dx[idx],dy[idx])/other_step).clip(0,1)
            # Preserve the photographed ridges and the low light between
            # them. Only the narrow overhang beyond the woven field is dyed.
            overlap = (1-body)*hem
            if overlap.any():
                lum = fine[idx]
                selvedge = (np.abs(d)<size)&(loose==0)
                level = max(13.,lum[selvedge].mean()) if selvedge.any() else 70.
                rolled = edge_color * (lum/level).clip(.12,1.45)[:,None]
                bound = (bound*body[:,None]+rolled*overlap[:,None])/np.maximum((body+overlap)[:,None],1e-6)
                body += overlap
    else:
        # At floor level the near side has a visible undercut. The shadow
        # falls underneath the strand tips and fades into the surrounding floor.
        skirt = (.5+(d+.53*radius*facing.clip(0,1))/step).clip(0,1)
        bound *= (1-.42*(skirt-body))[:,None]
        body = skirt
        core = .56*np.exp(np.minimum(d,0)/(1.13*radius))
        under = .34*np.exp(np.minimum(d+loose*.84,0)/(.87*radius))
        shade[idx] = core+(1-core)*under
        tips = (loose>0)&(d<step)&(d>-loose*1.1)&(np.maximum(dx[idx],dy[idx])>0)
        if tips.any():
            fraction = (-d[tips]/loose[tips]).clip(0,1.15)
            fibers,relief = _bundles(t[tips],fraction,along[tips])
            natural = np.array([209,179,137],np.float32)
            yarn = edge_color if design=='scene_ryokan' else .26*edge_color+.74*natural
            tassel = yarn*relief[:,None]
            join = body[tips]
            extra = (1-join)*fibers
            body[tips] = join+extra
            bound[tips] = (bound[tips]*join[:,None]+tassel*extra[:,None])/np.maximum(body[tips,None],1e-6)

    ink[idx] = bound
    alpha[idx] = body
    return alpha,shade
