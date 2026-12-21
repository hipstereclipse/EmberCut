"""Editable textiles. Store transforms in the room's unmirrored floor plane."""
from functools import lru_cache
import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QImage, QPainter, QPolygonF, QColor, QPainterPath, QPen, QTransform

MATERIALS = {'original': 'Original weave', 'wool': 'Knotted wool', 'linen': 'Flat linen',
             'silk': 'Silk', 'jute': 'Braided jute'}

try:
    from .rug_catalog import ART, DESIGNS as TEXTILES, WEAVES, texture_path
    from . import rug_textile
    from .rug_fits import QUADS, VISIBLE, EXTRA_HOLES
    from .rug_rooms import FLOORS, MASKS, HOLES, CLEAN, CONTACTS
except ImportError:
    from rug_catalog import ART, DESIGNS as TEXTILES, WEAVES, texture_path
    import rug_textile
    from rug_fits import QUADS, VISIBLE, EXTRA_HOLES
    from rug_rooms import FLOORS, MASKS, HOLES, CLEAN, CONTACTS

DESIGNS = {**TEXTILES, **WEAVES}
PLACEMENT = dict(x=0, y=0, width=1, depth=1, angle=0)


def original(key):
    return 'scene_' + key if key in QUADS else ''


def key_for(clip):
    key = clip.get("scene") or clip.get("room")
    if not key and clip.get('track') in ('V1','V2') and clip.get('path'):
        try:
            from .window_pick import _CLASSIC
        except ImportError:
            from window_pick import _CLASSIC
        key = _CLASSIC.get(str(clip["path"]))
        if not key and isinstance(clip['path'], str) and 'room3d' not in clip:
            path = Path(clip['path'])
            if (path.is_absolute() and path.parent != ART.parent and
                    path.suffix.lower() in ('.png','.jpg','.jpeg','.bmp')):
                return path
    return key if isinstance(key, str) and key in FLOORS else None


def available(clip):
    # Imported stills take the ordinary picture path until a user adds a rug.
    key = key_for(clip)
    return key is not None and (not isinstance(key,Path) or 'rug' in clip)


def _profile(key):
    # New photos have no calibrated camera. Use a neutral perspective and
    # let the editor supply the boundary in the photo's own coordinates.
    return (158,320,470,320,270,296,186,0,'',1.) if isinstance(key,Path) else FLOORS[key]


def floor_top(key):
    # The existing floor compositor works on the lower 160 rows. Stay in
    # front of the camera plane even for low, long-lens photographs.
    return max(200, _profile(key)[0]+12)


@lru_cache(maxsize=64)
def default_cutoff(key):
    if key in VISIBLE:
        # Refit extensions belong to the outer boundary, not to the holes.
        shape = _polygon(MASKS[key]).united(_polygon(VISIBLE[key]))
        outer = max(shape.toSubpathPolygons(),key=lambda q:q.boundingRect().width())
        # Boolean unions often leave tiny edge fragments. Consolidate those
        # handles for editing without changing the calibrated render mask.
        points = []
        for p in list(outer)[:-1]:
            xy = (p.x(),p.y())
            if not points or math.dist(xy,points[-1])>=3:
                points.append(xy)
        if math.dist(points[0],points[-1])<3:
            points.pop()
        return tuple(points)
    return tuple(MASKS.get(key, ((0,200),(640,200),(640,360),(0,360))))


def _polygon(points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(*p) for p in points]))
    path.closeSubpath()
    return path


