"""Map audible music in an Embercut edit to a public, plain-text track list."""
from pathlib import Path
import math
import re


def queue_timing(rows, fade):
    """Use the same circular overlap and handoff points as the FLAC renderer."""
    lengths = [r['duration'] for r in rows]
    fade = min(fade, min(lengths) * .4)
    total, starts = 0., []
    for seconds in lengths:
        starts.append(total)
        total += seconds - fade
    return fade, starts, total


def _parts(song):
    """Expand medleys only when their individual cues are known."""
    tracks = song.get('tracks')
    if not tracks or any('start' not in part for part in tracks):
        yield 0, song
        return
    for part in tracks:
        yield part['start'], {**song, **part, 'name': part['title'], 'set_name': song['name']}


def _cycle(clip, lookup):
    queue = clip.get('playlist')
    if queue:
        fade, starts, length = queue_timing(queue, clip.get('crossfade', 0))
        cuts = clip.get('cuts')
        if cuts and len(cuts) == len(queue)-1:
            starts = [0, *cuts]
    else:
        item = lookup(clip)
        if item.get('kind') not in ('Music', 'Audio', None):
            return [], 0
        length = item['duration']
        queue, starts, fade = [item], [0], 0
    cues = []
    for position, row in zip(starts, queue):
        song = lookup(row)
        silent = (row.get('volume', 1) <= 0 or row.get('level', 1) <= 0 or row.get('muted'))
        for offset, part in _parts(song):
            # The first fade seconds of the first song play at the end of a
            # circular mix. At every handoff, the next source is fade seconds in.
            when = position + max(0, offset - fade)
            cues.append((when, None if silent else part))
    return cues, length


def _audible_clips(project):
    """Rejoin contiguous fragments of a split so a cut adds no spurious credit."""
    last = {}
    clips = []
    for c in sorted(project.get('clips', []), key=lambda c: c.get('start', 0)):
        lane = c.get('track', '')
        mix = project.get('mix', {}).get(lane, {})
        if (not lane.startswith('A') or c.get('muted') or c.get('hidden') or mix.get('off')
                or mix.get('level', 1) <= 0 or c.get('volume', 1) <= 0 or c['duration'] <= 0):
            continue
        prev = last.get((lane, c.get('path')))
        speed = c.get('speed', 1)
        if (prev and speed == prev.get('speed', 1) and prev.get('playlist') == c.get('playlist')
                and abs(prev['start'] + prev['duration'] - c['start']) < .00001
                and abs(prev.get('offset', 0) + prev['duration'] * speed - c.get('offset', 0)) < .00001):
            prev['duration'] += c['duration']
        else:
            last[lane, c.get('path')] = fragment = dict(c)
            clips.append(fragment)
    return clips


def timeline(project, stock, repeats=False):
    """Return (seconds, song) pairs in play order. Keep deliberate duplicates."""
    paths = {str(r['path']): r for r in stock if r.get('path') and r.get('kind') != 'Audio'}
    files = {r['file']: r for r in stock if r.get('file')}
    # The installed editors share one library through a directory symlink.
    for path, row in list(paths.items()):
        paths[str(Path(path).resolve())] = row

    def lookup(row):
        path = str(row.get('path', ''))
        found = paths.get(path) or files.get(row.get('file'))
        if not found and path:
            found = paths.get(str(Path(path).resolve()))
        if found:
            return found
        return dict(row, name=row.get('name') or Path(path).stem or 'Imported audio')

    events = []
    for clip in _audible_clips(project):
        cues, cycle = _cycle(clip, lookup)
        if cycle <= 0 or not any(song for _, song in cues):
            continue
        speed = min(2., max(.5, clip.get('speed', 1)))
        offset = clip.get('offset', 0) % cycle
        span = clip['duration'] * speed
        # Each slot is visited at most once unless full repeats were requested.
        # Modulo alone would miss the song already playing at a trimmed start.
        for i, (start, song) in enumerate(cues):
            if not song:
                continue
            end = cues[i+1][0] if i+1 < len(cues) else cycle
            progress = offset - start if start <= offset < end else 0
            delta = 0 if progress else (start-offset) % cycle
            while delta < span - .000001:
                events.append((clip.get('start', 0) + delta / speed, song))
                if not repeats:
                    break
                if len(events) >= 10000:
                    raise ValueError('Too many repeats to list. Use the first pass for each clip.')
                delta += cycle - progress
                progress = 0
    return sorted(events, key=lambda cue: cue[0])


def _text(value):
    return ' '.join(str(value or '').replace('<', '(').replace('>', ')').split())


def _link(value):
    url = _text(value)
    if re.fullmatch(r'https?://[^/@\s]+/[^\s]*', url):
        return url
    return ''


def timestamp(seconds):
    hours, tail = divmod(math.floor(seconds + .000001), 3600)
    minutes, seconds = divmod(tail, 60)
    return (f'{hours}:' if hours else '') + f'{minutes:02d}:{seconds:02d}'


def format_credits(cues, links=True):
    """Keep timestamps together. Link each source and each license only once."""
    if not cues:
        return ''
    lines = ['Music & credits']
    sources, licenses = {}, {}
    for seconds, row in cues:
        title = _text(row.get('name')) or 'Imported audio'
        if title.startswith(('/', 'file:', '~/', '\\\\')) or re.match(r'^[A-Za-z]:[\\/]', title):
            title = Path(title.replace('\\', '/')).stem
        if row.get('set_name'):
            title = _text(row['set_name']) + ' / ' + title
        artist = _text(row.get('artist'))
        composer = _text(row.get('composer'))
        if composer:
            title = composer + ' · ' + title.split(' — ', 1)[-1]
        license_name = _text(row.get('license'))
        if license_name.startswith('CC0'):
            license_name = 'CC0 1.0'
        elif 'Public Domain Mark' in license_name:
            license_name = 'Public Domain Mark 1.0'
        credit = title + (' — ' + artist if artist else '')
        if license_name:
            credit += ' · ' + license_name
        if row.get('attribution'):
            credit += ' · ' + _text(row['attribution'])
        lines.append(f'{timestamp(seconds)}  {credit}')
        if links:
            if url := _link(row.get('source')):
                sources.setdefault(url, title)
            if url := _link(row.get('license_url')):
                licenses.setdefault(url, license_name)
    if sources:
        lines += ['', 'Song sources', *[f'{title} · {url}' for url, title in sources.items()]]
    if licenses:
        lines += ['', 'Licenses & public domain', *[f'{name} · {url}' for url, name in licenses.items()]]
    return '\n'.join(lines)
