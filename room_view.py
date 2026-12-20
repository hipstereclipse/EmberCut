"""Geometry, camera projections and visibility for the interactive room editor."""
from __future__ import annotations

import ctypes
from functools import lru_cache
import hashlib
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor

import room_data as data
import room_curves
from room_models import LIGHTS, MODELS, parts, decor_options
from room_mesh import GENERATORS
import room_pillows
import room_throws

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def _renderer():
    if os.name == 'nt':
        path = ROOT / 'windows/bin/embercut_room.dll'
    else:
        src = ROOT / 'room_view.cpp'
        digest = hashlib.sha256(src.read_bytes()).hexdigest()[:16]
        folder = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache') / 'Embercut'
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / f'room-{digest}.so'
        if not path.exists():
            compiler = shutil.which('c++')
            if not compiler:
                raise RuntimeError('Install g++ to build the 3D placement view.')
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                file = Path(temp)/path.name
                result = subprocess.run([compiler, '-O3', '-std=c++17', '-pthread', '-fPIC', '-shared',
                                         str(src), '-o', str(file)], capture_output=True, timeout=90)
                if result.returncode:
                    raise RuntimeError(result.stderr.decode(errors='replace')[-600:])
                os.replace(file, path)
    lib = ctypes.CDLL(str(path))
    draw = getattr(lib, 'room_draw_scene', None) or getattr(lib, 'room_draw_lit', None) or lib.room_draw
    draw.scene = hasattr(lib, 'room_draw_scene')
    draw.lit = draw.scene or hasattr(lib, 'room_draw_lit')
    i, p = ctypes.c_int, ctypes.c_void_p
    if hasattr(lib,'room_sky'):
        draw.sky = lib.room_sky
        draw.sky.argtypes = [i,i,p,p,p,i,i,p]
        draw.sky.restype = None
    draw.argtypes = [i, i, p, i, p, i, p, p] + [i,p] * (draw.lit + draw.scene)
    draw.restype = None
    return draw


def rgb(color):
    return tuple(bytes.fromhex(color[1:]))


def rotation(x=0, y=0, z=0):
    a,b,c = map(math.radians, (x,y,z))
    u,v,w = map(math.sin, (a,b,c))
    i,j,k = map(math.cos, (a,b,c))
    return np.array([[j*k, u*v*k-i*w, i*v*k+u*w],
                     [j*w, u*v*w+i*k, i*v*w-u*k], [-v, u*j, i*j]])


@lru_cache(maxsize=128)
def solid(shape, taper=1):
    if shape == 'box':
        vertices = np.array([[x,y,z] for z in (-.5,.5) for y in (-.5,.5) for x in (-.5,.5)])
        faces = [(0,1,3,2),(4,5,7,6),(0,1,5,4),(2,3,7,6),(0,2,6,4),(1,3,7,5)]
        return vertices[[t for a,b,c,d in faces for t in ((a,b,c),(a,c,d))]]
    steps = 12 if shape=='sphere' else 20
    s = np.arange(steps)*math.tau/steps
    ring = np.stack((np.cos(s), np.sin(s), np.zeros_like(s)), axis=1)
    rings = ([(math.sin(a), math.cos(a)) for a in np.linspace(-math.pi/2, math.pi/2, 8)]
             if shape=='sphere' else [(-1,0),(-1,1),(1,taper),(1,0)])
    mesh = np.array([ring*r+[0,0,z] for z,r in rings])*.5
    rotated = np.roll(mesh, 1, axis=1)
    # Only one triangle of each quad has area at a cap or pole.
    patches = np.stack((mesh[1:],mesh[:-1],rotated[1:],rotated[1:],mesh[:-1],
                        rotated[:-1]), axis=2).reshape(-1,steps,2,3,3)
    return np.concatenate((patches[0,:,0], patches[1:-1].reshape(-1,3,3), patches[-1,:,1]))


# The first 14 columns are the original room_draw ABI. New renderers also
# receive a material number and three compact signed XYZ vertex normals.
FINISH = {'wood':4, 'fabric':7, 'weave':7, 'velvet':8, 'leather':9, 'boucle':10,
          'metal':11, 'ceramic':12, 'marble':13, 'stone':13, 'mirror':14,
          'leaf':15, 'paint':16, 'concrete':17, 'slate':18, 'wax':19, 'shade':20,
          'flame':21, 'paper':22, 'charcoal':23}


def triangles(vertices, color, idx=-2, glow=0, finish=0, normals=None):
    result = np.zeros((len(vertices),18), np.float32)
    result[:,:9] = vertices.reshape(-1,9)
    result[:,9:12] = rgb(color) if isinstance(color,str) else color
    result[:,12:15] = idx,glow,finish
    if normals is not None:
        packed = result[:,15:].view(np.int8).reshape(-1,3,4)
        packed[:,:,:3] = np.rint(normals*127).astype(np.int8)
    return result


