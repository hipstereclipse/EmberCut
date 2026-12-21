"""Fit the woven throw to cross-sections of an imported sofa in its unit box."""
import numpy as np

import room_throws

# Local +X and +Y expressed as (mesh axis, sign). +Z is always up.
_AXES = {'Front': ((0, 1), (1, 1)), 'Back': ((0, -1), (1, -1)),
         'Left': ((1, -1), (0, 1)), 'Right': ((1, 1), (0, -1))}
_DEPTH = np.linspace(-.5, .5, 129)
_STITCHES = np.linspace(0., 1., 181)
_THICKNESS = .004  # Allow for the wool thickness added by the Cycles renderer.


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
    """Trace only the upholstery covered by this placement."""
    arm = drape in room_throws.ARM_DRAPES
    back = drape in room_throws.BACK_DRAPES
    folded = drape == 'Folded on seat'
    valid = heights > .2  # Ignore legs and low rails outside the upholstery.
    if valid.sum() < 3:
        return None
    x, z = _DEPTH[valid], heights[valid]
    start = x[0] if back or folded else max(x[0], x[-1]-(.155 if arm else .30))
    v = _DEPTH[(_DEPTH >= start) & (_DEPTH <= x[-1])]
    if len(v) < 3:
        return None
    z = np.interp(v, x, z)
    # Round off sharp corners and step out past the fronts of padded arms.
    scale = 2.36 if arm else .96
    pad = 1 if arm else 3
    z = np.max(np.lib.stride_tricks.sliding_window_view(np.pad(z,pad,'edge'),2*pad+1),axis=1)
    if folded or drape == 'Back runner':
        # The front third of the upholstery gives a useful seat height
        # even with a rounded nose or an unusually deep back cushion.
        seat = np.median(z[v >= v[-1]-.32])
    if folded:
        # Fit all layers to one footprint so their rounded ends stay intact.
        # On shallow seats shorten the folded throw to clear the backrest.
        rise = v[z > seat+.12]
        rear = max(v[-1]-.475, rise[-1]+.04 if len(rise) else v[0])
        front = v[-1]-.08
        if front-rear < .08:
            return None
        along = rear + _STITCHES*(front-rear)
        return np.column_stack((along*scale, np.interp(along,v,z)*.89))
    if back:
        high = np.argmax(z[:len(z)//2])
        z[:high] = z[high]
        if drape == 'Back runner':
            # Both ends hang from the crown. Stop the front hem part way
            # down the back cushion, leaving enough space for the fringe.
            end = seat + max(.10, .42*(z[high]-seat))
            below = np.flatnonzero(z < end)
            if end >= z[high] or not len(below):
                return None
            cut = below[0]
            v, z = v[:cut+1], np.r_[z[:cut], end]
        v = np.r_[v[0]-.026, v[0]-.026, v]
        z = np.r_[.68*z[0], z[0], z]
    if drape != 'Back runner':
        v = np.r_[v, v[-1]+.019/scale, v[-1]+.036/scale]
        z = np.r_[z, z[-1], .17 if arm else .13]
    line = np.column_stack((v*scale, z*.89))
    s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(line,axis=0),axis=1))]
    line = np.column_stack([np.interp(_STITCHES*s[-1],s,c) for c in line.T])
    # Give a square-edged import a gentle turn over the lip. Use a fixed
    # length of cloth, since a short seat throw has much denser stitches.
    radius = max(1, round(.03*(len(line)-1)/s[-1]))
    padded = np.pad(line, ((radius,radius),(0,0)), mode='reflect', reflect_type='odd')
    return np.lib.stride_tricks.sliding_window_view(padded,2*radius+1,axis=0).mean(axis=2)


