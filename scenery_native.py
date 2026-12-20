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
    sources = ['scenery.cpp', 'frame.hpp', 'scenes.hpp', 'scintillation.hpp',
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


def _exterior(index, view, w, h):
    if view == 'original':
        return None
    if __package__:
        from . import scenery, window_view
    else:
        import scenery, window_view
    if index not in scenery.WINDOW_IDS:
        return None
    return window_view.exterior(view, *_window_size(index, w, h))


def filter_expression(index, settings, offset, speed, directory=None, clip_index=0, sw=1920, sh=1080):
    """Encode only numbers. Never pass user strings or file paths to frei0r."""
    values = (int(index), int(settings['seed']), float(settings['strength']),
              float(settings['atmosphere']), int(settings['mode']), int(settings['weather']),
              float(settings['intensity']), float(offset), float(speed))
    outside = _exterior(index, settings.get('view', 'original'), sw, sh)
    slot = -1
    if outside:
        image, motion, strength, atmosphere = outside
        slot = int(clip_index)
        with (Path(directory) / f'view-{slot}.rgba').open('wb') as stream:
            header = f'{image.width()} {image.height()} {motion} {strength} {atmosphere}\n'
            stream.write(header.encode('ascii'))
            stream.write(image.constBits())
    values += (slot, int(settings.get('aurora', 0)), float(settings.get('aurora_strength', .72)))
    return f"frei0r=filter_name={MODULE}:filter_params=" + '_'.join(map(str, values))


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
                               integer, integer, ctypes.c_float, integer, ctypes.c_float]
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
        outside = _exterior(index, view, image.width(), image.height())
        args = (None, 0, 0, 0, 0., 0.)
        if outside:
            plate, motion, strength, atmosphere = outside
            args = (_pixels(plate), plate.width(), plate.height(), motion, strength, atmosphere)
        self._ptr = self._lib.scene_create(_pixels(self._source), image.width(), image.height(),
                                           index, seed, *args)
        if not self._ptr:
            raise RuntimeError('Could not prepare the scene preview.')
        weakref.finalize(self, self._lib.scene_destroy, self._ptr)

    def frame(self, t, strength, atmosphere, mode, weather=0, intensity=0., aurora=0, aurora_strength=.72):
        from PySide6.QtGui import QImage
        output = QImage(self._source.size(), QImage.Format_RGBA8888)
        if output.isNull() or not self._lib.scene_frame(self._ptr, _pixels(self._source),
                                                       _pixels(output), t, strength, atmosphere,
                                                       mode, weather, intensity, aurora, aurora_strength):
            raise RuntimeError('Could not draw the scene preview.')
        return output
