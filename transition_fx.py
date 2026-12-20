"""Stable project keys and the local FFmpeg compositor for video joins."""
from functools import lru_cache
import hashlib
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading


if __package__:
    from . import media_runtime
else:
    import media_runtime

# The order of each table matches the corresponding enum in transition_fx.cpp.
STYLES = {
    'dissolve': 'Light dissolve', 'dip': 'Dip to black', 'burn': 'Film burn',
    'luma': 'Luma reveal', 'focus': 'Rack focus', 'whip': 'Whip pan',
    'zoom': 'Zoom blur', 'push': 'Push', 'wipe': 'Feathered wipe',
    'iris': 'Iris bloom', 'prism': 'Prism sweep', 'ripple': 'Glass ripple',
}
CURVES = {'smooth': 'Ease in & out', 'linear': 'Linear', 'in': 'Ease in', 'out': 'Ease out'}
DIRECTIONS = {'left': 'Left', 'right': 'Right', 'up': 'Up', 'down': 'Down'}
DIRECTIONAL = frozenset(('burn', 'whip', 'push', 'wipe', 'prism'))
MODULE = 'embercut_transition'
_build_lock = threading.Lock()


def filter_expression(kind, curve, direction, offset, duration):
    """Blend a vertical stack with local PTS and a seek offset in seconds."""
    offset, duration = float(offset), float(duration)
    if not math.isfinite(offset) or not math.isfinite(duration) or duration <= 0:
        raise ValueError('Invalid transition timing.')
    # Keep arbitrary project text out of the filter graph.
    values = (tuple(STYLES).index(kind), tuple(CURVES).index(curve),
              tuple(DIRECTIONS).index(direction), offset, duration)
    return (f'format=rgba,frei0r=filter_name={MODULE}:filter_params='
            + '_'.join(map(str, values)) + ',crop=iw:ih/2:0:0')


@lru_cache(maxsize=1)
def module():
    """Build the bundled filter once per source revision for editor and export."""
    if media_runtime.WINDOWS:
        return media_runtime.plugin_folder(MODULE)
    source = Path(__file__).resolve().with_suffix('.cpp')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    folder = cache.absolute() / 'Embercut' / ('transition-' + digest)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = folder / (MODULE + '.so')
    with _build_lock:
        if target.is_file():
            return folder
        compiler = shutil.which('c++')
        if not compiler:
            raise RuntimeError('Install g++ to build the video transition filter.')
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp) / target.name
            # FFmpeg can close its filter handle while OpenMP workers are idle.
            # Keep the shared object loaded for the lifetime of that process.
            proc = subprocess.run([compiler, '-std=c++17', '-O3', '-fPIC', '-shared',
                                   '-fopenmp', '-Wl,-z,nodelete', str(source), '-o', str(staged)],
                                  capture_output=True, timeout=90)
            if proc.returncode:
                raise RuntimeError('Could not build video transitions. ' +
                                   proc.stderr.decode(errors='replace')[-950:])
            os.replace(staged, target)
    return folder