@lru_cache(maxsize=128)
def _valid_outline(key,points):
    # Reject crossing edges and folds. A polygon may extend out of shot
    # when dragged, but it must leave some visible floor to grab again.
    def orient(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    edges = list(zip(points,points[1:]+points[:1]))
    for i,(a,b) in enumerate(edges):
        if math.dist(a,b)<.001:
            return False
        for j in range(i+2,len(edges)):
            if i==0 and j==len(edges)-1:
                continue
            c,d = edges[j]
            if (all(min(a[k],b[k])<=max(c[k],d[k]) and min(c[k],d[k])<=max(a[k],b[k])
                    for k in (0,1)) and orient(a,b,c)*orient(a,b,d)<=0 and orient(c,d,a)*orient(c,d,b)<=0):
                return False
    if abs(sum(x*v-y*u for (x,y),(u,v) in edges))<8:
        return False
    return _mask(key,points).intersects(QRectF(1,floor_top(key),638,359-floor_top(key)))


def cutoff(key,raw):
    """Canonical, hashable coordinates for both JSON lists and live edits."""
    if not key or not isinstance(raw,(tuple,list)) or not 3<=len(raw)<=64:
        return ()
    if any(not isinstance(p,(tuple,list)) or len(p)!=2 or
           any(type(n) not in (int,float) for n in p) or
           not (-640<=p[0]<=1280 and floor_top(key)<=p[1]<=520) for p in raw):
        return ()
    points = tuple(tuple(p) for p in raw)
    return points if _valid_outline(key,points) else ()


def _number(raw, name, default, low, high):
    try:
        n = float(raw.get(name, default))
    except (TypeError, ValueError, OverflowError):
        return default
    return min(high, max(low, n)) if math.isfinite(n) else default


def state(clip):
    key = key_for(clip)
    default = original(key)
    raw = clip.get('rug')
    if not isinstance(raw, dict):
        raw = {}
    design, material, color = (raw.get(k) for k in ('design', 'material', 'color'))
    # Old saved placements are relative to the previous room calibration.
    # Leave those in place until the user selects a new design or resets.
    fitted = bool(default and raw.get('scene_fit', PLACEMENT.keys().isdisjoint(raw)))
    result = dict(
        enabled=bool(key and raw.get('enabled', default)),
        design=design if isinstance(design,str) and design in DESIGNS else default or 'tabriz',
        scene_fit=fitted,
        material=material if isinstance(material,str) and material in MATERIALS else 'original',
        color=color if isinstance(color,str) and len(color)==7 and color[0]=='#'
              and QColor.isValidColorName(color) else '',
        x=_number(raw,'x',0,-1200,1200), y=_number(raw,'y',0,-600,600),
        width=_number(raw,'width',1,.35,2), depth=_number(raw,'depth',1,.35,2),
        angle=_number(raw,'angle',0,-180,180))
    outline = cutoff(key,raw.get('cutoff'))
    if outline:
        result['cutoff'] = outline
    return result


def reset(clip):
    return dict(state(clip), enabled=True, scene_fit=key_for(clip) in QUADS, **PLACEMENT)


def select_design(clip, design):
    """Fit a new textile to the receiving room, keeping edits on a repeat click."""
    s = state(clip)
    if design == s['design']:
        return dict(s, enabled=True)
    s = dict(reset(clip), design=design)
    if design == original(key_for(clip)):
        s.update(material='original', color='')
    return s


def _photographed(key, s):
    # The full-resolution original is already present, including its fringe,
    # shadows and reflections. Don't replace it with a second rendering.
    return (s['enabled'] and s['scene_fit'] and s['design'] == original(key)
            and s['material'] == 'original' and not s['color']
            and all(s[k] == v for k, v in PLACEMENT.items()))


def _unchanged(key,s):
    return 'cutoff' not in s and _photographed(key,s)


def _basis(angle):
    rad = math.radians(angle)
    return math.cos(rad), math.sin(rad)


def _origin(key):
    h, vx, f, x, y, w, d, yaw, _, _ = _profile(key)
    co, si = _basis(yaw)
    return x - d*si/2, d*co/2


@lru_cache(maxsize=64)
def _camera(key):
    """Fit the floor plane once. Handles, hit testing and pixels use the same map."""
    plane = _world(key, PLACEMENT)
    photo = QUADS[key]
    transform = QTransform.quadToQuad([QPointF(*p) for p in plane], [QPointF(*p) for p in photo])
    inverse, valid = transform.inverted()
    if not valid:
        raise ValueError('Invalid rug projection for ' + key)
    return transform, inverse


def _map(m, x, y):
    # Clamp the denominator on the camera side of the horizon. Off-screen
    # corners can pass the camera when stretching a large rug toward us.
    q = np.maximum(.002, m.m13()*x + m.m23()*y + m.m33())
    return (m.m11()*x + m.m21()*y + m.m31())/q, (m.m12()*x + m.m22()*y + m.m32())/q


def _project(key, x, z, fitted=False):
    if fitted:
        return _map(_camera(key)[0], x, z)
    h, vx, f, _, by = _profile(key)[:5]
    q = max(.002, 1-z/f)
    return vx+(x-vx)/q, h+(by-h)/q


def _unproject(key, x, y, fitted=False):
    if fitted:
        return _map(_camera(key)[1], x, y)
    h, vx, f, _, by = _profile(key)[:5]
    q = (by-h)/np.maximum(12, y-h)
    return vx+(x-vx)*q, f*(1-q)


def _world(key, s):
    w, d, yaw = _profile(key)[5:8]
    x, z = _origin(key)
    x += s['x']
    z += s['y']
    co, si = _basis(yaw+s['angle'])
    a, b = w*s['width']/2, d*s['depth']/2
    return tuple((x+u*co-v*si, z+u*si+v*co) for u,v in ((-a,-b),(a,-b),(a,b),(-a,b)))


def _screen(clip, point):
    x, y = _project(key_for(clip), *point, state(clip)['scene_fit'])
    return ((640-x if clip.get('mirror') else x)/640, y/360)


def _floor(clip, point):
    u, v = point
    return _unproject(key_for(clip), (1-u if clip.get('mirror') else u)*640, v*360, state(clip)['scene_fit'])


def corners(clip):
    return tuple(_screen(clip,p) for p in _world(key_for(clip),state(clip))) if available(clip) else ()


def center(clip):
    if not available(clip):
        return .5,.5
    s = state(clip)
    x, z = _origin(key_for(clip))
    return _screen(clip,(x+s['x'],z+s['y']))


@lru_cache(maxsize=64)
def _mask(key,outline=()):
    if not outline and key in VISIBLE:
        area = _polygon(MASKS[key]).united(_polygon(VISIBLE[key]))
    else:
        area = _polygon(outline or default_cutoff(key))
    for points in (*HOLES.get(key, ()), *EXTRA_HOLES.get(key, ())):
        area = area.subtracted(_polygon(points))
    return area


def hit(clip, u, v):
    key = key_for(clip)
    s = state(clip)
    if not key or not s['enabled']:
        return False
    pos = QPointF((1-u if clip.get('mirror') else u)*640,v*360)
    if not _mask(key,s.get('cutoff',())).contains(pos):
        return False
    x, z = _floor(clip,(u,v))
    cx, cz = _origin(key)
    w, d, angle = _profile(key)[5:8]
    co, si = _basis(angle+s['angle'])
    dx, dz = x-cx-s['x'], z-cz-s['y']
    return abs(dx*co+dz*si) <= w*s['width']/2 and abs(dz*co-dx*si) <= d*s['depth']/2


def drag(clip, gesture, start, end):
    """Always calculate against the press state, including proxy grips at frame edges."""
    key = key_for(clip)
    s = state(clip)
    if not key:
        return s
    a,b = _floor(clip,start)
    x,z = _floor(clip,end)
    dx,dz = x-a,z-b
    cx,cz = _origin(key)
    w,d,yaw = _profile(key)[5:8]
    if gesture == 'move':
        s['x'] += dx
        s['y'] += dz
    elif gesture == 'rotate':
        cx += s['x']
        cz += s['y']
        delta = math.degrees(math.atan2(z-cz,x-cx)-math.atan2(b-cz,a-cx))
        s['angle'] = (s['angle']+delta+180)%360-180
        if abs(s['angle']) < 1.5:
            s['angle'] = 0
    elif gesture in range(4):
        co,si = _basis(yaw+s['angle'])
        sx,sz = (-1 if gesture in (0,3) else 1),(-1 if gesture < 2 else 1)
        oldw,oldd = s['width'],s['depth']
        s['width'] = max(.35,min(2, oldw+sx*(co*dx+si*dz)/w))
        s['depth'] = max(.35,min(2, oldd+sz*(co*dz-si*dx)/d))
        # Keep the opposite corner fixed.
        du,dv = sx*w*(s['width']-oldw)/2, sz*d*(s['depth']-oldd)/2
        s['x'] += co*du-si*dv
        s['y'] += si*du+co*dv
    return constrain(clip,s)


@lru_cache(maxsize=64)
def _visible_samples(key, fitted, outline=()):
    # Room-relative floor coordinates of a sparse screen lattice. Account
    # for cropped corners and furniture when keeping the rug within reach.
    area = _mask(key,outline)
    x,y = np.array([(x,y) for y in range(204,360,4)
                    for x in range(2,640,4) if area.contains(QPointF(x,y))]).reshape(-1,2).T
    return _unproject(key,x,y,fitted)


def constrain(clip,s):
    """Keep a grabbable portion in view even in a close-up or behind a desk."""
    key = key_for(clip)
    if not key or not s['enabled']:
        return s
    cx,cz = _origin(key)
    w,d,yaw = _profile(key)[5:8]
    a,b = w*s['width']/2, d*s['depth']/2
    x,z = _visible_samples(key,s['scene_fit'],s.get('cutoff',()))
    if not len(x):
        return s
    co,si = _basis(yaw+s['angle'])
    dx,dz = x-cx-s['x'], z-cz-s['y']
    u,v = co*dx+si*dz, co*dz-si*dx
    if np.count_nonzero((np.abs(u)<a) & (np.abs(v)<b)) >= 32:
        return s
    # Move the nearest patch back onto visible floor. This still permits
    # rugs larger than the frame and rotation underneath a fixed table.
    iu,iv = u-u.clip(-a*.63,a*.63), v-v.clip(-b*.57,b*.57)
    i = (iu*iu+iv*iv).argmin()
    return dict(s,x=float(s['x']+iu[i]*co-iv[i]*si),
                y=float(s['y']+iu[i]*si+iv[i]*co))


def swatch(design):
    if design not in DESIGNS:
        return QImage()
    return _sample(design)


@lru_cache(maxsize=64)
def _sample(design):
    # The picker and the 3D inspector can open without decoding every weave.
    small = ART/'swatches'/(design+'.jpg')
    if small.is_file():
        return QImage(str(small))
    return QImage(str(texture_path(design))).scaled(192,128,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)


def sources(clip):
    key = key_for(clip)
    if not key:
        return ()
    s = state(clip)
    if _unchanged(key, s):
        return ()
    result = []
    if key in CLEAN:
        result.append(ART.parent/'floors'/(key+'.png'))
    if s['enabled']:
        result.append(texture_path(s['design']))
    return tuple(result)


def _stamp(path):
    info = path.stat()
    return (info.st_size, info.st_mtime_ns, info.st_ino)


def _outline(key):
    return QPolygonF([QPointF(*p) for p in CLEAN[key]])


# The Longhall runner originally reached *behind* these projecting plinths.
# Measured right and bottom extents in the regenerated room, before mirroring.
_LONGHALL = {
    'stone': (299,247.5), 'gothic': (301.5,249.5), 'lodge': (299.5,248.5),
    'timber': (297,250.5), 'marble': (300.5,247), 'walnut': (298.5,248.5),
    'verdigris': (301,248), 'rocaille': (302,247.5), 'dragonoak': (298.5,244.5),
    'artdeco': (300,247.5), 'delft': (299,249.4), 'alhambra': (298.5,249),
}


def protect_floor(image,key,prop=None):
    """Keep a generated mantel's old rug out of static and fading replacements."""
    if key not in FLOORS:
        return
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(image.width()/640,image.height()/360)
        p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.black)
        if key == 'longhall' and prop in _LONGHALL:
            x,y = _LONGHALL[prop]
            exposed = QPainterPath()
            exposed.addRect(0,0,640,360)
            slab = QPainterPath()
            slab.addPolygon(QPolygonF([QPointF(u,v) for u,v in
                ((270,230),(x-2,230),(x-2,y-5),(x,y-3),(x,y-1),(x-1,y),(270,y))]))
            slab.closeSubpath()
            p.setClipPath(exposed.subtracted(slab))
        if key in CLEAN:
            p.drawPolygon(_outline(key))
        p.drawPath(_mask(key))


