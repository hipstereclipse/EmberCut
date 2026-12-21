"""Read-only image pyramids for printed surfaces in the placement view."""
import ctypes as c
from functools import lru_cache

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from room_models import SHELVES
import room_mantels
import rug_catalog


class _Image(c.Structure):
    _fields_ = [('pixels', c.c_void_p), ('w', c.c_int), ('h', c.c_int)]


class _PrintSet(c.Structure):
    _fields_ = [('landscape', c.POINTER(_Image)), ('chart', c.POINTER(_Image)),
                ('dyes', c.POINTER(c.c_uint32)), ('count', c.c_int),
                ('rugs', c.POINTER(c.POINTER(_Image))),
                ('mantel', c.POINTER(_Image) * len(room_mantels.MAPS))]


@lru_cache(maxsize=10)
def _pyramid(stem, rug=False):
    """Keep the QImages alive for the entire lifetime of their native pointers."""
    from room_view import exterior
    if stem in room_mantels.MAPS and not rug:
        from PySide6.QtGui import QImageReader
        from PySide6.QtCore import QSize
        reader = QImageReader(str(room_mantels.MAP_DIR/(stem+'.jpg')))
        reader.setScaledSize(QSize(1024,1024))
        image = reader.read()
    else:
        image = QImage(str(rug_catalog.texture_path(stem))) if rug else exterior(stem)
    if image.isNull():
        if rug:
            raise ValueError('Cannot read the selected rug design.')
        return None
    image = image.convertToFormat(QImage.Format_RGB32)
    levels = (_Image * 9)()
    levels.images = []
    for i in range(len(levels)):
        if i:
            image = image.scaled(max(1, image.width()//2), max(1, image.height()//2),
                                 Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        levels.images.append(image)
        buf = np.frombuffer(image.constBits(), np.uint32)
        levels[i] = _Image(buf.ctypes.data, image.width(), image.height())
    return levels


def print_set(room):
    objects = room['objects']
    landscape = chart = dyes = rugs = None
    textiles = {}
    scans = set()
    for i, obj in enumerate(objects):
        kind = obj['kind']
        if kind == 'fireplace':
            scans.update(room_mantels.textures(obj))
        elif kind == 'art':
            landscape = _pyramid('highlands')
        elif kind == 'rug' and obj.get('rug_pattern') in rug_catalog.DESIGNS:
            if rugs is None:
                rugs = (c.POINTER(_Image) * len(objects))()
            design = obj['rug_pattern']
            if design not in textiles:
                textiles[design] = _pyramid(design, rug=True)
            rugs[i] = textiles[design]
        elif kind in ('atlas', 'globe') or (kind in SHELVES and 'curios' in obj.get('rows', ())):
            chart = _pyramid('globe')
            if kind == 'globe':
                if dyes is None:
                    dyes = (c.c_uint32 * len(objects))()
                dyes[i] = 0xff000000 | int(obj['color'][1:], 16)
    store = _PrintSet(landscape, chart, dyes, len(objects), rugs)
    # Pin the mipmaps even when an overlapping preview evicts an LRU entry.
    store.maps = {name:_pyramid(name) for name in scans}
    for name, levels in store.maps.items():
        store.mantel[room_mantels.MAPS.index(name)] = levels
    return store


# One surface for all the lettering and bands keeps even a distant volume
# legible without rasterizing dozens of subpixel strips per shelf.
BINDINGS = ('spine_lozenge', 'spine_star', 'spine_gilt', 'spine_i', 'spine_ii', 'spine_iii')


@lru_cache(maxsize=128)
def binding(size, folio):
    """A closed book with a rounded spine. Retain only the external surfaces."""
    from room_shelf_mesh import _spine
    w,d,h = size[::-1] if folio else size
    vertices, normals = [], []
    for t in (-1.,-1/3,1/3,1.):
        x,y = t*w*.5, _spine(w,d,t)
        vertices.extend(((x,y,-h/2),(x,y,h/2),(x,d/2,h/2),(x,d/2,-h/2)))
        normals.append((.74*t,-1,0))
    # Front, boards, fore edge, then the top and bottom of the paper block.
    sides = [(i,i+4,i+5,i+1) for i in (0,4,8)]
    sides += [(0,1,2,3),(15,14,13,12),(3,2,14,15)]
    for i in (0,4,8):
        sides.extend(((i+1,i+5,i+6,i+2),(i,i+3,i+7,i+4)))
    order = [0,1,2,0,2,3]
    points = np.asarray(vertices)[sides][:,order].reshape(-1,3,3)
    smooth = np.zeros_like(points)
    n = np.asarray(normals)
    n /= np.linalg.norm(n,axis=1,keepdims=True)
    smooth[:6] = n[np.asarray(sides[:3])[:,order]//4].reshape(-1,3,3)
    if folio:
        points = points[:,:,[2,1,0]]*(1,1,-1)
        smooth = smooth[:,:,[2,1,0]]*(1,1,-1)
    return points,smooth


def stamp(mesh, design, foil, paper):
    mesh[10:,9:12] = paper
    mesh[10:,14] = 22
    if not design:
        return
    # The signed facet index records which triangle of the spine quad is hit.
    mesh[:6,14] = 36
    meta = mesh[:6,15:].view(np.int8).reshape(-1,3,4)[:,:,3]
    meta[:,0] = BINDINGS.index(design)+1
    meta[:,1] = {'#53352c':1, '#f1dba6':2}.get(foil,0)
    meta[:,2] = [1,-1,2,-2,3,-3]
