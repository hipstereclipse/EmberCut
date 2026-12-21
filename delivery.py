"""Frame-aligned background exports and non-destructive loop auditions.

Only the picture is partitioned for reuse. The mix, including EQ, compressor
state, tempo changes and source resampling, runs continuously across boundaries.
"""
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import numpy as np

import engine
import transitions


RATE = engine.RATE
SECTION = 15
BUDGET = 4 * 1024**3


@dataclass(frozen=True)
class Profile:
    edge: int = 0
    crf: int = 17
    audio: int = 256
    target: int = 0
    gpu: bool = False

    def __post_init__(self):
        if (self.edge not in (0, 1280, 1920, 2560, 3840) or not 12 <= self.crf <= 30
                or not 96 <= self.audio <= 320 or self.target and not -30 <= self.target <= -9):
            raise ValueError('Invalid delivery profile.')


PRESETS = {
    'High quality': Profile(),
    'Review · 720p': Profile(1280, 24, 128),
    'Web · 1080p': Profile(1920, 19, 192, -14),
    'Cinema · 4K': Profile(3840, 15, 320),
    'Quiet ambience': Profile(0, 17, 256, -20),
}


@dataclass(frozen=True)
class Span:
    """An inclusive in point and exclusive out point on the project clock."""
    first: int
    stop: int
    fps: int
    blend: int

    @classmethod
    def make(cls, project, start=0., end=None, overlap=0.):
        fps = engine._fps(project)
        duration = engine.length(project)
        end = duration if end is None else end
        if not (0 <= start < end <= duration + .00051 and duration > 0):
            raise ValueError('Choose an in point before the out point, within the timeline.')
        first = round(start * fps)
        stop = min(engine._frames(duration, fps), engine._frames(end, fps))
        if stop <= first:
            raise ValueError('Include at least one frame in the export.')
        blend = max(1, round(overlap * fps)) if overlap else 0
        if overlap < 0 or blend * 2 >= stop - first:
            raise ValueError('Keep the overlap shorter than half of the selected range.')
        return cls(first, stop, fps, blend)

    @property
    def seconds(self):
        return (self.stop - self.first - self.blend) / self.fps

    @property
    def fade(self):
        return self.blend / self.fps


def _ffmpeg():
    return [engine._tool('ffmpeg'), '-nostdin', '-hide_banner', '-v', 'error']


def _part(progress, begin, end):
    return lambda n: progress(begin + (end - begin) * n)


def _even_size(p, edge):
    w, h = engine.dimensions(p, False)
    factor = min(1., edge / max(w, h)) if edge else 1.
    return tuple(max(2, 2 * round(d * factor / 2)) for d in (w, h))


def _acrossfade(samples):
    # A linear complementary envelope keeps correlated beds at unity gain.
    return f'acrossfade=ns={samples}:c1=tri:c2=tri'


def _xfade(seconds, at=0.):
    return f'xfade=transition=fade:duration={seconds:.9f}:offset={at:.9f}'