def _pixels(image):
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(), image.width(),4)


@lru_cache(maxsize=6)
def _fabric(design,material,color,resolution,stamp):
    """Prefilter the weave before projection to prevent crawling horizontal lines."""
    src = QImage(str(texture_path(design)))
    if src.isNull():
        raise ValueError('Cannot read the selected rug design.')
    img = src.scaled(resolution,round(resolution*2/3),Qt.IgnoreAspectRatio,
                     Qt.SmoothTransformation).convertToFormat(QImage.Format_RGBA8888)
    tex = _pixels(img)[:,:,:3].astype(np.float32)
    if color:
        dye = np.array(QColor(color).getRgb()[:3],np.float32)
        # Preserve the contrast of the secondary knots and lighter embroidery.
        lum = tex @ np.array([.29,.56,.15],np.float32)
        value = lum[:,:,None] / max(30.,float(lum.mean()))
        tex = tex*.16 + dye*(.65*value+.11) + 38*np.maximum(0,value-1)
    # Wind the outermost dyed yarns around the binding. A mean over all
    # four sides prevents a single light/dark corner dictating the colour.
    rim = np.concatenate((tex[0],tex[-1],tex[:,0],tex[:,-1])).mean(axis=0)
    return np.minimum(tex,255).astype(np.uint8),rim


