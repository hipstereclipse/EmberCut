"""An edit lives on the outgoing video clip, and only plays at a clean cut."""
from copy import deepcopy
from dataclasses import dataclass
import math

if __package__:
    from . import transition_fx as fx
else:
    import transition_fx as fx


@dataclass(frozen=True)
class Join:
    left: int
    right: int
    cut: float
    maximum: float
    settings: dict | None

    @property
    def half(self):
        return self.settings['duration'] / 2 if self.settings else 0.


def _settings(data, minimum, maximum):
    if not isinstance(data, dict):
        return None
    kind = data.get('kind')
    if not isinstance(kind, str) or kind not in fx.STYLES:
        return None
    try:
        seconds = float(data.get('duration', 1))
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(seconds) or seconds <= 0:
        return None
    curve, direction = data.get('curve'), data.get('direction')
    return dict(kind=kind, duration=min(maximum, max(minimum, seconds)),
                curve=curve if isinstance(curve, str) and curve in fx.CURVES else 'smooth',
                direction=direction if isinstance(direction, str) and direction in fx.DIRECTIONS else 'left',
                audio=data.get('audio', True) is True)


def joins(project):
    """Find chronological neighbours independently of draw order or selection.

    Half of a transition lives on each side. Limiting the total to the
    shorter clip also keeps back-to-back transitions from colliding.
    """
    clips = project.get('clips', ())
    minimum = 2 / max(1, int(project.get('fps', 30)))
    result = {}
    for track in ('V1', 'V2'):
        lane = sorted((i for i, c in enumerate(clips) if c.get('track', 'V1') == track),
                      key=lambda i: clips[i].get('start', 0))
        for left, right in zip(lane, lane[1:]):
            a, b = clips[left], clips[right]
            cut = b.get('start', 0)
            maximum = min(10., a.get('duration', 0), b.get('duration', 0))
            if maximum < minimum or abs(a.get('start', 0) + a['duration'] - cut) > 1e-6:
                continue
            settings = _settings(a.get('transition'), minimum, maximum)
            result[left] = Join(left, right, cut, maximum, settings)
    return result


def apply(project, index, settings, all_on_lane=False):
    edits = joins(project)
    if index not in edits:
        raise ValueError('Place two video clips edge to edge on the same track.')
    result = deepcopy(project)
    clips = result['clips']
    for i, edit in edits.items():
        if i != index and not (all_on_lane and clips[i]['track'] == clips[index]['track']):
            continue
        if settings is None:
            clips[i].pop('transition', None)
        else:
            data = _settings(settings, 2 / project['fps'], edit.maximum)
            if not data:
                raise ValueError('Choose a valid transition and duration.')
            clips[i]['transition'] = data
    return result


class Plan:
    """Bounded transition windows, plus the layers that belong to each shot."""
    def __init__(self, project):
        self.edits, self.layers, self.picture, self.audio = {}, {}, {}, {}
        clips = project.get('clips', ())
        if not any(c.get('transition') for c in clips):
            return
        for edit in joins(project).values():
            if not edit.settings or any(clips[i].get('hidden') for i in (edit.left, edit.right)):
                continue
            self.edits[edit.left] = edit
            for side, i in enumerate((edit.right, edit.left)):  # head, tail
                clip = clips[i]
                self.picture.setdefault(i, [0., 0.])[side] = edit.half
                sound = edit.settings['audio']
                if sound:
                    self.audio.setdefault(i, [0., 0.])[side] = edit.half
                layers = self.layers.setdefault(i, [])
                for k, other in enumerate(clips):
                    track = other.get('track', 'V1')
                    if other.get('hidden') or track.startswith('V'):
                        continue
                    if (abs(clip.get('start', 0) - other.get('start', 0)) > 1e-6 or
                            abs(clip['duration'] - other.get('duration', 0)) > 1e-6):
                        continue
                    # Only take untagged layers with the primary picture.
                    # Titles, watermarks and music remain independent.
                    if other.get('scene_id'):
                        if other['scene_id'] != clip.get('scene_id'):
                            continue
                    elif clip.get('track', 'V1') != 'V1':
                        continue
                    if track == 'T1' and (other.get('layer') == 'prop' or other.get('decoration')):
                        if k not in layers:
                            layers.append(k)
                        self.picture.setdefault(k, [0., 0.])[side] = edit.half
                    elif sound and track.startswith('A') and not other.get('playlist') and (
                            other.get('bed') or track in ('A1', 'A2', 'A4')):
                        self.audio.setdefault(k, [0., 0.])[side] = edit.half

    def body(self, c, index):
        """The portion outside the transitions, with its original motion clock."""
        head, tail = self.picture[index]
        phase = c.get('phase', 0)
        body = dict(c, start=c.get('start', 0) + head, duration=max(0., c['duration'] - head - tail),
                    offset=c.get('offset', 0) + head * c.get('speed', 1), phase=phase + head,
                    phase_length=max(c.get('phase_length', 0), phase + c['duration']))
        if c.get('track') == 'T1' and c.get('fade'):
            body['fade'] = min(c['fade'], *(edge for edge in (head, tail) if edge))
        return body

    @staticmethod
    def handles(c, edges, period):
        """Use real media before/after a trim. Never wrap the end of a film
        into its opening or play its beginning over the end of a shot.
        Built-in ambience and sources already set to repeat can loop freely.
        """
        head, tail = edges
        speed = max(.5, min(2., c.get('speed', 1)))
        offset = c.get('offset', 0)
        if not period or c.get('scene') or c.get('room') or c.get('track', '').startswith('A') or (
                offset + c['duration'] * speed > period + .001):
            return head, tail
        return min(head, offset / speed), min(tail, max(0., (period-offset)/speed - c['duration']))

    def sound(self, c, index, period):
        """Retain the original source clock and use equal-power audio handles."""
        if index not in self.audio:
            return c, (0., 0.)
        head, tail = self.audio[index]
        before, after = self.handles(c, self.audio[index], period)
        if c.get('room_fires'):
            # Do not wrap the first crackles to the end of a looping room plate.
            before = 0.
        source = c.get('offset', 0) - before * c.get('speed', 1)
        if source < 0 and period:
            source %= period
        # Missing source handles get a short, click-free taper on the clip.
        fades = (head + before if before else min(.035, head),
                 tail + after if after else min(.035, tail))
        return dict(c, start=c.get('start', 0) - before, duration=c['duration'] + before + after,
                    offset=max(0., source)), fades
