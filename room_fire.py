"""Project Embercut's animated fire into visible hearths on a rendered camera shot."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np

import engine
import props
import room_fire_settings
from room_models import local_dimensions
import room_view
import util


def _fit(view, item):
    """Match the fire plate's baseline and perspective to the visible log bed."""
    origin = np.array([item[k] for k in 'xyz'])
    axes = room_view.rotation(z=item['angle'])
    scale = np.array([item[k] for k in 'wdh']) / local_dimensions(item)
    # Register a stove at the door glass. Its metal frame masks the sides of
    # the half-scale grate, especially when viewed from above or off axis.
    if item['kind'] == 'stove':
        depth, bottom, top, half = -.226, .354, .676, .183
    else:
        depth, bottom, top, half = -.105, .121, .862, .482
    def point(x, z):
        return origin + axes @ (scale * [x, depth, z])

    center = point(0, bottom)
    sight = center - view.eye
    if axes[:,1] @ sight < .79 * np.linalg.norm(sight):
        return None
    left, right = point(-half, bottom), point(half, bottom)
    zl, zr = (view.front @ (p-view.eye) for p in (left, right))
    if min(zl, zr) < .2:
        return None
    k = (zr-zl)/(zr+zl)
    dx, dy = np.subtract(view.screen(*right), view.screen(*left))
    # The active opening spans 44% of the square plate, with the log baseline
    # 30% below its pivot. Perspective also contributes slope along this edge.
    angle = math.atan2(dy, dx) + math.atan2(.6*k, .44)
    size = math.hypot(dx, dy) * (1-k*k) / math.hypot(.44, .6*k)
    if abs(angle) > .23 or abs(k) > .115 or not .031 < size/view.w < 1.1:
        return None
    base = view.screen(*center)
    height = math.dist(base, view.screen(*point(0, top)))
    ratio = height/(.366*size)
    if not .81 < ratio < 1.4:
        return None
    size *= min(1., ratio)
    k *= min(1., ratio)
    x = base[0] + .3*size*math.sin(angle)
    y = base[1] - .3*size*math.cos(angle)
    return dict(x=float(x/view.w), y=float(y/view.h), w=float(size/view.w),
                rotation=math.degrees(angle), skew=float(k))


def _clear(ids, index, pose):
    """Reject clipped or covered inserts using the placement view's depth test."""
    h, w = ids.shape
    angle = math.radians(pose['rotation'])
    a, b = math.cos(angle), math.sin(angle)
    u, v = np.meshgrid(np.linspace(-.2, .2, 41), np.linspace(-.038, .298, 35))
    scale = pose['w'] * w / (1 + pose['skew'] * u/.22)
    x = np.floor(pose['x']*w + scale*(a*u-b*v)).astype(int)
    y = np.floor(pose['y']*h + scale*(b*u+a*v)).astype(int)
    return (x.min() >= 0 and y.min() >= 0 and x.max() < w and y.max() < h
            and np.all(ids[y,x] == index))


def visible(room, width, height):
    """Save the depth-tested camera alignment once, alongside the room shot."""
    scale = min(1, 960/max(width, height))
    view = room_view.Projection(room, 'camera', max(2, round(width*scale)), max(2, round(height*scale)))
    poses = candidates(room, view)
    if not poses:
        return []
    _, ids = room_view.draw(room, view, 'camera')
    return [p for p in poses if _clear(ids, p['object'], p)]


def candidates(room, view):
    inserts = []
    for i, obj in enumerate(room['objects']):
        if obj['kind'] not in ('fireplace','stove') or not obj['power']:
            continue
        pose = _fit(view, obj)
        if pose:
            inserts.append(dict(object=i, **pose))
    return inserts


def lighting(obj, index=0):
    power = obj['power']
    return dict(enabled=True, power=min(1., .91*power), light=min(.66, .5*power),
                flicker=.64, radius=1.12, shadows=.56, density=0., sparks=0., seed=308+index)


def prepare(room, width, height):
    """Keep the editable geometry intact. Leave room on the plate for real fuel.

    A static orange flame and a second stack of logs underneath the live
    insert would remain visible through ignition, collapse and cooling.
    """
    if not room.get('fire_loop'):
        return room, []
    poses = visible(room, width, height)
    return clean_plate(room, poses), poses


def clean_plate(room, poses):
    plate = dict(room, objects=list(room['objects']))
    plate.pop('fire_offset', None)
    for pose in poses:
        i = pose['object']
        obj = dict(plate['objects'][i], live_grate=True, power=0.)
        obj.pop('fire', None)
        plate['objects'][i] = obj
    return plate


def camera_draft(room, view, render, elapsed):
    """Use the camera's own pick map so the quick preview respects foreground furniture."""
    poses = candidates(room, view)
    if not poses:
        return render(room)
    image, ids = render(clean_plate(room, poses))
    clear = [p for p in poses if _clear(ids, p['object'], p)]
    if len(clear) != len(poses):
        # Keep the modeled grate where a flat insert would cover another object.
        image, ids = render(clean_plate(room, clear))
    if clear:
        from scene_overlay import paint_layers
        clip = dict(room3d=room, room_fires=clear, start=0, duration=elapsed+1)
        image = paint_layers(image, list(layers(clip)), elapsed)
    return image, ids


