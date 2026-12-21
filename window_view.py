"""Local exterior plates for the photographic interiors."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QImageReader

if __package__:
    from . import scenery
else:
    import scenery

_CLASSIC = {'aurora': 'Arctic lights', 'dawn': 'Forest at dawn',
            'peaks': 'Moonlit Alps', 'rose': 'Coastal sunset'}
_ANIMATED = {s.key: s for s in scenery.SCENES if not s.windows and s.key != 'bulbs'}
VIEWS = {'original': 'Original view', **_CLASSIC, **{k: s.name for k, s in _ANIMATED.items()}}


def valid(view):
    if not isinstance(view, str) or '\x00' in view:
        return False
    path = Path(view)
    return view in VIEWS or (path.is_absolute() and path.suffix.lower() in ('.png', '.jpg', '.jpeg'))


def exterior(view, width, height):
    """Fit one continuous landscape behind all panes, retaining its full
    geometry for animation. The caller only stages decoded RGBA pixels."""
    if not valid(view) or view == 'original':
        raise ValueError('Choose a window view or a local JPEG or PNG.')
    scene = _ANIMATED.get(view)
    if scene:
        path = scene.path
    elif view in _CLASSIC:
        path = scenery.ART.parent / 'library' / 'views' / (view + '.png')
    else:
        path = Path(view)
    if not path.is_file():
        raise ValueError('The window image is missing. Choose another view.')
    # A slider edit restarts the preview. Reuse small fitted library plates
    # across restarts, but always reread the user's own image and large exports.
    read = _preview if view in VIEWS and max(width, height) <= 900 else _fit
    image = read(path, width, height, bool(scene))
    return (QImage(image), scene.index if scene else 0, scene.strength if scene else 0.,
            scene.atmosphere if scene else 0.)


def _fit(path, width, height, animated):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    if bytes(reader.format()).lower() not in (b'png', b'jpeg', b'jpg'):
        raise ValueError('Choose a JPEG or PNG for the window.')
    image = reader.read()
    if image.isNull():
        raise ValueError('Could not read the window image. Choose another view.')
    if animated:
        image = image.scaled(width, height, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    else:
        # Crop before scaling so a very narrow panorama cannot allocate a
        # huge offscreen image. Honour camera orientation before this step.
        crop = QSize(width, height).scaled(image.size(), Qt.KeepAspectRatio)
        cw, ch = max(1, crop.width()), max(1, crop.height())
        image = image.copy((image.width()-cw)//2, (image.height()-ch)//2, cw, ch)
        image = image.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if image.isNull():
        raise ValueError('Could not prepare the window image.')
    return image.convertToFormat(QImage.Format_RGBA8888)


# Hold every window plate of a typical project (often five or more views).
# Fewer entries than views evict each other in turn, so every playback start
# decoded all plates again. Fitted plates of up to 900 px are small.
_preview = lru_cache(maxsize=16)(_fit)
