"""Timeline operations. Each edit returns a new snapshot for one Studio undo step."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from copy import deepcopy
from uuid import uuid4

LIMIT = 43200.
EPS = 1e-6


def end(c):
    return c['start'] + c['duration']


def bounds(clips, indices):
    return min(clips[i]['start'] for i in indices), max(end(clips[i]) for i in indices)


def related(clips, index, linked=False):
    """Groups are explicit. A scene carries its window, but a window layer
    can still be selected and positioned independently of the room.
    """
    if not 0 <= index < len(clips):
        return set()
    clip = clips[index]
    if not linked and not clip.get('edit_group') and not (
            clip['track'].startswith('V') and clip.get('scene_id')):
        return {index}
    members = defaultdict(list)
    # Two independent, fully aligned pictures need not be one scene. Use
    # timing alone only for untagged beds and an unambiguous picture.
    aligned = defaultdict(list)
    beds = defaultdict(list)
    for i, c in enumerate(clips):
        for key in ('edit_group', 'outside_scene', 'scene_id', 'fire_id'):
            tag = c.get(key)
            if isinstance(tag, str) and tag:
                members[key, tag].append(i)
        if linked:
            span = (round(c['start'], 5), round(end(c), 5))
            if c['track'].startswith('V'):
                aligned[span].append(i)
            elif c.get('bed') and not c.get('scene_id'):
                beds[span].append(i)
    for span, audio in beds.items():
        if len(aligned[span]) == 1:
            members['aligned', *span] = aligned[span] + audio
    result = {index}
    pending = [index]
    while pending:
        c = clips[pending.pop()]
        keys = [('edit_group', c.get('edit_group'))]
        if c['track'].startswith('V'):
            keys.append(('outside_scene', c.get('scene_id')))
        if linked:
            tag = c.get('outside_scene') or c.get('scene_id')
            keys.extend([('scene_id', tag), ('outside_scene', tag), ('fire_id', c.get('fire_id'))])
            # Old factory scenes have an untagged, exactly aligned sound bed.
            if c.get('bed') or c['track'].startswith('V'):
                keys.append(('aligned', round(c['start'], 5), round(end(c), 5)))
        for key in keys:
            if len(key) == 2 and not isinstance(key[1], str):
                continue
            for i in members.pop(key, ()):
                if i not in result:
                    pending.append(i)
                    result.add(i)
    return result


def group(project, selected, remove=False):
    if not remove and len(selected) < 2:
        raise ValueError('Ctrl-click at least two clips to group them.')
    clips = project['clips'].copy()
    old = {clips[i]['edit_group'] for i in selected if clips[i].get('edit_group')}
    tag = uuid4().hex
    for i, clip in enumerate(clips):
        if i in selected or clip.get('edit_group') in old:
            c = clips[i] = clip.copy()
            if remove:
                c.pop('edit_group', None)
            else:
                c['edit_group'] = tag
    return dict(project, clips=clips)


def _relink(parts, splitting=False):
    """The second take gets independent owners, including paired fire sound."""
    scenes = {c['scene_id']: uuid4().hex for c in parts
              if c['track'].startswith('V') and c.get('scene_id')}
    groups = {}
    for c in parts:
        for key in ('scene_id', 'outside_scene'):
            if c.get(key) in scenes:
                c[key] = scenes[c[key]]
            elif key == 'scene_id' and not splitting:
                c.pop(key, None)
        for key in ('fire_id', 'edit_group'):
            if c.get(key):
                c[key] = groups.setdefault((key, c[key]), uuid4().hex)


def copy_clips(project, selected, anchor):
    """Keep internal clip data in this editor. The OS text clipboard is untouched."""
    order = sorted(selected)
    clips = deepcopy([project['clips'][i] for i in order])
    paths = {c.get('path') for c in clips}
    for c in clips:
        paths.update(item.get('path') for item in c.get('playlist', []) if isinstance(item, dict))
    return clips, order.index(anchor), [path for path in project.get('media', []) if path in paths]


def bind_outside(project, selected, moving=False):
    """Keep standalone outside layers visible when moving between shots."""
    clips = project['clips']
    layers = [i for i in selected if clips[i].get('outside')]
    if not layers:
        return project
    carried = {clips[i]['scene_id'] for i in selected
               if clips[i]['track'].startswith('V') and clips[i].get('scene_id')}
    owners = defaultdict(list)
    if moving:
        for c in clips:
            if c['track'].startswith('V') and c.get('scene_id'):
                owners[c['scene_id']].append(c)
    from window_pick import top_picture
    draft = dict(project, clips=clips.copy())
    for i in layers:
        c = clips[i]
        owner = c.get('outside_scene')
        if owner in carried:
            continue
        if moving and (not owner or any(base['start'] < end(c)-EPS and c['start'] < end(base)-EPS
                                        for base in owners[owner])):
            continue
        target = top_picture(draft, c['start'])
        if target < 0:
            raise ValueError('Place the outside object over a picture.')
        base = draft['clips'][target]
        tag = base.get('scene_id') or uuid4().hex
        draft['clips'][target] = dict(base, scene_id=tag)
        draft['clips'][i] = dict(c, outside_scene=tag)
    return draft


def paste(project, clipboard, at, magnetic=False):
    if not clipboard:
        raise ValueError('Copy clips on the timeline first.')
    source, anchor, media = clipboard
    a, b = bounds(source, range(len(source)))
    if at < 0 or at+b-a > LIMIT+EPS:
        raise ValueError('The pasted clips would exceed the 12-hour limit.')
    if magnetic and any(c['track'] == 'V1' for c in source):
        if any(c['track'] == 'V1' and c['start']+EPS < at < end(c)-EPS for c in project['clips']):
            raise ValueError('Paste at a cut or split the shot at the playhead first.')
        project = _insert(project, at, b-a)
    clips = project['clips'].copy()
    pos = len(clips)
    result = dict(project, clips=clips, media=list(dict.fromkeys(project.get('media', [])+media)))
    copies = deepcopy(source)
    _relink(copies)
    for c in copies:
        c['start'] = max(0., at+(c['start']-a))
    clips.extend(copies)
    selected = set(range(pos, len(clips)))
    return bind_outside(result, selected), pos+anchor, selected


def duplicate(project, selected, anchor, magnetic=False):
    clips = project['clips']
    a, b = bounds(clips, selected)
    if b + b - a > LIMIT + EPS:
        raise ValueError('There is no space for a duplicate before the 12-hour limit.')
    if magnetic and any(clips[i]['track'] == 'V1' for i in selected):
        project = _insert(project, b, b-a)
    copies = []
    order = sorted(selected)
    for i in order:
        c = deepcopy(clips[i])
        c['start'] += b-a
        if abs(end(clips[i])-b) < EPS:
            c.pop('transition', None)
        copies.append(c)
    _relink(copies)
    pos = max(selected)+1
    result = project['clips'].copy()
    result[pos:pos] = copies
    chosen = set(range(pos, pos+len(copies)))
    return bind_outside(dict(project, clips=result), chosen), pos+order.index(anchor), chosen


def split(project, selected, anchor, at):
    """Cut all intersecting members and partition links at the edit point."""
    clips = project['clips']
    result, right, focus = [], [], []
    primary = None
    cut = False
    for i, c in enumerate(clips):
        if i not in selected:
            result.append(c)
            continue
        if c['start']+.01 <= at <= end(c)-.01:
            cut = True
            length = max(c.get('phase_length', 0), c.get('phase', 0)+c['duration'])
            left = dict(c, duration=at-c['start'], phase_length=length)
            left.pop('transition', None)
            result.append(left)
            piece = dict(c, start=at, duration=end(c)-at, phase_length=length,
                         phase=c.get('phase', 0)+left['duration'],
                         offset=c.get('offset', 0)+left['duration']*c.get('speed', 1))
        elif c['start'] >= at-EPS:
            piece = c.copy()
        else:
            result.append(c)
            continue
        if i == anchor:
            primary = len(result)
        right.append(piece)
        focus.append(len(result))
        result.append(piece)
    if not cut:
        raise ValueError('Move the playhead inside a selected clip to split it.')
    _relink(right, splitting=True)
    return dict(project, clips=result), primary if primary is not None else focus[0], set(focus)


def _retime(project, clips, function):
    result = dict(project, clips=clips)
    result['markers'] = sorted({function(t) for t in project.get('markers', [])})
    wind = project.get('wind')
    if isinstance(wind, dict) and wind.get('keys'):
        from firelight import wind as settings
        keys = {round(function(t), 3): v for t, v in settings(project)['keys']}
        result['wind'] = dict(wind, keys=[[t, v] for t, v in sorted(keys.items())])
    return result


def _insert(project, cut, amount, fixed=()):
    """Open time at a cut. Content that spans the cut is left playing."""
    def shift(t):
        return t + amount if t >= cut-EPS else t
    clips = []
    for i, c in enumerate(project['clips']):
        if i not in fixed and c['start'] >= cut-EPS:
            c = dict(c, start=shift(c['start']))
            if end(c) > LIMIT+EPS:
                raise ValueError('That edit would extend the timeline past 12 hours.')
        clips.append(c)
    return _retime(project, clips, shift)


def _collapse(project, intervals, remove=(), fixed=()):
    """Remove the union of intervals once across tracks. Never silently cut
    an unselected clip or move a later clip into a continuous music bed.
    """
    starts, stops, totals = [], [], [0.]
    for a, b in sorted(intervals):
        if stops and a <= stops[-1]+EPS:
            stops[-1] = max(b, stops[-1])
            totals[-1] = totals[-2]+stops[-1]-starts[-1]
        else:
            starts.append(a)
            stops.append(b)
            totals.append(totals[-1]+b-a)

    def shift(t):
        i = bisect_right(stops, t+EPS)
        if i < len(starts):
            t = min(t, starts[i])
        return max(0., t-totals[i])

    result, occupied = project['clips'].copy(), {}
    for i, c in sorted(enumerate(project['clips']), key=lambda item: item[1]['start']):
        if i in remove or i in fixed:
            continue
        track = c['track']
        a, b = c['start'], end(c)
        first = bisect_right(stops, a+EPS)
        last = bisect_left(starts, b-EPS)-1
        new = shift(a)
        if new < a-EPS:
            if new < occupied.get(track, 0)-EPS:
                raise ValueError(f'This edit would overlap audio on {track}. Split the sound bed first.')
            result[i] = dict(c, start=new)
        if first <= last:
            # A continuous bed may cross any number of complete cuts. Its
            # trim, phase and recording remain untouched.
            if not track.startswith('A') or a > starts[first]+EPS or b < stops[last]-EPS:
                name = c.get('name') or track
                raise ValueError(f'“{name}” crosses this edit. Include it in the selection or split it first.')
            occupied[track] = max(occupied.get(track, 0), new+c['duration'])
    return _retime(project, [c for i, c in enumerate(result) if i not in remove], shift)


def delete(project, selected, ripple=False):
    clips = project['clips']
    if ripple:
        return _collapse(project, [(clips[i]['start'], end(clips[i])) for i in selected], selected)
    return dict(project, clips=[c for i, c in enumerate(clips) if i not in selected])


def trim(project, selected, anchor, edge, at, ripple=False):
    """Edit shared boundaries without resetting source, motion or fade clocks."""
    clips = project['clips'].copy()
    target = clips[anchor]
    left = edge == 'left'
    old = target['start'] if left else end(target)
    delta = at-old
    if abs(delta) < EPS:
        return project
    changes = set()
    for i in selected:
        c = clips[i]
        boundary = c['start'] if left else end(c)
        if abs(boundary-old) > EPS:
            # A late entrance stays anchored until the scene edge actually
            # reaches it. Once crossed, trim only the clipped part of the path.
            owned = (c.get('outside_scene') and c.get('outside_scene')==target.get('scene_id')
                     and target['track'].startswith('V'))
            if not owned or not min(old, at) <= boundary <= max(old, at):
                continue
            if left and delta < 0 or not left and delta > 0:
                continue
        change = at-boundary
        length = c['duration'] + (-change if left else change)
        if length < 1/project['fps']-EPS:
            raise ValueError('Leave at least one frame on each edited clip.')
        phase = c.get('phase', 0)
        part = clips[i] = dict(c, duration=length,
                               phase_length=max(c.get('phase_length', 0), phase+c['duration']))
        if left:
            part.update(start=old if ripple else at,
                        phase=max(0., phase+change),
                        offset=max(0., c.get('offset', 0)+change*c.get('speed', 1)))
        if end(part) > LIMIT+EPS:
            raise ValueError('That edit would extend the timeline past 12 hours.')
        changes.add(i)
    draft = dict(project, clips=clips)
    if not ripple:
        return draft
    amount = -delta if left else delta
    if amount > 0:
        return _insert(draft, old, amount, changes)
    return _collapse(draft, [(min(old, at), max(old, at))], fixed=changes)


def magnetic_move(project, selected, anchor, to):
    """Reorder a primary shot at the nearest cut, retaining time under it."""
    clips = project['clips']
    current = clips[anchor]
    start, stop = bounds(clips, selected)
    if current['track'] != 'V1':
        return None
    cursor = start
    for a, b in sorted((clips[i]['start'], end(clips[i])) for i in selected if clips[i]['track']=='V1'):
        if abs(a-cursor) > EPS:
            raise ValueError('Select consecutive V1 shots to move them together.')
        cursor = b
    if abs(cursor-stop) > EPS:
        raise ValueError('Select consecutive V1 shots to move them together.')
    cuts = [0.]
    for i, c in enumerate(clips):
        if i not in selected and c['track'] == 'V1':
            cuts.extend((c['start'], end(c)))
    destination = min(cuts+[start, stop], key=lambda t: abs(t-(to if to < start else to+stop-start)))
    if start-EPS <= destination <= stop+EPS:
        return project
    forward = destination > stop
    width = stop-start
    offset = destination - (stop if forward else start)
    a, b = (stop, destination) if forward else (destination, start)

    def shift(t):
        if start-EPS <= t < stop-EPS:
            return max(0., t+offset)
        if a-EPS <= t < b-EPS:
            return max(0., t+(-width if forward else width))
        return t

    result = clips.copy()
    for i, c in enumerate(clips):
        t, finish = c['start'], end(c)
        if i in selected:
            result[i] = dict(c, start=max(0., t+offset))
        elif finish > min(a, start)+EPS and t < max(b, stop)-EPS:
            if a-EPS <= t and finish <= b+EPS:
                result[i] = dict(c, start=shift(t))
            elif not (c['track'].startswith('A') and t <= min(a, start)+EPS and finish >= max(b, stop)-EPS):
                raise ValueError('Select the whole shot before moving it, or turn off Magnetic editing.')
    return _retime(project, result, shift)


def populate(timeline, menu, send=None):
    """Shared menu for the toolbar, track header and clip context menus."""
    send = send or timeline.command.emit
    bindings = getattr(timeline.window(), 'bindings', {})
    def action(title, command, enabled=True, checked=None):
        label, _, key = title.partition('\t')
        key = bindings.get('Ungroup clips' if label=='Ungroup' else label, key)
        item = menu.addAction(label+('\t'+key if key else ''), lambda _=False: send(command))
        item.setEnabled(enabled)
        if checked is not None:
            item.setCheckable(True)
            item.setChecked(checked)
        return item

    clips, selected = timeline.p['clips'], timeline.selection
    action('Linked scene selection', 'toggle_linked', checked=timeline.linked)
    action('Magnetic editing', 'toggle_magnetic', checked=timeline.magnetic)
    menu.addSeparator()
    action('Copy clips\tCtrl+C', 'copy_clips', bool(selected))
    action('Cut clips\tCtrl+X', 'cut_clips', bool(selected))
    action('Paste at playhead\tCtrl+V', 'paste_clips', bool(timeline.clipboard))
    menu.addSeparator()
    action('Select linked scene', 'select_scene', bool(selected))
    action('Select all clips\tCtrl+A', 'select_all', bool(clips))
    action('Group clips\tCtrl+Alt+G', 'group', len(selected) > 1)
    action('Ungroup\tCtrl+Alt+U', 'ungroup', any(clips[i].get('edit_group') for i in selected))
    menu.addSeparator()
    inside = bool(selected) and clips[timeline.sel]['start'] < timeline.t < end(clips[timeline.sel])
    action('Ripple trim start to playhead', 'ripple_start', inside)
    action('Ripple trim end to playhead', 'ripple_end', inside)
    action('Ripple delete\tShift+Delete', 'ripple_delete', bool(selected))
    menu.addSeparator()
    action('Subtitles && SRT…', 'subtitles')


def handle(studio, cmd):
    """Route only sequence edits. Existing single-clip commands stay intact."""
    if cmd == 'subtitles':
        from subtitles import edit
        edit(studio)
        return True
    if cmd not in ('select_all', 'select_scene', 'group', 'ungroup', 'toggle_linked',
                   'toggle_magnetic', 'ripple_start', 'ripple_end', 'ripple_delete',
                   'delete', 'copy', 'split', 'copy_clips', 'cut_clips', 'paste_clips'):
        return False
    w, p, anchor = studio.timeline, studio.p, studio.idx
    clips = p['clips']
    if cmd == 'toggle_magnetic':
        w.magnetic = not w.magnetic
        if not w.explicit_selection:
            w.select_clip(anchor)
        w.invalidate()
        studio.note('Magnetic editing on. Drag V1 shots to reorder. Trims and deletes ripple.'
                    if w.magnetic else 'Magnetic editing off.')
        return True
    if cmd == 'toggle_linked':
        w.linked = not w.linked
        w.select_clip(anchor)
        studio.note('Scene selection includes its layers and sound.' if w.linked else
                    'Linked scene selection off. Window objects still follow their shot.')
        return True
    if cmd == 'select_all':
        if clips:
            w.select_many(range(len(clips)), max(0, anchor))
        return True
    if cmd == 'paste_clips':
        try:
            new, anchor, selected = paste(p, w.clipboard, studio.t, w.magnetic)
        except ValueError as exc:
            studio.note(str(exc))
            return True
        studio.commit(new, anchor)
        if studio.p == new:
            w.select_many(selected, anchor, notify=False)
        return True
    if not 0 <= anchor < len(clips):
        return True
    selected = w.selection if w.sel == anchor and anchor in w.selection else related(clips, anchor, w.linked)
    if cmd in ('copy_clips', 'cut_clips'):
        clipboard = copy_clips(p, selected, anchor)
        if cmd == 'copy_clips':
            w.clipboard = clipboard
            studio.note('Copied 1 clip.' if len(selected)==1 else f'Copied {len(selected)} clips.')
            return True
    if cmd == 'select_scene':
        w.select_many(related(clips, anchor, True), anchor)
        if len(w.selection) == 1:
            studio.note('No linked layers or sound found for this clip.')
        return True
    if (len(selected) == 1 and cmd in ('delete', 'copy', 'split') and not w.magnetic
            and not (cmd == 'copy' and clips[anchor].get('outside'))):
        return False
    try:
        if cmd in ('group', 'ungroup'):
            new = group(p, selected, remove=cmd == 'ungroup')
            if cmd == 'ungroup':
                selected = related(new['clips'], anchor, w.linked)
        elif cmd == 'copy':
            new, anchor, selected = duplicate(p, selected, anchor, w.magnetic)
        elif cmd == 'split':
            new, anchor, selected = split(p, selected, anchor, studio.t)
        elif cmd in ('ripple_start', 'ripple_end'):
            if not clips[anchor]['start'] < studio.t < end(clips[anchor]):
                raise ValueError('Move the playhead inside the selected clip to ripple trim.')
            edge = 'left' if cmd == 'ripple_start' else 'right'
            new = trim(p, selected, anchor, edge, studio.t, ripple=True)
            if edge == 'left':
                studio.t = clips[anchor]['start']
        else:
            ripple = cmd == 'ripple_delete' or w.magnetic
            new = delete(p, selected, ripple)
            anchor = min(min(selected), len(new['clips'])-1)
            selected = set()
    except ValueError as exc:
        studio.note(str(exc))
        return True
    studio.commit(new, anchor)
    if cmd == 'cut_clips' and studio.p == new:
        w.clipboard = clipboard
    if selected and studio.p == new:
        w.select_many(selected, anchor, notify=False)
    return True
