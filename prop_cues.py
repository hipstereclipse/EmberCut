"""Timed overrides of an object's repeating animation program.

All saved times use the source clock, like behavior.program. A move, trim,
speed change or split therefore needs no special cue edits. The timeline and
the editor display project time. Only the editor needs Qt.
"""
try:
    from . import animation_cues, behavior
    from .atelier import enabled
except ImportError:
    import animation_cues, behavior
    from atelier import enabled

MAX_CUES = animation_cues.MAX_CUES
CYCLE = animation_cues.CYCLE
project_time = animation_cues.project_time


def cues(clip):
    if not clip.get('cues') or not enabled(clip):
        return []
    return animation_cues.valid_rows(clip['cues'], behavior.states(clip))


def active(clip, source_seconds):
    return animation_cues.active_row(cues(clip), source_seconds)


def sections(clip):
    return animation_cues.visible_sections(clip, cues(clip))


def trigger(clip, seconds, state):
    """Create one cycle at the playhead, replacing any cue at the same instant."""
    if not enabled(clip) or state not in behavior.states(clip):
        raise ValueError('Choose an animation for this object.')
    if not clip['start'] <= seconds < clip['start'] + clip['duration']:
        raise ValueError('Move the playhead inside the selected object clip.')
    start = behavior.time_in(clip, seconds)
    return animation_cues.trigger(cues(clip), start, state, CYCLE)


def edit(parent, clip, seconds, fps=24, *, selected_start=None):
    """Return the draft schedule on Apply or None on Cancel."""
    from cue_ui import CueDialog
    dialog = CueDialog(parent, clip, seconds, fps, selected_start=selected_start)
    try:
        if dialog.exec():
            return dialog.rows
    finally:
        dialog.deleteLater()
