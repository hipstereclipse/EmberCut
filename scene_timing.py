"""Grow one scene in place and ripple later edits as a single project change."""
from copy import deepcopy
import math

try:
    from . import behavior, engine, firelight, flight
except ImportError:
    import behavior, engine, firelight, flight

_EPS = 1e-6  # Match the adjacency tolerance for transitions.


def _scene(project, index):
    clips = project['clips']
    if not 0 <= index < len(clips) or clips[index]['track'] not in ('V1', 'V2'):
        raise ValueError('Choose a scene on V1 or V2.')
    return clips[index]


def max_duration(project, index):
    """Maximum total length of this scene, reserving room for the rest of the edit."""
    scene = _scene(project, index)
    return max(0., engine.MAX_REPEAT - (engine.length(project) - scene['duration']))


def map_time(project, index, seconds, t):
    """Keep earlier times, follow scene progress, then preserve offsets from the cut."""
    scene = _scene(project, index)
    start, length = scene['start'], scene['duration']
    if t <= start:
        return t
    if t >= start + length:
        return t + (seconds - length)
    return start + (t - start) * seconds / length


def _fit_burn(clip):
    """Spread remaining fuel over the new clip, preserving already consumed wood."""
    burn = clip['burn']
    times = behavior.burn_times(burn)
    offset = clip.get('offset', 0.)
    target = min(engine.MAX_REPEAT, offset + clip['duration'] * clip.get('speed', 1.))
    if offset >= times[-1] or target <= times[-1]:
        return
    # A cut may begin part-way through a stage. Distribute the added time
    # in proportion to the unplayed portion of each phase.
    extra = (target - times[-1]) / (times[-1] - offset)
    smolder = behavior.smolder_time(burn)
    if smolder > offset:
        burn['smolder'] = smolder + (smolder - offset) * extra
    for key, a, b in zip(('ignite', 'blaze', 'collapse', 'coals', 'cool'), times, times[1:]):
        burn[key] += max(0., b - max(a, offset)) * extra


def _grow(clip, delta, retime):
    clip['duration'] += delta
    if clip.get('phase_length'):
        clip['phase_length'] += delta
    if clip.get('burn'):
        _fit_burn(clip)
    if clip.get('room_fires'):
        # Fit the remaining fuel on each visible hearth to the extended shot.
        room = clip['room3d']
        for pose in clip['room_fires']:
            burn = room['objects'][pose['object']].get('fire',{}).get('burn')
            if burn:
                _fit_burn(dict(clip, burn=burn, offset=clip.get('offset',0)+room.get('fire_offset',0)))
    if clip.get('prop') in firelight.CANDLES:
        snuff = firelight.settings(clip)['snuff']
        if snuff >= 0:
            # The inspector displays project time, while the renderer stores
            # the cue in source seconds. Respect both trims and layer speed.
            speed = firelight.number(clip.get('speed'), 1, .5, 2)
            offset = firelight.number(clip.get('offset'))
            t = clip['start'] + (snuff - offset) / speed
            clip['firelight']['snuff'] = offset + (retime(t) - clip['start']) * speed


def _single_pass(clip):
    """Keep a meteor or flyby at its original pace, even in Whole clip mode."""
    if not flight.enabled(clip):
        return False
    settings = flight.settings(clip)
    return (settings['mode'] == 'once' or
            settings['mode'] == 'whole' and settings['motion'] != 'hover')


def _continues(clip, scene, end, owners):
    """Recognize sustained media, including older projects without ownership tags."""
    start = clip['start']
    stop = start + clip['duration']
    if stop < end - _EPS:
        return False
    if (clip.get('outside_scene') or clip.get('scene_id')) and (clip.get('outside_scene') or clip.get('scene_id')) not in owners:
        return False
    if clip['track'].startswith('A'):
        return clip.get('bed') or clip.get('playlist') or start <= scene['start'] + _EPS
    if clip['track'] == 'T1':
        return clip.get('layer') in ('prop', 'image')
    # Keep a picture beneath V2, including during a fade or at a transparent
    # edge. In the other direction only a fully aligned V2 plate follows V1.
    if clip['track'] == 'V1' and scene['track'] == 'V2':
        return True
    return (clip['track'] != scene['track'] and abs(start - scene['start']) <= _EPS
            and abs(stop - end) <= _EPS)


def extend_scene(project, index, seconds):
    """Return a new project. The target is the scene's total duration in seconds."""
    scene = _scene(project, index)
    if not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds <= scene['duration']:
        raise ValueError('Choose a duration longer than the current scene.')
    if seconds > max_duration(project, index):
        raise ValueError('The extended timeline would exceed 12 hours.')
    result = deepcopy(project)
    end = scene['start'] + scene['duration']
    delta = seconds - scene['duration']
    owners = [scene.get('scene_id')]
    if scene['track'] == 'V2':
        owners.extend(c.get('scene_id') for c in project['clips']
                      if c['track'] == 'V1' and c['start'] < end - _EPS <= c['start'] + c['duration'])

    def retime(t):
        return map_time(project, index, seconds, t)

    # Preserve cue markers on short real-time events, including the sound
    # effects that accompany a single flyby. An outro title stays at the cut.
    cues = []
    for i, clip in enumerate(result['clips']):
        start = clip['start']
        stop = start + clip['duration']
        if i == index:
            _grow(clip, delta, retime)
        elif start >= end - _EPS:
            clip['start'] += delta
        elif stop <= scene['start']:
            continue
        elif clip['track'] == 'T1' and clip.get('layer') in (None, 'text'):
            shift = delta if abs(stop - end) <= _EPS and start > scene['start'] + _EPS else 0
            clip['start'] += shift
            if clip['duration'] < scene['duration']:
                cues.append((start, stop, shift))
        elif _single_pass(clip):
            cues.extend((a, b, 0) for a, b in flight.visits(clip))
        elif _continues(clip, scene, end, owners):
            _grow(clip, delta, retime)
        elif clip['track'].startswith('A') and stop <= end:
            cues.append((start, stop, 0))

    def marker(t):
        if scene['start'] < t < end:
            for a, b, shift in cues:
                if a <= t <= b:
                    return t + shift
        return retime(t)

    if 'markers' in result:
        result['markers'] = [marker(t) for t in project['markers']]
    wind = result.get('wind')
    if isinstance(wind, dict) and wind.get('keys'):
        wind['keys'] = [[round(retime(t), 3), v] for t, v in firelight.wind(project)['keys']]
    return result
