"""Reusable transparent motion masters and single-frame sampling for editor seeks."""
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import tempfile
import threading

from PySide6.QtGui import QImage

if __package__:
    from . import media_runtime, nature
else:
    import media_runtime, nature


@lru_cache(maxsize=256)
def _lock(path):
    return threading.Lock()


def source(directory, slot, c, state, clock, width, still, preview, check):
    key = c['prop']
    season = c.get('season') if nature.seasonal(key) else None
    if season not in nature.SEASONS:
        season = 'summer'
    walking = state=='walk'
    if walking:
        import animal_routes,animal_gaits
        period=animal_gaits.PERIODS[key]
    else:
        period=6
        state = state if state in nature.states(key) else next(iter(nature.states(key)))
    def render(t):
        if walking:return animal_routes.walking_frame(key,t,size)
        return nature.frame(key,state,t,size,season)
    # A bounded set of sizes avoids building a new cycle for every resize.
    size = next((w for w in (128, 256, 384, 512) if width <= w), 768)
    if preview:
        size = min(size, 384)
    if still or state == 'still':
        path = directory/f'nature-{slot}.png'
        im = render(clock%period)
        if not im.save(str(path)):
            raise ValueError('Could not prepare this nature layer.')
        return path

    root = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache').absolute()
    folder = root/'Embercut'/'nature'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    sources=[Path(__file__),Path(nature.__file__),Path(nature.source(key).__file__)]
    if walking:
        sources.extend([Path(c['path']),Path(animal_gaits.__file__),Path(animal_routes.__file__)])
    else:sources.append(nature.asset(key))
    version = max(p.stat().st_mtime_ns for p in sources)
    path = folder / f'{key}-{state}-{season}-{size}-{version}.mov'
    with _lock(path):
        if path.is_file():
            return path
        # Each complete cycle can serve many clips, including a twelve-hour film.
        check()
        first = render(0)
        shape = f'{first.width()}x{first.height()}'
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp)/'loop.mov'
            cmd = [media_runtime.tool('ffmpeg'),'-v','error','-nostdin','-f','rawvideo','-pixel_format','rgba',
                   '-video_size',shape,'-framerate','24','-i','pipe:0','-an','-c:v','png',
                   '-compression_level','2','-threads','2',str(staged)]
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, **media_runtime.CHILD) as proc:
                try:
                    for i in range(round(period*24)):
                        check()
                        im = render(i/24) if i else first
                        if im.size()!=first.size():
                            raise ValueError('Inconsistent motion artwork size.')
                        im = im.convertToFormat(QImage.Format_RGBA8888)
                        proc.stdin.write(im.constBits())
                    proc.stdin.close()
                    if proc.wait(timeout=30):
                        raise ValueError('Could not prepare a transparent motion loop.')
                except BaseException:
                    proc.kill()
                    raise
            os.replace(staged, path)
    return path