def vertex_normals(vertices, indices):
    """Average adjacent normals on sewn panels and curved surfaces, preserving creases."""
    a,b,c = vertices.transpose(1,0,2)
    normal = np.cross(b-a,c-a)
    normal /= np.maximum(1e-12,np.linalg.norm(normal,axis=1,keepdims=True))
    sums = np.column_stack([np.bincount(indices.ravel(),v.repeat(3)) for v in normal.T])
    sums /= np.maximum(1e-12,np.linalg.norm(sums,axis=1,keepdims=True))
    corners = sums[indices]
    hard = np.einsum('ijk,ik->ij',corners,normal)<.74
    return np.where(hard[:,:,None],normal[:,None,:],corners)


@lru_cache(maxsize=96)
def rounded_box(size,radius):
    """Project the corners and edge strips onto a fillet. Leave the broad faces flat."""
    half = np.array(size)*.5
    core = half-radius
    patches = []
    for axis in range(3):
        points = np.empty((4,4,3))
        for j in (1,2):
            dim = (axis+j)%3
            edge = [-half[dim],-core[dim],core[dim],half[dim]]
            points[:,:,dim] = edge if j==1 else np.array(edge)[:,None]
        for side in (-1,1):
            points[:,:,axis] = side*half[axis]
            patches.append(np.stack((points[:-1,:-1],points[:-1,1:],points[1:,1:],points[1:,:-1]),axis=2))
    grid = np.concatenate(patches)[:,:,[0,1,2,0,2,3]].reshape(-1,3,3)
    origin = np.clip(grid,-core,core)
    normal = grid-origin
    normal /= np.maximum(1e-12,np.linalg.norm(normal,axis=2,keepdims=True))
    return origin+radius*normal, normal


