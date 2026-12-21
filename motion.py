"""Non-destructive timeline animation. All clocks use seconds, before source speed.

Key times include the clip phase so splits and trims preserve existing curves.
Atmosphere cues and adjustment layers use absolute project time.
"""
from copy import deepcopy
import math
import random

if __package__:
    from . import color_grade, scenery, flight, behavior
else:
    import color_grade, scenery, flight, behavior


# label, lower bound, upper bound, neutral value
CHANNELS = {
    'zoom': ('Camera zoom', 1., 3., 1.),
    'focus_x': ('Camera center X', 0., 1., .5),
    'focus_y': ('Camera center Y', 0., 1., .5),
    'brightness': ('Brightness', -1., 1., 0.),
    'contrast': ('Contrast', 0., 2., 1.),
    'saturation': ('Saturation', 0., 2., 1.),
    'x': ('Position X', -.5, 1.5, .5),
    'y': ('Position Y', -.5, 1.5, .5),
    'rotation': ('Rotation (°)', -360., 360., 0.),
    'scale': ('Scale multiplier', .01, 2., 1.),
    'opacity': ('Opacity multiplier', 0., 1., 1.),
    'gain': ('Volume multiplier', 0., 2., 1.),
    'pan': ('Stereo pan', -1., 1., 0.),
}
EASING = {
    'Linear': (1/3, 2/3), 'Smooth': (0., 1.), 'Ease in': (0., 1/3),
    'Ease out': (2/3, 1.), 'Hold': None, 'Bézier': (0., 1.),
}
# Brightness, saturation and approximate red / blue gamma of the ambient light.
LIGHT = {
    'Original': (0., 1., 1., 1.), 'Dawn': (.015, .92, 1.07, .98),
    'Midday': (.07, 1.02, 1., 1.), 'Golden hour': (.01, 1.12, 1.12, .89),
    'Dusk': (-.055, .92, 1.04, 1.10), 'Moonlight': (-.13, .77, .86, 1.16),
}
# Delay in milliseconds, relative level of each early reflection.
ROOMS = {
    'Dry': (), 'Study': ((16, .09), (26, .045)),
    'Cabin': ((27, .14), (43, .09), (66, .04)),
    'Great hall': ((42, .18), (79, .13), (126, .09), (193, .055), (251, .03)),
    'Courtyard': ((72, .12), (158, .07), (263, .04)),
}
VARIATIONS = {'gold': 'Fireside gold', 'blue': 'Blue hour', 'rain': 'Rainy evening',
              'snow': 'Fresh snowfall', 'dawn': 'First light'}
MAX_KEYS = 128


def channels(c):
    if c.get('track') == 'T1':
        if c.get('animal_path'):
            return ('rotation', 'opacity')
        if isinstance(c.get('motion_path'), dict):
            # The drawn path owns position and size, and rotation when it
            # follows the curve. Stored keys return if the path is removed.
            if c['motion_path'].get('facing') == 'Follow the curve' and not flight.enabled(c):
                return ('opacity',)
            return ('rotation', 'opacity')
        if c.get('layer'):
            return ('x', 'y', 'scale', 'rotation', 'opacity')
        return ('x', 'y', 'opacity')
    if c.get('track', '').startswith('A'):
        return ('gain', 'pan')
    photo = c.get('scene') or c.get('room3d') or str(c.get('path','')).lower().endswith(
        ('.png', '.jpg', '.jpeg', '.bmp', '.webp'))
    audio = () if photo and not c.get('room_fires') else ('gain','pan')
    return ('zoom', 'focus_x', 'focus_y', 'brightness', 'contrast', 'saturation',
            'opacity', *audio)


def atmosphere(length):
    return dict(start=0., duration=max(.001, length), seed=73, variation=.25,
                first=dict(light='Original', weather=-1, intensity=.55),
                last=dict(light='Dusk', weather=-1, intensity=.65))


def _check(value, lo, hi):
    if type(value) not in (int, float) or not lo <= value <= hi:
        raise ValueError('A motion value is missing or out of range.')


