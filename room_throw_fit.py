"""Fit the woven throw to cross-sections of an imported sofa in its unit box."""
import numpy as np

import room_throws

# Local +X and +Y expressed as (mesh axis, sign). +Z is always up.
_AXES = {'Front': ((0, 1), (1, 1)), 'Back': ((0, -1), (1, -1)),
         'Left': ((1, -1), (0, 1)), 'Right': ((1, 1), (0, -1))}
_DEPTH = np.linspace(-.5, .5, 129)
_STITCHES = np.linspace(0., 1., 181)


def _section(triangles, u, across, along):
    """Intersect triangles with a vertical plane and trace the top of the fabric.

    Sampling intersections, rather than vertex heights, also handles flat seat
    cushions made from just two triangles. Missing bins bridge cushion seams.
    """
    if len(triangles) > 4096:
        # Bound the scan workspace even for meshes with very long, thin faces.
        heights = np.zeros(len(_DEPTH))
        for start in range(0, len(triangles), 4096):
            segment = _section(triangles[start:start+4096], u, across, along)
            np.maximum(heights, segment, out=heights)
        return heights
    axis, sign = across
    d = triangles[:, :, axis]
    a = d > u*sign
    rows, starts = np.nonzero(a != np.roll(a, -1, axis=1))
    ends = (starts+1) % 3
    p, q = triangles[rows, starts], triangles[rows, ends]
    t = (u*sign - p[:, axis]) / (q[:, axis] - p[:, axis])
    cut = p + (q-p)*t[:, None]
    v = (cut[:, along[0]]*along[1] + .5)*(len(_DEPTH)-1)
    # Sample each segment once per bin. Include its ends to capture narrow
    # piping and vertical steps. Pairing follows the triangle's edge order.
    n = np.ceil(np.abs(v[1::2]-v[::2])).astype(int)+1
    index = np.repeat(np.arange(len(n)), n)
    t = (np.arange(len(index)) - (np.cumsum(n)-n)[index]) / np.maximum(n[index]-1, 1)
    def sample(values):
        return (1-t)*values[2*index]+t*values[2*index+1]
    heights = np.zeros(len(_DEPTH))
    bins = np.rint(sample(v)).astype(int).clip(0,len(_DEPTH)-1)
    np.maximum.at(heights, bins, sample(cut[:, 2]))
    return heights


def _arm_span(triangles, x, y, side, u):
    """Keep the inside edge on the seat, clear of high back cushions."""
    d = triangles[:, :, x[0]]*x[1]
    plane = .32*side
    selected = (d.min(axis=1) <= plane) & (d.max(axis=1) > plane)
    z = _section(triangles[selected], plane, x, y)
    seat = z[(_DEPTH < -.12) & (z > .2)]
    if len(seat):
        back = _DEPTH[(_DEPTH > -.14) & (z > np.median(seat)+.16)]
        if len(back) and back[0] < u.max()+.05:
            return np.interp(u, (u.min(),u.max()), (-.426,back[0]-.05))
    return u


def _path(heights, drape):
    """Bridge the back and seat, then let the hem fall outside the front edge."""
    arm = drape in ('Left arm', 'Right arm')
    full = drape == 'Over back'
    valid = heights > .2  # Ignore legs and low rails outside the upholstery.
    if valid.sum() < 3:
        return None
    x, z = _DEPTH[valid], heights[valid]
    start = x[0] if full else max(x[0], x[-1]-(.155 if arm else .30))
    v = _DEPTH[(_DEPTH >= start) & (_DEPTH <= x[-1])]
    if len(v) < 3:
        return None
    z = np.interp(v, x, z)
    # Round off sharp corners and step out past the fronts of padded arms.
    scale = 2.36 if arm else .96
    pad = 1 if arm else 3
    z = np.max(np.lib.stride_tricks.sliding_window_view(np.pad(z,pad,'edge'),2*pad+1),axis=1)
    if full:
        high = np.argmax(z[:len(z)//2])
        z[:high] = z[high]
        v = np.r_[v[0]-.026, v[0]-.026, v]
        z = np.r_[.68*z[0], z[0], z]
    v = np.r_[v, v[-1]+.019/scale, v[-1]+.036/scale]
    z = np.r_[z, z[-1], .17 if arm else .13]
    line = np.column_stack((v*scale, z*.89))
    s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(line,axis=0),axis=1))]
    return np.column_stack([np.interp(_STITCHES*s[-1],s,c) for c in line.T])


