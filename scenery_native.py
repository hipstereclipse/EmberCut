"""One native renderer for the scene browser and FFmpeg's timeline."""
import ctypes
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import weakref

if __package__:
    from . import media_runtime
else:
    import media_runtime

ROOT = Path(__file__).resolve().parent
MODULE = 'embercut_scenery'
_build_lock = threading.Lock()


@lru_cache(maxsize=1)
def module():
    """Build only from the shipped sources and install atomically in the cache."""
    if media_runtime.WINDOWS:
        return media_runtime.plugin_folder(MODULE)
    sources = ['scenery.cpp', 'frame.hpp', 'scenes.hpp', 'estate.hpp', 'scintillation.hpp',
               'canopy.hpp', 'weather_scene.hpp', 'panes.hpp', 'glazing.hpp', 'window_aurora.hpp']
    digest = hashlib.sha256(b''.join((ROOT / f).read_bytes() for f in sources)).hexdigest()[:16]
    cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    folder = cache.absolute() / 'Embercut' / ('scenery-' + digest)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = folder / (MODULE + media_runtime.SUFFIX)
    with _build_lock:
        if target.is_file():
            return folder
        compiler = shutil.which('c++')
        if not compiler:
            raise RuntimeError('Scene animation needs a C++17 compiler for the first build. Install g++ and try again.')
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp) / target.name
            proc = subprocess.run([compiler, '-std=c++17', '-O3', '-fPIC', '-shared',
                                   str(ROOT / 'scenery.cpp'), '-o', str(staged)],
                                  capture_output=True, timeout=90)
            if proc.returncode:
                raise RuntimeError('Could not build the scene renderer. ' +
                                   proc.stderr.decode(errors='replace')[-950:])
            os.replace(staged, target)
    return folder


@lru_cache(maxsize=128)
def _window_size(index, w, h):
    # Panes depend only on the plate and render dimensions. A different
    # landscape or a slider edit does not require tracing every pixel again.
    size = (ctypes.c_int * 2)()
    if not _library().scene_view_size(index, w, h, size):
        raise ValueError('This scene has no visible window.')
    return tuple(size)


def view_travel(index, view, w, h, zoom):
    """Return pan distances in full-scene pixels without decoding a frame."""
    if view == 'original':
        return 0., 0.
    if __package__:
        from . import scenery, window_view
    else:
        import scenery, window_view
    if index not in scenery.WINDOW_IDS:
        return 0., 0.
    if _library.cache_info().currsize:
        size = _window_size(index, w, h)
    else:
        # The first preview may still be compiling. Use its precalculated
        # pick mask rather than blocking a pointer event on a compiler.
        import numpy as np
        from window_pick import _mask
        key = next(s.key for s in scenery.SCENES if s.index == index)
        glass = np.unpackbits(np.frombuffer(_mask(key), np.uint8)).reshape(180, 320)
        y, x = np.nonzero(glass)
        size = round((np.ptp(x)+1)*w/320)+2, round((np.ptp(y)+1)*h/180)+2
    return window_view.travel(view, *size, zoom)


def _framing(settings):
    return (float(settings.get('view_zoom', 1.)), float(settings.get('view_x', 0.)),
            float(settings.get('view_y', 0.)))


def _exterior(index, view, w, h, framing):
    if view == 'original':
        return None
    if __package__:
        from . import scenery, window_view
    else:
        import scenery, window_view
    if index not in scenery.WINDOW_IDS:
        return None
    return window_view.exterior(view, *_window_size(index, w, h), framing)


def _estate(settings):
    # Identical order in the Qt preview and the frei0r parameter stream.
    return (int(settings.get('tub_finish', 0)), int(settings.get('water_tint', 0)),
            int(settings.get('bubble_style', 0)), float(settings.get('steam', 0)),
            float(settings.get('reflection', 0)), float(settings.get('steam_seconds', 0)))


def _palette(settings):
    """Thirty numbers for a built aurora, or None for off and the original three."""
    if __package__:
        from . import aurora_palette
    else:
        import aurora_palette
    aurora = int(settings.get('aurora', 0) or 0)
    return aurora_palette.native(aurora, settings.get('aurora_colors')) if aurora else None