def clock(clip):
    room = clip['room3d']
    return dict(start=clip['start'], duration=clip['duration'], speed=clip.get('speed',1),
                offset=room.get('fire_offset',0) + clip.get('offset',0))


def layers(clip):
    """Use the same native fire score as a T1 inset, on the camera's clock."""
    for pose in clip.get('room_fires', ()):
        index = pose['object']
        obj = clip['room3d']['objects'][index]
        settings = room_fire_settings.settings(obj)
        if settings['wood'] == 'empty' and not settings.get('burn'):
            continue
        yield dict(track='T1', name=obj['name'], layer='prop', prop='inset',
                   path=str(props.asset('inset')), opacity=min(1., obj['power']),
                   smoke='none', firelight=lighting(obj, index),
                   **clock(clip), **pose, **settings)


def sound(clip):
    """One recording per shot, even when more than one fire is visible."""
    fires = list(layers(clip))
    if not fires:
        return None
    source = max(fires, key=lambda f: f['w'])
    burn = source.get('burn')
    return dict(track='A1', name='Quiet hearth', path=str(util.LIB/'recordings'/'quiet-hearth.flac'),
                bed=True, **clock(clip)), source if burn and burn.get('sound',True) else None


def validate(clip):
    room = clip.get('room3d', {})
    poses = clip['room_fires']
    objects = room.get('objects', ())
    if not room.get('fire_loop') or not isinstance(poses, list) or len(poses)>len(objects):
        raise ValueError('Invalid 3D fire placement.')
    seen = set()
    for pose in poses:
        index = pose.get('object') if isinstance(pose, dict) else None
        if (type(index) is not int or not 0<=index<len(objects) or index in seen
                or objects[index]['kind'] not in ('fireplace','stove') or not objects[index]['power']):
            raise ValueError('Invalid 3D hearth.')
        seen.add(index)
        if set(pose) != {'object','x','y','w','rotation','skew'}:
            raise ValueError('Invalid 3D fire placement.')
        for key,lo,hi in (('x',-.5,1.5),('y',-4,5),('w',0,1.1),('rotation',-14,14),('skew',-.12,.12)):
            if type(pose[key]) not in (int,float) or not lo<=pose[key]<=hi:
                raise ValueError('Invalid 3D fire projection.')


def _project(room, source, width, height, duration=6):
    clip = dict(room3d=room, room_fires=visible(room,width,height), start=0, duration=duration)
    inserts = list(layers(clip))
    if not inserts:
        return None
    bed, linked = sound(clip)
    if linked:
        bed['fire_id'] = 'room'
        next(c for c in inserts if c['object']==linked['object'])['fire_id'] = 'room'
    bed['fade'] = .04
    project = util.baseproject('Hearth')
    project.update(width=width, height=height, fps=24, media=[source,bed['path']], clips=[
        dict(track='V1', name='Room', path=source, start=0, duration=duration), bed,
        *inserts])
    return project


def animate(room, source, width, height, job, duration=6):
    """Keep the full celestial shot when adding looping flame and sound."""
    if job.cancel:
        raise engine.Cancelled('Render canceled.')
    source = Path(source)
    project = _project(room, str(source), width, height, duration)
    if not project:
        return str(source)
    digest = hashlib.sha256(Path(__file__).read_bytes())
    digest.update(json.dumps(project, sort_keys=True).encode())
    for path in (source, Path(project['media'][1])):
        info = path.stat()
        digest.update(str((info.st_size, info.st_mtime_ns)).encode())
    target = source.with_name(f'{source.stem}-fire-{digest.hexdigest()[:16]}.mp4')
    if target.is_file():
        try:
            info = engine.probe(target)
            if (info['video'] and info['audio'] and (info['width'], info['height']) == (width,height)
                    and abs(info['duration']-duration) < .05):
                return str(target)
        except (ValueError, OSError):
            pass
    # engine.render writes to a private staging directory and publishes only
    # after validating the mux and checking cancellation one last time.
    engine.render(project, str(target), cancelled=lambda: job.cancel)
    return str(target)


def proof(room, poses, image, job, offset=0):
    """Composite the opening frame onto a private copy of the preview plate."""
    import tempfile
    from PySide6.QtGui import QImage
    if not poses:
        return image
    with tempfile.TemporaryDirectory() as folder:
        plate, target = Path(folder)/'plate.png', Path(folder)/'proof.jpg'
        if not image.save(str(plate)):
            raise OSError('Could not save the room preview.')
        project = util.baseproject('Hearth preview')
        clip = dict(track='V1', path=str(plate), start=0, duration=1, offset=offset,
                    room3d=room, room_fires=poses)
        project.update(width=image.width(), height=image.height(), clips=[clip])
        engine.still(project, 0, str(target), cancelled=lambda:job.cancel)
        result = QImage(str(target))
        if result.isNull():
            raise RuntimeError('Could not read the fireplace preview.')
        return result
