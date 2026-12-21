"""Short cut fibres and raised overcasting for close views in Cycles."""
import numpy as np

import room_rugs


# One Blender process builds one room, including all its shots. Identical
# rugs share a collection. Bound the extra geometry of unique textiles too.
_remaining = 300_000  # quads


def _strip(points):
    """Index layered rows of parallel threads without building Python tuples."""
    count,steps,width,_ = points.shape
    ids = np.arange(count*steps*width,dtype=np.int32).reshape(count,steps,width)
    corners = ids[:,:-1,:-1].reshape(-1,1)
    return points.reshape(-1,3), corners+np.array([0,1,width+1,width],np.int32)


def _stitches(rings, scale, rng):
    """Carry each thread over the actual rolled edge, then back under the seam."""
    start = rings[0,:,:2]
    delta = np.roll(start,-1,axis=0)-start
    length = np.linalg.norm(delta*scale,axis=1)
    # Keep an even stitch pitch along curved and diagonal sections.
    counts = (length/max(.0039,length.sum()/2100)).astype(int)
    edge = np.repeat(np.arange(len(length)),counts)
    n = len(edge)
    if not n:
        return None
    index = np.arange(n)-(np.cumsum(counts)-counts)[edge]
    t = (index+rng.uniform(.43,.57,n))/counts[edge]
    # A slight slant across the seam. Remain inside each mitred corner.
    t = t[:,None] + np.linspace(-.16,.16,len(rings))/counts[edge,None]
    a = rings[:,edge].transpose(1,0,2)
    b = rings[:,(edge+1)%len(start)].transpose(1,0,2)
    path = a+t[:,:,None]*(b-a)
    width = rng.uniform(.00044,.00075,n)/length[edge]
    cross = (b-a)*width[:,None,None]
    threads = path[:,:,None,:]+cross[:,:,None,:]*np.array([-1.,0.,1.])[None,None,:,None]
    threads[:,:,:,2] += [.00014,.00055,.00014]
    threads[:,0] += .18*(threads[:,1]-threads[:,0])
    threads[:,[0,-1],:,2] -= .0012
    return _strip(threads)


def _tufts(poly,scale,height,fibre,rng):
    """Scatter only on the flat pile. Cut wool leans, bouclé curls back to the backing."""
    # Work in metres for stable spacing when a runner or mat is resized.
    ring = poly*scale
    span = np.ptp(ring,axis=0)
    if min(span)<.035:
        return None
    loop = fibre=='Bouclé'
    length = {'Knotted wool':.0021, 'Bouclé':.0028, 'Silk':.00074, 'Flatweave':.00052}[fibre]
    count = min(11000,int(span.prod()*(4500 if length>.001 else 2400)))
    xy = rng.random((count,2))*span+ring.min(axis=0)
    x,y = xy.T
    # Reject samples in notches, and leave room for the curl of each thread.
    inside = np.zeros(count,bool)
    clear = np.ones(count,bool)
    for i,b in enumerate(ring):
        a = ring[i-1]
        dx,dy = b-a
        if dy:
            inside ^= ((a[1]>y)!=(b[1]>y)) & (x<a[0]+dx*(y-a[1])/dy)
        u,v = x-a[0],y-a[1]
        t = np.clip((u*dx+v*dy)/(dx*dx+dy*dy),0.,1.)
        clear &= (u-t*dx)**2+(v-t*dy)**2 > .004**2
    xy = xy[inside & clear]
    n = len(xy)
    if not n:
        return None
    x,y = xy.T
    angle = .65*np.sin(17*x+6*y)+.51*np.cos(22*y)+rng.normal(0,.48,n)
    axis = np.stack((np.cos(angle),np.sin(angle)),axis=1)
    across = np.stack((axis[:,1],-axis[:,0]),axis=1)
    lift = rng.uniform(.58,1.28,n)*length
    if loop:
        lean,z,width = [-.07,.04,.5,.97,1.08],[-.2,.68,1.,.68,-.2],[.8,1.,1.,1.,.8]
    else:
        lean,z,width = [0.,.17,.53,.92],[-.2,.54,1.,.91],[.84,1.,.69,.15]
    reach = rng.uniform(.001,.0029,n)
    half = (.00042 if loop else .00023)*rng.uniform(.65,1.25,n)
    path = xy[:,None]+axis[:,None]*(reach[:,None]*lean)[:,:,None]
    offset = across[:,None]*(half[:,None]*width)[:,:,None]
    strip = np.empty((n,len(z),2,3))
    strip[:,:,0,:2],strip[:,:,1,:2] = (path-offset)/scale,(path+offset)/scale
    strip[:,:,:,2] = height+(lift[:,None]*z)[:,:,None]
    return _strip(strip)


def geometry(size,options):
    """Reuse the underlying cloth profile and its inset, including hand-cut corners."""
    if outline:=options.get('rug_outline'):
        points,_ = room_rugs.mesh(outline,size,soft=True)
        rings = np.asarray(points).reshape(-1,len(outline),3)
        profile = rings[1:8] if len(rings)>2 else None
    else:
        points,_ = room_rugs.woven_mesh('rug_pile',tuple(size))
        # The rectangular mesh ends in two cap centres, after the binding rings.
        rings = np.asarray(points[:-2]).reshape(12,-1,3)
        profile = rings[3:8]
    scale = np.asarray(options.get('rug_scale',(1.,1.)))
    rng = np.random.default_rng(7821)
    patches = []
    if profile is not None:
        patches.append(_stitches(profile,scale,rng))
    patches.append(_tufts(rings[-1,:,:2],scale,size[2]/2,options.get('rug_fibre','Knotted wool'),rng))
    vertices,faces = [],[]
    offset = 0
    for v,f in filter(None,patches):
        vertices.append(v)
        faces.append(f+offset)
        offset += len(v)
    if vertices:
        return np.concatenate(vertices).astype(np.float32),np.concatenate(faces)


def add(size,options,surface,link,parent,loc,collection):
    """Share the exact dye, object coordinates and photo UVs of the foundation."""
    import bpy
    global _remaining
    # Up to 11,000 four-quad loops and 2,100 twelve-quad stitches.
    if _remaining<70_000:
        return
    result = geometry(size,options)
    if not result:
        return
    vertices,faces = result
    _remaining -= len(faces)
    mesh = bpy.data.meshes.new('Rug yarn')
    mesh.vertices.add(len(vertices))
    mesh.vertices.foreach_set('co',vertices.ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set('vertex_index',faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set('loop_start',np.arange(0,faces.size,4,dtype=np.int32))
    mesh.polygons.foreach_set('use_smooth',np.ones(len(faces),bool))
    mesh.materials.append(surface)
    mesh.update()
    mesh.use_auto_texspace = False
    mesh.texspace_location = (0.,0.,0.)
    mesh.texspace_size = tuple(s/2 for s in size)
    return link('Rug yarn',mesh,parent,loc,collection)