def validate(p):
    """Validate automation before deserializing it into controls or a render."""
    if 'atmosphere' in p:
        a = p['atmosphere']
        if not isinstance(a, dict):
            raise ValueError('Invalid atmosphere.')
        _check(a.get('start'), 0, 86400)
        _check(a.get('duration'), .001, 86400)
        _check(a.get('seed'), 1, 65535)
        _check(a.get('variation'), 0, 1)
        for end in (a.get('first'), a.get('last')):
            if (not isinstance(end, dict) or not isinstance(end.get('light'), str)
                    or end.get('light') not in LIGHT):
                raise ValueError('Invalid light cue.')
            _check(end.get('intensity'), 0, 1)
            _check(end.get('weather'), -1, len(scenery.WEATHER)-1)
    layers = p.get('adjustments', [])
    if not isinstance(layers, list) or len(layers) > 64:
        raise ValueError('Use up to 64 adjustment layers.')
    for layer in layers:
        if not isinstance(layer, dict) or not isinstance(layer.get('name'), str):
            raise ValueError('Invalid adjustment layer.')
        _check(layer.get('start'), 0, 86400)
        _check(layer.get('duration'), .001, 86400)
        _check(layer.get('opacity'), 0, 1)
        color_grade.settings(layer.get('grade'))
    for c in p.get('clips', ()):
        if 'framing' in c:
            if not isinstance(c['framing'], dict):
                raise ValueError('Invalid camera framing.')
            _check(c['framing'].get('angle'), -8, 8)
            _check(c['framing'].get('zoom'), 1, 2)
        if 'color_grade' in c:
            color_grade.settings(c['color_grade'])
        if 'spatial' in c:
            s = c['spatial']
            if (not isinstance(s, dict) or not isinstance(s.get('room', 'Dry'), str)
                    or s.get('room', 'Dry') not in ROOMS):
                raise ValueError('Invalid acoustic space.')
            _check(s.get('pan', 0), -1, 1)
            _check(s.get('distance', 0), 0, 100)
        keys = c.get('keyframes', {})
        if not isinstance(keys, dict):
            raise ValueError('Invalid keyframes.')
        for name, points in keys.items():
            if name not in CHANNELS or not isinstance(points, list) or not 1 <= len(points) <= MAX_KEYS:
                raise ValueError('Invalid keyframe channel or point count.')
            last = -1.
            for key in points:
                if (not isinstance(key, dict) or not isinstance(key.get('ease', 'Linear'), str)
                        or key.get('ease', 'Linear') not in EASING):
                    raise ValueError('Invalid easing type.')
                _check(key.get('value'), *CHANNELS[name][1:3])
                _check(key.get('time'), 0, 172800)
                if key['time']-last < 1e-8:
                    raise ValueError('Keyframes must have unique, increasing times.')
                last = key['time']
                _check(key.get('p1', 0), 0, 1)
                _check(key.get('p2', 1), 0, 1)


def _num(number):
    if type(number) not in (int, float) or not math.isfinite(number):
        raise ValueError('Invalid motion value.')
    return f'{number:.10f}'.rstrip('0').rstrip('.') or '0'


def controls(key):
    if key.get('ease') == 'Bézier':
        return key.get('p1', 0), key.get('p2', 1)
    return EASING[key.get('ease', 'Linear')]


def amount(key, u):
    """Cubic Bézier with x controls at 1/3 and 2/3, so x(u) == u."""
    curve = controls(key)
    if curve is None:
        return float(u >= 1)
    a, b = curve
    return 3*(1-u)**2*u*a + 3*(1-u)*u*u*b + u**3


def sample(points, time, default=0):
    if not points:
        return default
    if time <= points[0]['time']:
        return points[0]['value']
    for left, right in zip(points, points[1:]):
        if time < right['time']:
            u = (time-left['time'])/(right['time']-left['time'])
            return left['value'] + (right['value']-left['value'])*amount(left, u)
    return points[-1]['value']