@lru_cache(maxsize=1)
def _landscape(pos, size):
    """Spend the triangle budget on trees and ridgelines in the framed print."""
    nx, ny = 192, 120
    source = exterior('highlands')
    if source.isNull():
        return triangles(solid('box')*size+pos, '#a49374')
    # Match the 8:5 centre crop in the Cycles material.
    width = round(source.width()*.9)
    image = source.copy((source.width()-width)//2, 0, width, source.height())
    image = image.scaled(nx, ny, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    image = image.convertToFormat(QImage.Format_RGBA8888)
    colors = np.frombuffer(image.constBits(), np.uint8).reshape(ny,nx,4)[:,:,:3]
    blocks = colors.reshape(ny//2,2,nx//2,2,3)
    # Refine the highest-contrast third of the 2x2 cells, leaving the sky
    # and distant hills as a single area-averaged sample per cell.
    contrast = np.ptp(blocks,axis=(1,3)).max(axis=2)
    split = np.zeros(contrast.shape,bool)
    split.flat[np.argsort(contrast.ravel(),kind='stable')[-contrast.size//3:]] = True
    fine = split.repeat(2,axis=0).repeat(2,axis=1)
    palette = np.concatenate((blocks.mean(axis=(1,3))[~split], colors[fine]))
    cells = []
    for mask in (~split, fine):
        y,x = np.nonzero(mask)
        u = (x[:,None]+[0,1,1,0])/mask.shape[1]-.5
        v = .5-(y[:,None]+[1,1,0,0])/mask.shape[0]
        cells.append(np.stack((u,np.full_like(u,-.5),v),axis=2)*size+pos)
    vertices = np.concatenate(cells)[:,[0,1,2,0,2,3]].reshape(-1,3,3)
    return triangles(vertices, palette.repeat(2,axis=0))


@lru_cache(maxsize=4)
def _map_colors(cols, rows):
    """One sample of the Cycles equirectangular print per draft grid cell."""
    source = exterior('globe')
    image = source.scaled(cols,rows,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
    if image.isNull():
        return None
    image = image.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(image.constBits(),np.uint8).reshape(rows,cols,4)[::-1,:,:3].copy()


def _globe(pos, size, angles, paint, miniature):
    # Longitude and latitude are local, so moving the globe's pole or
    # spinning the sphere carries both the chart and its normals with it.
    n = 32 if miniature else 96
    colors = _map_colors(n,n//2)
    if colors is None:
        return triangles(solid('sphere')*size+pos,paint)
    sea = colors[:,:,1:2] > colors[:,:,:1]
    ink = np.where(sea,.48*colors+.52*np.asarray(rgb(paint)),colors)
    u,v = np.meshgrid(np.linspace(-math.pi,math.pi,n+1),
                      np.linspace(-math.pi/2,math.pi/2,n//2+1))
    grid = np.stack((np.cos(v)*np.cos(u),np.cos(v)*np.sin(u),np.sin(v)),axis=2)
    cells = np.stack((grid[:-1,:-1],grid[:-1,1:],grid[1:,1:],grid[1:,:-1]),axis=2)
    unit = cells[:,:,[0,1,2,0,2,3]].reshape(-1,3,3)
    rot = rotation(*angles).T
    normals = (unit/size) @ rot
    normals /= np.linalg.norm(normals,axis=2,keepdims=True)
    return triangles((.5*unit*size) @ rot + pos,ink.reshape(-1,3).repeat(2,axis=0),
                     normals=normals)


def blanket(kind, options, source=None):
    vertices, faces, slots = room_throws.mesh(options['throw'], options['drape'], kind=kind)
    if kind == 'glb':
        import room_throw_fit
        vertices = room_throw_fit.fit(vertices, source, options['drape'], options['sofa_front'])
    quads = np.asarray(vertices)[np.asarray(faces)]
    colors = np.asarray([rgb(c) for c in room_throws.palette(options)])[slots]
    return triangles(quads[:,[0,1,2,0,2,3],:].reshape(-1,3,3), colors.repeat(2, axis=0),finish=FINISH['weave'])


@lru_cache(maxsize=16)
def fitted_blanket(path, stamp, decor):
    mesh, _ = glb_mesh(path, stamp)
    return blanket('glb', dict(decor), mesh[:,:9].reshape(-1,3,3))


@lru_cache(maxsize=512)
def _piece(shape, size):
    """Cache draft geometry before pose and tint. Reuse small shelf parts."""
    flags = None
    ribs = None
    if shape == 'cushion':
        from room_models import cushion
        points, faces = cushion(size, draft=True)
    elif shape == 'leaf_blade':
        from room_models import leaf_blade
        points, faces, ribs = leaf_blade(size, draft=True)
    else:
        points, faces, *extra = GENERATORS[shape](shape, size, draft=True)
        if extra:
            flags = np.asarray(extra[0], bool)
    indices = np.asarray(faces)
    if indices.shape[1] == 4:
        indices = indices[:, [0,1,2,0,2,3]].reshape(-1,3)
        if flags is not None:
            flags = flags.repeat(2)
    xyz = np.asarray(points)[indices]
    normals = None
    if flags is None or flags.any():
        normals = vertex_normals(xyz,indices)
        if flags is not None:
            normals[~flags] = 0  # The rasterizer uses the geometric normal on flat faces.
    return xyz, normals, ribs


@lru_cache(maxsize=128)
def _cylinder_normals(size, taper):
    """Analytic side normals on circular and elliptical turnings, flat end caps."""
    unit = solid('cylinder', taper)
    normals = unit.copy()
    radial = np.linalg.norm(unit[:,:,:2],axis=2)
    normals[:,:,2] = radial*(1-taper)*.5
    normals /= size
    normals /= np.maximum(1.e-12, np.linalg.norm(normals,axis=2,keepdims=True))
    normals[np.ptp(unit[:,:,2],axis=1)==0] = 0
    return normals


@lru_cache(maxsize=144)
def prototype(kind, color, rows, stocked, spin, empty, styles, seed, finish, decor=()):
    meshes = []
    options = dict(decor)
    if kind=='pillow':
        vertices, faces, slots = room_pillows.mesh(*options['cut'], draft=True)
        palette = room_pillows.palette(color,options['trim'])
        colors = np.asarray([rgb(c) for c in palette])[slots]
        indices = np.asarray(faces)[:,[0,1,2,0,2,3]].reshape(-1,3)
        points = np.asarray(vertices)[indices]
        return triangles(points,colors.repeat(2,axis=0),finish=FINISH[options.get('textile','fabric')],
                         normals=vertex_normals(points,indices))
    if kind in room_throws.SOFAS and options.get('throw','None') != 'None':
        meshes.append(blanket(kind, options))
    for shape, pos, size, paint, mat, angles, bevel, taper in parts(
            kind, color, shelves=rows, stocked=stocked, spin=spin, empty=empty, rows=styles,
            seed=seed, decor=decor):
        if mat=='art':
            meshes.append(_landscape(pos, size))
            continue
        if mat=='globe':
            meshes.append(_globe(pos,size,angles,paint,kind!='globe'))
            continue
        if mat=='wood' and finish!='original':
            paint=data.WOODS[finish]
        normals = None
        surface = FINISH.get(mat,0)
        if mat=='wood':
            surface += size.index(max(size))
        if shape in GENERATORS or shape in ('leaf_blade','cushion'):
            points, normals, ribs = _piece(shape,tuple(size))
            if ribs is not None:
                paint = np.asarray([rgb(paint),rgb('#779145')])[ribs].repeat(2, axis=0)
            elif shape in ('chart_west','chart_east'):
                n = math.isqrt(len(points)//2)
                ink = _map_colors(2*n,n)
                if ink is not None:
                    half = ink[:,:n] if shape=='chart_west' else ink[:,n:]
                    paint = (.82*half+.18*np.asarray(rgb(paint))).reshape(-1,3).repeat(2,axis=0)
            elif shape=='fire_tongue':
                t = (points[:,:,2].mean(axis=1)/size[2]+.5)[:,None]
                paint = (1-t)**2*np.asarray([80,156,63])+np.asarray([174,32,4])
            rot = rotation(*angles).T
            vertices = points @ rot + pos
            if normals is not None:
                normals = normals @ rot
        elif shape=='box' and bevel>=.006 and kind not in data.SHELVES and max(size)>.13:
            points,normals = rounded_box(tuple(size),bevel)
            rot = rotation(*angles).T
            vertices = points @ rot + pos
            normals = normals @ rot
        else:
            unit = solid(shape,taper)
            rot = rotation(*angles).T
            vertices = (unit*size) @ rot + pos
            if shape=='cylinder' and max(size[:2])>.017:
                normals = _cylinder_normals(tuple(size), taper) @ rot
            elif shape=='sphere' and max(size)>.017:
                normals = (unit/size) @ rot
                normals /= np.maximum(1e-12,np.linalg.norm(normals,axis=2,keepdims=True))
        meshes.append(triangles(vertices, paint, glow={'flame':1.4,'shade':.4}.get(mat,0),
                                finish=surface,normals=normals))
    return np.concatenate(meshes)


def imported(obj):
    try:
        p = Path(obj['path'])
        return glb_mesh(str(p), p.stat().st_mtime_ns)
    except (OSError, ValueError, IndexError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        # Complex/compressed GLBs still render through Blender. Mark the proxy.
        return None


def _cluster(xyz, faces, limit):
    """Merge nearby vertices and discard only collapsed faces, retaining the silhouette."""
    if len(faces) <= limit:
        return xyz[faces], faces
    low, span = xyz.min(axis=0), np.maximum(np.ptp(xyz, axis=0), 1.e-7)
    if not np.isfinite(span).all():
        raise ValueError('Invalid GLB positions.')
    # Adapt the grid to the actual surface density. Chunk large index buffers
    # so intermediate arrays stay small even on multi-million triangle meshes.
    grid = max(2, int(math.sqrt(limit / 6)))
    while grid:
        code = np.zeros(len(xyz), np.int32)
        for axis in range(3):
            code *= grid+1
            code += np.rint((xyz[:,axis]-low[axis])*(grid/span[axis])).astype(np.int32)
        kept, total = [], 0
        for start in range(0, len(faces), 65536):
            batch = faces[start:start+65536]
            a, b, c = code[batch].T
            live = batch[(a != b) & (b != c) & (a != c)]
            total += len(live)
            if total > limit:
                break
            kept.append(live)
        if 0 < total <= limit:
            source = np.concatenate(kept)
            _, indices = np.unique(code[source].ravel(), return_inverse=True)
            points = xyz[source.ravel()]
            count = np.bincount(indices)
            centers = np.column_stack([np.bincount(indices, weights=v) / count for v in points.T])
            return centers[indices].reshape(-1,3,3), source
        grid = int(grid*.72)
    raise ValueError('Use a box proxy for this mesh.')


def _texture(doc, buffer, index):
    """Read a compact copy of an embedded base-color image for triangle shading."""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImageReader
    image = doc['images'][index]
    kind = {'image/jpeg': b'jpeg', 'image/png': b'png'}.get(image.get('mimeType'))
    view = doc['bufferViews'][image['bufferView']]
    start, length = view.get('byteOffset',0), view['byteLength']
    if not kind or length > 24 * 1024**2:
        return None
    stream = QBuffer()
    stream.setData(buffer[start:start+length].tobytes())
    stream.open(QIODevice.ReadOnly)
    reader = QImageReader(stream, kind)
    size = reader.size()
    if size.isEmpty() or max(size.width(), size.height()) > 4096:
        return None
    if max(size.width(),size.height()) > 512:
        reader.setScaledSize(size.scaled(512,512,Qt.KeepAspectRatio))
    image = reader.read().convertToFormat(QImage.Format_RGBA8888)
    if image.isNull():
        return None
    return np.frombuffer(image.constBits(),np.uint8).reshape(image.height(),image.width(),4)[:,:,:3].copy()


@lru_cache(maxsize=32)
def glb_mesh(path, stamp):
    """Static placement proxy. At most 48k triangles (~3.3 MiB) per cached model."""
    doc, offset = data.glb_header(path)
    buffer = np.memmap(path, offset=offset, dtype=np.uint8, mode='r')

    def read(idx, kind):
        if type(idx) is not int or idx < 0:
            raise ValueError('Invalid GLB accessor index.')
        a = doc['accessors'][idx]
        if type(a['bufferView']) is not int or a['bufferView'] < 0:
            raise ValueError('Invalid GLB buffer view index.')
        view = doc['bufferViews'][a['bufferView']]
        size = {'VEC3':3,'VEC2':2,'SCALAR':1}[kind]
        fmt = np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[a['componentType']])
        local, count = a.get('byteOffset',0), a['count']
        step = view.get('byteStride',fmt.itemsize*size)
        width = fmt.itemsize * size
        if (a['type'] != kind or 'sparse' in a or type(count) is not int or not 0 < count <= 12000000
                or type(step) is not int or not width <= step <= 252 or type(local) is not int or local < 0
                or local + (count-1)*step + width > view['byteLength']
                or (kind == 'VEC3' and fmt.kind != 'f') or (kind == 'SCALAR' and fmt.kind != 'u')):
            raise ValueError('Invalid or unsupported GLB accessor.')
        start = view.get('byteOffset',0)+local
        return np.ndarray((count,size), fmt, buffer, start, (step,fmt.itemsize))

    textures = {}
    def colors(part, faces):
        mat = doc['materials'][part['material']] if 'material' in part else {}
        pbr = mat.get('pbrMetallicRoughness',{})
        info = pbr.get('baseColorTexture')
        factor = pbr.get('baseColorFactor', [1]*4 if info else [.65,.59,.48,1])
        tint = np.sqrt(np.clip(factor[:3],0,1))
        if info:
            texture = doc['textures'][info['index']]
            idx = texture.get('source')
            attr = 'TEXCOORD_' + str(info.get('texCoord', 0))
            if idx is not None and attr in part['attributes']:
                if idx not in textures and len(textures) < 8:
                    textures[idx] = _texture(doc, buffer, idx)
                image = textures.get(idx)
                if image is not None:
                    uv = read(part['attributes'][attr], 'VEC2')[faces]
                    centers = uv.mean(axis=1)
                    if uv.dtype.kind == 'u':
                        centers /= np.iinfo(uv.dtype).max
                    # glTF uses a top-left origin. Sample one texel at each
                    # triangle's centroid. Cycles keeps the full material.
                    sampler = doc['samplers'][texture['sampler']] if 'sampler' in texture else {}
                    for axis, key in enumerate(('wrapS', 'wrapT')):
                        mode = sampler.get(key,10497)
                        coord = centers[:,axis]
                        if mode == 33071:    # Clamp to edge
                            coord[:] = np.clip(coord,0,1)
                        elif mode == 33648:  # Mirrored repeat
                            coord[:] = 1 - abs(coord % 2 - 1)
                        else:
                            coord %= 1
                    size = np.array(image.shape[1::-1])
                    pixels = np.minimum((centers * size).astype(np.int32), size-1)
                    return image[pixels[:,1],pixels[:,0]] * tint
        return tint*218

    pieces = []
    visited = set()
    def visit(index, parent):
        if index in visited or len(visited)>2048:
            raise ValueError('Invalid node tree.')
        visited.add(index)
        node = doc['nodes'][index]
        if 'matrix' in node:
            transform = np.array(node['matrix'], float).reshape(4,4).T
        else:
            x,y,z,w = node.get('rotation',[0,0,0,1])
            transform = np.eye(4)
            transform[:3,:3] = np.array([
                [1-2*y*y-2*z*z, 2*x*y-2*z*w, 2*x*z+2*y*w],
                [2*x*y+2*z*w, 1-2*x*x-2*z*z, 2*y*z-2*x*w],
                [2*x*z-2*y*w, 2*y*z+2*x*w, 1-2*x*x-2*y*y]]) * node.get('scale',[1]*3)
            transform[:3,3] = node.get('translation',[0]*3)
        m = parent @ transform
        for child in node.get('children', []):
            visit(child, m)
        if 'mesh' not in node:
            return
        for part in doc['meshes'][node['mesh']]['primitives']:
            if part.get('mode',4) != 4:
                continue
            xyz = read(part['attributes']['POSITION'], 'VEC3')
            ids = read(part['indices'],'SCALAR') if 'indices' in part else None
            count = len(ids) if ids is not None else len(xyz)
            if count % 3 or len(pieces) >= 1024:
                raise ValueError('Unsupported GLB primitives.')
            pieces.append((part, xyz, ids, count//3, m))

    for idx in doc['scenes'][doc.get('scene',0)]['nodes']:
        visit(idx, np.eye(4))
    total = sum(n for _,_,_,n,_ in pieces)
    if not total or total > 4000000 or sum(len(xyz) for _,xyz,_,_,_ in pieces) > 12000000:
        raise ValueError('Use a proxy for this GLB.')
    # Reserve faces for every primitive, including small details in later meshes.
    base = min(128, 24000//len(pieces))
    remaining = 48000 - sum(min(n,base) for _,_,_,n,_ in pieces)
    meshes = []
    for part, xyz, ids, n, m in pieces:
        limit = n if total <= 48000 else min(n,base) + n*remaining//total
        if ids is None:
            ids = np.arange(len(xyz), dtype=np.int32)
        verts, faces = _cluster(xyz, ids.reshape(-1,3), limit)
        meshes.append(triangles(verts @ m[:3,:3].T + m[:3,3], colors(part,faces)))
    mesh = np.concatenate(meshes)
    vertices = mesh[:,:9].reshape(-1,3)
    vertices[:] = vertices[:,[0,2,1]]*[1,-1,1]
    dimensions = np.maximum(.001,np.ptp(vertices, axis=0))
    vertices[:] = (vertices-vertices.min(axis=0))/dimensions - [.5,.5,0]
    mesh[:,:9] = vertices.reshape(-1,9)
    if not np.isfinite(mesh).all() or not np.isfinite(dimensions).all():
        raise ValueError('Invalid geometry.')
    return mesh, tuple(map(float,dimensions))


def furniture(obj, idx):
    kind = obj['kind']
    size = np.array([obj[k] for k in ('w','d','h')],float)
    if kind == 'glb':
        source = imported(obj)
        mesh = source[0].copy() if source else triangles(solid('box')+[0,0,.5], '#7995ad')
        if source and room_throws.sofa(obj) and obj.get('throw','None') != 'None':
            path = Path(obj['path'])
            cloth = fitted_blanket(str(path), path.stat().st_mtime_ns, decor_options(obj))
            mesh = np.concatenate((mesh, cloth))
    else:
        # Posed pillow vertices already include the cut dimensions.
        if kind=='pillow':
            size[:]=1
        else:
            size /= MODELS[kind][2:5]
        mesh = prototype(kind, obj['color'], obj.get('shelves',0),obj.get('stocked',True),
                         obj.get('spin',0),tuple(obj.get('empty',[])),tuple(obj.get('rows',())),
                         obj.get('seed',0),obj.get('finish','original'),decor_options(obj)).copy()
    p = mesh[:,:9].reshape(-1,3,3)
    if obj.get('taper') or obj.get('lean'):
        t=p[:,:,2]*size[2]/obj['h']
        p[:,:,:2]*=(1+obj.get('taper',0)*t)[:,:,None]
        p[:,:,0]+=obj.get('lean',0)*t/size[0]
    # A single affine pass, without allocating two room-sized float64 buffers.
    transform = (rotation(z=obj['angle'])*size).T.astype(np.float32)
    p[:] = p @ transform
    p += np.asarray([obj['x'],obj['y'],obj['z']],np.float32)
    mesh[:,12] = idx
    mesh[:,13] *= obj['power']
    if not obj['power'] and kind in LIGHTS:
        mesh = mesh[mesh[:,14] != FINISH['flame']]
    return mesh


def floor_mesh(poly):
    # Ear clipping handles concave rooms without a fan spanning the recess.
    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    loop = list(poly)
    faces = []
    while len(loop)>2:
        for i, b in enumerate(loop):
            a,c = loop[i-1], loop[(i+1)%len(loop)]
            turn = side(a,b,c)
            if abs(turn)<1e-9:
                loop.pop(i)
                break
            if turn<0 or any(min(side(a,b,p),side(b,c,p),side(c,a,p))>=0
                             for p in loop if p not in (a,b,c)):
                continue
            faces.append([[*v,0] for v in (a,b,c)])
            loop.pop(i)
            break
        else:
            raise ValueError('Invalid floor outline.')
    return np.array(faces)


def walls(room, camera, mode):
    poly, h = room_curves.boundary(room), room['height']
    base = floor_mesh(poly)
    yield triangles(base, data.FLOORS[room['floor']])
    if mode=='camera':
        yield triangles(base+[0,0,h], '#ece5d8')
    if mode=='plan':
        return
    for i, a, b in room_curves.segments(room):
        dx,dy = b[0]-a[0],b[1]-a[1]
        if mode=='orbit' and dx*camera.front[1]-dy*camera.front[0]>=0:
            continue
        length = math.hypot(dx,dy)
        matrix = rotation(z=math.degrees(math.atan2(dy,dx)))
        def wall(x1,x2,z1,z2,trim=False):
            position = [(x1+x2)/2, .012 if trim else -.08, (z1+z2)/2]
            size = [x2-x1,.025 if trim else .16,z2-z1]
            return triangles((solid('box')*size+position) @ matrix.T + [*a,0],
                             '#f3eadf' if trim else room['wall'])
        openings = []
        bounds = [0,length]
        for obj in room['objects']:
            if obj['kind'] in data.OPENINGS and obj['wall']==i:
                x = math.dist(a,(obj['x'],obj['y']))
                openings.append((x-obj['w']/2,x+obj['w']/2,obj['z'],obj['z']+obj['h']))
                bounds.extend(openings[-1][:2])
        bounds.sort()
        for left,right in zip(bounds,bounds[1:]):
            if right-left<.00001:
                continue
            z = 0
            for bottom,top in sorted((z1,z2) for x1,x2,z1,z2 in openings if x1<(left+right)/2<x2):
                if bottom>z:
                    yield wall(left,right,z,bottom)
                z = top
            if z<h:
                yield wall(left,right,z,h)
            if not any(x1<(left+right)/2<x2 and z1<.1 for x1,x2,z1,z2 in openings):
                yield wall(left,right,0,.105,True)


class Projection:
    def __init__(self, room, mode, w, h, yaw=-65, pitch=35, zoom=1., pan=(0,0), focus=None, level=None):
        self.w,self.h = w,h
        self.perspective = mode=='camera'
        if self.perspective:
            cam = room['cameras'][room['active']]
            self.eye = np.array([cam[k] for k in ('x','y','z')])
            front = np.array([cam[k] for k in ('tx','ty','tz')])-self.eye
            self.front = front/np.linalg.norm(front)
            self.scale = w*cam['lens']/36
        else:
            poly = np.array(room_curves.boundary(room))
            center = (poly.max(axis=0)+poly.min(axis=0))/2
            width, depth = np.ptp(poly,axis=0)
            if mode=='plan':
                self.front = np.array([0,0,-1.])
                self.scale = .78*zoom*min(w/width,h/depth)
                elevation = 0
            else:
                a,b = map(math.radians,(yaw,pitch))
                self.front = -np.array([math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)])
                elevation = room['height']*.4
                self.scale = .86*zoom*min(w/(width*abs(math.sin(a))+depth*abs(math.cos(a))),
                    h/((width*abs(math.cos(a))+depth*abs(math.sin(a)))*math.sin(b)+room['height']*math.cos(b)))
            if focus is not None:
                obj=room['objects'][focus]
                center=obj['x'],obj['y']
                elevation=obj['z']+obj['h']*.52
                angle=a-math.radians(obj['angle'])
                span=obj['w']*abs(math.sin(angle))+obj['d']*abs(math.cos(angle))
                depth=obj['w']*abs(math.cos(angle))+obj['d']*abs(math.sin(angle))
                height=obj['h']
                if level is not None and obj['kind'] in data.SHELVES:
                    from room_surfaces import heights
                    pitch=height/(obj.get('shelves') or 6)
                    elevation=heights(obj)[level]+pitch*.4
                    height=min(height,2.4*pitch)
                self.scale=.72*zoom*min(w/span,h/(depth*math.sin(b)+height*math.cos(b)))
            self.eye = np.array([*center,elevation])-self.front*350
        self.right = np.cross(self.front,[0,0,1]) if mode!='plan' else np.array([1.,0,0])
        self.right /= np.linalg.norm(self.right)
        self.up = np.cross(self.right,self.front)
        if not self.perspective:
            self.eye += (pan[1]*self.up-pan[0]*self.right)/self.scale

    def screen(self,x,y,z=0):
        p = np.array([x,y,z])-self.eye
        f = self.scale/max(.025,self.front@p) if self.perspective else self.scale
        return self.w/2+f*(self.right@p),self.h/2-f*(self.up@p)

    def floor(self,x,y,z=0):
        delta = ((x-self.w/2)*self.right+(self.h/2-y)*self.up)/self.scale
        start = self.eye if self.perspective else self.eye+delta
        direction = self.front+delta if self.perspective else self.front
        if abs(direction[2])<1.e-5 or (start[2]-z)*direction[2]>=0:
            return None
        return tuple(map(float,(start-direction*((start[2]-z)/direction[2]))[:2]))


@lru_cache(maxsize=2)
def exterior(stem):
    return QImage(str(ROOT/'scenes'/(stem+'.png')))


def draw(room, view, mode, selected=-1, focus=None, cache=None):
    w,h = view.w,view.h
    image = QImage(w,h,QImage.Format_RGB32)
    image.fill(QColor('#1a1d23'))
    renderer=_renderer()
    items = list(walls(room,view,mode)) if focus is None else []
    visible = {focus}
    perimeter=room_curves.boundary(room)
    budget=800000
    current={}
    for idx,obj in enumerate(room['objects']):
        if focus is not None and idx!=focus and obj.get('support',[-1])[0] not in visible:
            continue
        if mode=='orbit' and focus is None and idx!=selected and obj['kind'] in (*data.SHELVES,'gallery','curtains','blinds','blackboard'):
            a=math.radians(obj['angle'])
            if view.front[0]*math.sin(a)-view.front[1]*math.cos(a)>.09:
                step=max(.75,obj['d'])
                if not data.contains(perimeter,obj['x']-step*math.sin(a),obj['y']+step*math.cos(a)):
                    continue
        visible.add(idx)
        old=cache.get(idx) if cache is not None else None
        if budget<=0 and idx!=selected and idx!=focus:
            proxy=dict(obj,kind='glb',path='')
            mesh=furniture(proxy,idx)
        elif old and old[0]==obj:
            mesh=old[1]
        else:
            mesh=furniture(obj,idx)
        if budget>0:
            current[idx]=(obj,mesh)
        budget-=len(mesh)
        items.append(mesh)
    if cache is not None:
        cache.clear()
        cache.update(current)
    image,ids=raster(image,items,view,room,selected,mode=='plan')
    if mode=='camera' and hasattr(renderer,'sky'):
        import room_outside
        room_outside.fill(image,room,view,ids,renderer)
    return image,ids


def _lights(room, daylight):
    """Soft sources in world metres, shared with Cycles' fixture locations."""
    for obj in room['objects']:
        kind, power = obj['kind'], obj['power']
        if not power or (kind == 'tree' and obj.get('lights') == 'Off'):
            continue
        if kind in ('window','glassdoor','opening'):
            area = obj['w']*obj['h']
            if daylight:
                yield (obj['x'], obj['y'], obj['z']+obj['h']*.52, .35*area,
                       .88, .95, 1., .215*daylight*power*area)
        elif kind in LIGHTS:
            loc, watts, color, radius = LIGHTS[kind]
            if kind == 'tree':
                color = {'Ice blue':'#9ddcff', 'Candlelight':'#ffac54'}.get(obj.get('lights'),color)
            scale = np.array([obj[k] for k in 'wdh']) / MODELS[kind][2:5]
            p = rotation(z=obj['angle']) @ (loc*scale) + [obj['x'],obj['y'],obj['z']]
            # Soften the near field over the luminous area of the shade.
            yield (*p, (.055+radius*min(scale)*1.75)**2,
                   *((c/255)**1.45 for c in rgb(color)), .0048*power*watts)


def raster(image, items, view, room, selected, plan=False):
    a,b = math.radians(room['azimuth']), math.radians(room['altitude'])
    sun = [math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)]
    warmth = room['warmth']
    light = [.8+.4*warmth,1,1.2-.6*warmth]
    import room_outside
    direct,sky=room_outside.weather_light(room)
    ambient = 1.15 if plan else .5+.32*room['ambient']+.21*room['daylight']*sky
    args = np.array([*view.eye,*view.right,*view.up,*view.front,view.scale,view.perspective,
                     ambient,1 if plan else 2**(.45*room['exposure']),*sun,
                     .12 if plan else room['sun']*.37*direct,*light],np.float32)
    mesh = np.ascontiguousarray(np.concatenate(items),np.float32)
    if mesh.shape[1]!=18 or len(args)!=23 or not np.isfinite(args).all():
        raise ValueError('Invalid projection.')
    ids = np.empty((image.height(),image.width()),np.int32)
    draw = _renderer()
    extra = ()
    if draw.lit:
        # The local frame keeps grain aligned as furniture turns. The inverse
        # scale transforms normals correctly under independent dimension edits.
        frames = np.empty((len(room['objects']),9 if draw.scene else 8),np.float32)
        for i,obj in enumerate(room['objects']):
            a = math.radians(obj['angle'])
            dims = MODELS[obj['kind']][2:5] if obj['kind'] not in ('pillow','glb') else None
            inverse = [v/obj[k] for k,v in zip('wdh',dims)] if dims else (1.,1.,1.)
            frames[i,:8] = obj['x'],obj['y'],obj['z'],math.cos(a),math.sin(a),*inverse
            if draw.scene:
                frames[i,8] = obj.get('support',(-1,))[0] if obj['kind']!='pillow' else -1
        extra = len(frames),frames.ctypes.data
        if draw.scene:
            sources = [] if plan else list(_lights(room, room['daylight']*sky))
            lights = np.asarray(sources, np.float32).reshape(-1, 8)
            extra += len(lights), lights.ctypes.data
    else:
        mesh = np.ascontiguousarray(mesh[:,:14])  # Earlier Windows DLLs
    draw(image.width(),image.height(),args.ctypes.data,len(mesh),mesh.ctypes.data,selected,
         np.frombuffer(image.bits(),np.uint8).ctypes.data,ids.ctypes.data,*extra)
    return image,ids