def _measure(path, index):
    rgb = subprocess.check_output([*_ffmpeg(), '-i', path, '-vf',
        f'select=eq(n\\,{index}),scale=64:36:flags=area', '-frames:v', '1',
        '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], timeout=25)
    pcm = subprocess.check_output([*_ffmpeg(), '-i', path, '-vn', '-ac', '2',
                                    '-ar', str(RATE), '-f', 'f32le', '-'], timeout=25)
    if len(rgb) != 64 * 36 * 3 or len(pcm) < 8:
        raise RuntimeError('The loop preview is missing picture or sound.')
    return np.frombuffer(rgb, np.uint8).astype(float), np.frombuffer(pcm, '<f4').reshape(-1, 2)


def audition(p, span, folder, progress=lambda x: None, cancelled=lambda: False):
    """Render only the edges, then audition a cut and a dissolve side by side."""
    fps = span.fps
    count = min(2 * fps + span.blend, (span.stop - span.first) // 2)
    if count <= span.blend or not span.blend:
        raise ValueError('Choose a shorter overlap or a longer loop.')
    seconds = count / fps
    folder = Path(folder).absolute()
    w, h = _even_size(p, 768)
    project = dict(p, width=w, height=h)
    edges = []
    for i, (name, frame) in enumerate((('tail', span.stop - count), ('head', span.first))):
        path = folder / (name + '.mov')
        work = folder / name
        args = engine.command(project, work, preview=True, start=frame / fps, duration=seconds,
                              cancelled=cancelled)
        _append_filter(args, work, 'a', f'apad=whole_len={round(seconds*RATE)}')
        args += ['-c:v', 'libx264', '-threads:v', '3', '-crf', '16', '-preset', 'veryfast',
                 '-pix_fmt', 'yuv420p', '-c:a', 'pcm_s24le', str(path)]
        engine._run(args, work, seconds, _part(progress, .35*i, .35*(i+1)), cancelled)
        edges.append(_measure(path, count-1 if i == 0 else 0))
    (last, tail), (first, head) = edges
    error = np.mean(np.abs(first - last)) * 100 / 255
    jump = float(np.max(np.abs(tail[-1] - head[0])))
    rms = lambda a: 20 * math.log10(max(1e-6, float(np.sqrt(np.mean(a*a)))))
    delta = abs(rms(tail[-4800:]) - rms(head[:4800]))
    for i, name in enumerate(('cut', 'blend')):
        if i:
            video = _xfade(span.fade, seconds - span.fade)
            audio = _acrossfade(round(span.fade * RATE))
        else:
            video, audio = 'concat=n=2:v=1:a=0', 'concat=n=2:v=0:a=1'
        filters = (f'[0:v][1:v]{video}[v];[0:a][1:a]{audio}[a]')
        args = [*_ffmpeg(), '-i', 'tail.mov', '-i', 'head.mov', '-filter_complex', filters,
                '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'veryfast',
                '-threads:v', '3', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
                '-r', str(fps), name + '.mp4']
        engine._run(args, folder, seconds*2 - i*span.fade,
                    _part(progress, .70 + .15*i, .85 + .15*i), cancelled)
    progress(1.)
    return dict(picture=float(error), step=jump, levels=delta, join=seconds)


def _append_filter(args, work, kind, filters):
    """Extend an engine graph at its mapped output, without re-parsing it."""
    i = args.index('-map') + (1 if kind == 'v' else 3)
    label = '[delivery_' + kind + ']'
    with (Path(work) / 'graph.txt').open('a', encoding='utf8') as out:
        out.write(';\n' + args[i] + filters + label)
    args[i] = label


class _Mix(engine._Graph):
    """Use the engine's original clip, transition and fire audio paths alone."""
    def add(self, expression):
        if not self.lines and expression.startswith('color='):
            return '[unused_video]'
        return super().add(expression)

    def clip(self, c, index, **kw):
        if kw.get('picture_only') or c.get('track') == 'T1':
            return
        if c.get('track', 'V1').startswith('V'):
            kw['sound_only'] = True
        super().clip(c, index, **kw)

    def transition(self, *args):
        pass

    def command(self, cancelled):
        # No picture chains were built. Drop the unused video map.
        args = self.build(self.project['clips'], cancelled)
        del args[-4:-2]
        return args


def _mix(p, span, folder, progress, cancelled):
    duration = (span.stop - span.first) / span.fps
    graph = _Mix(dict(p, color_grade=None, adjustments=[]), folder, span.first / span.fps,
                 duration, True, False, None)
    args = graph.command(cancelled)
    # Preserve at least 24 bits through the analysis and delivery passes.
    encode = ['-c:a', 'flac', '-sample_fmt', 's32', '-compression_level', '1']
    source = folder / 'mix.flac'
    engine._run([*args, *encode, source], folder, duration,
                _part(progress, 0, .7 if span.blend else 1.), cancelled)
    if not span.blend:
        return source
    n = round(span.fade * RATE)
    # Separate short head input avoids buffering hours behind acrossfade.
    blend = folder / 'joined.flac'
    filters = (f'[0:a]atrim=start_sample={n},asetpts=PTS-STARTPTS[body];'
               f'[1:a]atrim=end_sample={n}[head];[body][head]{_acrossfade(n)},'
               'asetnsamples=n=4096:p=0[a]')
    args = [*_ffmpeg(), '-i', source, '-t', engine._fmt(span.fade), '-i', source,
            '-filter_complex', filters, '-map', '[a]', *encode, blend]
    engine._run(args, folder, span.seconds, _part(progress, .7, 1), cancelled)
    return blend


def _loudness(path, target, progress, cancelled):
    prefix = f'loudnorm=I={target}:LRA=11:TP=-1.5'
    # Keep stdout for the engine's progress protocol. FFmpeg's measurement
    # filter emits its report at info level on stderr.
    args = [*_ffmpeg(), '-v', 'info', '-nostats', '-i', path, '-af',
            prefix + ':print_format=json', '-f', 'null', '-']
    with tempfile.TemporaryFile(dir=path.parent) as log:
        proc = subprocess.Popen(args, stderr=log, stdout=subprocess.DEVNULL)
        try:
            while proc.poll() is None:
                engine._check(cancelled)
                try:
                    proc.wait(.1)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        log.seek(max(0, log.tell() - 5000))
        text = log.read().decode(errors='replace')
    engine._check(cancelled)
    block = re.search(r'\{\s*"input_i".*?\}', text, re.S)
    if proc.returncode or not block:
        raise RuntimeError('Loudness measurement failed. ' + text[-400:])
    data = json.loads(block.group())
    values = [float(data[k]) for k in ('input_i','input_lra','input_tp','input_thresh','target_offset')]
    progress(1)
    level, spread, peak, threshold, offset = values
    if not all(map(math.isfinite, values)):
        return 'Below measurement threshold · gain unchanged', 'anull'
    filters = (f'{prefix}:measured_I={level}:measured_LRA={spread}:measured_TP={peak}:'
               f'measured_thresh={threshold}:offset={offset}:linear=true,aresample={RATE},'
               'asetnsamples=n=4096:p=0')
    return f'{level:.1f} LUFS   ·   {peak:.1f} dBTP   ·   {spread:.1f} LU range', filters


def analyze(p, span, progress=lambda x: None, cancelled=lambda: False):
    with tempfile.TemporaryDirectory(prefix='embercut-levels-') as d:
        path = _mix(p, span, Path(d), _part(progress, 0, .65), cancelled)
        return _loudness(path, -14, _part(progress, .65, 1.), cancelled)[0]


def _video(profile, kind, size, scale=False):
    w, h = size
    device, filters = [], ''
    if kind == 'NVENC':
        options = ['-c:v','h264_nvenc','-rc','vbr','-cq',str(profile.crf),'-b:v','0']
        filters = 'format=yuv420p,hwupload_cuda'
        if scale:
            filters += f',scale_cuda=w={w}:h={h}:passthrough=0'
    elif kind.startswith('VAAPI'):
        device = ['-vaapi_device', kind.split()[1]]
        options = ['-c:v', 'h264_vaapi', '-qp', str(profile.crf)]
        filters = 'format=nv12,hwupload'
        if scale:
            filters += f',scale_vaapi=w={w}:h={h}:format=nv12'
    else:
        options = ['-c:v','libx264','-crf',str(profile.crf),'-pix_fmt','yuv420p',
                   '-preset','veryfast' if profile.crf >= 22 else 'fast','-threads:v','5']
    return device, filters, [*options, '-bf', '0', '-video_track_timescale', str(RATE)]


def _accelerator(profile, scale, cancelled):
    if not profile.gpu:
        return 'CPU'
    variants = ['NVENC'] + ['VAAPI ' + str(d) for d in sorted(Path('/dev/dri').glob('renderD*'))]
    for kind in variants:
        engine._check(cancelled)
        device, vf, options = _video(profile, kind, (128, 96), scale)
        args = [*_ffmpeg(), *device, '-f', 'lavfi', '-i', 'color=s=256x192:d=0.12',
                '-vf', vf, '-frames:v', '1', *options, '-f', 'mp4', os.devnull, '-y']
        try:
            subprocess.run(args, check=True, stderr=subprocess.DEVNULL, timeout=8)
            return kind
        except (OSError, subprocess.SubprocessError):
            continue
    return 'CPU'


def _version(path):
    try:
        s = path.stat()
        return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns
    except OSError:
        return None


@lru_cache(maxsize=1)
def _renderer():
    root = Path(__file__).resolve().parent
    return [(x.name, _version(x)) for x in sorted(root.iterdir()) if
            x.suffix in ('.py', '.cpp', '.hpp') and not x.name.startswith('test_')] + [
                ('ffmpeg', _version(Path(engine._tool('ffmpeg'))))]


class _Keys:
    def __init__(self, p, profile, kind):
        self.p = p
        self.plan = transitions.Plan(p)
        self.fps = engine._fps(p)
        fields = {k:v for k,v in p.items() if k not in ('title','media','clips','markers','tags',
                                                        'prompt','description','mix','quality')}
        self.visuals = [(i, c) for i,c in enumerate(p['clips'])
                        if not c.get('hidden') and not c.get('track','V1').startswith('A')]
        self.base = [fields, profile.edge, profile.crf, kind, len(self.visuals) == 1, _renderer()]

    def key(self, first, stop):
        active = []
        for i, clip in self.visuals:
            head, tail = self.plan.picture.get(i, (0., 0.))
            start = clip.get('start', 0)
            if start - head < stop/self.fps and start + clip['duration'] + tail > first/self.fps:
                active.append((i, head, tail, clip))
        deps = engine.source_paths(dict(self.p, clips=[row[-1] for row in active], media=[]))
        versions = sorted((str(p), _version(Path(p).expanduser())) for p in deps)
        material = [self.base, first, stop, active, versions]
        return hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode()).hexdigest()


def cache_dir():
    return Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'Embercut'/'delivery'


def prune(cache=None, budget=BUDGET):
    root = cache or cache_dir()
    files = []
    for item in root.glob('*.mp4'):
        if not re.fullmatch('[0-9a-f]{64}\\.mp4', item.name) or item.is_symlink():
            continue
        try:
            s = item.stat()
            files.append((s.st_mtime_ns, s.st_size, item))
        except OSError:
            continue
    total = 0
    for _, size, item in sorted(files, reverse=True):
        if total + size > budget:
            try:
                item.unlink()
            except OSError:
                continue
        else:
            total += size
    return total


def _valid(path, seconds, size, audio=False):
    try:
        m = engine.probe(path)
        return (m['video'] and m['audio'] == audio and abs(m['duration'] - seconds) < .002
                and (m['width'], m['height']) == size)
    except (ValueError, RuntimeError, OSError):
        return False


def _publish(path, entry):
    """The cache is disposable. Read-only or full caches must not break delivery."""
    try:
        entry.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=entry.parent) as d:
            temp = Path(d)/'picture.mp4'
            try:
                os.link(path, temp)
            except OSError:
                shutil.copyfile(path, temp)
            os.replace(temp, entry)
    except OSError:
        pass


def _picture(p, span, folder, profile, kind, cache, progress, cancelled):
    size = _even_size(p, profile.edge)
    scale = size != engine.dimensions(p, False)
    project = p if kind != 'CPU' else dict(p, width=size[0], height=size[1])
    device, vf, encode = _video(profile, kind, size, scale)
    fps = span.fps
    first, stop = span.first + span.blend, span.stop - span.blend
    sections, hits = [], 0
    keys = _Keys(p, profile, kind)
    # Keep interior boundaries pinned to the timeline for overlapping ranges.
    step = SECTION * fps
    at = [first, *range((first//step+1)*step, stop, step), stop]
    if span.blend:
        at += [span.stop]
    pairs = list(zip(at, at[1:]))
    if span.blend:
        pairs.append((span.first, first))
    for i, (lo, hi) in enumerate(pairs):
        engine._check(cancelled)
        key = keys.key(lo, hi)
        entry = cache / (key + '.mp4') if cache else None
        part = folder / f'part{i}.mp4'
        seconds = (hi-lo)/fps
        found = False
        if entry and entry.is_file() and not entry.is_symlink() and _valid(entry, seconds, size):
            try:
                os.link(entry, part)
            except OSError:
                shutil.copyfile(entry, part)
            found = True
            hits += 1
            try:
                entry.touch(exist_ok=True)
            except OSError:
                pass
        if not found:
            with tempfile.TemporaryDirectory(dir=folder) as d:
                args = engine.command(project, d, start=lo/fps, duration=seconds, preview=False,
                                      audio=False, cancelled=cancelled)
                if vf:
                    j = args.index('-filter_complex_threads')
                    args[j:j] = device
                    _append_filter(args, d, 'v', vf)
                args += [*encode, part]
                engine._run(args, d, seconds, _part(progress,i/(len(pairs)+1),
                                                   (i+1)/(len(pairs)+1)), cancelled)
            if not _valid(part, seconds, size):
                raise RuntimeError(f'Picture duration check failed at {lo/fps:.3f}s.')
            if entry and key == keys.key(lo, hi):
                _publish(part, entry)
        sections.append(part)
        progress((i+1)/(len(pairs)+1))
    if span.blend:
        head, tail = sections.pop(), sections.pop()
        join = folder/'join.mp4'
        filters = f'[0:v][1:v]{_xfade(span.fade)}'
        if vf:
            filters += ',' + _video(profile, kind, size)[1]
        args = [*_ffmpeg(), *device, '-i', tail, '-i', head, '-filter_complex', filters+'[v]',
                '-map','[v]', *encode, '-frames:v', str(span.blend), join]
        engine._run(args, folder, span.fade, _part(progress,len(pairs)/(len(pairs)+1),1), cancelled)
        sections.append(join)
    (folder/'picture.txt').write_text(''.join(f'file {section.name}\n' for section in sections))
    progress(1.)
    return hits, len(pairs)


def _repeat(stage, audio, filters, seconds, target, bitrate, progress, cancelled):
    folder = stage.parent
    samples = round(seconds * RATE)
    copies, group = engine._audio_group(samples, round(target * RATE))
    mix = stage
    if copies > 1 and target > seconds:
        if filters != 'anull':
            prepared = folder / 'normalized.flac'
            args = [*_ffmpeg(), '-i', audio, '-af', filters, '-c:a', 'flac', '-sample_fmt', 's32', prepared]
            engine._run(args, folder, seconds, _part(progress, 0, .1), cancelled)
            audio = prepared
        mix = folder / 'group.m4a'
        args = [*_ffmpeg(), '-stream_loop', '-1', '-i', audio, '-af', f'atrim=end_sample={group}',
                '-c:a', 'aac', '-b:a', f'{bitrate}k', '-movie_timescale', str(RATE), mix]
        engine._run(args, folder, group/RATE, _part(progress, .1, .2), cancelled)
    final = folder / 'repeated.mp4'
    args = engine._repeat_command(stage, mix, samples, copies, target, final)
    engine._run(args, folder, target, _part(progress, .2, 1.), cancelled)
    return final


def render(p, span, output, profile=Profile(), progress=lambda x: None, cancelled=lambda: False,
           cache=True, repeat=0):
    if repeat and not 1/RATE <= repeat <= engine.MAX_REPEAT:
        raise ValueError('Choose a repeat duration up to 12 hours.')
    engine._check(cancelled)
    path = engine._destination(p, output, cancelled)
    if path.suffix.lower() != '.mp4' or engine._output_version(path) is not None:
        raise ValueError('Choose an unused MP4 filename. Existing files are kept intact.')
    root = cache_dir() if cache is True else (Path(cache) if cache else None)
    sources = {Path(i).expanduser() for i in engine.source_paths(p)}
    initial = {s: _version(s) for s in sources}
    size = _even_size(p, profile.edge)
    kind = _accelerator(profile, size != engine.dimensions(p, False), cancelled)
    progress(0.)
    report = _part(progress, 0., .75 if repeat else 1.)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix='.embercut-delivery-') as d:
        folder = Path(d)
        audio = _mix(p, span, folder, _part(report, 0, .06), cancelled)
        level, filters = '', 'anull'
        if profile.target:
            level, filters = _loudness(audio, profile.target,
                                        _part(report,.06,.12), cancelled)
        while True:
            try:
                with tempfile.TemporaryDirectory(dir=folder) as scratch:
                    work = Path(scratch)
                    hits, total = _picture(p, span, work, profile, kind, root,
                                           _part(report, .12, .91), cancelled)
                    stage = folder / 'delivery.mp4'
                    args = [*_ffmpeg(), '-f', 'concat', '-safe', '1', '-i', 'picture.txt',
                            '-i', audio, '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                            '-af', filters, '-c:a', 'aac', '-b:a', f'{profile.audio}k',
                            '-ac', '2', '-ar', str(RATE), '-metadata',
                            'title=' + str(p.get('title','Embercut')).replace('\0',''),
                            *engine._mp4_options(), '-y', stage]
                    engine._run(args, work, span.seconds, _part(report, .91, 1), cancelled)
                    if not _valid(stage, span.seconds, size, True):
                        raise RuntimeError('Final picture or sound failed validation.')
                break
            except engine.Cancelled:
                raise
            except RuntimeError:
                if kind == 'CPU':
                    raise
                kind = 'CPU'
            finally:
                if root:
                    prune(root)
        engine._check(cancelled)
        if repeat:
            stage = _repeat(stage, audio, filters, span.seconds, repeat, profile.audio,
                            _part(progress, .75, 1.), cancelled)
            if not _valid(stage, repeat, size, True):
                raise RuntimeError('Repeated output failed validation.')
        engine._check(cancelled)
        if any(_version(s) != v for s,v in initial.items()):
            raise RuntimeError('A source changed while rendering. Retry with the latest media.')
        # Publish atomically with no overwrite window, even for a racing writer.
        try:
            os.link(stage, path)
        except FileExistsError:
            raise RuntimeError('The destination changed during export and was left untouched.') from None
    progress(1.)
    backend = 'CPU fallback' if kind == 'CPU' and profile.gpu else kind.split()[0]
    return dict(path=str(path), backend=backend, hits=hits, sections=total, level=level)