def expression(points, clock):
    """Balanced piecewise function keeps FFmpeg's expression stack shallow."""
    def branch(i, j):
        if i == j:
            if i == len(points)-1:
                return _num(points[i]['value'])
            a, b = points[i:i+2]
            u = f"clip(({clock}-{_num(a['time'])})/{_num(b['time']-a['time'])},0,1)"
            if controls(a) is None:
                return _num(a['value'])
            if a.get('ease', 'Linear') != 'Linear':
                p1, p2 = controls(a)
                u = f"({u}*({_num(3*p1)}+{u}*({_num(3*p2-6*p1)}+{u}*{_num(1+3*p1-3*p2)})))"
            return f"({_num(a['value'])}+{_num(b['value']-a['value'])}*{u})"
        mid = (i + j + 1)//2
        return f"if(lt({clock},{_num(points[mid]['time'])}),{branch(i,mid-1)},{branch(mid,j)})"
    return branch(0, len(points)-1)


def lighting(a, origin):
    if not a:
        return ''
    left, right = (LIGHT[a[side]['light']] for side in ('first', 'last'))
    u = f"clip((t+{_num(origin-a['start'])})/{_num(a['duration'])},0,1)"
    smooth = f"({u}*{u}*(3-2*{u}))"
    fields = []
    for name, x, y, zero in zip(('brightness', 'saturation', 'gamma_r', 'gamma_b'),
                                 left, right, LIGHT['Original']):
        if x == y == zero:
            continue
        fields.append(f"{name}='{_num(x)}+{_num(y-x)}*{smooth}'")
    return 'eq=' + ':'.join(fields) + ':eval=frame' if fields else ''


def weather(settings, a, origin):
    """Weather transitions stay inside the native renderer's window masks."""
    if not a:
        return ()
    def resolve(end):
        if end['weather'] == -1:
            return settings['weather'], settings['intensity']
        return int(end['weather']), end['intensity']
    first, last = resolve(a['first']), resolve(a['last'])
    if not first[0] and not last[0]:
        # Clear at both ends can also mean removing previously active weather.
        settings['weather'] = 0
        return ()
    return (float(origin-a['start']), float(a['duration']), *first, *last, float(a['variation']))


def clip_grade(c):
    # Curves preserve alpha in planar GBR+A, including transparent PNG props.
    return color_grade.filters(c.get('color_grade')).replace('format=gbrp', 'format=gbrap')


