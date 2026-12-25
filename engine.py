"""Synchronous, stateless FFmpeg renderer for Embercut.

Each invocation owns a working directory for captions, particle textures and
the filter graph. Public project and clip dictionaries are never mutated.
"""
from __future__ import annotations

import functools
from copy import copy
from fractions import Fraction
from itertools import count
import json
import math
import os
from pathlib import Path
import random
import re
from queue import SimpleQueue, Empty
from threading import Thread
import shutil
import stat
import struct
import subprocess
import tempfile
import zlib
if __package__:
    from . import fire_fit, motion as automation
else:
    import fire_fit
    import motion as automation
try:
    from . import media_runtime, rug, mantel, behavior, firelight, fire_audio, equalizer, scenery, scenery_native, flight, transitions, transition_fx, atelier, nature, nature_video, props
    from . import glimmer
except ImportError:
    import media_runtime, rug, mantel, behavior, firelight, fire_audio, equalizer, scenery, scenery_native, flight, transitions, transition_fx, atelier, nature, nature_video, props
    import glimmer

RATE = 48_000
STEM_FRAMES = RATE // 100  # One 10 ms stereo block per placement for live EQ.
MAX_REPEAT = 12 * 3600
# Overall progress boundaries for the three phases of a repeat export.
TIMELINE_DONE, MIX_DONE = .60, .70
TRACKS = ('V1', 'V2', 'A1', 'A2', 'A3', 'A4', 'A5', 'T1')


class Cancelled(RuntimeError):
    """The caller cancelled rendering. The destination remains untouched."""


def _number(v, default=0, lo=0, hi=math.inf):
    number = float(default if v is None else v)
    if not math.isfinite(number):
        raise ValueError("Time and effect values must be finite numbers.")
    return min(max(number, lo), hi)


def _fmt(value):
    return f"{value:.9f}".rstrip("0").rstrip(".") or "0"


def layer_skew(c):
    """Change in vertical scale at each side, shared with the Layers canvas."""
    if c.get('prop') in behavior.HEARTHS:
        return firelight.hearth_skew(c)
    return firelight.number(c.get('skew'), 0, -.12, .12) if c.get('layer') == 'image' else 0


def _perspective(c, w, h):
    """Project the full fireplace or decoration around its centre."""
    k = layer_skew(c)
    if not k or min(w, h) < 8:
        return [], w, h
    filters = []
    # Vertical scale at output coordinate u is 1 - k*(2*u-1).
    # A full image needs transparent room around its near edge.
    if c.get('prop') != 'inset':
        extra = abs(k) / (1 - abs(k))
        dx, dy = math.ceil(w * extra/2) + 2, math.ceil(h * extra/2) + 2
        filters.append(f"pad=iw+{2*dx}:ih+{2*dy}:{dx}:{dy}:color=black@0")
        k *= (w + 2*dx) / w
        w, h = w + 2*dx, h + 2*dy
    # Mapping all four corners with a common vanishing point keeps the
    # centre pinned to the layer's pivot. Interpolate premultiplied alpha.
    left, right = .5 / (1 - k), .5 / (1 + k)
    filters.append("perspective=sense=destination:"
                   f"x0={_fmt(.5-left)}*W:y0={_fmt(.5-left)}*H:"
                   f"x1={_fmt(.5+right)}*W:y1={_fmt(.5-right)}*H:"
                   f"x2={_fmt(.5-left)}*W:y2={_fmt(.5+left)}*H:"
                   f"x3={_fmt(.5+right)}*W:y3={_fmt(.5+right)}*H")
    return filters, w, h


_tool = media_runtime.tool


@functools.lru_cache(maxsize=256)
def _inspect(path, mtime, size, inode, ctime):
    # Built-in scenery and surrounds are static PNGs. Read their dimensions
    # from the header, keeping FFprobe for imported or animated media.
    src = Path(path)
    if src.suffix == '.png' and (
            src.parent == scenery.ART and src.stem in scenery.BY_KEY or
            src.stem in behavior.MANTELS and src == behavior.surround(src.stem)):
        from PySide6.QtGui import QImageReader
        reader = QImageReader(path, b'png')
        frame = reader.size()
        if not frame.isEmpty():
            return (dict(duration=0., video=True, audio=False, image=True,
                         width=frame.width(), height=frame.height()),
                    {'index': 0, 'codec_type': 'video', 'codec_name': 'png'}, {})
    try:
        result = subprocess.run(
            [_tool("ffprobe"), "-v", "error", "-protocol_whitelist", "file,pipe",
             "-show_format", "-show_streams", "-of", "json", path],
            capture_output=True, timeout=25, **media_runtime.CHILD)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Timed out reading {Path(path).name}.") from exc
    if result.returncode:
        reason = result.stderr.decode(errors='replace').strip().splitlines()
        raise ValueError(f"Cannot open {Path(path).name}. " +
                         (reason[-1] if reason else "Unsupported media."))
    data = json.loads(result.stdout)
    streams, fmt = data.get("streams", []), data.get("format", {})
    video = next((s for s in streams if s.get('codec_type') == 'video'
                  and not s.get('disposition', {}).get('attached_pic')), {})
    audio = next((s for s in streams if s.get('codec_type') == 'audio'), {})
    if not video and not audio:
        raise ValueError(f"No playable audio or video in {Path(path).name}.")

    def duration(stream):
        try:
            return _number(stream.get('duration'))
        except ValueError:
            return 0

    seconds = duration(fmt) or max(duration(video), duration(audio))
    container = fmt.get("format_name", "")
    frames = video.get("nb_frames")
    image = bool(video and not audio and (
        container.endswith("_pipe") or container in {"image2", "image2pipe"}
        or frames == "1" and Path(path).suffix.lower() in {".avif", ".heic", ".gif", ".webp", ".apng"}
        or not seconds and frames in (None, "1")))
    width, height = int(video.get('width', 0)), int(video.get('height', 0))
    rotation = next((side["rotation"] for side in video.get("side_data_list", [])
                     if "rotation" in side), 0)
    if abs(int(rotation)) % 180 == 90:
        width, height = height, width
    return {
        "duration": 0.0 if image else float(seconds),
        "video": bool(video), "audio": bool(audio), "width": width,
        "height": height, "image": image,
    }, video, audio


def _info(path):
    src = Path(path).expanduser().absolute()
    try:
        info = src.stat()
    except FileNotFoundError:
        raise FileNotFoundError(f"Missing media file: {src}") from None
    if not stat.S_ISREG(info.st_mode):
        raise FileNotFoundError(f"Missing media file: {src}")
    # A replacement can inherit the original file's length and timestamps.
    return _inspect(str(src), info.st_mtime_ns, info.st_size, info.st_ino, info.st_ctime_ns)


def probe(path: str) -> dict:
    """Return media properties, excluding embedded album covers."""
    return dict(_info(path)[0])


def length(project: dict) -> float:
    """Length of the entire timeline, including hidden or muted clips."""
    return max((_number(c.get("start")) + _number(c.get("duration"))
                for c in project.get("clips", ())), default=0.0)


def dimensions(project, preview=True):
    """Even output dimensions. Preserve aspect ratio in a 720p preview."""
    w = int(_number(project.get("width"), 1920, 2, 16384))
    h = int(_number(project.get("height"), 1080, 2, 16384))
    scale = min(1.0, 1280 / max(w, h), 720 / min(w, h)) if preview else 1
    return tuple(max(2, 2 * round(d * scale / 2)) for d in (w, h))


def _fps(project):
    return int(_number(project.get("fps"), 30, 1, 240))


def _frames(seconds, fps):
    return max(1, math.ceil(seconds * fps - 1e-7))


def _chunk(name, payload):
    return (struct.pack(">I", len(payload)) + name + payload
            + struct.pack(">I", zlib.crc32(name + payload)))


@functools.lru_cache(maxsize=18)
def _particles(kind, layer, portrait):
    """Generate deterministic transparent weather plates at three depths."""
    w, h = (720, 1280) if portrait else (1280, 720)
    rng = random.Random(f'Embercut/{kind}/{layer}')
    rain = kind == 'Rain'
    count, radius, color, opacity = {
        'Snow': ((570, 225, 61), (1.55, 2.55, 4.4), (241, 248, 255), (110, 185, 152)),
        'Rain': ((570, 240, 89), (1.0, 1.2, 1.5), (188, 213, 239), (98, 118, 128)),
        'Dust': ((118, 60, 19), (1.3, 2.4, 4.6), (255, 219, 147), (145, 185, 102)),
    }[kind]
    # Gray+alpha weather would lose the warm gold of dust. PNG scanlines
    # use a transparent solid color, with only individual opacities varying.
    row = b'\0' + bytes((*color, 0)) * w
    raw = bytearray(row * h)
    for _ in range(count[layer]):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        rx = radius[layer] * rng.uniform(.65, 1.38)
        ry = rx * (rng.uniform(7, 15) if rain else 1.16)
        strength = rng.uniform(.46, 1) * opacity[layer]
        for py in range(int(cy - ry), int(cy + ry) + 1):
            x = cx - .24 * (py - cy) if rain else cx
            v = ((py - cy) / ry) ** 2
            for px in range(int(x - rx), int(x + rx) + 1):
                r2 = v + ((px - x) / rx) ** 2
                if r2 < 1:
                    i = (py % h) * len(row) + (px % w) * 4 + 4
                    alpha = int(strength * (1 - r2) ** (1.65 if layer == 2 else .78))
                    raw[i] = max(raw[i], alpha)
    return (b"\x89PNG\r\n\x1a\n" +
            _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
            _chunk(b"IDAT", zlib.compress(raw, level=2)) + _chunk(b"IEND", b""))


