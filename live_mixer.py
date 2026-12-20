"""Live EQ and stereo summing for 10 ms groups of source-aligned float PCM."""
import ctypes as ct
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Lock
import weakref

try:
    from . import equalizer, media_runtime
except ImportError:
    import equalizer, media_runtime


# Qt Multimedia wheels can ship a reduced FFmpeg with the same sonames as
# the system libraries. Load the system set together before Qt initializes
# its backend, or libavfilter can end up bound to an incompatible libavutil.
try:
    _system_avfilter = None if media_runtime.WINDOWS else ct.CDLL('libavfilter.so')
except OSError:
    # Preserve the build-time diagnostics for machines without FFmpeg headers.
    _system_avfilter = None


BLOCK_FRAMES = 480
BLOCK_BYTES = BLOCK_FRAMES * 2 * 4  # Stereo float32 per source.
_PCM_BYTES = BLOCK_FRAMES * 2 * 2
_CURVE = ct.POINTER(ct.c_double)


def _build_module():
    """Build the local source once, then atomically publish it to the user cache."""
    source = Path(__file__).resolve().with_suffix('.cpp')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')
    folder = cache.absolute()/'Embercut'/('live-mixer-' + digest)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = folder/'live_mixer.so'
    try:
        lib = ct.CDLL(str(target))
    except OSError:
        # Also rebuild after an FFmpeg upgrade retires a linked shared library.
        compiler = shutil.which('g++') or shutil.which('c++')
        if not compiler:
            raise RuntimeError('Live mixing needs a C++17 compiler for its first build.')
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp)/target.name
            proc = subprocess.run([compiler, '-std=c++17', '-O3', '-fPIC', '-shared',
                                   str(source), '-o', str(staged), '-lavfilter', '-lavutil'],
                                  capture_output=True, timeout=90)
            if proc.returncode:
                raise RuntimeError('Could not build the live mixer. Check FFmpeg development headers. '
                                   + proc.stderr.decode(errors='replace')[-950:])
            os.replace(staged, target)
        lib = ct.CDLL(str(target))
    return lib


@lru_cache(maxsize=1)
def module():
    if media_runtime.WINDOWS:
        # ctypes uses LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR for an absolute DLL path.
        lib = ct.CDLL(str(media_runtime.BIN / 'live_mixer.dll'))
    else:
        lib = _build_module()
    lib.ember_mix_open.argtypes = [ct.c_int, _CURVE, ct.POINTER(ct.c_int64), ct.c_char_p]
    lib.ember_mix_open.restype = ct.c_void_p
    lib.ember_mix_process.argtypes = [ct.c_void_p, ct.c_char_p, _CURVE, ct.c_int,
                                      ct.c_char_p, ct.c_int, ct.c_char_p]
    lib.ember_mix_process.restype = ct.c_int
    lib.ember_mix_close.argtypes = [ct.c_void_p]
    lib.ember_mix_close.restype = None
    return lib


class LiveMixer:
    """One graph per playback. The first result is short by the limiter's lookahead."""
    def __init__(self, curves, bounds=None):
        """Bounds are optional (start, exclusive end) sample pairs from playback start."""
        self._lock = Lock()
        self._done = False
        self._count = len(curves)
        self._free = None
        if bounds is not None:
            pairs = []
            for start, end in bounds:
                if not 0 <= start <= end < 2**63:
                    raise ValueError('Invalid clip sample bounds.')
                pairs.extend((start, end))
            if len(pairs) != self._count * 2:
                raise ValueError('Supply one pair of sample bounds per source.')
            bounds = (ct.c_int64 * len(pairs))(*pairs)
        if self._count:
            self._lib = module()
            self._error = ct.create_string_buffer(512)
            self._output = ct.create_string_buffer(2 * _PCM_BYTES)
            self._ptr = self._lib.ember_mix_open(self._count, self._gains(curves), bounds, self._error)
            if not self._ptr:
                raise RuntimeError(self._error.value.decode(errors='replace'))
            self._free = weakref.finalize(self, self._lib.ember_mix_close, self._ptr)

    def _gains(self, curves):
        values = []
        for curve in curves:
            data = equalizer.settings(curve) if curve else None
            if data and data['enabled']:
                values.extend(data['gains'])
                values.append(10.**(data.get('trim', 0) / 20))
            else:
                values.extend(equalizer.FLAT)
                values.append(1.)
        if len(values) != self._count * 8:
            raise ValueError('Supply one EQ curve per source.')
        return (ct.c_double * len(values))(*values)

    def _process(self, block, gains, solo):
        n = self._lib.ember_mix_process(self._ptr, block, gains, solo,
                                        self._output, len(self._output), self._error)
        if n < 0:
            self._done = True
            raise RuntimeError(self._error.value.decode(errors='replace'))
        return self._output[:n]

    def mix(self, block, curves, solo=None):
        """Mix consecutive stereo source blocks. Solo is a zero-based index or -1 to mute."""
        if not isinstance(block, bytes):
            block = memoryview(block).tobytes()
        # A picture-only timeline can include a single placeholder silence stream.
        placeholder = not self._count and len(block) == BLOCK_BYTES
        if len(block) != self._count * BLOCK_BYTES and not placeholder:
            raise ValueError('Supply 480 stereo float32 frames per source.')
        if solo is not None and (type(solo) is not int or not -1 <= solo < self._count):
            raise ValueError('Invalid solo source.')
        with self._lock:
            if self._done:
                raise RuntimeError('The live mixer has finished.')
            gains = self._gains(curves)
            if not self._count:
                return bytes(_PCM_BYTES)
            return self._process(block, gains, -2 if solo is None else solo)

    def flush(self):
        """Drain the limiter exactly once after the last block."""
        with self._lock:
            if self._done:
                return b''
            self._done = True
            return self._process(None, None, -2) if self._count else b''

    def close(self):
        with self._lock:
            self._done = True
            if self._free:
                self._free()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
