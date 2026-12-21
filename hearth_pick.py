"""Locate a movable mantel, firebox or painted shelf without decoding any media."""
from math import radians, tan

from PySide6.QtCore import QPointF, QRectF, QSize

import behavior
import engine
import fire_fit
import mantel
import motion
from object_pick import alpha, fire_contains, geometry
from window_pick import source_point, top_picture
from scenery import HEARTHS, MANTELS

_MISS = (-1, '')


def _visible(clip, seconds):
    return (clip.get('track') == 'T1' and not clip.get('hidden')
            and clip['start'] <= seconds < clip['start'] + clip['duration']
            and alpha(clip, seconds) > 0)


def _on_shelf(key, u, v):
    # Scenery measures each shelf and fire in a 640 × 360 proof. Some
    # garlands sit on a nearby sill rather than above the fire itself.
    x, y = u*640, v*360
    cx, cy, width, angle = MANTELS[key]
    dx = x-cx
    dy = y-cy-dx*tan(radians(angle))
    if abs(dx) <= width*.56 and -width*.085 <= dy <= width*.16:
        return True
    box = HEARTHS[key]
    distance = abs(x-box.centre)/box.size
    rise = (box.floor-y)/box.size
    # Include the lintel, side posts and raised hearth around the empty
    # opening. Keep an open center for the active fire and its logs.
    return (distance <= .39 and -.075 <= rise <= .56 and
            (distance > .235 or rise > .44 or rise < -.03))


def _part(clip, seconds, frame, point, opaque):
    # Every surround and fuel animation uses the same padded square.
    transform, rect = geometry(clip, seconds, frame, QSize(1, 1))
    if rect.isEmpty():
        return ''
    local = transform.inverted()[0].map(point)
    dx, dy = abs(local.x())/rect.width(), local.y()/rect.height()
    if dx <= .23 and -.14 <= dy <= .33:
        # The log bed starts two thirds down a registered hearth plate.
        return 'logs' if dy >= .165 else 'fire'
    if clip.get('prop') == 'inset':
        return 'fire' if opaque else ''
    if opaque or (dx <= .39 and -.36 <= dy <= .39):
        return 'mantel'
    return ''


def hearth_target(project, seconds, x, y, layer_index=-1):
    """Return (T1 clip index, 'mantel', 'fire' or 'logs' mode), or (-1, '').

    Supply the visible layer hit from pick_layer or the editable canvas. An
    opaque title, photo or unrelated prop always wins over a hearth below.
    """
    if not (0 <= x < 1 and 0 <= y < 1) or project.get('mix', {}).get('T1', {}).get('off'):
        return _MISS
    clips = project['clips']
    hit = clips[layer_index] if 0 <= layer_index < len(clips) else None
    if hit and (not _visible(hit, seconds) or
                (hit.get('prop') not in behavior.HEARTHS and not hit.get('decoration'))):
        return _MISS

    # The room's own surround has no alpha on the separate fire layer.
    # Resolve it through the visible background and that placement's ID.
    linked = None
    if hit and hit.get('decoration'):
        linked = hit.get('scene_id')
        if not linked:
            return _MISS
    elif MANTELS and (not hit or hit.get('prop') == 'inset'):
        picture = top_picture(project, seconds)
        if picture >= 0:
            base = clips[picture]
            key = base.get('scene')
            if base.get('scene_id') and isinstance(key, str) and key in MANTELS:
                u, v = source_point(project, base, seconds, x, y)
                if 0 <= u < 1 and 0 <= v < 1 and _on_shelf(key, u, v):
                    linked = base['scene_id']

    frame = QRectF(0, 0, *engine.dimensions(project))
    top = top_picture(project, seconds)
    framed = (motion.camera_members(clips).get(top, ()) if top >= 0
              and (clips[top].get('framing') or clips[top].get('keyframes')) else ())
    for i in range(len(clips)-1, -1, -1):
        clip = clips[i]
        if clip.get('prop') not in behavior.HEARTHS or not _visible(clip, seconds):
            continue
        if hit and not hit.get('decoration') and layer_index != i:
            continue
        view = mantel.view_for(clip, clips, seconds, frame.width(), frame.height())
        u, v = motion.camera_point(project,clips[top],seconds,x,y) if i in framed else (x,y)
        if mantel.occluded(view, u, v):
            continue
        point = QPointF(u*frame.width(), v*frame.height())
        if clip.get('fire_fit') and (not hit or layer_index == i):
            # A moved fire can overlap the room's original lintel or shelf.
            # Prefer the visible fuel there, but never through a clipped edge.
            aspect = frame.width()/frame.height()
            if fire_contains(clip, aspect, u, v):
                insert = fire_fit.placed(mantel.insert(clip), aspect)
                mode = _part(insert, seconds, frame, point, layer_index == i and clip['prop'] == 'inset')
                if mode:
                    return i, mode
        if linked and clip.get('scene_id') == linked:
            return i, 'mantel'
        if not hit or layer_index == i:
            if clip.get('fire_fit') and clip['prop'] == 'inset':
                continue
            mode = _part(clip, seconds, frame, point, layer_index == i)
            if mode:
                return i, 'mantel' if clip.get('fire_fit') else mode
    return _MISS
