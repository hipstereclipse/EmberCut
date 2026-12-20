"""Project Embercut's animated fire into visible hearths on a rendered camera shot."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np

import engine
import props
import room_view
import util


def _fit(view, item):
    """Match the fire plate's baseline and perspective to the visible log bed."""
    origin = np.array([item[k] for k in 'xyz'])
    axes = room_view.rotation(z=item['angle'])
    scale = np.array([item[k] for k in 'wdh']) / (1.86, .76, 1.34)
    def point(x, z):
        return origin + axes @ (scale * [x, -.105, z])

    center = point(0, .121)
    sight = center - view.eye
    if axes[:,1] @ sight < .79 * np.linalg.norm(sight):
        return None
    left, right = point(-.482, .121), point(.482, .121)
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
    height = math.dist(base, view.screen(*point(0, .862)))
    ratio = height/(.366*size)
    if not .81 < ratio < 1.4:
        return None
    size *= min(1., ratio)
    k *= min(1., ratio)
    x = base[0] + .3*size*math.sin(angle)
    y = base[1] - .3*size*math.cos(angle)
    return dict(x=float(x/view.w), y=float(y/view.h), w=size/view.w,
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


def _project(room, source, width, height):
    scale = min(1, 960/max(width, height))
    view = room_view.Projection(room, 'camera', max(2, round(width*scale)), max(2, round(height*scale)))
    ids = None
    inserts = []
    for i, obj in enumerate(room['objects']):
        if obj['kind'] != 'fireplace' or not obj['power']:
            continue
        pose = _fit(view, obj)
        if not pose:
            continue
        if ids is None:
            _, ids = room_view.draw(room, view, 'camera')
        if _clear(ids, i, pose):
            power = obj['power']
            inserts.append(dict(track='T1', name='Firebox insert', layer='prop', prop='inset',
                                start=0, duration=6, path=str(props.asset('inset')), wood='oak',
                                opacity=min(1., power), smoke='none', **pose,
                                firelight=dict(enabled=True, power=min(1., .91*power),
                                               light=min(.66, .5*power), flicker=.64, radius=1.12,
                                               shadows=.56, density=0., sparks=0., seed=308+i)))
    if not inserts:
        return None
    audio = str(util.LIB/'recordings'/'quiet-hearth.flac')
    project = util.baseproject('Hearth')
    project.update(width=width, height=height, fps=24, media=[source,audio], clips=[
        dict(track='V1', name='Room', path=source, start=0, duration=6),
        dict(track='A1', name='Quiet hearth', path=audio, start=0, duration=6, bed=True, fade=.04),
        *inserts])
    return project


def animate(room, source, width, height, job, duration=6):
    """Keep the full celestial shot when adding looping flame and sound."""
    if job.cancel:
        raise engine.Cancelled('Render canceled.')
    source = Path(source)
    project = _project(room, str(source), width, height)
    if not project:
        return str(source)
    for clip in project['clips']:
        clip['duration'] = duration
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