def alpha(points, origin):
    # Correctly multiply existing alpha, including keyframed PNGs with fades.
    opacity = expression(points, f"(T+{_num(origin)})")
    return ['format=gbrap',
            f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*({opacity})':i=nearest"]


def adjustments(p, start, end):
    for layer in p.get('adjustments', ()):
        begin = layer['start']
        stop = begin + layer['duration']
        if not layer.get('enabled', True) or stop <= start or begin >= end:
            continue
        v = color_grade.settings(layer.get('grade'))
        v['strength'] = round(v['strength']*layer['opacity'])
        grade = color_grade.filters(v)
        if grade:
            gate = f":enable='gte(t,{_num(begin-start)})*lt(t,{_num(stop-start)})'"
            # The format filter has no timeline support. Gate each grade stage.
            yield ','.join(part if part.startswith('format=') else part+gate
                           for part in grade.split(','))


def audio(c, origin, samples):
    """Stereo balance, inverse-distance falloff, air absorption and reflections."""
    keys = c.get('keyframes', {})
    clock = f"(t+{_num(origin)})"
    if keys.get('gain'):
        yield f"volume='{expression(keys['gain'], clock)}':eval=frame"
    space = c.get('spatial', {})
    distance = space.get('distance', 0)
    if distance:
        yield f"volume={_num(1/(1+distance/6))}"
        yield f"lowpass=f={_num(19000/(1+distance*.15))}"
    room = ROOMS[space.get('room', 'Dry')]
    if room:
        delays = '|'.join(str(d) for d, _ in room)
        decays = '|'.join(_num(g) for _, g in room)
        yield f"aecho=1:{_num(1/(1+sum(g for _,g in room)))}:{delays}:{decays}"
        yield f'atrim=end_sample={samples}'
    if keys.get('pan'):
        pan = expression(keys['pan'], clock)
        yield f"aeval='val(0)*min(1,1-({pan}))|val(1)*min(1,1+({pan}))':c=stereo"
    elif space.get('pan'):
        pan = space['pan']
        yield f"pan=stereo|c0={_num(min(1,1-pan))}*c0|c1={_num(min(1,1+pan))}*c1"


def options(key, seed):
    """Saved project values and batch defaults come from the same recipe."""
    decor, fire, weather, light, look, room = {
        'gold': ('harvest','natural', 0, 'Golden hour', 'Ember', 'Cabin'),
        'blue': ('midnight','blue', 3, 'Dusk', 'Frost', 'Great hall'),
        'rain': ('','natural', 2, 'Dusk', 'Grove', 'Study'),
        'snow': ('yule','aurora', 1, 'Moonlight', 'Frost', 'Cabin'),
        'dawn': ('spring','natural', 0, 'Dawn', 'Matinée', 'Courtyard'),
    }[key]
    rng = random.Random(int(seed)+sum(map(ord, key)))
    return dict(decor=decor, fire=fire, light=light, weather=weather, look=look, room=room,
                angle=round(rng.uniform(-1.6,1.6),1),
                zoom=round(rng.uniform(1.06,1.18),2))


def _flame(item, fire):
    item.update(flame_color=fire, color_strength=1.)
    if item.get('burn'):
        item['burn'].update(flame_color=fire, color_strength=1.)


def variation(project, key, seed=1, *, decor='preset', angle=None, zoom=None, fire='preset',
              light=None, weather=None):
    """Return an independent edit, suitable for both a preview and batch export."""
    defaults = options(key, seed)
    room, look = defaults['room'], defaults['look']
    weather_id = defaults['weather'] if weather is None else weather
    light = defaults['light'] if light is None else light
    decor = defaults['decor'] if decor == 'preset' else decor
    fire = defaults['fire'] if fire == 'preset' else fire
    if (decor is not None and decor not in scenery.DECOR) or (fire is not None and fire not in behavior.FLAMES):
        raise ValueError('Choose an available décor and fire color.')
    camera = dict(angle=defaults['angle'] if angle is None else angle,
                  zoom=defaults['zoom'] if zoom is None else zoom)
    out = deepcopy(project)
    rng = random.Random(int(seed))
    length = max((c.get('start', 0) + c['duration'] for c in out['clips']), default=1)
    a = atmosphere(length)
    a.update(seed=rng.randint(1, 65535), variation=rng.uniform(.24,.76))
    a['first'] = dict(light=light, weather=weather_id, intensity=rng.uniform(.35,.58))
    a['last'] = dict(light=light, weather=weather_id, intensity=rng.uniform(.58,.85))
    out['atmosphere'] = a
    out['color_grade'] = dict(color_grade.LOOKS[look], strength=rng.randint(56,85))
    # Framing and décor belong to the built-in scene. Imported files and
    # unrelated overlay geometry stay untouched, even across multiple shots.
    for index, c in enumerate(tuple(out['clips'])):
        scene = scenery.spec_for(c)
        if (scene or c.get('room3d')) and c.get('track') in ('V1','V2'):
            if camera['angle'] or camera['zoom'] > 1:
                c['framing'] = camera.copy()
            else:
                c.pop('framing', None)
            if scene and scene.fireplace and decor is not None:
                if not c.get('scene_id'):
                    c['scene_id'] = f"room-{index}-{a['seed']}"
                scenery.set_decor(c, out['clips'], decor)
                for layer in scenery.room_layers(c, out['clips']):
                    if layer.get('decoration') and layer['path'] not in out.setdefault('media', []):
                        out['media'].append(layer['path'])
            if fire is not None:
                for pose in c.get('room_fires', ()):
                    obj = c['room3d']['objects'][pose['object']]
                    _flame(obj.setdefault('fire', {}), fire)
        if c.get('prop') in behavior.HEARTHS and fire is not None:
            _flame(c, fire)
        if flight.enabled(c):
            c['flight'] = dict(flight.settings(c), seed=rng.randint(1,65535))
        if c.get('track', '').startswith('A') or c.get('room_fires'):
            c['spatial'] = dict(c.get('spatial', {}), room=room)
    validate(out)
    return out


def native_keys(c):
    """Negative indices identify transform channels in native scene files."""
    validate({'clips':[c]})
    for channel, name in enumerate(('x', 'y', 'scale', 'rotation', 'opacity'), 1):
        for point in c.get('keyframes', {}).get(name, ()):
            value = point['value']
            if name == 'rotation':
                value = math.radians(value)
            first, second = controls(point) or (-1., -1.)
            yield f"{-channel} {point['time']} {value} {first} {second}\n"


def camera_members(clips):
    """Only scene-owned foreground props follow the native room camera."""
    children = {}
    for i, c in enumerate(clips):
        if (c.get('track') == 'T1' and isinstance(c.get('scene_id'), str) and not c.get('outside') and
                (c.get('layer') == 'prop' or c.get('decoration'))):
            children.setdefault(c['scene_id'], []).append(i)
    result = {}
    for i, c in enumerate(clips):
        if (c.get('track') not in ('V1','V2') or not isinstance(c.get('scene_id'), str)
                or not c['scene_id'] or c.get('hidden')):
            continue
        if not (c.get('framing') or any(k in c.get('keyframes', {}) for k in ('zoom','focus_x','focus_y'))):
            continue
        for j in children.get(c['scene_id'], ()):
            child = clips[j]
            if (c['start'] <= child['start']+1e-6 and
                    c['start']+c['duration']+1e-6 >= child['start']+child['duration']):
                result.setdefault(i, []).append(j)
    return result


def framing(view, w, h):
    """Rotate and crop once. Crop enough to keep every corner inside the shot."""
    angle = math.radians(view['angle'])
    cs, sn = math.cos(angle), math.sin(angle)
    fit = max(cs+abs(sn)*max(w/h, h/w), view['zoom'])
    values = []
    for i, (u, v) in enumerate(((-1,-1),(1,-1),(-1,1),(1,1))):
        x = .5*w + .5*(cs*u*w+sn*v*h)/fit
        y = .5*h + .5*(cs*v*h-sn*u*w)/fit
        values.extend([f'x{i}={_num(x)}', f'y{i}={_num(y)}'])
    return 'perspective=interpolation=cubic:' + ':'.join(values)


def camera_point(project, clip, seconds, x, y):
    """Invert framing and camera animation in normalized canvas coordinates."""
    zoom = min(3, max(1, clip.get('zoom', 1)))
    ax = ay = .5
    move = clip.get('motion')
    keys = clip.get('keyframes', {})
    phase = clip.get('phase', 0)
    time = seconds - clip.get('start', 0) + phase
    if any(k in keys for k in ('zoom', 'focus_x', 'focus_y')):
        zoom = sample(keys.get('zoom'), time, zoom)
        ax = sample(keys.get('focus_x'), time, ax)
        ay = sample(keys.get('focus_y'), time, ay)
    elif move in ('Push in', 'Pull out', 'Drift'):
        duration = max(clip['duration']+phase, clip.get('phase_length', 0))
        frame = 1/project.get('fps', 24)
        progress = min(1, max(0, time/max(frame, duration-frame)))
        if move == 'Drift':
            zoom *= 1.14
            ax = progress
        else:
            zoom *= 1 + .19*(1-progress if move == 'Pull out' else progress)
    x = ax + (x-ax)/zoom
    y = ay + (y-ay)/zoom
    view = clip.get('framing')
    if view:
        w, h = project.get('width', 1920), project.get('height', 1080)
        angle = math.radians(view['angle'])
        cs, sn = math.cos(angle), math.sin(angle)
        fit = max(cs+abs(sn)*max(w/h, h/w), view['zoom'])
        x, y = (.5+(cs*(x-.5)+sn*(y-.5)*h/w)/fit,
                .5+(cs*(y-.5)-sn*(x-.5)*w/h)/fit)
    return x, y