def _folds(points, path):
    """Separate fabric position along the original profile from its ripples."""
    best = np.full(len(points), np.inf)
    along = np.zeros(len(points))
    lift = np.zeros(len(points))
    total = 0.
    for start, end in zip(path, path[1:]):
        delta = np.subtract(end, start)
        span = np.linalg.norm(delta)
        tangent = delta/span
        travel = ((points-start)@tangent).clip(0,span)
        error = points-start-travel[:,None]*tangent
        dist = np.sum(error*error, axis=1)
        closer = dist < best
        best[closer] = dist[closer]
        along[closer] = total+travel[closer]
        lift[closer] = error[closer]@(-tangent[1],tangent[0])
        total += span
    # Tassel tips continue beyond the last stitch.
    extra = np.maximum(0., (points-end)@tangent)
    return along/total, lift, extra


def fit(vertices, triangles, drape, front):
    """Return normalized XYZ vertices, retaining the original quads and colors.

    Both renderers pass normalized triangle soup. A missing placement mesh
    falls back to the standard couch proportions in the selected orientation.
    """
    x, y = _AXES[front]
    arm = drape in ('Left arm', 'Right arm')
    side = -1 if drape == 'Left arm' else 1
    across, along = (y,(x[0],side*x[1])) if arm else (x,(y[0],-y[1]))
    verts = np.asarray(vertices, dtype=float)
    result = np.empty_like(verts)
    result[:,x[0]] = x[1]*verts[:,0]/2.36
    result[:,y[0]] = y[1]*verts[:,1]/.96
    result[:,2] = verts[:,2]/.89
    if triangles is None or not len(triangles):
        return result
    triangles = np.asarray(triangles)
    u = result[:,across[0]]*across[1]
    if arm:
        u = _arm_span(triangles,x,y,side,u)
        result[:,across[0]] = u*across[1]
    planes = np.linspace(u.min(),u.max(),17)
    d = triangles[:,:,across[0]]*across[1]
    lo, hi = d.min(axis=1), d.max(axis=1)
    sections = [_section(triangles[(lo <= p) & (hi > p)],p,across,along) for p in planes]
    lines = [_path(h,drape) for h in sections]
    valid = [i for i, line in enumerate(lines) if line is not None]
    if not valid:
        return result
    # Fill gaps between separate cushions, then soften both axes of the cloth.
    grid = np.array([lines[min(valid,key=lambda j:abs(j-i))] for i in range(len(lines))])
    for _ in range(3):
        grid[:,1:-1] = .25*(grid[:,:-2] + 2*grid[:,1:-1] + grid[:,2:])
        grid[1:-1] = .25*(grid[:-2] + 2*grid[1:-1] + grid[2:])
    path = room_throws._ARM if arm else room_throws._BACK if drape=='Over back' else room_throws._SEAT
    points = np.column_stack((side*verts[:,0] if arm else -verts[:,1], verts[:,2]))
    s, lift, extra = _folds(points, path)
    col = np.interp(u,planes,np.arange(len(planes)))
    row = s*(len(_STITCHES)-1)
    i = np.minimum(col.astype(int),len(planes)-2)
    j = np.minimum(row.astype(int),len(_STITCHES)-2)
    def between(k):
        return grid[i,k]*(1-col+i)[:,None]+grid[i+1,k]*(col-i)[:,None]
    a,b = between(j),between(j+1)
    tangent = b-a
    tangent /= np.maximum(1e-9,np.linalg.norm(tangent,axis=1))[:,None]
    normal = tangent[:,::-1]*(-1,1)
    fitted = a + (b-a)*(row-j)[:, None] + (.009+lift[:,None])*normal + extra[:,None]*tangent
    result[:,along[0]] = along[1]*fitted[:,0]/(2.36 if arm else .96)
    result[:,2] = fitted[:,1]/.89
    return result