class _Graph:
    def __init__(self, project, directory, start, duration, audio, preview, live, stems=None, playback=False):
        self.project, self.live = project, live
        self.plugin_paths = set()
        self.dir = Path(directory).absolute()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.w, self.h = dimensions(project, preview)
        self.fps = _fps(project)
        self.start, self.end = start, start + duration
        self.audio, self.preview = audio, preview
        self.playback = preview and playback
        self.stems = stems
        self.samples = max(1, round(duration * RATE))
        self.proxies = project.get('_prop_proxies', {}) if preview else {}
        self.size = f"{self.w}x{self.h}"
        self.scale = "bilinear" if preview else "lanczos"
        self.inputs, self.lines, self.mix = [], [], []
        self.fitted = set()
        self.inputs_counter = count()
        self.slot = 0
        # Branches on both sides of a transition share this counter.
        self.hearth_slots = count(3 * len(project['clips']))
        self.frames = _frames(duration, self.fps)
        self.canvas = self.add(f"color=c=black:s={self.size}:r={self.fps},trim=end_frame={self.frames}")
        self.video = self.canvas
        if audio and stems is None:
            self.mix.append(self.add(
                f"anullsrc=r={RATE}:cl=stereo,atrim=end_sample={self.samples}"))

    def add(self, expression):
        label = f'[layer{len(self.lines)}]'
        self.lines.append(expression + label)
        return label

    def source(self, path, options=()):
        number = next(self.inputs_counter)
        self.inputs.extend(['-threads', '2', '-protocol_whitelist', 'file,pipe',
                            *options, '-i', str(path)])
        return number

    def alpha_curve(self, points, origin):
        if not firelight._supported():
            return automation.alpha(points, origin)
        self.plugin_paths.add(firelight.module())
        slot = next(self.hearth_slots)
        keys = automation.native_keys(dict(keyframes=dict(opacity=points)))
        (self.dir/f'opacity-{slot}.scene').write_text(f'{origin} {len(points)}\n' + ''.join(keys))
        return ['format=rgba', f'frei0r=filter_name={firelight.MODULE}:filter_params=p{slot}']

    def caption(self, c, delay, skip, span, fade, duration):
        # A relative file and expansion=none keep literal punctuation, % and
        # Unicode out of FFmpeg's filter-expression parser.
        filename = f'caption{len(self.lines)}.txt'
        text = str(c.get("text", "")).replace("\x00", "")
        (self.dir / filename).write_text(text, encoding='utf-8')
        color = str(c.get("color", "#ffffff"))
        if not re.fullmatch(r"#[a-fA-F0-9]{6}", color):
            color = "#ffffff"
        size = max(1, round(self.h * _number(c.get("size"), 6, 2, 20) / 100))
        y = {"Top": "h*0.09", "Center": "(h-text_h)/2",
             "Bottom": "h*0.91-text_h"}.get(c.get("position"), "h*0.91-text_h")
        t = f"(t-{_fmt(delay)}+{_fmt(skip)})"
        alpha = f"clip(min({t},{_fmt(duration)}-{t})/{_fmt(fade)},0,1)" if fade else "1"
        keys = c.get('keyframes', {})
        x = "(w-text_w)/2"
        if keys.get('x'):
            x = f"w*({automation.expression(keys['x'], t)})-text_w/2"
        if keys.get('y'):
            y = f"h*({automation.expression(keys['y'], t)})-text_h/2"
        if keys.get('opacity'):
            alpha += f"*({automation.expression(keys['opacity'], t)})"
        font = 'Sans Bold'
        for candidate in ('/usr/share/fonts/noto/NotoSans-Bold.ttf',
                          '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'):
            if Path(candidate).is_file():
                font = candidate
                break
        face = f"fontfile={font}" if font.startswith('/') else f"font={font}"
        if media_runtime.WINDOWS:
            # A relative filename keeps drive letters out of the filter grammar.
            fonts = Path(os.environ['WINDIR']) / 'Fonts'
            for name in ('segoeuib.ttf', 'arialbd.ttf', 'arial.ttf'):
                if (fonts / name).is_file():
                    shutil.copyfile(fonts / name, self.dir / 'caption.ttf')
                    face = 'fontfile=caption.ttf'
                    break
            else:
                raise RuntimeError('Install Segoe UI or Arial to render captions.')
        self.video = self.add(
            f"{self.video}drawtext={face}:textfile={filename}:expansion=none"
            f":fontsize={size}:fontcolor=0x{color[1:]}:x='{x}':y='{y}'"
            f":borderw={max(1, round(size*.036))}:bordercolor=black@0.76"
            f":shadowx=1:shadowy={max(1, size//25)}:shadowcolor=black@0.55"
            f":line_spacing={size//5}:text_align=C:fix_bounds=1:alpha='{alpha}'"
            f":enable='gte(t,{_fmt(delay)})*lt(t,{_fmt(delay+span)})'")

    def overlay(self, c, delay, skip, span, fade, duration, cue, panel=None):
        """Composite a raster title, an image, or a looping transparent prop."""
        fps = self.fps
        first = math.ceil(delay * fps - 1e-7)
        end = _frames(delay + span, fps)
        opacity = _number(c.get("opacity"), 1, 0, 1)
        fraction = _number(c.get("w"), .25)
        if end <= first or not opacity or not fraction:
            return
        # The first frame may be slightly after the clip's start. Keep both
        # the prop's source phase and the fade envelope aligned when seeking.
        elapsed = max(0., skip + first / fps - delay)
        phase = elapsed + _number(c.get("phase"))
        keys = c.get('keyframes', {})
        key_clock = f"(t+{_fmt(phase-first/fps)})"
        filters, options = [], []
        pace = _number(c.get('speed'),1,.5,2)
        clock = _number(c.get('offset'))+elapsed*pace
        route=c.get('animal_path')
        drawn=None if route else c.get('motion_path')
        spatial_clock=key_clock
        rotation_clock=key_clock
        if drawn:
            import motion_path
            motion_path.validate(c)
            aspect=self.w/self.h
            keys={**keys,**motion_path.curves(c,aspect)}
            spatial_clock=motion_path.clock(drawn,key_clock)
            if drawn['facing']=='Follow the curve':
                rotation_clock=spatial_clock
        if route:
            import animal_routes
            animal_routes.validate(c)
            aspect=self.w/self.h
            keys={**keys,**animal_routes.curves(c,aspect)}
            spatial_clock=animal_routes.clock(route,key_clock)
            pace=animal_routes.speed(c,aspect)
            walk=max(0.,phase-route['start'])
            if route['finish'] in ('Hold','Fade away'):walk=min(walk,route['duration'])
            clock=walk*pace
        if cue.get('period'):
            phase_start=(clock+1e-6)%cue['period']
            phase_end=phase_start+(end-first-1)*pace/fps
            if not any(phase_start<b+off and phase_end>=a+off
                       for a,b in cue['ranges'] for off in (0,cue['period'])):return
        if cue.get('ramp'):
            rise,_,out,stop=cue['ramp']
            if clock+span*pace<=rise:return
            if stop is not None and clock>=stop:return
        # In a still or short preview most actions do not play. Avoid
        # probing every movie in a sequence before checking its cue.
        path = Path(self.proxies.get(c.get('path'),c.get('path')) or "")
        if 'nature_state' in cue:
            path = nature_video.source(self.dir, len(self.lines), c, cue['nature_state'], clock,
                                       fraction*self.w, end-first==1, self.preview,
                                       lambda: _check(self.cancelled))
        if not path.is_absolute():
            raise ValueError("Choose a local overlay file with an absolute path.")
        if panel is not None:
            # One pre-matted, uncompressed RGBA frame per selected room. FFmpeg
            # scales it only once, then loops it for the life of the layer.
            iw, ih = panel.width(), panel.height()
            path = self.dir/f'mantel-{len(self.lines)}.rgba'
            path.write_bytes(panel.constBits())
            options += ['-f', 'rawvideo', '-pixel_format', 'rgba', '-video_size', f'{iw}x{ih}']
            meta, stream = dict(image=True), dict(index=0)
        else:
            meta, stream, _ = _info(path)
            iw, ih = meta["width"], meta["height"]
        if not stream or min(iw, ih) < 1:
            raise ValueError(f"{path.name} has no picture for this overlay.")

        if cue.get('retime'):
            # Map each structural keyframe to an absolute time. A seek begins
            # with the preceding pose, without decoding hours of repeated video.
            a,b,d,e=cue['retime']
            count=int(stream.get('nb_frames') or 144)
            stride,remainder=divmod(count-1,143)
            if not stride or remainder:
                raise ValueError(f"Invalid burn sequence in {path.name}.")
            burn_keys=((0,0),(17*stride,a),(50*stride,b),(137*stride,d),(143*stride,e))
            index=0
            times='0'
            for (l,start),(r,finish) in zip(burn_keys,burn_keys[1:]):
                step=(finish-start)/(r-l)
                if clock>=start:index=r if not step else min(r,l+int((clock-start)/step+1e-7))
                times+=f'+clip(K-{l},0,{r-l})*{_fmt(step)}'
            target=times.replace('K',f'(N+{index})')
            if index:
                rate=float(Fraction(stream['avg_frame_rate']))
                options += ['-ss',_fmt((index-.25)/rate)]
            filters += ['tpad=stop_mode=clone:stop=1','settb=AVTB',
                f"setpts='if(eq(N,0),0,if(gte(N+{index},{count}),{_fmt(span+1)},({target}-{_fmt(clock)})/{_fmt(pace)}))/TB'"]
        elif not meta["image"]:
            # Animation masters use constant frame rates. Seek just inside
            # the preceding frame, then retain fractional source time across
            # the loop boundary, including Matroska's millisecond rounding.
            rate = 0.
            for field in ("avg_frame_rate", "r_frame_rate"):
                try:
                    rate = float(Fraction(stream.get(field, "0/1")))
                except (TypeError, ValueError, ZeroDivisionError):
                    continue
                if 0 < rate <= 1000:
                    break
            if not 0 < rate <= 1000 or not meta["duration"]:
                raise ValueError(f"Cannot determine the animation rate for {path.name}.")
            count = max(1, int(stream.get("nb_frames") or round(meta["duration"] * rate)))
            mult=1.07413 if cue.get('secondary') else 1.
            speed=pace*mult
            source = (clock*mult+(2.17 if cue.get('secondary') else 0)) * rate
            whole = math.floor(source + 1e-7)
            part = max(0., source - whole)
            index = whole % count
            # An input seek combined with -stream_loop can drop the opening
            # frames on the first wrap when seeking past a video keyframe.
            # Trim the initial partial cycle instead. A short playhead seek
            # inside one cycle can still go straight to the target frame.
            read_time = span * speed + 3 / rate
            if index + read_time * rate >= count:
                options += ["-stream_loop", "-1"]
                if index:
                    filters.append(f"trim=start_frame={index}")
                    read_time += index / rate
            elif index:
                options += ["-ss", _fmt((index - .25) / rate)]
            options += ["-t", _fmt(read_time)]
            # Each input frame begins on the first output frame at or after
            # its timestamp. The fps filter drops or duplicates accordingly.
            filters += [f"settb=1/{fps}",
                        f"setpts=ceil((N-{_fmt(part)})*{fps}/{_fmt(rate*speed)}-1e-7)",
                        f"fps={fps}:start_time=0"]

        # Width is relative to the visible canvas before rotation. Keep the
        # original aspect ratio and center, including partially offscreen art.
        angle = _number(c.get("rotation"), 0, -math.inf) % 360
        if keys.get('rotation'):
            angle = 0
        x = _number(c.get("x"), .5, 0, 1) * self.w
        y = _number(c.get("y"), .5, 0, 1) * self.h
        width = fraction * self.w
        if width > 32768:
            raise ValueError("Reduce the overlay width.")
        w = max(1, round(width))
        h = self.h if panel is not None else max(1, round(width * ih / iw))
        perspective, pw, ph = _perspective(c, w, h)
        ow, oh = pw, ph
        if keys.get('rotation'):
            ow = oh = math.ceil(math.hypot(pw, ph)) + 4
        elif angle in (90, 270):
            ow, oh = ph, pw
        elif angle not in (0, 180):
            rad = math.radians(angle)
            cos, sin = abs(math.cos(rad)), abs(math.sin(rad))
            ow = math.ceil(pw * cos + ph * sin) + 4
            oh = math.ceil(pw * sin + ph * cos) + 4
        largest = max([1.] + [key['value'] for key in keys.get('scale', ())])
        if max(ow, oh)*largest > 32768 or ow * oh * largest**2 > max(64 * 1024**2, self.w * self.h * 4):
            raise ValueError("Reduce the overlay width or use a less extreme aspect ratio.")

        # Interpolate premultiplied RGB to avoid colored fringes from hidden
        # pixels, then return to straight alpha for opacity and compositing.
        interpolate = (iw, ih) != (w, h) or angle % 90 != 0 or bool(perspective)
        if interpolate:
            filters += ["format=gbrap", "premultiply=inplace=1"]
        if (iw, ih) != (w, h):
            filters += [f"scale={w}:{h}:flags={self.scale}", "format=gbrap"]
        animated = atelier.enabled(c)
        # Flames and bulbs painted into a still prop or image flicker in place.
        lights = [] if animated or panel is not None or not meta["image"] else glimmer.filters(
            self.dir, c, next(self.hearth_slots), phase)
        if animated or lights:
            # Loop the scaled plate once. Render local effects in straight RGBA
            # before rotation. Stills and seeks use the first actual frame time.
            self.plugin_paths.add(glimmer.module() if lights else firelight.module())
            if interpolate:
                filters.append("unpremultiply=inplace=1")
            filters += ["format=rgba", "loop=loop=-1:size=1", f"trim=end_frame={end-first}",
                        f"settb=1/{fps}", "setpts=N",
                        *(lights or [atelier.configure(self.dir, c, len(self.lines), clock, pace)])]
            interpolate = bool(angle % 90)
            if interpolate:
                filters += ["format=gbrap", "premultiply=inplace=1"]
        if nature.placeable(c) and c.get('flip_subject'):
            filters.append('hflip')
        if perspective:
            if cue.get('secondary'):
                filters.append('hflip')
            filters.extend(perspective)
        if angle in (90, 270):
            filters.append("transpose=clock" if angle == 90 else "transpose=cclock")
        elif angle == 180:
            filters += ["hflip", "vflip"]
        elif angle:
            filters += ["pad=iw+4:ih+4:2:2:color=black@0",
                        f"rotate={_fmt(rad)}:ow={ow}:oh={oh}:c=black@0"]
        if interpolate:
            filters.append("unpremultiply=inplace=1")
        filters += ["format=rgba", "setsar=1"]
        if nature.placeable(c):
            red, green, blue = map(_fmt, nature.tint(c))
            if (red,green,blue) != ('1','1','1'):
                filters.append(f"colorchannelmixer=rr={red}:gg={green}:bb={blue}")
        elif props.gain(c) is not None:
            filters.append(props.curve(props.gain(c)))
        grade = automation.clip_grade(c)
        if grade:
            filters.extend([grade, 'format=rgba'])
        opacity *= cue.get('gain',1)
        if opacity < 1:
            filters.append(f"colorchannelmixer=aa={_fmt(opacity)}")
        if cue.get('retime'):
            # Transform each wood pose only once, then hold its pixels while
            # light and smoke keep moving independently at the output rate.
            filters.append(f'fps={fps}:start_time=0:round=up')
        elif meta["image"] and not (animated or lights):
            # Transform a still once and reuse it for the entire clip.
            filters.append("loop=loop=-1:size=1")
        filters.append(f"trim=end_frame={end-first}")
        if cue.get('ramp') or cue.get('dim'):
            filters += ['settb=AVTB', f"setpts=(N*{_fmt(pace)}/{fps}+{_fmt(clock)})/TB"]
            if cue.get('ramp'):
                a,b,d,e=cue['ramp']
                if b>a:filters.append(f"fade=in:st={_fmt(a)}:d={_fmt(b-a)}:alpha=1")
                if d is not None:filters.append(f"fade=out:st={_fmt(d)}:d={_fmt(e-d)}:alpha=1")
            if cue.get('dim'):
                a,b=cue['dim']
                # Retain faint charcoal detail under ambient light. Bound the
                # fade clock so later seeks hold that same final exposure.
                filters += [f"setpts='min(PTS,{_fmt(b)}/TB)'",
                            f"fade=out:st={_fmt(a)}:d={_fmt((b-a)/.86)}:color=0x080707"]
        if route:
            # Hold the last stride at arrival. A seek after the arrival samples
            # that same frame, even when the original clip has since been split.
            if route['finish'] in ('Hold','Fade away'):
                steps=max(1,math.floor((route['start']+route['duration']-phase)*fps+1e-6)+1)
                if steps<end-first:
                    filters += [f"trim=end_frame={steps}",f"tpad=stop_mode=clone:stop={end-first-steps}"]
        if fade:
            filters += ["settb=AVTB", f"setpts=(N/{fps}+{_fmt(phase)})/TB",
                        f"fade=t=in:d={_fmt(fade)}:alpha=1",
                        f"fade=t=out:st={_fmt(duration-fade)}:d={_fmt(fade)}:alpha=1"]
        filters += [f"settb=1/{fps}", f"setpts=N+{first}"]
        if route or drawn:
            turn=(animal_routes if route else motion_path).flip_filter(c,aspect,key_clock)
            if turn:filters.append(turn)
            ending=route or drawn
            if ending['finish']=='Fade away':
                seconds=min(.8,ending['duration']*.18)
                filters+=['settb=AVTB',f"setpts=(N/{fps}+{_fmt(phase)})/TB",
                          f"fade=t=out:st={_fmt(ending['start']+ending['duration']-seconds)}:d={_fmt(seconds)}:alpha=1",
                          f"settb=1/{fps}",f"setpts=N+{first}"]
        if keys.get('rotation'):
            angle_expr = automation.expression(keys['rotation'], rotation_clock)
            filters.extend(['format=gbrap', 'premultiply=inplace=1',
                            f"rotate='({angle_expr})*PI/180':ow={ow}:oh={oh}:c=black@0",
                            'unpremultiply=inplace=1', 'format=rgba'])
        if keys.get('opacity'):
            filters.extend(self.alpha_curve(keys['opacity'], phase-first/fps))
        if keys.get('scale'):
            zoom = automation.expression(keys['scale'], spatial_clock)
            # Downstream alpha and overlay filters cache their input geometry.
            # Keep a fixed transparent canvas even as the artwork changes size.
            ow, oh = math.ceil(ow*largest)+2, math.ceil(oh*largest)+2
            filters.extend(['format=gbrap', 'premultiply=inplace=1',
                            f"scale=w='max(1,round(iw*({zoom})))':h='max(1,round(ih*({zoom})))':eval=frame:flags={self.scale}",
                            f"pad={ow}:{oh}:(ow-iw)/2:(oh-ih)/2:color=black@0:eval=frame",
                            'unpremultiply=inplace=1', 'format=rgba', 'setsar=1'])
        if cue.get('secondary') and not perspective:filters.append('hflip')
        effect=cue['effect']
        strength=cue['strength']
        if effect=='pulse':
            filters.append(f"format=yuva444p,eq=brightness='-{_fmt(strength*.15)}*sin(PI*(t+{_fmt(clock/pace-first/fps)})*{_fmt(pace)}/6)^2':eval=frame,format=rgba")
        n = self.source(path, options)
        source = f"[{n}:{stream['index']}]"
        if c.get('prop') in behavior.MANTELS and path == behavior.surround(c['prop']):
            # These cutouts have no surrounding room. Soften their silhouette
            # twice for wall shadow and close contact with the floor. Composite
            # once before the still is transformed, faded and looped.
            art, wall, foot = (f'[mantel{n}{k}]' for k in range(3))
            self.lines.append(source + f'format=gbrap,split=3{art}{wall}{foot}')
            soft = self.add(wall + 'lutrgb=r=10:g=5:b=3:a=val*0.68,gblur=sigma=29:sigmaV=23:planes=8')
            edge = self.add(foot + 'lutrgb=r=6:g=3:b=2:a=val*0.88,gblur=sigma=7:sigmaV=6:planes=8')
            shadow = self.add(soft + edge + 'overlay=y=5:format=gbrp:alpha=straight')
            source = self.add(shadow + art + 'overlay=format=gbrp:alpha=straight')
        layer = self.add(source + ",".join(filters))
        local=f'({ _fmt(clock)}+(t-{_fmt(first/fps)})*{_fmt(pace)})'
        enable=f'gte(n,{first})*lt(n,{end})'
        if cue.get('period'):
            ph=f'mod({local}+0.000001,{cue["period"]})'
            enable+='*('+'+'.join(f'gte({ph},{a})*lt({ph},{b})' for a,b in cue['ranges'])+')'
        xexpr,yexpr=str(round(x-ow/2)),str(round(y-oh/2))
        if keys.get('x'):
            xexpr = f"({automation.expression(keys['x'], spatial_clock)})*{self.w}-{_fmt(ow/2)}"
        if keys.get('y'):
            yexpr = f"({automation.expression(keys['y'], spatial_clock)})*{self.h}-{_fmt(oh/2)}"
        if effect in ('sway','drift'):
            xexpr+=f'+{_fmt(strength*w*.08)}*sin(PI*{local}/3)'
        if effect in ('float','lift','drift'):
            yexpr+=f'-{_fmt(strength*h*(.26 if effect=="lift" else .07))}*sin(PI*{local}/6)^2'
        self.video = self.add(
            f"{self.video}{layer}overlay=x='{xexpr}':y='{yexpr}'"
            f":format=rgb:alpha=straight:eof_action=pass:repeatlast=0"
            f":enable='{enable}'")

    def weather(self, video, effect, skip, frames):
        speeds = {
            'Snow': [(-.012, .068), (.031, .124), (.052, .185)],
            'Rain': [(-.113, .83), (-.185, 1.37), (-.269, 2.00)],
            'Dust': [(.011, -.019), (-.023, -.034), (.021, -.047)],
        }
        for depth, (vx, vy) in enumerate(speeds[effect]):
            path = self.dir / f'{effect}{depth}.png'
            if not path.exists():
                path.write_bytes(_particles(effect, depth, self.h > self.w))
            n = self.source(path)
            # The scroll filter moves the sampling window opposite to the
            # apparent motion. Seek using the same phase as the full render.
            horizontal, vertical = -vx / self.fps, -vy / self.fps
            layer = self.add(
                f"[{n}:v]format=yuva444p,scale={self.w}:{self.h}:flags=bilinear,"
                f"loop=loop=-1:size=1,trim=end_frame={frames},settb=1/{self.fps},setpts=N,"
                f"scroll=h={horizontal:.10f}:v={vertical:.10f}"
                f":hpos={(vx * skip) % 1:.10f}:vpos={(vy * skip) % 1:.10f}")
            video = self.add(f"{video}{layer}overlay=shortest=1:format=auto,format=yuva420p")
        return video

    @staticmethod
    def save_matte(matte,path):
        from PySide6.QtGui import QImage
        # Luma is the coverage, even for translucent feather pixels.
        alpha=matte.convertToFormat(QImage.Format_Alpha8)
        alpha.reinterpretAsFormat(QImage.Format_Grayscale8)
        return alpha.save(str(path))

    def region_merge(self, base, overlay, region, width, height, frames, gate=''):
        """Use a still, antialiased coverage map on two synchronous video streams."""
        import occlusion
        path=self.dir / f'foreground-{len(self.lines)}.png'
        matte=occlusion.mask(region,width,height)
        if not self.save_matte(matte,path):
            raise OSError('Could not prepare a foreground mask.')
        src=self.source(path)
        mask=self.add(f'[{src}:v]format=gbrap,loop=loop=-1:size=1,trim=end_frame={frames},'
                      f'settb=1/{self.fps},setpts=N')
        # Merge the three color channels only, preserving the base plate's alpha.
        return self.add(f'{base}{overlay}{mask}maskedmerge=planes=7{gate}')

    def fire_split(self, video):
        # Keep a clean branch after the masonry and before any part of this
        # fire. The same cutoff then includes logs, smoke, sparks and spill.
        tag = len(self.lines)
        clean, fire = f'[unlit{tag}]', f'[lit{tag}]'
        self.lines.append(f'{video}format=rgba,split{clean}{fire}')
        return clean, fire

    def foreground(self, prior, current, region, c, start, frames):
        # Sample the unmodified picture at the SAME frame. Animated weather,
        # water and lights behind the silhouette remain in motion.
        gate=''
        if c.get('motion_path'):
            import motion_path
            local=start-c['start']+c.get('phase',0)
            expr=motion_path.gate(c,f"(t+{_fmt(local)})",local,local+frames/self.fps)
            if expr is not None:gate=f":enable='{expr}'"
        elif region.get('ground') is not None and c.get('animal_path'):
            import animal_routes
            route=c['animal_path']
            keys=[dict(time=t,value=y) for t,x,y,s in animal_routes.knots(route,self.w/self.h)[0]]
            clock=animal_routes.clock(route,f"(t+{_fmt(start-c['start']+c.get('phase',0))})")
            height=automation.expression(keys,clock)
            gate=f":enable='lt({height},{_fmt(region['ground'])})'"
        return self.region_merge(current,prior,region,self.w,self.h,frames,gate)

    def outdoor_plate(self, label, base, objects, width, height, start, frames):
        """Composite on the picture clock before zoom, camera moves, grading and cuts."""
        branch = copy(self)
        branch.start, branch.end = start, start+frames/self.fps
        branch.w, branch.h = width, height
        branch.video = label
        branch.outdoor = ()
        path = nature.glass(base)
        custom = base.get('window_panes')
        if custom:
            from PySide6.QtGui import QImage
            path = self.dir / f'panes-{len(self.lines)}.png'
            matte = nature.mask(base,width,height)
            if not self.save_matte(matte,path):
                raise OSError('Could not prepare the window mask.')
        if path:
            # Keep the room at its original exposure. Only the glazing sees the new layers.
            n = self.source(path)
            room, branch.video = f'[wall{n}]', f'[view{n}]'
            self.lines.append(f'{label}format=gbrap,split{room}{branch.video}')
        for i, obj in objects:
            # Each camera plate needs an independent clock for the same flight.
            branch.slot = next(self.hearth_slots) - i
            regions=base.get('foreground_masks',())
            if regions:
                import occlusion
                regions=[r for r in regions if occlusion.applies(r,obj)]
            if regions:
                tag=len(self.lines)
                repeats=[f'[prior{tag}_{j}]' for j in range(len(regions))]
                source=f'[outside{tag}]'
                self.lines.append(f"{branch.video}format=gbrap,split={len(regions)+1}{source}"+''.join(repeats))
                branch.video=source
            branch.clip(obj, i, picture_only=True)
            if regions:
                for region,prior in zip(regions,repeats):
                    branch.video=branch.foreground(prior,branch.video,region,obj,start,frames)
        if not path:
            return branch.video
        flip = 'hflip,' if base.get('mirror') and not custom else ''
        mask = self.add(f'[{n}:v]{flip}scale={width}:{height}:force_original_aspect_ratio=decrease,'
                        f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,format=gbrap,'
                        f'loop=loop=-1:size=1,trim=end_frame={frames},settb=1/{self.fps},setpts=N')
        return self.add(f'{room}{branch.video}{mask}maskedmerge=planes=7')

    def picture(self, label, c, image, delay, skip, span, speed, fade, duration, index):
        w, h, fps = self.w, self.h, self.fps
        first = math.ceil(delay * fps - 1e-7)
        frames = _frames(delay + span, fps) - first
        if frames < 1:
            return
        motion, effect = c.get('motion'), c.get('effect')
        keys = c.get('keyframes', {})
        camera = any(k in keys for k in ('zoom', 'focus_x', 'focus_y'))
        moving = camera or motion in ('Push in', 'Pull out', 'Drift')
        atmosphere = self.project.get('atmosphere')
        origin = self.start + first/fps
        light = automation.lighting(atmosphere, origin)
        key_origin = origin - _number(c.get('start')) + _number(c.get('phase'))
        if index in self.plan.picture:
            initial = self.originals[index]
            key_origin = origin - initial.get('start', 0) + _number(initial.get('phase'))
        zoom = _number(c.get('zoom'), 1, 1, 3)
        filters = []
        if not image:
            filters.extend([f"setpts=(PTS-STARTPTS)/{_fmt(speed)}",
                            f"fps={fps}:round=near:eof_action=pass"])
        # Keep transparent margins for compositing photos and PNG overlays.
        # With stills, scale a single frame before looping it in memory.
        mul = 2 if moving and max(w, h) <= 1920 and not self.preview else 1
        rw, rh = mul * w, mul * h
        fires = []
        fw, fh = rw, rh
        fitting = False
        if c.get('room_fires'):
            import room_fire
            fires = list(room_fire.layers(c))
            fitting = any(fire.get('fire_fit') for fire in fires)
            if fitting:
                # Match the scaled camera image, excluding any letterbox bars.
                source = probe(c['path'])
                # Like FFmpeg's force_divisible_by=2, round ties up.
                iw, ih = source['width'], source['height']
                fw = min(rw, max(2, 2 * ((rh * iw + ih) // (2 * ih))))
                fh = min(rh, max(2, 2 * ((rw * ih + iw) // (2 * iw))))
        timing = [f"trim=end_frame={frames}", f"settb=1/{fps}", "setpts=N"]
        if image:
            timing.insert(0, "loop=loop=-1:size=1")
        scene = scenery.spec_for(c) if image else None
        if scene:
            # The photographic plates are 16:9 to within one source pixel.
            # Fit that exact aspect so the masks follow the full image and
            # a wide export has no thin bars along the edges.
            sw = min(rw, max(2, 2 * round(rh * 8/9)))
            sh = min(rh, max(2, 2 * round(rw * 9/32)))
            filters.append(f"scale={sw}:{sh}:flags={self.scale}")
            # Keep camera and source clocks aligned on sub-frame edits.
            elapsed = max(0., self.start + first/fps - _number(c.get("start")))
            skip = elapsed + _number(c.get('phase'))
            settings = scenery.settings(c)
            weather_cue = automation.weather(settings, atmosphere, origin)
            if atmosphere:
                settings['seed'] = int(atmosphere['seed'])
            if (weather_cue or settings['strength'] or settings['atmosphere'] or scenery.weather_active(settings)
                    or (settings.get('aurora') and settings['aurora_strength'])
                    or settings.get('tub_finish') or settings.get('water_tint')
                    or settings.get('steam') or settings.get('reflection')
                    or settings.get('view', 'original') != 'original'):
                self.plugin_paths.add(scenery_native.module())
                # Source in already includes the time before a split.
                offset = _number(c.get("offset")) + elapsed * speed
                if not settings.get('steam_seconds'):
                    offset %= scenery.SECONDS
                filters.extend(["format=rgba", *timing, scenery_native.filter_expression(
                    scene.index, settings, offset, speed, self.dir, self.slot + index, sw, sh, weather_cue,
                    c.get('foreground_masks'), bool(scene.windows and c.get('mirror')))])
                timing = []
            if scene.windows and c.get('mirror'):
                filters.append('hflip')
        else:
            # Legacy window loops carry the room in each video frame.
            # Composite the transparent floor band once per input, below
            # every prop, before padding, camera motion and colour effects.
            if rug.available(c) and not image and 'rug' in c:
                meta, _, _ = _info(Path(c['path']))
                width,height = meta['width'],meta['height']
                frame = rug.classic_overlay(c,width,height)
                raw = self.dir/f'floor-{len(self.lines)}.rgba'
                raw.write_bytes(frame.constBits())
                src = self.source(raw,['-f','rawvideo','-pixel_format','rgba',
                                       '-video_size',f'{width}x{height}'])
                label = self.add(f'{label}[{src}:v]overlay=format=auto:repeatlast=1')
            if rug.available(c) and c.get('mirror'):
                filters.append('hflip')
            if fitting:
                filters.append(f"scale={fw}:{fh}:flags={self.scale},setsar=1")
            else:
                filters.append(f"scale={rw}:{rh}:flags={self.scale}:force_original_aspect_ratio=decrease:"
                               "force_divisible_by=2:reset_sar=1")
        if image:
            # Living lights: flames and bulbs painted into the still flicker on
            # the picture's own clock, before padding, camera moves and grading.
            flipped = bool(c.get('mirror')) and (scene.windows if scene else rug.available(c))
            shown = max(0., self.start + first/fps - _number(c.get("start"))) + _number(c.get('phase'))
            lights = glimmer.filters(self.dir, c, next(self.hearth_slots), shown, mirror=flipped)
            if lights:
                self.plugin_paths.add(glimmer.module())
                filters.extend(["format=rgba", *timing, *lights])
                timing = []
        if fires:
            # Work in the rendered camera frame before padding, zoom, grade,
            # transitions and overlays. A long burn never repeats with the plate.
            self.plugin_paths.add(firelight.module())
            shot = dict(clips=fires, wind=self.project.get('wind'))
            filters.extend(timing)
            timing = []
            for i, fire in enumerate(fires):
                region = None
                if fire.get('fire_fit'):
                    region = fire_fit.region(fire, fw/fh)
                    fires[i] = fire_fit.placed(fire, fw/fh)
                if region:
                    if filters:
                        label = self.add(label + ','.join(filters))
                        filters = []
                    clean, label = self.fire_split(label)
                filters.append(firelight.configure(self.dir, shot, i, origin, None,
                               slot=next(self.hearth_slots), width=fw, playback=self.playback))
                if region:
                    label = self.region_merge(clean, self.add(label + ','.join(filters)),
                                              region, fw, fh, frames)
                    filters = []
        filters.extend([
            "format=yuva444p" if moving else "format=yuva420p",
            f"pad={rw}:{rh}:(ow-iw)/2:(oh-ih)/2:color=black@0,setsar=1"])
        if self.outdoor:
            start = self.start + first/fps
            active = [(i, obj) for i, obj in self.outdoor if nature.belongs(obj,c) and obj['start'] < start+frames/fps
                      and obj['start']+obj['duration'] > start]
            if active:
                plate = self.add(label + ','.join([*filters, *timing, 'format=rgba']))
                label = self.outdoor_plate(plate, c, active, rw, rh, start, frames)
                filters = ['format=yuva444p' if moving else 'format=yuva420p']
                timing = []
        # A camera belongs to the assembled shot. Keep linked fire, props
        # and shelf décor registered as the camera moves around the room.
        if self.camera_members.get(index):
            branch = copy(self)
            branch.start, branch.end = origin, origin+frames/fps
            branch.w, branch.h = rw, rh
            branch.camera_children = set()
            branch.video = self.add(label + ','.join([*filters, *timing, 'format=rgba']))
            for child in self.camera_members[index]:
                branch.clip(self.project['clips'][child], child, picture_only=True)
            label = branch.video
            filters = ['format=yuva444p' if moving else 'format=yuva420p']
            timing = []
        if c.get('framing'):
            filters.append(automation.framing(c['framing'], rw, rh))
        if zoom > 1 and not moving:
            filters.extend([f"crop=w=iw/{_fmt(zoom)}:h=ih/{_fmt(zoom)}",
                            f"scale={w}:{h}:flags={self.scale},setsar=1"])
        # An unmoving photo can be graded once, before repeating its pixels.
        # Animated scenes already consumed their timing in the native filter.
        static = image and bool(timing) and not moving and not keys and not light
        if not static:
            filters.extend(timing)
        if moving:
            if index in self.plan.picture:
                # The camera belongs to the original clip. Extra source
                # frames at a join hold its first or last camera pose.
                origin = self.originals[index]
                phase = _number(origin.get('phase'))
                skip = self.start + first/fps - origin.get('start', 0) + phase
                duration = max(origin['duration'] + phase, _number(origin.get('phase_length')))
            p = f"clip((on/{fps}+{_fmt(skip)})/{_fmt(max(1/fps, duration-1/fps))},0,1)"
            x, y = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
            if camera:
                clock = f"(on/{fps}+{_fmt(key_origin)})"
                z = automation.expression(keys['zoom'], clock) if 'zoom' in keys else _fmt(zoom)
                if 'focus_x' in keys:
                    x = f"(iw-iw/zoom)*({automation.expression(keys['focus_x'], clock)})"
                if 'focus_y' in keys:
                    y = f"(ih-ih/zoom)*({automation.expression(keys['focus_y'], clock)})"
            elif motion == 'Drift':
                z, x = f"{_fmt(zoom)}*1.14", f"(iw-iw/zoom)*({p})"
            else:
                if motion == 'Pull out':
                    p = f"1-{p}"
                z = f"{_fmt(zoom)}*(1+.19*({p}))"
            filters.append(f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={self.size}:fps={fps}")
        b = _number(c.get('brightness'), 0, -1, 1)
        k = _number(c.get('contrast'), 1, 0, 2)
        sat = 0 if effect == 'Mono' else _number(c.get('saturation'), 1, 0, 2)
        if any(name in keys for name in ('brightness', 'contrast', 'saturation')):
            clock = f"(t+{_fmt(key_origin)})"
            values = [automation.expression(keys[name], clock) if name in keys else _fmt(value)
                      for name, value in zip(('brightness','contrast','saturation'), (b,k,sat))]
            filters.append(f"eq=brightness='{values[0]}':contrast='{values[1]}':saturation='{values[2]}':eval=frame")
        elif (b, k, sat) != (0, 1, 1):
            filters.append(f"eq=brightness={_fmt(b)}:contrast={_fmt(k)}:saturation={_fmt(sat)}")
        if light:
            filters.append(light)
        grade = automation.clip_grade(c)
        if grade:
            filters.append(grade)
        if static:
            if (self.video == self.canvas and first == 0 and frames == self.frames and frames > 1
                    and not fade and effect not in ('Snow', 'Rain', 'Dust', 'Grain', 'Vignette')):
                # The base is a blank canvas for the whole shot. Flatten alpha
                # and letterboxing just once. All later layers keep their clocks.
                plate = self.add(label + ",".join([*filters, "setpts=PTS-STARTPTS"]))
                # When this is the only visual, the entire grade is constant.
                # Apply it once after flattening alpha and before looping.
                if self.finish and self.one_visual:
                    timing.insert(0, self.finish)
                    self.finish = ''
                self.video = self.add(f"{self.video}{plate}overlay=shortest=1," + ",".join(timing))
                return
            filters.extend(timing)
        if effect == 'Grain':
            filters.append("noise=c0s=11:c0f=t+u")
        elif effect == 'Vignette':
            filters.append("vignette=PI/4.7")
        video = self.add(label + ",".join(filters))
        if effect in ('Snow', 'Rain', 'Dust'):
            video = self.weather(video, effect, skip, frames)
        filters = ["format=yuva420p"]
        if keys.get('opacity'):
            filters.extend(self.alpha_curve(keys['opacity'], key_origin))
        if fade:
            head, tail = self.plan.picture.get(index, (0., 0.))
            filters.append(f"setpts=PTS+{_fmt(skip)}/TB")
            if not head:
                filters.append(f"fade=t=in:d={_fmt(fade)}:alpha=1")
            if not tail:
                filters.append(f"fade=t=out:st={_fmt(duration-fade)}:d={_fmt(fade)}:alpha=1")
        filters += [f"setpts=PTS-STARTPTS+{first}"]
        video = self.add(video + ",".join(filters))
        self.video = self.add(
            f"{self.video}{video}overlay=eof_action=pass:repeatlast=0"
            f":enable='gte(t,{_fmt(delay)})*lt(t,{_fmt(delay+span)})'")

    def sound(self, label, volume, delay, skip, span, speed, fade, duration, fire=None, eq=None,
              cross=(0., 0.), phase=0., envelope=None, clip=None):
        filters = [f"aresample={RATE}", "aformat=sample_fmts=fltp:channel_layouts=stereo",
                   "asetpts=N/SR/TB"]
        if speed != 1:
            filters.append(f"atempo={_fmt(speed)}")
        samples = max(1, round(span * RATE))
        filters.append(f"atrim=end_sample={samples}")
        if fire:
            # Group the moving wood and the recording before the clip's
            # volume, fades and EQ. The mixer still sees one stereo stem.
            pace = _number(fire.get('speed'), 1, .5, 2)
            start = (self.start + delay - fire['start']) * pace + _number(fire.get('offset'))
            source = self.add(label + ','.join(filters))
            label = fire_audio.render(self, source, fire['burn'], start, pace, samples, RATE)
            filters = []
        filters.append(f"volume={_fmt(volume)}")
        if clip:
            filters.extend(automation.audio(clip, phase+skip, samples))
        if fade or any(cross):
            filters.append(f"asetpts=PTS+{_fmt(skip)}/TB")
            for side, ramp in zip(('in', 'out'), cross):
                length = ramp or fade
                if length:
                    begin = (duration if ramp else envelope) - length if side == 'out' else 0.
                    curve = ':curve=qsin' if ramp else ''
                    if not ramp and phase:
                        filters.append(f"asetpts=PTS+{_fmt(phase)}/TB")
                    filters.append(f"afade=t={side}:st={_fmt(begin)}:d={_fmt(length)}{curve}")
                    if not ramp and phase:
                        filters.append(f"asetpts=PTS-{_fmt(phase)}/TB")
            filters.append("asetpts=PTS-STARTPTS")
        # Keep the envelope and EQ in the same order in live playback and export.
        if self.stems is None:
            filters.extend(equalizer.filters(eq))
        if delay > 0:
            filters.append(f"adelay={round(delay*RATE)}S:all=1")
        self.mix.append(self.add(label + ",".join(filters)))

    def room_mantels(self, base, begin, end):
        """Resolve each fitted design against its own picture and time span."""
        if not base.get('scene_id'):
            return []
        walls = []
        for i, layer in enumerate(self.project['clips']):
            if (layer.get('track') != 'T1' or layer.get('hidden')
                    or layer.get('scene_id') != base['scene_id']):
                continue
            at = max(begin, layer['start'])
            stop = min(end, layer['start'] + layer['duration'])
            if at >= stop:
                continue
            view = mantel.view_for(layer, [base], at, self.w, self.h)
            if view:
                self.fitted.add(i)
                walls.append((layer, view, at, stop))
        return walls

    def timed_wall(self, layer, view, at, stop):
        # A cut or a fade can change the mantel partway through a picture.
        # Limit it to the intersection with the linked room, under all props.
        wall = dict(layer, layer='image', prop=None, x=.5, y=.5, w=1, skew=0, rotation=0)
        length = max(layer['duration'] + _number(layer.get('phase')), _number(layer.get('phase_length')))
        self.overlay(wall, at-self.start, at-layer['start'], stop-at,
                     _number(layer.get('fade'), 0, 0, length/2), length,
                     dict(effect='rest', strength=0), mantel.panel(view))

    def room_intervals(self, clip, index):
        """Cut only the 3D plate. Camera, hearth, fades and audio span the shot."""
        parts = clip['room_segments']
        source = clip.get('offset', 0.)
        pace = clip.get('speed', 1.)
        stop = source + clip['duration'] * pace
        phase = clip.get('phase', 0.)
        envelope = max(clip.get('phase_length', 0.), phase+clip['duration'])
        base = dict(clip)
        base.pop('room_segments')
        for i, part in enumerate(parts):
            a = max(source, part['start'])
            b = min(stop, parts[i+1]['start']) if i+1 < len(parts) else stop
            if b <= a:
                continue
            delta = (a-source)/pace
            section = dict(base, path=part['path'], start=clip['start']+delta, offset=a,
                           duration=(b-a)/pace, phase=phase+delta, phase_length=envelope)
            self.clip(section, index, picture_only=True)

    def clip(self, c, index, *, picture_only=False, sound_only=False, cross=(0., 0.), linked=None):
        begin, duration = _number(c.get("start")), _number(c.get("duration"))
        skip = max(0., self.start - begin)
        delay = max(0., begin - self.start)
        span = min(begin + duration, self.end) - max(begin, self.start)
        if span < 1e-7 or c.get('hidden'):
            return
        # A cut keeps the original camera and envelope phase on both sides.
        phase = _number(c.get('phase'))
        envelope = max(duration + phase, _number(c.get('phase_length')))
        fade = _number(c.get("fade"), 0, 0, envelope / 2)
        track = c.get("track", "V1")
        if track == "T1":
            if index in self.camera_children:
                return
            if self.outdoor and nature.outside(c):
                return
            if flight.enabled(c):
                self.plugin_paths.add(firelight.module())
                self.video = self.add(self.video + flight.configure(self.dir, c, self.slot + index, self.start, self.end))
                return
            if c.get('layer') in ('text', 'image', 'prop'):
                project = self.project
                region = None
                fit = c.get('fire_fit') and c.get('prop') in behavior.HEARTHS
                if fit:
                    region = fire_fit.region(c, self.w/self.h)
                    if index not in self.fitted and c['prop'] != 'inset':
                        # A free-standing surround stays on its original pose,
                        # even across fuel cues and a scheduled burn.
                        empty = dict(c, wood='empty', smoke='none', burn=None,
                                     program=[dict(row, state='empty') for row in behavior.program(c)])
                        for part, cue in behavior.instances(empty):
                            self.overlay(part, delay, skip, span, fade, envelope, cue)
                    if region:
                        clean, self.video = self.fire_split(self.video)
                if index in self.fitted or fit:
                    c = mantel.insert(c)
                    if fit:
                        c = fire_fit.placed(c, self.w/self.h)
                    clips = list(project['clips'])
                    clips[index] = c
                    project = dict(project, clips=clips)
                lit = firelight.enabled(c) or firelight.native_hearth(c)
                parts = firelight.instances(c, self.dir) if lit else behavior.instances(c)
                for part,cue in parts:
                    self.overlay(part,delay,skip,span,fade,envelope,cue)
                if lit:
                    # Light reaches the room and the layers below the source.
                    # Later overlays, including titles, stay in the foreground.
                    self.plugin_paths.add(firelight.module())
                    effect = firelight.configure(self.dir, project, index, self.start, self.live,
                                                 slot=self.slot + index, width=self.w, playback=self.playback)
                    self.video = self.add(self.video + effect)
                if region:
                    self.video = self.region_merge(clean, self.video, region, self.w, self.h,
                                                   _frames(self.end-self.start, self.fps))
            else:
                self.caption(c, delay, skip+phase, span, fade, envelope)
            return
        if track not in TRACKS:
            raise ValueError(f"Unknown track {track}.")
        volume = _number(c.get("volume"), 1, 0, 2)
        video = track.startswith('V') and not sound_only
        audio = self.audio and not picture_only and not c.get("muted") and volume > 0
        if audio and c.get('room_fires'):
            # The room's one stereo stem follows the shot through splits,
            # volume, EQ, crossfades and source trims, even on a still plate.
            import room_fire
            pair = room_fire.sound(c)
            if pair:
                bed, fire = pair
                bed.update(volume=volume, eq=c.get('eq'), fade=fade or min(.04, duration/2),
                           phase=phase, phase_length=envelope, keyframes=c.get('keyframes', {}),
                           spatial=c.get('spatial', {}))
                self.clip(bed, index, sound_only=True, cross=cross, linked=fire)
            audio = False
        if video and c.get('room_segments'):
            self.room_intervals(c, index)
            return
        if not video and not audio:
            return
        path = Path(c.get("path", "")).expanduser().absolute()
        meta, v, a = _info(path)
        if sound_only and not a:
            return
        if (video and not v) or (not video and not a):
            raise ValueError(f"{path.name} has no {'video' if video else 'audio'} stream for {track}.")
        speed = _number(c.get("speed"), 1, .5, 2)
        image = meta["image"]
        options = []
        trim = 0
        if not image:
            offset = _number(c.get("offset")) + skip * speed
            if meta["duration"]:
                offset %= meta["duration"]
            options += ["-stream_loop", "-1"]
            # A demuxer seek inside the last GOP of a looping short movie
            # can discard frames on its first wrap. Decode the initial tail
            # using the filter clock in that case, including linked audio.
            if (video or sound_only) and 0 < offset < 90 and offset + span * speed + .25 >= meta['duration']:
                trim = offset
            elif offset > 0:
                options += ["-ss", _fmt(offset)]
            options += ["-t", _fmt(trim + span * speed + .25)]
        start, stop = max(begin, self.start), min(begin+duration, self.end)
        walls = self.room_mantels(c, start, stop) if video and image else []
        frame = None
        if len(walls) == 1:
            layer, view, at, until = walls[0]
            if at == start and until == stop and not layer.get('fade'):
                # Composite the still only once, before animation, exposure,
                # weather, cuts and dissolves. A cached dialog plate has
                # already been mirrored, whereas a native room has not.
                if scenery.spec_for(c):
                    view = (*view[:2], False)
                frame = mantel.room_frame(path, view, _number(layer.get('opacity'), 1, 0, 1), c)
                walls = []
        if (frame is None and video and image and rug.available(c)
                and ('rug' in c or scenery.spec_for(c)) and rug.sources(c)):
            frame = mantel.room_frame(path, None, 1, c)
        if frame is not None:
            path = self.dir/f'room-{len(self.lines)}.rgba'
            path.write_bytes(frame.constBits())
            options += ['-f', 'rawvideo', '-pixel_format', 'rgba', '-video_size',
                        f'{frame.width()}x{frame.height()}']
        n = self.source(path, options)
        if video:
            label = f"[{n}:{v['index']}]"
            if trim:
                label = self.add(f"{label}trim=start={_fmt(trim)}")
            self.picture(label, c, image, delay, skip+phase, span, speed, fade, envelope, index)
            for wall in walls:
                self.timed_wall(*wall)
        if audio and a:
            if (linked is None and c.get('bed') and not self.originals[index].get('room_fires')
                    and path.parent.resolve()==(behavior.LIB/'recordings').resolve()):
                origin = self.originals[index].get('start', 0)
                linked=next((f for f in self.fires if abs(f['start']-origin)<.04
                             and f.get('fire_id')==c.get('fire_id')),None)
            label = f"[{n}:{a['index']}]"
            if trim:
                label = self.add(f"{label}atrim=start={_fmt(trim)}")
            self.sound(label, volume, delay, skip, span, speed, fade, duration, linked,
                       c.get('eq'), cross, phase, envelope, c)
            if self.stems is not None:
                self.stems.append(index)

    def stem_audio(self):
        """Interleave equal-length dry stereo blocks in clip order for the player."""
        if not self.mix:
            self.mix.append(self.add(f"anullsrc=r={RATE}:cl=stereo"))
        blocks = []
        for ordinal, label in enumerate(self.mix):
            # Keep silent gaps in every stream. A microsecond offset breaks ties
            # between blocks at the same timeline position without moving samples.
            blocks.append(self.add(
                f"{label}apad=whole_len={self.samples},atrim=end_sample={self.samples},"
                f"asetnsamples=n={STEM_FRAMES}:p=1,asettb=AVTB,asetpts=N/SR/TB+{ordinal}"))
        if len(blocks) == 1:
            return blocks[0]
        # Each group represents just 10 ms on the video clock.
        return self.add("".join(blocks) + f"ainterleave=n={len(blocks)},"
                        f"asettb=1/{RATE},asetpts=N/{len(blocks)}")

    def transition_plate(self, clips, plan, index, start, frames, incoming):
        """Render just the visible handle, even when seeking hours into a shot.

        Share the filter list and input numbering with the parent graph, but
        keep the two picture clocks and native configuration files separate.
        """
        fps = self.fps
        c = clips[index]
        layers = plan.layers[index]
        period = probe(c['path'])['duration']
        before, after = plan.handles(c, plan.picture[index], period)
        before, after = (before, 0.) if incoming else (0., after)
        if (layers or c.get('room_fires') or c.get('room_span')
                or scenery.spec_for(c) and scenery.settings(c).get('steam_seconds')):
            # Scheduled props start on a specific frame. Don't play the end
            # of a burn or a one-shot visit under the incoming first frame.
            before = 0.
        begin = c.get('start', 0) - before
        end = c.get('start', 0) + c['duration'] + after
        # Clamp missing handles to the first or last real frame of the shot.
        # Match the grid of the full render when a still is requested mid-cut.
        low = math.ceil((begin - start)*fps - 1e-7)
        high = math.ceil((end - start)*fps - 1e-7) - 1
        first = min(high, max(low, 0))
        last = min(high, max(low, frames - 1))
        count_frames = last - first + 1
        branch = copy(self)
        branch.fitted = set()
        branch.start = start + first/fps
        branch.end = branch.start + count_frames/fps
        branch.slot = len(clips)*(1 if incoming else 2)
        branch.video = branch.add(f"color=c=black@0:s={self.size}:r={fps},"
                                  f"format=yuva420p,trim=end_frame={count_frames}")
        sources = list(clips)
        for i in (index, *layers):
            original = clips[i]
            source_in = original.get('offset', 0) - before*original.get('speed', 1)
            if source_in < 0:
                source_in %= period or scenery.SECONDS
            sources[i] = dict(original, start=begin, duration=end-begin,
                              offset=source_in, fade=0.)
        branch.project = dict(self.project, clips=sources)
        for i in (index, *layers):
            branch.clip(sources[i], i, picture_only=True)
        prefix = min(frames-1, max(0, first))
        return self.add(f"{branch.video}format=rgba,tpad=start_mode=clone:start={prefix}:"
                        f"stop_mode=clone:stop={frames-count_frames-prefix},"
                        f"settb=1/{fps},setpts=N")

    def transition(self, clips, plan, edit):
        start, stop = edit.cut - edit.half, edit.cut + edit.half
        first = max(0, math.ceil((start - self.start)*self.fps - 1e-7))
        end = math.ceil((min(stop, self.end) - self.start)*self.fps - 1e-7)
        if end <= first:
            return
        at = self.start + first/self.fps
        a = self.transition_plate(clips, plan, edit.left, at, end-first, False)
        b = self.transition_plate(clips, plan, edit.right, at, end-first, True)
        self.plugin_paths.add(transition_fx.module())
        data = edit.settings
        effect = transition_fx.filter_expression(data['kind'], data['curve'], data['direction'],
                                                 at - start, data['duration'])
        layer = self.add(f"{a}{b}vstack=inputs=2:shortest=1,{effect},"
                         f"settb=1/{self.fps},setpts=N+{first}")
        self.video = self.add(f"{self.video}{layer}overlay=eof_action=pass:repeatlast=0:"
                              f"enable='gte(n,{first})*lt(n,{end})'")

    def build(self, clips, cancelled):
        self.cancelled = cancelled
        automation.validate(self.project)
        self.outdoor = [(i, c) for i,c in enumerate(clips) if nature.outside(c) and not c.get('hidden')]
        if self.outdoor and not any(c.get('track') in ('V1','V2') or c.get('outside_scene') for c in clips):
            self.outdoor = []
        self.originals = clips
        self.camera_members = automation.camera_members(clips)
        self.camera_children = {i for members in self.camera_members.values() for i in members}
        self.finish = ''
        if self.project.get('color_grade'):
            if __package__:
                from . import color_grade
            else:
                import color_grade
            self.finish = color_grade.filters(self.project['color_grade'])
            self.one_visual = not self.project.get('adjustments') and sum(not c.get('hidden') and c.get('track','V1') in ('V1','V2','T1')
                                  for c in clips) == 1
        self.fires=[c for c in clips if c.get('burn') and not c.get('hidden') and c['burn'].get('sound',True)]
        self.plan = plan = transitions.Plan(self.project)
        if plan.edits:
            body = [plan.body(c, i) if i in plan.picture else c for i, c in enumerate(clips)]
            self.project = dict(self.project, clips=body)
        # Stable ordering keeps later clips on top within a track.
        order = {'V1': 0, 'V2': 1, 'T1': 3}
        def stacking(item):
            clip = item[1]
            if clip.get('subtitle'):
                return 4
            return 2 if nature.outside(clip) else order.get(clip.get('track','V1'), 2)
        for index, c in sorted(enumerate(clips), key=stacking):
            _check(cancelled)
            if index in plan.picture:
                self.clip(body[index], index, picture_only=True)
                if index in plan.edits:
                    self.transition(clips, plan, plan.edits[index])
            elif index not in plan.audio:
                self.clip(c, index)
                continue
            # Audio has a separate overlap, but retains the original stem
            # index for live EQ, mute and solo during playback.
            if self.audio and c.get('track') != 'T1' and not c.get('muted'):
                head, tail = plan.audio.get(index, (0., 0.))
                begin = c.get('start', 0)
                if begin - head < self.end and begin + c['duration'] + tail > self.start:
                    sound, cross = plan.sound(c, index, probe(c['path'])['duration'])
                    self.clip(sound, index, sound_only=True, cross=cross)
        for layer in automation.adjustments(self.project, self.start, self.end):
            self.video = self.add(self.video + layer)
        if self.finish:
            self.video = self.add(self.video + self.finish)
        maps = ["-map", self.video]
        if self.audio:
            if self.stems is not None:
                mixed = self.stem_audio()
            else:
                mixed = self.add("".join(self.mix) + f"amix=inputs={len(self.mix)}:duration=first:"
                                 "normalize=0,alimiter=limit=0.96:level=0:latency=1")
            maps.extend(['-map', mixed])
        (self.dir / "graph.txt").write_text(";\n".join(self.lines), encoding='utf-8')
        # Linux plugins are built in separate source-specific directories.
        paths = os.pathsep.join(map(str, sorted(self.plugin_paths)))
        prefix = [_tool("env"), f"FREI0R_PATH={paths}"] if paths and not media_runtime.WINDOWS else []
        return [*prefix, _tool("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-nostats",
                "-filter_complex_threads", "3", *self.inputs,
                "-/filter_complex", "graph.txt", *maps]


def command(project, tempdir, *, start=0, preview=True, audio=True, duration=None, live=None, stems=None,
            playback=False, cancelled=lambda: False):
    """Build a mapped FFmpeg command. Append output flags and run in tempdir.

    Each concurrent call needs its own directory for auxiliary files. A start
    time seeks the active sources before decoding, including repeated media.
    Pass an empty list as stems to collect clip indices and receive dry stereo
    blocks for live EQ. An empty result still maps one stream of silence.
    """
    start = _number(start)
    room = max(0, length(project) - start)
    span = room if duration is None else min(room, _number(duration))
    span = max(span, 1 / _fps(project) if span <= 0 else 1 / RATE)
    graph = _Graph(project, tempdir, start, span, audio, preview, live, stems, playback)
    return graph.build(project.get("clips", ()), cancelled)



def _check(cancelled):
    if cancelled():
        raise Cancelled("Export cancelled.")


def _run(args, directory, seconds, progress, cancelled, *, still_frame=False):
    """Drain progress without blocking cancellation or buffering stderr in RAM."""
    _check(cancelled)
    first = 3 if len(args)>2 and args[1].startswith('FREI0R_PATH=') else 1
    args = [*args[:first], "-progress", "pipe:1", "-stats_period", "0.20", *args[first:]]
    with tempfile.TemporaryFile(dir=directory) as errors:
        process = subprocess.Popen(args, cwd=directory, stdout=subprocess.PIPE,
                                   stdin=subprocess.DEVNULL, stderr=errors, **media_runtime.CHILD)
        # Only sockets can be selected on Windows. A reader wakes the render
        # thread on progress or EOF, even for a frame that takes seconds.
        updates = SimpleQueue()
        def drain():
            try:
                for line in process.stdout:
                    if line.startswith(b'out_time_us='):
                        updates.put(line)
            finally:
                updates.put(None)

        reader = Thread(target=drain, daemon=True)
        reader.start()
        try:
            last = 0.
            while True:
                _check(cancelled)
                try:
                    line = updates.get(timeout=.025 if still_frame else .1)
                except Empty:
                    continue
                if line is None:
                    break
                try:
                    fraction = int(line.split(b'=')[1]) / 1_000_000 / seconds
                except ValueError:
                    continue
                last = min(.995, max(fraction, last))
                progress(last)
            while process.poll() is None:
                _check(cancelled)
                try:
                    process.wait(.05)
                except subprocess.TimeoutExpired:
                    pass
            _check(cancelled)
            if process.returncode:
                errors.seek(max(0, errors.tell() - 3500))
                message = errors.read().decode(errors='replace').strip()
                raise RuntimeError(message or f"FFmpeg exited with code {process.returncode}.")
        finally:
            # A superseded preview owns a disposable private JPEG. There
            # is no container to finalize while the next seek waits.
            if still_frame and process.poll() is None:
                process.kill()
                process.wait()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(.8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            reader.join()
            process.stdout.close()


def source_paths(project):
    """Media dependencies, including generated prop actions and their textures."""
    sources = set(project.get('media', ()))
    for clip in project.get('clips', ()):
        sources.add(clip.get('path'))
        if clip.get('room3d'):
            sources.update(o['path'] for o in clip['room3d']['objects'] if o['kind']=='glb')
            sources.update(part['path'] for part in clip.get('room_segments', ()))
        if clip.get('room_fires'):
            import room_fire
            for fire in room_fire.layers(clip):
                sources.add(behavior.LIB/'recordings'/'quiet-hearth.flac')
                sources.update(behavior.texture_path(wood) for wood in firelight.fuels(fire))
        if clip.get('track') in ('V1','V2') and (clip.get('scene') or 'rug' in clip):
            sources.update(map(str,rug.sources(clip)))
        if scenery.spec_for(clip):
            view = scenery.settings(clip).get('view')
            if isinstance(view, str) and Path(view).is_absolute():
                sources.add(view)
        sources.update(song.get('path') for song in clip.get('playlist', ()) if isinstance(song,dict))
        if clip.get('layer')=='prop':
            view = mantel.view_for(clip, project['clips'], clip.get('start', 0), *dimensions(project))
            if view:
                sources.add(str(scenery.variant(*view[:2])))
            elif clip.get('fire_fit') and clip.get('prop') in behavior.HEARTHS and clip['prop'] != 'inset':
                sources.add(behavior.surround(clip['prop']))
            if view or clip.get('fire_fit') and clip.get('prop') in behavior.HEARTHS:
                clip = mantel.insert(clip)
            sources.update(part.get('path') for part,_ in behavior.instances(clip))
            for wood in firelight.fuels(clip):
                sources.add(behavior.texture_path(wood))
            if firelight.enabled(clip) and clip.get('prop') in firelight.CANDLES:
                sources.add(behavior.ART/'source'/(clip['prop']+'.png'))
    return set(filter(None, sources))


def _destination(project, output, cancelled=lambda: False):
    path = Path(output).expanduser().absolute()
    resolved = path.resolve()
    try:
        existing = path.stat()
    except FileNotFoundError:
        existing = None
    for item in source_paths(project):
        _check(cancelled)
        source = Path(item).expanduser()
        # One stat covers both symbolic links and hard links. Avoid walking
        # every directory of every source again for each preview frame.
        try:
            info = source.stat()
        except OSError:
            # Protect offline dependencies, including a dangling link.
            conflict = source.resolve() == resolved
        else:
            conflict = existing is not None and os.path.samestat(existing, info)
        if conflict:
            raise ValueError("Choose a new filename to keep your original media intact.")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _output_version(path):
    """Identify the destination selected at the start of a long export."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) and path.is_file()):
        raise ValueError("Choose a regular file as the export destination.")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def still(project, seconds: float, output: str, *, full=False, cancelled=lambda: False):
    """Save a JPEG frame at the playhead, optionally at full project resolution."""
    _check(cancelled)
    path = _destination(project, output, cancelled)
    _check(cancelled)
    fps = _fps(project)
    frame = 1 / fps
    # A non-frame-aligned cut still contains the final partial frame.
    position = min(_number(seconds), (_frames(length(project), fps) - 1) / fps)
    with tempfile.TemporaryDirectory(prefix=".embercut-", dir=path.parent) as d:
        args = command(project, d, start=position, preview=not full, audio=False, duration=frame,
                       cancelled=cancelled)
        stage = Path(d) / 'frame.jpg'
        args += ["-frames:v", "1", "-q:v", "2", "-c:v", "mjpeg", "-threads", "2", "-update", "1", str(stage)]
        _run(args, d, frame, lambda _: None, cancelled, still_frame=True)
        if not stage.is_file() or not stage.stat().st_size:
            raise RuntimeError("No frame was produced at this playhead position.")
        _check(cancelled)
        os.replace(stage, path)


def _mp4_options(*, intermediate=False):
    # Faststart rewrites the file. Only the delivered movie needs it.
    flags = [] if intermediate else ['-movflags', '+faststart']
    return ['-movie_timescale', str(RATE), '-video_track_timescale', str(RATE),
            *flags, '-f', 'mp4']


def _audio_group(samples, goal):
    """Find a short common period between a timeline and 1024-sample AAC frames.

    Repeating a padded AAC packet at each join would gradually desynchronize
    decoders which assume all packets always contain exactly 1024 samples.
    Combine short loops before AAC encoding. Prefer an exact common multiple.
    If that exceeds two minutes, choose the nearest boundary and clock both
    streams from that same boundary to keep the error under half a packet.
    """
    copies = 1024 // math.gcd(samples, 1024)
    limit = max(1, 120 * RATE // samples)
    if copies > limit:
        copies = limit
    if samples * copies >= goal:
        return copies, goal
    return copies, max(1024, round(samples * copies / 1024) * 1024)


def _repeat_command(unit, audio_source, timeline_samples, copies, end, output):
    """Stream-copy video and AAC using one clock, removing extra encoder delay.

    FFmpeg's stream_loop normally adds a priming-packet delay to each MP4
    join. Count packets, then timestamp on a common 48 kHz clock, including
    a shortened last packet for targets between frame boundaries.
    """
    _, video, _ = _info(unit)
    _, _, audio = _info(audio_source)
    vcount, acount = int(video['nb_frames']), int(audio['nb_frames']) - 1
    total = round(end * RATE)
    if min(vcount, acount, timeline_samples) <= 0:
        raise RuntimeError("Unexpected media timing. Cannot repeat this timeline.")
    if int(audio['duration_ts']) >= total:
        # The mix already covers the target, no packet boundary to align.
        numerator, denominator = timeline_samples, vcount
    else:
        numerator, denominator = acount * 1024, vcount * copies
    frames_v = math.ceil(total * denominator / numerator)
    if frames_v > 1 and round((frames_v - 1)*numerator/denominator) >= total:
        frames_v -= 1
    frames_a = (total + 1023) // 1024
    # These packets are copied unchanged. Scale the actual encoded files by
    # their repeat counts, counting a combined MP4 only once. Free space here
    # already excludes the staging files and any existing destination.
    video_loops, audio_loops = frames_v / vcount, frames_a / acount
    if unit == audio_source:
        estimate = unit.stat().st_size * max(video_loops, audio_loops)
    else:
        estimate = (unit.stat().st_size * video_loops
                    + audio_source.stat().st_size * audio_loops)
    # Leave room for the MP4 index and variation in the last partial loop.
    needed = math.ceil(estimate * 1.04 + 12 * (frames_v + frames_a))
    free = shutil.disk_usage(output.parent).free
    if free < needed:
        def amount(n):
            return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.2f} MB"
        raise RuntimeError(f"Insufficient disk space. The repeat export needs about {amount(needed)} "
                           f"including headroom. Only {amount(free)} is free. Choose a different "
                           "drive, a shorter duration, or lower export quality.")
    vpts = f"round(N*{numerator}/{denominator})"
    vlen = f"min({total},round((N+1)*{numerator}/{denominator}))-{vpts}"
    apts = "(N-1)*1024"
    alen = f"min(1024,{total}-({apts}))"
    return [_tool('ffmpeg'), '-hide_banner', '-nostdin', '-v', 'error', '-nostats',
            '-stream_loop', str((frames_v - 1) // vcount), '-i', str(unit),
            '-stream_loop', str((frames_a - 1) // acount), '-i', str(audio_source),
            '-map', '0:v:0', '-map', '1:a:0', '-frames:v', str(frames_v), '-frames:a', str(frames_a + 1),
            '-c', 'copy', '-bsf:v', f"setts=pts='{vpts}':dts='{vpts}':duration='{vlen}'",
            '-bsf:a', f"setts=pts='{apts}':dts='{apts}':duration='{alen}'",
            *_mp4_options(), str(output)]


def render(project, output: str, progress=lambda fraction: None, cancelled=lambda: False,
           *, repeat_seconds=0, preview=False):
    """Render H.264 + stereo AAC to a staged MP4, then atomically replace output."""
    _check(cancelled)
    duration = length(project)
    if duration < 1 / RATE:
        raise ValueError("Add a clip to the timeline before exporting.")
    target = _number(repeat_seconds)
    if target > MAX_REPEAT or 0 < target < 1 / RATE:
        raise ValueError("Choose a repeat duration of up to 12 hours.")
    path = _destination(project, output, cancelled)
    original = _output_version(path)
    crf, preset, bitrate = {'Draft': (23, 'veryfast', '160k'), 'Master': (14, 'medium', '320k')
                            }.get(project.get('quality'), (17, 'fast', '256k'))
    if preview:
        crf, preset, bitrate = 24, 'ultrafast', '128k'
    progress(0.)
    with tempfile.TemporaryDirectory(prefix=".embercut-", dir=path.parent) as d:
        unit, final = Path(d) / 'timeline.mp4', Path(d) / 'repeated.mp4'
        seconds = min(duration, target) if target else duration
        args = command(project, d, preview=preview, duration=seconds, cancelled=cancelled)
        samples = round(seconds * RATE)
        copies, group = _audio_group(samples, round(target * RATE)) if target else (0, 0)
        split_audio = copies > 1 and target > seconds
        audio_options = ['-c:a', 'aac', '-b:a', bitrate, '-ar', str(RATE), '-ac', '2']
        if split_audio:
            audio_map, args = args[-2:], args[:-2]
        else:
            args += audio_options
        key_seconds = 8 if (target or duration) >= 1800 else 2
        args += ['-c:v', 'libx264', '-preset', preset, '-crf', str(crf), '-pix_fmt', 'yuv420p',
                 '-g', str(_fps(project) * key_seconds), '-threads:v', '6', '-metadata',
                 'title=' + str(project.get('title', 'Embercut')).replace('\0', '')]
        if target:
            args += ['-bf', '0']  # Keep presentation and decode order identical.
        args += [*_mp4_options(intermediate=bool(target)), str(unit)]
        if split_audio:
            args += [*audio_map, '-c:a', 'pcm_s24le', 'mix.wav']
        weight = TIMELINE_DONE if target else 1.
        _run(args, d, seconds, lambda x: progress(x * weight), cancelled)
        if target:
            audio_source = unit
            if split_audio:
                progress(weight)
                audio_source = Path(d) / 'mix.m4a'
                args = [_tool('ffmpeg'), '-nostdin', '-v', 'error', '-stream_loop', '-1',
                        '-i', 'mix.wav', '-af', f'atrim=end_sample={group}', *audio_options,
                        '-movie_timescale', str(RATE), str(audio_source)]
                _run(args, d, group / RATE,
                     lambda x: progress(weight + (MIX_DONE - weight) * x), cancelled)
            progress(MIX_DONE)
            _check(cancelled)
            args = _repeat_command(unit, audio_source, samples, copies, target, final)
            _run(args, d, target, lambda x: progress(MIX_DONE + (1 - MIX_DONE) * x), cancelled)
            expected, stage = target, final
        else:
            expected, stage = duration, unit
        _check(cancelled)
        result = probe(stage)
        tolerance = (1 / RATE if target else 1 / _fps(project)) + 1e-6
        if (not result['video'] or not result['audio'] or
                abs(result['duration'] - expected) > tolerance):
            raise RuntimeError(f"Export duration check failed. Expected {expected:.4f}s, "
                               f"received {result['duration']:.4f}s.")
        _check(cancelled)
        if _output_version(path) != original:
            raise RuntimeError("The destination changed during export. "
                               "It was left untouched. Choose another filename and try again.")
        os.replace(stage, path)
    progress(1.)

