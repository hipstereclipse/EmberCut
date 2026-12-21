"""Geometry, camera projections and visibility for the interactive room editor."""
from __future__ import annotations

import ctypes
from copy import deepcopy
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
from PySide6.QtGui import QImage, QColor

import room_data as data
import room_sky
import room_curves
from room_models import LIGHTS, MODELS, parts, decor_options, local_dimensions
from room_mesh import GENERATORS
import room_pillows
import room_rugs
import room_throws
import room_life
import room_mantels

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def _renderer():
    if os.name == 'nt':
        path = ROOT / 'windows/bin/embercut_room.dll'
    else:
        src = ROOT / 'room_view.cpp'
        build = hashlib.sha256(src.read_bytes())
        for header in ('room_surfaces_draft.hpp','room_prints.hpp','room_sky.hpp'):
            build.update((ROOT/header).read_bytes())
        digest = build.hexdigest()[:16]
        folder = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache') / 'Embercut'
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / f'room-{digest}.so'
        if not path.exists():
            compiler = shutil.which('c++')
            if not compiler:
                raise RuntimeError('Install g++ to build the 3D placement view.')
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                file = Path(temp)/path.name
                result = subprocess.run([compiler, '-O3', '-fno-math-errno', '-std=c++17', '-pthread', '-fPIC', '-shared',
                                         str(src), '-o', str(file)], capture_output=True, timeout=90)
                if result.returncode:
                    raise RuntimeError(result.stderr.decode(errors='replace')[-600:])
                os.replace(file, path)
    lib = ctypes.CDLL(str(path))
    draw = (getattr(lib, 'room_draw_interactive', None) or getattr(lib, 'room_draw_scene', None)
            or getattr(lib, 'room_draw_lit', None) or lib.room_draw)
    draw.interactive = hasattr(lib, 'room_draw_interactive')
    draw.scene = draw.interactive or hasattr(lib, 'room_draw_scene')
    draw.lit = draw.scene or hasattr(lib, 'room_draw_lit')
    i, p = ctypes.c_int, ctypes.c_void_p
    draw.coats = hasattr(lib,'room_coats')
    draw.mantels = hasattr(lib,'room_mantels')
    draw.optics = hasattr(lib,'room_optics')
    draw.sky_fields = hasattr(lib,'room_sky_v2')
    if draw.sky_fields or hasattr(lib,'room_sky'):
        draw.sky = lib.room_sky_v2 if draw.sky_fields else lib.room_sky
        draw.sky.argtypes = [i,i,p,p,p,i,i,p]
        draw.sky.restype = None
        if hasattr(lib,'room_sky_v3'):
            draw.garden = lib.room_sky_v3
            draw.garden.argtypes = [*draw.sky.argtypes, p]
            draw.garden.restype = None
        if hasattr(lib,'room_sky_v4'):
            draw.framed_sky = lib.room_sky_v4
            draw.framed_sky.argtypes = [*draw.sky.argtypes, p, p]
            draw.framed_sky.restype = None
    draw.argtypes = [i, i, p, i, p, i, p, p] + [i,p] * (draw.lit + draw.scene)
    if draw.interactive:
        draw.prepare = lib.room_prepare
        draw.prepare.argtypes = [p, i, p, i, p, p]
        draw.prepare.restype = p
        draw.interrupt = lib.room_interrupt
        draw.interrupt.argtypes = [p]
        draw.interrupt.restype = None
        draw.release = lib.room_release
        draw.release.argtypes = [p]
        draw.release.restype = None
        draw.argtypes += [p,p,i,p]
        draw.grade = lib.room_grade
        draw.grade.argtypes = [i,i,p,p]
        draw.grade.restype = None
    draw.restype = i if draw.interactive else None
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
          'limestone':17, 'travertine':13, 'fireclay':17, 'fieldstone':17, 'plaster':17,
          'metal':11, 'ceramic':12, 'marble':13, 'stone':13, 'mirror':14,
          'leaf':15, 'paint':16, 'concrete':17, 'slate':18, 'wax':19, 'shade':20,
          'flame':21, 'paper':22, 'charcoal':23, 'rug':47,
          'knit':58, 'satin':59, 'felt':60, 'lacquer':61, 'rind':62,
          'bauble':63, 'giftwrap':64, 'kraft':65}

# Keep the stock finish IDs for older native renderers. Each of the three
# timber axes gets its own ID. Other objects retain their existing finishes.
_MANTEL_FINISH = {'fieldstone':66, 'limestone':67, 'travertine':68, 'fireclay':69,
                   'wood':70, 'ceramic':73, 'slate':74, 'marble':75, 'metal':76}