def _layers(settings):
    if __package__:
        from . import scenery
    else:
        import scenery
    return scenery.weather_layers(settings)


def foreground(regions, w, h, mirror=False):
    """The union of enabled traced foreground shapes as w × h coverage bytes."""
    regions = [r for r in regions or () if isinstance(r, dict) and r.get('enabled', True)]
    if not regions:
        return None
    import numpy as np
    from PySide6.QtGui import QImage, QPainter
    if __package__:
        from . import occlusion
    else:
        import occlusion
    union = QImage(w, h, QImage.Format_Alpha8)
    union.fill(0)
    with QPainter(union) as painter:
        for region in regions:
            painter.drawImage(0, 0, occlusion.mask(region, w, h))
    if mirror:
        union = union.mirrored(True, False)
    rows = np.ndarray((h, w), np.uint8, union.constBits(), strides=(union.bytesPerLine(), 1))
    return rows.tobytes() if rows.any() else None


def _needs_mask(settings):
    # Only layers that pass behind traced shapes need the mask.
    return any(kind and depth < 2 for kind, _, depth, _ in _layers(settings))


def filter_expression(index, settings, offset, speed, directory=None, clip_index=0, sw=1920, sh=1080,
                      weather_cue=(), foreground_masks=None, mirror=False):
    """Encode only numbers. Never pass user strings or file paths to frei0r."""
    values = (int(index), int(settings['seed']), float(settings['strength']),
              float(settings['atmosphere']), int(settings['mode']), int(settings['weather']),
              float(settings['intensity']), float(offset), float(speed))
    framing = _framing(settings)
    outside = _exterior(index, settings.get('view', 'original'), sw, sh, framing)
    slot = -1
    if outside:
        image, motion, strength, atmosphere = outside
        slot = int(clip_index)
        with (Path(directory) / f'view-{slot}.rgba').open('wb') as stream:
            header = f'{image.width()} {image.height()} {motion} {strength} {atmosphere}\n'
            stream.write(header.encode('ascii'))
            stream.write(image.constBits())
    values += (slot, int(settings.get('aurora', 0)), float(settings.get('aurora_strength', .72)))
    palette = _palette(settings)
    estate = 'tub_finish' in settings or settings.get('steam_seconds')
    if (outside and motion) or weather_cue or estate or palette:
        values += framing
    if weather_cue:
        values += tuple(int(v) if i in (2, 4) else float(v) for i, v in enumerate(weather_cue))
    elif estate or palette:
        # Keep the seven weather automation slots ahead of the bath controls.
        values += (0,) * 7
    if estate:
        values += _estate(settings)
    elif palette:
        # Neutral bath controls and no cooling ahead of the aurora palette.
        values += (0,) * 6
    if palette:
        values += palette
    text = '_'.join(map(str, values))
    layers = _layers(settings)
    coverage = foreground(foreground_masks, int(sw), int(sh), mirror) if _needs_mask(settings) else None
    if len(layers) > 1 or layers[0][2:] != [0, 0.] or coverage:
        mask = -1
        if coverage and directory is not None:
            mask = int(clip_index)
            with (Path(directory) / f'weather-{mask}.mask').open('wb') as stream:
                stream.write(f'{int(sw)} {int(sh)}\n'.encode('ascii'))
                stream.write(coverage)
        flat = [len(layers)] + [n for layer in layers for n in
                                (int(layer[0]), float(layer[1]), int(layer[2]), float(layer[3]))]
        text += '_W_' + '_'.join(map(str, flat + [mask]))
    return f"frei0r=filter_name={MODULE}:filter_params=" + text