def _folds(points, path):
    """Separate fabric position along the original profile from its ripples."""
    # Project between the normals at consecutive knots. Projecting onto
    # each straight segment independently collapses several rows of a
    # pleat onto one stitch where the fabric turns over the cushion lip.
    tangents = np.gradient(np.asarray(path), axis=0)
    tangents /= np.linalg.norm(tangents, axis=1)[:,None]
    best = np.full(len(points), np.inf)
    along = np.zeros(len(points))
    lift = np.zeros(len(points))
    total = 0.
    first = before = (points-path[0])@tangents[0]
    for i, (start, end) in enumerate(zip(path, path[1:])):
        delta = np.subtract(end, start)
        span = np.linalg.norm(delta)
        after = (points-end)@tangents[i+1]
        # Allow the free ends and tassels to extend past the profile.
        rows = np.flatnonzero(((before >= 0) | (i == 0)) &
                              ((after < 0) | (i == len(path)-2)))
        a,b = np.maximum(0., before[rows]), np.maximum(0., -after[rows])
        t = a/np.maximum(a+b, 1e-9)
        error = points[rows]-start-t[:,None]*delta
        dist = np.sum(error*error, axis=1)
        closer = dist < best[rows]
        take = rows[closer]
        tangent = tangents[i]+t[:,None]*(tangents[i+1]-tangents[i])
        tangent /= np.linalg.norm(tangent, axis=1)[:,None]
        best[take] = dist[closer]
        along[take] = total+span*t[closer]
        lift[take] = np.sum(error[closer]*tangent[closer,::-1]*(-1,1),axis=1)
        total += span
        before = after
    extra = np.where(along == 0., first, np.where(along >= total, after, 0.))
    return along/total, lift, extra


def fit(vertices, triangles, drape, front):
    """Return normalized XYZ vertices, retaining the original quads and colors.

    Both renderers pass normalized triangle soup. A missing placement mesh
    falls back to the standard couch proportions in the selected orientation.
    """
    x, y = _AXES[front]
    arm = drape in room_throws.ARM_DRAPES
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
    sections = np.array([_section(triangles[(lo <= p) & (hi > p)],p,across,along)
                         for p in planes])
    # Bridge narrow gaps where a cut found the frame between two cushions.
    sections[1:-1] = np.maximum(sections[1:-1],np.minimum(sections[:-2],sections[2:]))
    folded = drape == 'Folded on seat'
    if folded:
        # Don't stretch one side of a folded stack over an extended chaise.
        edges = [np.flatnonzero(h > .2)[-1] for h in sections if (h > .2).sum() >= 3]
        if edges:
            sections[:,min(edges)+1:] = 0.
    lines = [_path(h,drape) for h in sections]
    valid = [i for i, line in enumerate(lines) if line is not None]
    if not valid:
        return result
    # Fill gaps between separate cushions, then soften both axes of the cloth.
    grid = np.array([lines[min(valid,key=lambda j:abs(j-i))] for i in range(len(lines))])
    for _ in range(3):
        grid[:,1:-1] = .25*(grid[:,:-2] + 2*grid[:,1:-1] + grid[:,2:])
        grid[1:-1] = .25*(grid[:-2] + 2*grid[1:-1] + grid[2:])
    if folded:
        # Unlike a single sheet, a folded stack doubles back on itself.
        # Keep each layer directly above the same stitch in the bottom one.
        depth = -verts[:,1]
        s = (depth-depth.min()) / max(np.ptp(depth), 1e-9)
    else:
        path, _, _ = room_throws._cut('glb', drape)
        points = np.column_stack((side*verts[:,0] if arm else -verts[:,1], verts[:,2]))
        s, lift, extra = _folds(points, room_throws._profile(path, detail=False))
    col = np.interp(u,planes,np.arange(len(planes)))
    row = s*(len(_STITCHES)-1)
    i = np.minimum(col.astype(int),len(planes)-2)
    j = np.minimum(row.astype(int),len(_STITCHES)-2)
    def sample(field):
        def between(k):
            return field[i,k]*(1-col+i)[:,None]+field[i+1,k]*(col-i)[:,None]
        a,b = between(j),between(j+1)
        return a + (b-a)*(row-j)[:, None]
    fitted = sample(grid)
    if folded:
        fitted[:,1] += verts[:,2]-room_throws._SEATS['glb'][1]+_THICKNESS
    else:
        # Turn the pleats gradually at sharp upholstery seams. Use a
        # centred tangent spanning several stitches on either side.
        padded = np.pad(grid, ((0,0),(4,4),(0,0)), mode='edge')
        tangent = sample(padded[:,8:]-padded[:,:-8])
        tangent /= np.maximum(1e-9,np.linalg.norm(tangent,axis=1))[:,None]
        normal = tangent[:,::-1]*(-1,1)
        fitted += (_THICKNESS+lift[:,None])*normal + extra[:,None]*tangent
    result[:,along[0]] = along[1]*fitted[:,0]/(2.36 if arm else .96)
    result[:,2] = fitted[:,1]/.89
    return result