# Extra trim is instanced on top of the economical navigation meshes.
# Keep the whole room inside the placement renderer's triangle budget.
_CLOSE_DECOR = frozenset(('wreath', 'garland', 'stocking', 'nutcracker', 'snowman',
                           'gifts', 'advent', 'witchhat', 'ghost', 'jackolantern', 'pumpkin'))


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


def _interactive_renderer():
    # Older Windows builds still use a flat color for each triangle.
    return os.name != 'nt' or getattr(_renderer(), 'interactive', False)


def _print_grid(mesh, cols, rows, material):
    """Carry a UV grid address in the three unused normal padding bytes.

    The sign of the column count selects the triangle in the quad, with
    corners (00,10,11) then (00,11,01). Keep the base color for fallback.
    """
    assert 0 < cols < 127 and 0 < rows < 127 and len(mesh) == 2*cols*rows
    meta = mesh[:,15:].view(np.int8).reshape(rows,cols,2,3,4)[:,:,:,:,3]
    meta[:,:,:,0] = np.arange(cols)[None,:,None]
    meta[:,:,:,1] = np.arange(rows)[:,None,None]
    meta[:,:,:,2] = (cols,-cols)
    mesh[:,14] = material
    return mesh


@lru_cache(maxsize=1)
def _landscape(pos, size):
    """Apply the same centre crop as Cycles. Resolve the print per pixel."""
    n = 12 if _interactive_renderer() else 110
    source = exterior('highlands')
    if source.isNull():
        return triangles(solid('box')*size+pos, '#a49374')
    width = round(source.width()*.9)
    image = source.copy((source.width()-width)//2, 0, width, source.height())
    image = image.scaled(n, n, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    image = image.convertToFormat(QImage.Format_RGBA8888)
    colors = np.frombuffer(image.constBits(), np.uint8).reshape(n,n,4)[::-1,:,:3]
    y,x = np.indices((n,n))
    u = (x.ravel()[:,None]+[0,1,1,0])/n-.5
    v = (y.ravel()[:,None]+[0,0,1,1])/n-.5
    cells = np.stack((u,np.full_like(u,-.5),v),axis=2)*size+pos
    vertices = cells[:,[0,1,2,0,2,3]].reshape(-1,3,3)
    return _print_grid(triangles(vertices,colors.reshape(-1,3).repeat(2,axis=0)),n,n,32)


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
    n = 32 if miniature else 80 if _interactive_renderer() else 96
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
    mesh = triangles((.5*unit*size) @ rot + pos,ink.reshape(-1,3).repeat(2,axis=0),
                     normals=normals)
    _print_grid(mesh,n,n//2,33)
    # A triangle at each pole collapses to a line.
    valid = np.ones(len(mesh), bool)
    valid[:2*n:2] = False
    valid[-2*n+1::2] = False
    return mesh[valid]


def blanket(kind, options, source=None, fine=False):
    vertices, faces, slots = room_throws.mesh(options['throw'], options['drape'], detail=fine, kind=kind)
    if kind == 'glb':
        import room_throw_fit
        vertices = room_throw_fit.fit(vertices, source, options['drape'], options['sofa_front'])
    indices = np.asarray(faces)[:,[0,1,2,0,2,3]].reshape(-1,3)
    points = np.asarray(vertices)[indices]
    colors = np.asarray([rgb(c) for c in room_throws.palette(options)])[slots]
    return triangles(points,colors.repeat(2,axis=0),finish=FINISH['weave'],
                     normals=vertex_normals(points,indices))


@lru_cache(maxsize=16)
def fitted_blanket(path, stamp, decor):
    mesh, _ = glb_mesh(path, stamp)
    return blanket('glb', dict(decor), mesh[:,:9].reshape(-1,3,3))


@lru_cache(maxsize=512)
def _piece(shape, size, fine=False):
    """Cache draft geometry before pose and tint. Reuse small shelf parts."""
    flags = None
    ribs = None
    if shape == 'cushion':
        from room_models import cushion
        points, faces = cushion(size, draft=not fine)
    elif shape in ('lampbody','stoneware','urn_bowl','lampshade'):
        # Resolve the sides of each flute, not only its peaks and valleys.
        # Keep the simpler draft profile between rings.
        from room_furnishings import _PROFILES, revolve
        from room_tabletop import _SOLIDS
        profile = _SOLIDS[shape] if shape=='urn_bowl' else _PROFILES[shape]
        n = dict(lampbody=144,stoneware=64 if size[0]<.18 else 96,urn_bowl=120,lampshade=128)[shape]
        points, faces = revolve(shape, size, profile, n, True, shape=='lampshade')
    elif shape == 'sand_bulb' and _interactive_renderer():
        from room_furnishings import revolve
        from room_tabletop import _SOLIDS
        points, faces = revolve(shape, size, _SOLIDS[shape], 36, True)
    elif shape == 'leaf_blade':
        from room_models import leaf_blade
        points, faces, ribs = leaf_blade(size, draft=True)
    else:
        # Use the same fine curve as Cycles for a chart. One row spans
        # the page since the native renderer handles the print.
        chart = shape in ('chart_west','chart_east') and _interactive_renderer()
        points, faces, *extra = GENERATORS[shape](shape, size, draft=not (chart or fine))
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
def prototype(kind, color, rows, stocked, spin, empty, styles, seed, finish, decor=(), fine=False):
    meshes = []
    options = dict(decor)
    if kind=='pillow':
        vertices, faces, slots = room_pillows.mesh(*options['cut'], draft=not fine)
        palette = room_pillows.palette(color,options['trim'])
        colors = np.asarray([rgb(c) for c in palette])[slots]
        indices = np.asarray(faces)[:,[0,1,2,0,2,3]].reshape(-1,3)
        points = np.asarray(vertices)[indices]
        return triangles(points,colors.repeat(2,axis=0),finish=FINISH[options.get('textile','fabric')],
                         normals=vertex_normals(points,indices))
    if kind in room_throws.SOFAS and options.get('throw','None') != 'None':
        meshes.append(blanket(kind, options, fine=fine))
    mantel = kind=='fireplace' and (os.name!='nt' or getattr(_renderer(),'mantels',False))
    walnut = mantel and options.get('hearth_style') in room_mantels.WALNUT
    elements = parts(
            kind, color, shelves=rows, stocked=stocked, spin=spin, empty=empty, rows=styles,
            seed=seed, decor=decor, detail=fine or kind in ('rug','fireplace','lamp','tablelamp',
                                                    'candle','art','globe','atlas','hourglass') or
                                     (kind in ('clockcase','stove') and _interactive_renderer()))
    books = kind in data.SHELVES and _interactive_renderer()
    if books:
        from room_prints import BINDINGS, binding, stamp
        # The case, paper and tooling are registered at the same local centre.
        designs = {pos:(name.removeprefix('folio_'),paint) for name,pos,_,paint,*_ in elements
                   if name.removeprefix('folio_') in BINDINGS}
        pages = {pos:rgb(paint) for name,pos,_,paint,*_ in elements if name.endswith('shelf_pages')}
    for shape, pos, size, paint, mat, angles, bevel, taper in elements:
        if books and pos in pages:
            if shape.endswith('hardcover'):
                points, smooth = binding(tuple(size),shape.startswith('folio_'))
                rot = rotation(*angles).T
                mesh = triangles(points@rot+pos,paint,finish=FINISH[mat],normals=smooth@rot)
                stamp(mesh,*designs.get(pos,(None,None)),pages[pos])
                meshes.append(mesh)
                continue
            if shape.endswith('shelf_pages') or shape.removeprefix('folio_').startswith('spine_'):
                continue
        if mat=='art':
            meshes.append(_landscape(pos, size))
            continue
        if mat=='globe':
            meshes.append(_globe(pos,size,angles,paint,kind!='globe'))
            continue
        veneer = mat if mat in room_mantels.shelves.WOODS else ''
        if veneer:
            mat = 'wood'
        elif mat=='wood' and finish!='original':
            paint=data.WOODS[finish]
        normals = None
        surface = FINISH.get(mat,0)
        if mantel:
            surface = _MANTEL_FINISH.get(mat, surface)
        if shape == 'rug_fringe':
            surface = 7.5  # Woven cloth with twisted cords and floor contact.
        if mat=='rug':
            # 8 bits per dye in each float channel. Keep the integer part of
            # the material ID for the existing floor and contact shadow pass.
            trim = options.get('rug_trim', room_rugs.TRIM)
            paint = np.asarray(rgb(paint))+np.asarray(rgb(trim))/256
            design = options.get('rug_pattern','Berber')
            # Photograph IDs select a per-object texture in room_prints.
            pattern = room_rugs.PATTERNS.index('Solid' if design in room_rugs.PHOTOS else design)
            fibre = room_rugs.FIBRES.index(options.get('rug_fibre','Knotted wool'))
            surface += (pattern + 8*fibre)/32
        if mat=='glass' and _interactive_renderer():
            surface = 24
        if mat=='wood':
            if mantel:
                if veneer:
                    surface = 77 if veneer=='walnut_veneer' else 70
                elif finish!='original':
                    surface = FINISH['wood']
                elif walnut:
                    surface = 77
                surface += room_mantels.grain_axis(size)
            else:
                surface += size.index(max(size))
        if shape == 'rug_cut':
            coords,faces = room_rugs.mesh(options['rug_outline'],size,soft=True)
            vertices = np.asarray(coords)[faces]+pos
        elif shape in GENERATORS or shape in ('leaf_blade','cushion'):
            # Fine relief and raised embroidery are visible at close range.
            embroidery = ((kind == 'stocking' and shape != 'sock_loop')
                          or shape in ('guard_locks', 'guard_beard', 'ilex_fruit'))
            refine = embroidery or shape.startswith(('sofa_', 'mantel_', 'rug_')) or shape in (
                'patera','laurel','cushion','pearling','nailheads')
            points, normals, ribs = _piece(shape,tuple(size), fine and refine)
            if ribs is not None:
                paint = np.asarray([rgb(paint),rgb('#779145')])[ribs].repeat(2, axis=0)
            elif shape in ('chart_west','chart_east'):
                n = len(points)//2 if _interactive_renderer() else math.isqrt(len(points)//2)
                ink = _map_colors(2*n,1 if _interactive_renderer() else n)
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
        glow = {'flame':1.4, 'shade':.4}.get(mat,0)
        if shape=='mantel_coal' and mat=='flame':
            glow = .42
        if shape == 'fairy_light':
            glow = 1.8
        elif shape == 'lantern_glow':
            glow = 1.17
        mesh = triangles(vertices, paint, glow=glow, finish=surface, normals=normals)
        if shape == 'rug_cut':
            # Mark one directed edge per side, below the five style bits.
            edges = len(options['rug_outline'])
            mesh[-2*edges::2,14] += (3 if options['rug_edge']=='Fringe' else 2)/128
        if shape in ('chart_west','chart_east') and _interactive_renderer():
            _print_grid(mesh,len(mesh)//2,1,34 if shape=='chart_west' else 35)
        meshes.append(mesh)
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


@lru_cache(maxsize=8)
def _fibers(kind,color,draft):
    from room_fur import Coat
    rest=room_life.mesh(dict(kind=kind,color=color,action='still'),draft=draft)
    coat=Coat(kind,color,draft,rest,limit=9700 if draft else 85000)
    # The C++ preview interpolates this bind-space field along with pigment.
    # Store 7 bits in the unused byte of each packed normal.
    x,y,z=rest[0].T
    u=np.rint(7.5+7.45*np.sin(x*96+y*29-z*66))
    v=np.rint(3.5+3.48*np.sin(z*124+y*53+x*51))
    # Avoid the IEEE float NaN exponent in a reinterpreted packed normal.
    return coat,np.minimum(124,u*8+v).astype(np.uint8)


def living(obj,elapsed,fine=False):
    v,f,slots,palette=room_life.mesh(obj,elapsed,draft=not fine)
    kind=obj['kind']
    animal=room_life.animal(kind)
    draw=_renderer()
    optics=getattr(draw,'optics',False)
    names=np.array([m for _,m in palette])
    if animal:
        # The native pass shades the domed iris directly. Cycles traces a
        # separate tear film. Avoid opaque corneas and double catchlights.
        skip=names=='cornea'
        if optics and 'iris' in names:skip|=names=='glint'
        keep=~skip[slots]
        f,slots=f[keep],slots[keep]
    points=v[f]
    swatches=np.asarray([rgb(c) for c,_ in palette],np.float32)
    colors=swatches[slots]
    if animal:
        pigment=room_life.pigment(len(v),f,colors)
        colors=pigment[f].mean(axis=1)
    mesh=triangles(points,colors,normals=vertex_normals(points,f))
    finishes={'eye':'ceramic','fur':'velvet','petal':'leaf','nose':'leather',
              'feather':'velvet','hair':'velvet','glint':'ceramic','compound':'ceramic',
              'lip':'leather','lid':'leather','pupil':'ceramic','iris':'ceramic'}
    mesh[:,14]=np.asarray([FINISH.get(finishes.get(m,m),0) for _,m in palette])[slots]
    if getattr(draw,'coats',False):
        if animal:
            # Three sRGB bytes per corner fit exactly in one float32 integer.
            # Older binaries use the interpolated triangle average above.
            use=np.isin(names,('fur','feather'))[slots]
            packed=np.rint(pigment) @ np.array([65536,256,1],np.float32)
            mesh[use,9:12]=packed[f[use]]
            mesh[use,14]=51
            if optics:
                mesh[np.isin(names,('eye','compound'))[slots],14]=54
                mesh[(names=='nose')[slots],14]=56
                iris=np.isin(names,('iris','pupil'))[slots]
                if iris.any():
                    source=room_life.SOURCES[kind]
                    uv=source.eye_coords(kind,obj['color'],not fine)
                    xy=np.rint(np.clip(uv*1024+2048,0,4095))
                    mesh[iris,9:12]=(xy[:,0]*4096+xy[:,1])[f[iris]]
                    mesh[iris,14]=np.where((names=='iris')[slots[iris]],55,57)
                    # Seven bits of the iris swatch per corner, separate from UV.
                    pad=mesh[:,15:].view(np.uint8).reshape(-1,3,4)[:,:,3]
                    pad[iris]=swatches[slots[iris]]*.49
            if use.any():
                coat,grain=_fibers(kind,obj['color'],not fine)
                if optics:
                    pad=mesh[:,15:].view(np.uint8).reshape(-1,3,4)[:,:,3]
                    pad[use]=grain[f[use]]
                tips=coat.points(v,preview=True)
                dye=np.clip(coat.pigment(pigment,preview=True),0,255)
                # Use the surface normal under each follicle. Tiny flat wedge
                # normals otherwise flash from black to white during a turn.
                a,b,c=v[coat.anchor].transpose(1,0,2)
                roots=np.cross(b-a,c-a)
                roots/=np.maximum(1e-14,np.linalg.norm(roots,axis=1,keepdims=True))
                mesh=np.concatenate((mesh,triangles(tips,dye,finish=8,normals=roots[:,None,:])))
        else:
            mesh[(names=='bark')[slots],14]=52
    return mesh


@lru_cache(maxsize=4)
def yard(extent,clearings):
    v=np.array(room_life.ground_vertices(extent))
    color=room_life.PALETTE[extent[0]]
    ground=triangles(v[[[0,1,2],[0,2,3]]],color,finish=53)
    if extent[0] in ('grass','leaves'):
        canopy,slots,tones=room_life.verge(extent)
        shades=np.asarray([rgb(c) for c in tones])[slots]
        ground=np.concatenate((ground,triangles(canopy,shades,finish=15)))
    if clearings[0] and extent[0] in ('grass','leaves'):
        points,shade=room_life.meadow(*clearings,draft=True)
        return np.concatenate((ground,triangles(points,shade*rgb(color),finish=15)))
    return ground


def furniture(obj, idx, elapsed=0., fine=False):
    kind = obj['kind']
    size = np.array([obj[k] for k in ('w','d','h')],float)
    if kind in room_life.MODELS:
        size /= local_dimensions(obj)
        mesh=living(obj,elapsed,fine)
    elif kind == 'glb':
        source = imported(obj)
        mesh = source[0].copy() if source else triangles(solid('box')+[0,0,.5], '#7995ad')
        if source and room_throws.sofa(obj) and obj.get('throw','None') != 'None':
            path = Path(obj['path'])
            cloth = fitted_blanket(str(path), path.stat().st_mtime_ns, decor_options(obj))
            mesh = np.concatenate((mesh, cloth))
    else:
        size /= local_dimensions(obj)
        mesh = prototype(kind, obj['color'], obj.get('shelves',0),obj.get('stocked',True),
                         obj.get('spin',0),tuple(obj.get('empty',[])),tuple(obj.get('rows',())),
                         obj.get('seed',0),obj.get('finish','original'),decor_options(obj),fine).copy()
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


# IDs and physical dimensions correspond to room_surfaces_draft.hpp and
# room_cycles.wall respectively. Offsets are measured from the inside face.
_FLOOR_FINISH = {'oak':40, 'walnut':41, 'aged':42, 'parquet':43,
                 'marble':44, 'concrete':45, 'flagstone':46}
_SKIRT = ((0,0),(.024,0),(.024,.018),(.021,.022),(.014,.022),(.014,.089),
          (.019,.091),(.019,.098),(.014,.102),(.014,.107),(.010,.11),(0,.11))
_CROWN = ((0,-.09),(.015,-.09),(.018,-.084),(.018,-.071),(.024,-.068),
          (.026,-.059),(.041,-.041),(.059,-.032),(.067,-.025),(.067,0),(0,0))


@lru_cache(maxsize=16)
def _profile_faces(profile):
    # Ear clip the ends of the moulding as well as bridging its two rings.
    count=len(profile)
    faces=[]
    for i in range(count):
        j=(i+1)%count
        faces.extend(((i,j,j+count),(i,j+count,i+count)))
    cap=np.array([[profile.index((x,y)) for x,y,_ in tri] for tri in floor_mesh(profile)])
    return np.concatenate((faces,cap[:,::-1],cap+count))


@lru_cache(maxsize=4)
def _floor(outline,curves,floor):
    edges=room_curves.segments(dict(outline=outline,curves=dict(curves)))
    base=floor_mesh([a for _,a,b in edges])
    ground=triangles(base,data.FLOORS[floor],finish=_FLOOR_FINISH[floor])
    return ground,base,edges


@lru_cache(maxsize=4)
def _interior(key,h,paint,openings):
    """Reuse the same immutable geometry across camera and object moves."""
    _,base,edges=_floor(*key)
    ceiling=triangles(base+[0,0,h],'#fff5e9',finish=50)
    delta=np.array([b for _,a,b in edges])-np.array([a for _,a,b in edges])
    lengths=np.linalg.norm(delta,axis=1)
    tangent=delta/lengths[:,None]
    inward=tangent[:,::-1]*(-1,1)
    # Share each bisector at the corners, including along a curved wall.
    joints=inward+np.roll(inward,1,axis=0)
    joints/=np.maximum(.2,(joints*inward).sum(axis=1))[:,None]
    sections=[]
    for i, (index,a,b) in enumerate(edges):
        length=lengths[i]
        pieces=[]
        def sweep(left,right,profile,z=0,trim=False):
            rings=np.empty((2,len(profile),3))
            depths,heights=np.array(profile).T
            rings[:,:,2]=heights+z
            for end,x in enumerate((left,right)):
                if x<1e-6:
                    point,direction=a,joints[i]
                elif x>length-1e-6:
                    point,direction=b,joints[(i+1)%len(edges)]
                else:
                    point,direction=a+tangent[i]*x,inward[i]
                rings[end,:,:2]=point+depths[:,None]*direction
            vertices=rings.reshape(-1,3)[_profile_faces(profile)]
            pieces.append(triangles(vertices,'#eee8dc' if trim else paint,finish=49 if trim else 48))

        holes=[]
        bounds={0,length}
        for edge,x,y,z,w,height in openings:
            if edge==index:
                centre=math.dist(a,(x,y))
                holes.append((centre-w/2,centre+w/2,z,z+height))
                bounds.update(holes[-1][:2])
        bounds=sorted(bounds)
        for left,right in zip(bounds,bounds[1:]):
            if right-left<1e-6:
                continue
            bottom=0
            cuts=sorted((z,top) for l,r,z,top in holes if l<right and r>left)
            for z,top in cuts+[(h,h)]:
                if z>bottom+1e-6:
                    sweep(left,right,((0,bottom),(0,z),(-.16,z),(-.16,bottom)))
                bottom=top
        for profile,elevation in ((_SKIRT,0),(_CROWN,h)):
            start=0
            for left,right,z,top in sorted(holes)+[(length+.065,length,0,h)]:
                if (elevation and top<h-.18) or (not elevation and z>.2):
                    continue
                if left-.065>start+1e-6:
                    sweep(start,left-.065,profile,elevation,True)
                start=max(start,right+.065)
        sections.append((*delta[i],np.concatenate(pieces)))
    return ceiling,sections


def walls(room, camera, mode):
    key=tuple(map(tuple,room['outline'])),tuple(room.get('curves',{}).items()),room['floor']
    yield _floor(*key)[0]
    if mode=='plan':
        return
    openings=tuple((o['wall'],o['x'],o['y'],o['z'],o['w'],o['h'])
                   for o in room['objects'] if o['kind'] in data.OPENINGS)
    ceiling,sections=_interior(key,room['height'],room['wall'],openings)
    if mode=='camera':
        yield ceiling
    for dx,dy,section in sections:
        if mode!='orbit' or dx*camera.front[1]-dy*camera.front[0]<0:
            yield section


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
                if obj['kind']=='fireplace' and level is None:
                    obj=room_mantels.footprint(obj)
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


class ViewCache(dict):
    """One canvas's immutable object meshes and last prepared lighting data."""
    scene = None
    refining = False

    def fork(self):
        other = ViewCache(self)
        other.scene = self.scene
        return other

    def clear(self):
        self.scene = None
        super().clear()


class _Prepared:
    """Own the contiguous geometry and its native, view-independent acceleration data."""
    def __init__(self, items, key, args, frames, draw):
        from weakref import finalize
        self.items = tuple(items)
        self.key = key
        self.mesh = np.ascontiguousarray(np.concatenate(items), np.float32)
        if self.mesh.shape[1]!=18:
            raise ValueError('Invalid triangle layout.')
        ends = np.cumsum([len(a) for a in items],dtype=np.int32)
        self.handle = draw.prepare(args.ctypes.data, len(self.mesh), self.mesh.ctypes.data,
                                   len(frames), frames.ctypes.data, ends.ctypes.data)
        if not self.handle:
            raise RuntimeError('Could not prepare the room for display.')
        finalize(self, draw.release, self.handle)

    def interrupt(self):
        _renderer().interrupt(self.handle)

    def matches(self, items, key):
        return (key == self.key and len(items) == len(self.items)
                and all(a is b for a,b in zip(items,self.items)))


def draw(room, view, mode, selected=-1, focus=None, cache=None, motion=False, transparent=False, elapsed=0.,
         *, highlight=True, high_detail=False):
    """A swap preview prioritizes the selected mesh without tinting its materials."""
    w,h = view.w,view.h
    image = QImage(w,h,QImage.Format_RGB32)
    image.fill(QColor('#1a1d23'))
    renderer=_renderer()
    # Keep the entire scene (including its shadows) through orbit cutaways.
    # Only the batch visibility mask changes as we cross a wall.
    cutaway = renderer.interactive and mode=='orbit' and focus is None
    items = list(walls(room,view,'camera' if cutaway else mode)) if focus is None else []
    mask = None
    if cutaway:
        shown = {id(a) for a in walls(room,view,mode)}
        mask = [id(a) in shown for a in items]
    if mode=='camera' and (extent:=room_life.ground(room)):
        items.append(yard(extent,room_life.clearings(room)))
    visible = {focus}
    perimeter=room_curves.boundary(room)
    budget=800000
    current = {}
    # The sky has its own offset. Only the actors follow the room cue clock.
    pose_time=elapsed+room.get('cue_offset',0.)
    for idx,obj in enumerate(room['objects']):
        if focus is not None and idx!=focus and obj.get('support',[-1])[0] not in visible:
            continue
        show=True
        if mode=='orbit' and focus is None and idx!=selected and obj['kind'] in (*data.SHELVES,'gallery','curtains','blinds','blackboard'):
            a=math.radians(obj['angle'])
            if view.front[0]*math.sin(a)-view.front[1]*math.cos(a)>.09:
                step=max(.75,obj['d'])
                if not data.contains(perimeter,obj['x']-step*math.sin(a),obj['y']+step*math.cos(a)):
                    if not cutaway:
                        continue
                    show=False
        if cutaway:
            mask.append(show)
        visible.add(idx)
        old=cache.get(idx) if cache is not None else None
        fine=(obj['kind'] in room_life.MODELS and not motion and
              (idx==focus or (mode=='camera' and view.scale*max(obj['w'],obj['h']) >
                               270*max(.1,view.front@(np.array([obj[k] for k in 'xyz'])-view.eye)))))
        if obj['kind'] in _CLOSE_DECOR and not motion and (idx == focus or budget > 135000):
            depth = view.front @ (np.array([obj[k] for k in 'xyz'])-view.eye) if mode=='camera' else 1.
            span = view.scale * max(obj['w'], obj['h']) / max(.1,depth)
            fine = idx == focus or (mode != 'plan' and span > (135 if obj['kind']=='stocking' else 60))
        if high_detail and idx==selected:
            fine=True
        if budget<=0 and idx!=selected and idx!=focus and obj['kind'] not in room_life.MODELS:
            proxy=dict(obj,kind='glb',path='')
            mesh=furniture(proxy,idx)
        elif old and old[0]==obj and old[3]==fine and (not room_life.moving(obj) or old[2]==pose_time):
            mesh=old[1]
        else:
            mesh=furniture(obj,idx,pose_time,fine) if pose_time or fine else furniture(obj,idx)
        if budget>0:
            current[idx]=old if old and mesh is old[1] else (deepcopy(obj),mesh,pose_time,fine)
        budget-=len(mesh)
        items.append(mesh)
    if cache is not None:
        dict.clear(cache)
        cache.update(current)
    image,ids=raster(image,items,view,room,selected if highlight else -1,mode=='plan',cache,motion,mask)
    if mode=='camera' and transparent:
        image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        np.frombuffer(image.bits(),np.uint32).reshape(h,w)[ids==-1] = 0
    elif mode=='camera' and hasattr(renderer,'sky'):
        import room_outside
        phase=(elapsed/room_life.PERIOD)%1 if room.get('weather_loop',True) else 0.
        room_outside.fill(image,room,view,ids,renderer,phase=phase,elapsed=elapsed)
        if motion and room.get('look','Neutral')!='Neutral':
            image = grade_motion(image,room)
    return image,ids


def grade_motion(image, room):
    """Keep the camera look during navigation. Film grain returns at rest."""
    import room_look
    renderer = _renderer()
    if not renderer.interactive:
        return room_look.grade(image,room)
    contrast, saturation, tone, black, edge, _ = room_look.STOCKS[room['look']]
    values = np.array((contrast,saturation,*tone,black,edge,room.get('grade',.75)),np.float32)
    pixels = np.frombuffer(image.bits(),np.uint32)
    renderer.grade(image.width(),image.height(),pixels.ctypes.data,values.ctypes.data)
    return image


def _lights(room, daylight, interactive=False):
    """Soft sources in world metres, shared with Cycles' fixture locations."""
    window_color=room_sky.light_color(room,(.88,.95,1.))
    for obj in room['objects']:
        kind, power = obj['kind'], obj['power']
        if not power or (kind == 'tree' and obj.get('lights') == 'Off'):
            continue
        if kind in ('window','glassdoor','opening'):
            area = obj['w']*obj['h']
            if daylight:
                a=math.radians(obj['angle'])
                bounds=(math.cos(a),math.sin(a),obj['w'],obj['h']) if interactive else ()
                yield (obj['x'], obj['y'], obj['z']+obj['h']*.52, .35*area,
                       *window_color, .215*daylight*power*area, *bounds)
        elif kind in LIGHTS:
            loc, watts, color, radius = LIGHTS[kind]
            if kind == 'tree':
                color = {'Ice blue':'#9ddcff', 'Candlelight':'#ffac54'}.get(obj.get('lights'),color)
            scale = np.array([obj[k] for k in 'wdh']) / local_dimensions(obj)
            p = rotation(z=obj['angle']) @ (loc*scale) + [obj['x'],obj['y'],obj['z']]
            # Soften the near field over the luminous area of the shade.
            fixture = -2 if kind in ('fireplace','stove') else -3 if kind=='candle' else -1
            bounds = (0.,0.,fixture,radius*min(scale)) if interactive else ()
            yield (*p, (.055+radius*min(scale)*1.75)**2,
                   *((c/255)**1.45 for c in rgb(color)), .0048*power*watts, *bounds)


def raster(image, items, view, room, selected, plan=False, cache=None, motion=False, mask=None):
    a,b = math.radians(room['azimuth']), math.radians(room['altitude'])
    sun = [math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)]
    warmth = room['warmth']
    light = [.8+.4*warmth,1,1.2-.6*warmth]
    import room_outside
    direct,sky=room_outside.weather_light(room)
    ambient = 1.15 if plan else .5+.32*room['ambient']+.21*room['daylight']*sky
    if _renderer().interactive and not plan:
        # Dark walls return less light to shadowed surfaces. A softly lit
        # ceiling and window sky supply the remaining indirect illumination.
        r,g,b = rgb(room['wall'])
        reflectance = (.25*r+.63*g+.12*b)/255
        ambient = (.28+.43*reflectance)*math.sqrt(room['ambient']) + .23*reflectance*math.sqrt(room['daylight']*sky)
        if not view.perspective:
            ambient = max(.76,ambient)
        light = [.81+.42*warmth,1.-.30*warmth,1.17-.76*warmth]
    if not plan:
        light=room_sky.light_color(room,light,direct=True)
    args = np.array([*view.eye,*view.right,*view.up,*view.front,view.scale,view.perspective,
                     ambient,1 if plan else 2**(.45*room['exposure']),*sun,
                     .12 if plan else room['sun']*.37*direct,*light],np.float32)
    if len(args)!=23 or not np.isfinite(args).all():
        raise ValueError('Invalid projection.')
    ids = np.empty((image.height(),image.width()),np.int32)
    draw = _renderer()
    extra = ()
    if not draw.interactive:
        mesh = np.ascontiguousarray(np.concatenate(items),np.float32)
    if draw.lit:
        # The local frame keeps grain aligned as furniture turns. The inverse
        # scale transforms normals correctly under independent dimension edits.
        frames = np.empty((len(room['objects']),9 if draw.scene else 8),np.float32)
        for i,obj in enumerate(room['objects']):
            a = math.radians(obj['angle'])
            inverse = [v/obj[k] for k,v in zip('wdh',local_dimensions(obj))]
            frames[i,:8] = obj['x'],obj['y'],obj['z'],math.cos(a),math.sin(a),*inverse
            if draw.scene:
                frames[i,8] = obj.get('support',(-1,))[0] if obj['kind']!='pillow' else -1
        extra = len(frames),frames.ctypes.data
        if draw.scene:
            sources = [] if plan else list(_lights(room, room['daylight']*sky, draw.interactive))
            lights = np.asarray(sources, np.float32).reshape(-1, 12 if draw.interactive else 8)
            extra += len(lights), lights.ctypes.data
            if draw.interactive:
                from room_prints import print_set
                prints = print_set(room)
                # Projection, camera and local light levels do not move shadow casters.
                key = (plan, args[16:19].tobytes(), bool(args[19]), frames.tobytes())
                scene = cache.scene if isinstance(cache,ViewCache) else None
                if scene is None or not scene.matches(items,key):
                    scene = _Prepared(items,key,args,frames,draw)
                    if isinstance(cache,ViewCache):
                        cache.scene = scene
                mesh = scene.mesh
                if mask is not None:
                    mask = np.asarray(mask,dtype=np.uint8)
                # Only the optional idle pass is interruptible. Still exports
                # and frames used for picking must always finish.
                quality = -1 if getattr(cache,'refining',False) else int(motion)
                extra += scene.handle, ctypes.byref(prints), quality, (mask.ctypes.data if mask is not None else None)
    else:
        mesh = np.ascontiguousarray(mesh[:,:14])  # Earlier Windows DLLs
    status = draw(image.width(),image.height(),args.ctypes.data,len(mesh),mesh.ctypes.data,selected,
                  np.frombuffer(image.bits(),np.uint8).ctypes.data,ids.ctypes.data,*extra)
    if draw.interactive and status!=1:
        raise RuntimeError('Refinement canceled.' if status==-1 else 'Could not draw the room at this resolution.')
    return image,ids
