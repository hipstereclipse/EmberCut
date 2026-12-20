"""Reusable artwork from Embercut's two image generators, local to this profile."""
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
import re

from PySide6.QtCore import QIODevice, QSaveFile
from PySide6.QtGui import QImageReader

import util


GROUP = 'My backgrounds'
# Both providers save validated originals using util.fresh(). Recognize those
# exact names so earlier generations work too, without searching user folders.
_GENERATED = re.compile(r'(?:Scene [0-9a-f]{6}\.png|Gemini scene [0-9a-f]{6}\.(?:png|jpg|webp))')
_RATIOS = {'16:9': (1920, 1080), '9:16': (1080, 1920), '1:1': (1080, 1080)}
_MOTION = ('None', 'Drift', 'Push in', 'Pull out')
_EFFECT = ('None', 'Snow', 'Dust', 'Rain', 'Grain', 'Vignette', 'Mono')


def _settings(path):
    return util.DATA / 'backgrounds' / (path.name + '.json')


def register(clip, ratio, theme=''):
    """Store only playback controls and a preset name. Never serialize the project."""
    path = Path(clip['path'])
    if path.parent != util.DATA or not _GENERATED.fullmatch(path.name):
        return
    data = {key: clip[key] for key in ('duration', 'motion', 'effect')}
    data.update(ratio=ratio, theme=theme)
    try:
        # Per-image atomic records keep two running editions from losing entries.
        util.savejson(_settings(path), data)
    except OSError:
        # The saved image itself is the library entry. Even a read-only profile
        # can use it with the defaults, just like pre-library artwork.
        pass


@dataclass(frozen=True)
class Background:
    poster: Path
    name: str
    dimensions: tuple
    duration: float
    motion: str
    effect: str
    modified: int
    group = GROUP
    spec = None
    fireplace = False

    @property
    def key(self):
        return 'ai-' + self.poster.name

    @property
    def keywords(self):
        provider = 'Gemini' if self.poster.name.startswith('Gemini') else 'OpenAI'
        return f'{self.name} {self.group} generated AI image {provider} {self.motion} {self.effect}'

    def project(self):
        if not _entry(self.poster):
            return None
        p = util.baseproject(self.name)
        p['width'], p['height'] = self.dimensions
        clip = dict(track='V1', name=self.name, path=str(self.poster), start=0,
                    duration=self.duration, motion=self.motion, effect=self.effect)
        p.update(media=[clip['path']], clips=[clip])
        return p


@lru_cache(maxsize=256)
def _read(path, modified, settings_version):
    reader = QImageReader(str(path))
    if bytes(reader.format()).lower() not in (b'png', b'jpeg', b'webp'):
        return None
    size = reader.size()
    if size.isEmpty():
        return None
    d = {}
    if settings_version:
        try:
            raw = json.loads(_settings(path).read_text(encoding='utf8'))
            if isinstance(raw, dict):
                d = raw
        except (OSError, ValueError):
            pass
    stamp = datetime.fromtimestamp(modified / 1e9)
    theme = d.get('theme')
    name = (theme + stamp.strftime(' · %H:%M') if isinstance(theme, str) and theme
            else stamp.strftime('Artwork · %b %d, %H:%M'))
    ratio = d.get('ratio')
    if ratio not in tuple(_RATIOS):
        ratio = '16:9' if size.width() > size.height() else '9:16' if size.height() > size.width() else '1:1'
    duration = d.get('duration')
    return Background(path, name, _RATIOS[ratio],
                      duration if type(duration) in (float, int) and 1 <= duration <= 600 else 16,
                      d['motion'] if d.get('motion') in _MOTION else 'None',
                      d['effect'] if d.get('effect') in _EFFECT else 'None', modified)


def _entry(path):
    try:
        if path.is_symlink() or not path.is_file():
            return None
        settings = _settings(path)
        version = settings.stat().st_mtime_ns if settings.is_file() else 0
        return _read(path, path.stat().st_mtime_ns, version)
    except (OSError, OverflowError, ValueError):
        return None


def catalog():
    try:
        items = (_entry(path) for path in util.DATA.iterdir() if _GENERATED.fullmatch(path.name))
        return sorted(filter(None, items), key=lambda item: item.modified, reverse=True)
    except OSError:
        return []


def window_images():
    """Both window renderers accept PNG and JPEG. Keep the original for the timeline."""
    return {str(util.DATA/'backgrounds'/(row.poster.name+'.png')
                if row.poster.suffix == '.webp' else row.poster): row.name for row in catalog()}


def window_source(path):
    """Use WebP directly for thumbnails, before the first window preview."""
    path = Path(path)
    if (path.parent == util.DATA/'backgrounds' and path.name.endswith('.webp.png')
            and _GENERATED.fullmatch(path.stem)):
        source = util.DATA/path.stem
        if source.is_file() and not source.is_symlink():
            return source
    return path


def prepare_window(path):
    """Materialize a compatible local copy in the preview worker on first use."""
    source = window_source(path)
    target = Path(path)
    if source == target or (target.is_file() and target.stat().st_mtime_ns >= source.stat().st_mtime_ns):
        return str(path)
    reader = QImageReader(str(source))
    reader.setAutoTransform(True)
    image = reader.read()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    output = QSaveFile(str(target))
    if (image.isNull() or not output.open(QIODevice.WriteOnly) or not image.save(output, 'PNG', 85)
            or not output.commit()):
        raise ValueError('Could not prepare the generated image for this window.')
    return str(target)