@lru_cache(maxsize=1)
def _library():
    lib = ctypes.CDLL(str(module() / (MODULE + media_runtime.SUFFIX)))
    ptr, integer = ctypes.c_void_p, ctypes.c_int
    lib.scene_view_size.argtypes = [integer, integer, integer, ctypes.POINTER(integer)]
    lib.scene_view_size.restype = integer
    lib.scene_create.argtypes = [ptr, integer, integer, integer, integer,
                                 ptr, integer, integer, integer, ctypes.c_float, ctypes.c_float]
    lib.scene_create.restype = ptr
    lib.scene_destroy.argtypes = [ptr]
    lib.scene_destroy.restype = None
    lib.scene_frame.argtypes = [ptr, ptr, ptr, ctypes.c_double, ctypes.c_float, ctypes.c_float,
                               integer, integer, ctypes.c_float, integer, ctypes.c_float,
                               ctypes.c_float, ctypes.c_float, ctypes.c_float,
                               integer, integer, integer, ctypes.c_float, ctypes.c_float, ctypes.c_double,
                               ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float), integer,
                               ctypes.c_char_p]
    lib.scene_frame.restype = integer
    return lib


def _pixels(image):
    return ctypes.addressof(ctypes.c_char.from_buffer(image.bits()))


class Preview:
    """Own one immutable, tightly packed RGBA plate and its precomputed masks."""
    def __init__(self, image, index, seed, view='original'):
        from PySide6.QtGui import QImage
        if image.isNull():
            raise ValueError('Could not open the scene artwork.')
        self._source = image.convertToFormat(QImage.Format_RGBA8888)
        if self._source.bytesPerLine() != image.width() * 4:
            self._source = self._source.copy()
        self._lib = _library()
        self.index, self.seed, self.view = index, seed, view
        self._ptr = self._crop = None

    def _prepare(self, framing):
        # Animated sources retain their original coordinates between drags.
        # A changed static crop is resampled once from the full photo.
        if self._ptr and (self._crop is None or self._crop == framing):
            return
        image = self._source
        outside = _exterior(self.index, self.view, image.width(), image.height(), framing)
        args = (None, 0, 0, 0, 0., 0.)
        if outside:
            plate, motion, strength, atmosphere = outside
            args = (_pixels(plate), plate.width(), plate.height(), motion, strength, atmosphere)
        ptr = self._lib.scene_create(_pixels(image), image.width(), image.height(),
                                     self.index, self.seed, *args)
        if not ptr:
            raise RuntimeError('Could not prepare the scene preview.')
        if self._ptr:
            self._release()
        self._ptr = ptr
        self._release = weakref.finalize(self, self._lib.scene_destroy, ptr)
        self._crop = framing if outside and not motion else None

    def frame(self, t, strength, atmosphere, mode, weather=0, intensity=0., aurora=0, aurora_strength=.72,
              *, framing=None, foreground_masks=None, mirror=False):
        """framing is the clip's scene settings. It also carries any extra
        weather layers. foreground_masks are the clip's traced shapes, in
        the displayed picture, which is mirrored when mirror is set."""
        from PySide6.QtGui import QImage
        placement = _framing(framing or {})
        self._prepare(placement)
        output = QImage(self._source.size(), QImage.Format_RGBA8888)
        # The settings passed as framing also carry a custom aurora palette.
        palette = _palette(dict(framing or {}, aurora=aurora)) if aurora else None
        colors = (ctypes.c_float * len(palette))(*palette) if palette else None
        layers = _layers(dict(framing or {}, weather=weather, intensity=intensity))
        flat = [float(n) for layer in layers for n in layer]
        sky = (ctypes.c_float * len(flat))(*flat)
        size = self._source.width(), self._source.height()
        coverage = None
        if foreground_masks and _needs_mask(dict(framing or {}, weather=weather, intensity=intensity)):
            key = (repr(foreground_masks), size, bool(mirror))
            if getattr(self, '_mask_key', None) != key:
                self._mask_key, self._mask = key, foreground(foreground_masks, *size, mirror)
            coverage = self._mask
        if output.isNull() or not self._lib.scene_frame(self._ptr, _pixels(self._source),
                                                       _pixels(output), t, strength, atmosphere,
                                                       mode, weather, intensity, aurora, aurora_strength,
                                                       *placement, *_estate(framing or {}), colors,
                                                       sky, len(layers), coverage):
            raise RuntimeError('Could not draw the scene preview.')
        return output
