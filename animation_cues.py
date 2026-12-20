"""Source-clock cue operations shared by 3D models and layered objects.

This module also runs in Blender without Qt or the editor's asset catalogs.
"""
MAX_CUES = 256
CYCLE = 6.
_EPS = 1e-7


def valid_rows(rows, states):
    """Keep the entire valid schedule, including hidden cues beyond a trim."""
    if not isinstance(rows, list) or not states:
        return []
    result = []
    for row in rows[:MAX_CUES]:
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


def active_row(rows, source_seconds):
    """The most recently started active cue wins. Earlier cues can resume."""
    t = source_seconds + _EPS
    return next((row for row in reversed(rows)
                 if row['start'] <= t < row['start'] + row['duration']), None)


def project_time(clip, row):
    return clip['start'] + (row['start'] - clip.get('offset', 0)) / clip.get('speed', 1)


def visible_sections(clip, rows):
    """Yield visible project-time intervals and the original cue for editing."""
    end = clip['start'] + clip['duration']
    for row in rows:
        t = project_time(clip, row)
        a = max(t, clip['start'])
        b = min(end, t + row['duration'] / clip.get('speed', 1))
        if b > a + _EPS:
            yield a, b, row


def trigger(rows, start, state, duration):
    """Replace any cue at this instant, then return the new sorted score."""
    rows = [r for r in rows if abs(r['start'] - start) > _EPS]
    if len(rows) >= MAX_CUES:
        raise ValueError(f'This object already has {MAX_CUES} cues. Remove a cue to add another.')
    rows.append(dict(state=state, start=start, duration=duration))
    return sorted(rows, key=lambda row: row['start'])