def _path_mask(key, w, h, clean, outline=()):
    image = QImage(w,h,QImage.Format_RGBA8888)
    image.fill(Qt.transparent)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(w/640,h/160)
        p.translate(0,-200)
        if clean:
            outline = _outline(key)
            # Feather outwards only. The binding itself must be fully gone.
            p.setBrush(Qt.NoBrush)
            for width,alpha in ((6,30),(4,68),(2,118)):
                p.setPen(QPen(QColor(255,255,255,alpha),width))
                p.drawPolygon(outline)
            p.setBrush(Qt.white)
            p.setPen(Qt.NoPen)
            p.drawPolygon(outline)
        else:
            p.fillPath(_mask(key,outline),Qt.white)
    return _pixels(image)[:,:,3].copy()


@lru_cache(maxsize=5)
def _plate(key,w,stamp):
    """Cache the clean plate and soft illumination independently of edits."""
    h = round(w/4)
    band = QImage(w,h,QImage.Format_RGBA8888)
    band.fill(Qt.transparent)
    if key in CLEAN:
        raw = QImage(str(ART.parent/'floors'/(key+'.png')))
        if raw.isNull():
            raise ValueError('Cannot read the reconstructed floor for '+key+'.')
        band = raw.scaled(w,h,Qt.IgnoreAspectRatio,Qt.SmoothTransformation).convertToFormat(QImage.Format_RGBA8888)
        _pixels(band)[:,:,3] = _path_mask(key,w,h,True)
    else:
        raw = QImage(str(key if isinstance(key,Path) else ART.parent/(key+'.png')))
        raw = raw.copy(0,round(raw.height()*5/9),raw.width(),round(raw.height()*4/9))
    # Recover broad falloff, table shadows and window light without making the
    # pattern pick up individual floorboards, tiles or specular highlights.
    small = raw.scaled(72,18,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
    diffuse = small.scaled(w,h,Qt.IgnoreAspectRatio,Qt.SmoothTransformation).convertToFormat(QImage.Format_RGBA8888)
    return band,diffuse


@lru_cache(maxsize=4)
def _ground(key,w,stamp,fitted,outline=()):
    band,diffuse = _plate(key,w,stamp)
    h = band.height()
    mask = _path_mask(key,w,h,False,outline)
    rows,cols = np.nonzero(mask)
    if not len(rows):
        empty = np.empty(0,np.float32)
        return band,rows,cols,empty,empty,empty,empty.reshape(0,3)
    local = np.frombuffer(diffuse.constBits(),np.uint8).reshape(h,w,4)[rows,cols,:3].astype(np.float32)
    average = local.mean(axis=0).clip(12,245)
    brightness = local.mean(axis=1)/average.mean()
    tint = (average/average.mean()).clip(.58,1.45)
    light = ((.52+.48*brightness.clip(.1,1.62))[:,None] *
             (.72+.28*tint) * _profile(key)[9] * .96 * rug_textile.EXPOSURE.get(key,1.)).astype(np.float32)
    # Approximate ambient occlusion in a narrow strip along foreground
    # silhouettes. Keep their cores completely opaque, including thin legs
    # and the spaces between them. Do this once per camera and resolution.
    sx = (cols.astype(np.float32)+.5)*640/w
    sy = (rows.astype(np.float32)+.5)*160/h+200
    x,z = _unproject(key,sx,sy,fitted)
    if key in HOLES:
        edge = QImage(w,h,QImage.Format_RGBA8888)
        edge.fill(Qt.transparent)
        with QPainter(edge) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(w/640,h/160)
            p.translate(0,-200)
            p.setBrush(Qt.NoBrush)
            for points in HOLES[key]:
                outline = QPolygonF([QPointF(*pt) for pt in points])
                for size,strength in ((7,14),(3,28),(1.4,42)):
                    pen = QPen(QColor(0,0,0,strength),size)
                    pen.setJoinStyle(Qt.RoundJoin)
                    p.setPen(pen)
                    p.drawPolygon(outline)
        shadow = _pixels(edge)[rows,cols,3].astype(np.float32)/255
        # A polygon that exits the photo is not a physical edge.
        shadow *= np.minimum.reduce([sx,640-sx,360-sy]).clip(0,4)/4
        light *= (1-shadow[:,None])
    for px,py,rx,ry in CONTACTS.get(key,()):
        area = (np.abs(sx-px)<3*rx) & (np.abs(sy-py)<3*ry)
        radius = ((sx[area]-px)/rx)**2 + ((sy[area]-py)/ry)**2
        light[area] *= (1-.6*np.exp(-radius))[:,None]
    return band,rows,cols,mask[rows,cols].astype(np.float32)/255,x,z,light


def _repeat(u, ratio):
    """Keep the two bound edges, mirror the field when making a runner."""
    if ratio <= 1:
        return u
    # Run a whole number of alternating motifs between the borders.
    # Starting and ending on the exact selvage UV avoids a visible seam.
    edge = .10
    runs = 1 + 2*int(ratio/2)
    field = (u*ratio-edge)/(ratio-2*edge)
    center = edge + (1-2*edge)*(1-np.abs((field*runs)%2-1))
    return np.where(field<0, u*ratio, np.where(field>1, 1-(1-u)*ratio, center))


@lru_cache(maxsize=4)
def _relief(key,w,stamp):
    """Separate the original pile's fine relief from broad incident light."""
    if key in ('room','cabin'):
        if __package__:
            from .behavior import ART as folder
        else:
            from behavior import ART as folder
    else:
        folder = ART.parent
    source = QImage(str(folder/(key+'.png')))
    if source.isNull():
        return None
    height = round(w/4)
    source = source.copy(0,round(source.height()*5/9),source.width(),round(source.height()*4/9))
    def level(size):
        small = source.scaled(size,round(size/4),Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        image = small.scaled(w,height,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        image = image.convertToFormat(QImage.Format_RGBA8888)
        return _pixels(image)[:,:,:3].astype(np.float32).mean(axis=2)

    # Preserve only the high-frequency relief, never a second pattern.
    fine = level(w)
    local = level(min(720,w//2))
    detail = ((fine-local)/(local+22)).clip(-.52,.52)
    return detail,level(52),fine


def _derivatives(key,w,cols,rows,fitted,co,si,x,z):
    """Inverse-camera pixel footprint, including oblique and off-axis scenes."""
    sx = (cols.astype(np.float32)+.5)*640/w
    sy = (rows.astype(np.float32)+.5)*160/round(w/4)+200
    def delta(px,py):
        xx,zz = _unproject(key,px,py,fitted)
        dx,dz = xx-x,zz-z
        return co*dx+si*dz,co*dz-si*dx
    ux,vx = delta(sx+640/w,sy)
    uy,vy = delta(sx,sy+160/round(w/4))
    return np.hypot(ux,uy),np.hypot(vx,vy),uy,vy


def _sample_field(fabric,u,v,a,b,uy,vy):
    """Project the full motif and integrate the foreshortened pixel axis."""
    h,w = fabric.shape[:2]
    r = a/(1.5*b)
    tx = _repeat(u/a+.5,r)*w-.5
    ty = _repeat(v/b+.5,1/r)*h-.5
    # Four taps straddle both axes, following the floor gradient instead
    # of a single depth step for the entire room. Retain the far border.
    across = (uy*(w/a)*max(1,r)).clip(-12,12)
    along = (vy*(h/b)*max(1,1/r)).clip(-12,12)
    def tap(x,y):
        ix = (x+.5).astype(np.int32).clip(0,w-1)
        iy = (y+.5).astype(np.int32).clip(0,h-1)
        return fabric[iy,ix]
    sample = np.zeros((len(u),3),np.float32)
    for j in (-.375,-.125,.125,.375):
        sample += tap(tx+j*across+(.23 if abs(j)==.375 else -.23),ty+j*along)
    return sample*.25


def _weave(material,x,y):
    if material=='original':
        return 1.
    warp = np.cos(x*3.6)
    weft = np.sin(y*3.3)
    if material=='jute':
        return .98+.13*np.cos(x*2.4+.85*weft)+.065*weft
    if material=='silk':
        return 1.04+.09*np.sin(y*.07)+.035*warp
    if material=='linen':
        return 1.06+.065*warp*weft
    return .96+.095*np.sin(8.4*x+5.1*y)*np.sin(3.7*y-6*x)


@lru_cache(maxsize=6)
def _render(key,w,items,ground_stamp,texture_stamp):
    s = dict(items)
    band,rows,cols,opacity,x,z,light = _ground(key,w,ground_stamp,s['scene_fit'],s.get('cutoff',()))
    if not s['enabled']:
        return band
    if _photographed(key,s):
        # With only a cutoff change, reveal the original photo inside the
        # outline and use the reconstructed floor where it has been cut away.
        result = QImage(band)
        alpha = _pixels(result)[:,:,3]
        alpha[rows,cols] = np.round(alpha[rows,cols]*(1-opacity))
        return result
    width,depth,yaw = _profile(key)[5:8]
    cx,cz = _origin(key)
    dx, dz = x-(cx+s['x']), z-(cz+s['y'])
    co,si = _basis(yaw+s['angle'])
    u,v = co*dx+si*dz, co*dz-si*dx
    a,b = width*s['width'], depth*s['depth']
    # Keep the body inside the measured knots, never beyond the original
    # footprint. A placed runner keeps its long axis when the user resizes.
    runner = key in ('longhall','newsroom') if s['scene_fit'] else width < depth
    aligned = s['scene_fit'] and all(s[k]==n for k,n in PLACEMENT.items())
    design,material = s['design'],s['material']
    left,far,right,near = rug_textile.ends(key,design,s['scene_fit'],runner)
    trim = left*a,far*b,right*a,near*b
    u -= (left-right)*a*.5
    v -= (far-near)*b*.5
    a *= 1-left-right
    b *= 1-far-near
    # Evaluate only the cloth and its contact shadow, especially on bare
    # floors. Everything else is the unmodified clean plate.
    if not aligned or 'cutoff' not in s:
        region = (np.abs(u)<a*.5+max(trim)+10)&(np.abs(v)<b*.5+max(trim)+10)
        rows,cols,opacity,x,z,light,u,v = (val[region] for val in (rows,cols,opacity,x,z,light,u,v))
    if not len(rows):
        return band
    du,dv,uy,vy = _derivatives(key,w,cols,rows,s['scene_fit'],co,si,x,z)
    span = min(b,1.5*a) if runner else min(a,1.5*b)
    if s['scene_fit']:
        p,q,r,t = QUADS[key]
        visible = max(math.dist(p,q),math.dist(r,t))*s['width']
        span = max(span,visible*1.5 if runner else visible)
    resolution = max(192,min(1536,round(span*w/640*1.14/64)*64))
    fabric,rim = _fabric(design,material,s['color'],resolution,texture_stamp)
    sample = (_sample_field(fabric,v,-u,b,a,vy,-uy) if runner else
              _sample_field(fabric,u,v,a,b,uy,vy))
    pile = rug_textile.pile(design,material,u,v,du,dv)*_weave(material,u,v)
    fine = None
    if aligned:
        relief = _relief(key,w,ground_stamp)
        if relief is not None:
            detail,broad,fine = relief
            fine = fine[rows,cols]
            # Plain originals carry real pools of window light and directional
            # nap. Reduce transfer on ornate carpets so their motifs stay out.
            plain = original(key) in rug_textile.BRAID or key in ('tea','aerie','penthouse')
            field = broad[rows,cols]
            centre = (np.abs(u)<a*.46)&(np.abs(v)<b*.46)
            level = max(15.,field[centre].mean() if centre.any() else field.mean())
            contrast = (field/level-1).clip(-.66,.65)
            pile *= (1+(.42 if plain else .14)*contrast)
            pile *= (1+(.47 if plain else .17)*detail[rows,cols])
    alpha,shade = rug_textile.finish(design,material,sample,rim,u,v,a,b,trim,du,dv,uy,vy,aligned,key,fine)
    # A small diffuse component scatters between adjacent dyed fibres.
    # Compress highlights like the surrounding photograph, keeping pale wool
    # from clipping to white under brighter windows.
    rgb = (.945*sample+.055*sample.mean(axis=1,keepdims=True))*light*pile[:,None]
    high = np.maximum(0,rgb-174)
    rgb -= high*high/(high+81)
    alpha *= opacity
    shade *= opacity
    # Composite into the repair band, retaining alpha on untouched flooring.
    result = QImage(band)
    px = _pixels(result)
    floor = px[rows,cols]
    if aligned:
        # Leave the actual photographed edge, tassels and shadow in place.
        # With a custom cutoff the clean plate still fills the removed area.
        if 'cutoff' not in s:
            px[:,:,3] = 0
            px[rows,cols,:3] = np.clip(rgb+.5,0,255)
            px[rows,cols,3] = np.round(alpha*255)
            return result
        floor[:,3] = np.round(floor[:,3]*(1-opacity))
    base = (1-alpha)*(1-shade)*floor[:,3]/255
    total = alpha + (1-alpha)*shade + base
    rgb = (rgb*alpha[:,None]+floor[:,:3]*base[:,None]) / np.maximum(total[:,None],1e-6)
    px[rows,cols,:3] = np.clip(rgb+.5,0,255)
    px[rows,cols,3] = np.round(total*255)
    return result


def paint(image,clip):
    """Paint once, under all movable props, before the scene's camera and grade."""
    key = key_for(clip)
    if not key:
        return
    s = state(clip)
    if _unchanged(key,s) or (not s['enabled'] and key not in CLEAN):
        return
    floor = key if isinstance(key,Path) else ART.parent/('floors' if key in CLEAN else '')/(key+'.png')
    texture = _stamp(texture_path(s['design'])) if s['enabled'] else None
    band = _render(key, max(160, min(image.width(),1920)), tuple(s.items()), _stamp(floor),texture)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if clip.get('mirror'):
            band = band.mirrored(True,False)
        p.drawImage(QRectF(0,image.height()*5/9,image.width(),image.height()*4/9),band)


def classic_overlay(clip,w,h):
    result = QImage(w,h,QImage.Format_RGBA8888)
    result.fill(Qt.transparent)
    paint(result,dict(clip,mirror=False))
    return result
