"""Timed overrides of an object's repeating animation program.

All saved times use the source clock, like behavior.program. A move, trim,
speed change or split therefore needs no special cue edits. The timeline and
the editor display project time. Only the editor needs Qt.
"""
try:
    from . import behavior
    from .atelier import enabled
except ImportError:
    import behavior
    from atelier import enabled

MAX_CUES = 256
CYCLE = 6.
_EPS = 1e-7


def cues(clip):
    """Validate the score without changing or discarding cues beyond a trim."""
    raw = clip.get('cues')
    if not raw or not isinstance(raw, list) or not enabled(clip):
        return []
    states = behavior.states(clip)
    result = []
    for row in raw[:MAX_CUES]:
        if not isinstance(row, dict):
            continue
        state, start, duration = (row.get(k) for k in ('state', 'start', 'duration'))
        if not isinstance(state, str) or state not in states:
            continue
        # A 12-hour timeline may start part-way into a 2× layer. Compare
        # before converting to float, including for enormous JSON integers.
        if (type(start) in (int, float) and 0 <= start <= 43200 * 4
                and type(duration) in (int, float) and 0 < duration <= 43200 * 2):
            result.append(dict(state=state, start=float(start), duration=float(duration)))
    return sorted(result, key=lambda row: row['start'])


def active(clip, source_seconds):
    """The most recently started active cue wins. Earlier cues can resume."""
    t = source_seconds + _EPS
    return next((row for row in reversed(cues(clip))
                 if row['start'] <= t < row['start'] + row['duration']), None)


def project_time(clip, row):
    return clip['start'] + (row['start'] - clip.get('offset', 0)) / clip.get('speed', 1)


def sections(clip):
    """Yield visible project-time intervals and the original cue for editing."""
    end = clip['start'] + clip['duration']
    for row in cues(clip):
        t = project_time(clip, row)
        a = max(t, clip['start'])
        b = min(end, t + row['duration'] / clip.get('speed', 1))
        if b > a + _EPS:
            yield a, b, row


def trigger(clip, seconds, state):
    """Create one cycle at the playhead, replacing any cue at the same instant."""
    if not enabled(clip) or state not in behavior.states(clip):
        raise ValueError('Choose an animation for this object.')
    if not clip['start'] <= seconds < clip['start'] + clip['duration']:
        raise ValueError('Move the playhead inside the selected object clip.')
    start = behavior.time_in(clip, seconds)
    rows = [r for r in cues(clip) if abs(r['start'] - start) > _EPS]
    if len(rows) >= MAX_CUES:
        raise ValueError(f'This object already has {MAX_CUES} cues. Remove a cue to add another.')
    rows.append(dict(state=state, start=start, duration=CYCLE))
    return sorted(rows, key=lambda row: row['start'])


def edit(parent, clip, seconds, fps=24, *, selected_start=None):
    """Return the draft schedule on Apply or None on Cancel."""
    from cue_ui import CueDialog
    dialog = CueDialog(parent, clip, seconds, fps, selected_start=selected_start)
    try:
        if dialog.exec():
            return dialog.rows
    finally:
        dialog.deleteLater()
