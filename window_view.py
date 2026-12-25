"""Local exterior plates for the photographic interiors."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QImageIOHandler, QImageReader

if __package__:
    from . import exterior_views, scenery
else:
    import exterior_views
    import scenery

_CLASSIC = {'aurora': 'Arctic lights', 'dawn': 'Forest at dawn',
            'peaks': 'Moonlit Alps', 'rose': 'Coastal sunset'}
_ANIMATED = {s.key: s for s in scenery.SCENES if not s.windows and s.key != 'bulbs'}
VIEWS = {'original': 'Original view', **_CLASSIC, **exterior_views.VIEWS, **{k: s.name for k, s in _ANIMATED.items()}}


def valid(view):
    if not isinstance(view, str) or '\x00' in view:
        return False
    path = Path(view)
    return view in VIEWS or (path.is_absolute() and path.suffix.lower() in ('.png', '.jpg', '.jpeg'))


def view_path(view):
    if not valid(view) or view == 'original':
        raise ValueError('Choose a window view or a local JPEG or PNG.')
    if view in exterior_views.VIEWS:
        return scenery.ART / (view + '.png')
    if view in _ANIMATED:
        return _ANIMATED[view].path
    if view in _CLASSIC:
        return scenery.ART.parent / 'library' / 'views' / (view + '.png')
    return Path(view)


@lru_cache(maxsize=32)
def _size(path, modified):
    # Read only the image header on the pointer event path.
    reader = QImageReader(str(path))
    size = reader.size()
    if reader.transformation() & QImageIOHandler.Transformation.TransformationRotate90:
        size.transpose()
    return size


def travel(view, width, height, zoom):
    """Available displacement from a centered crop, in preview pixels."""
    try:
        path = view_path(view)
        size = _size(path, path.stat().st_mtime_ns)
    except (OSError, ValueError):
        return 0., 0.
    if size.isEmpty():
        return 0., 0.
    fitted = size.scaled(width, height, Qt.KeepAspectRatioByExpanding)
    return (fitted.width()*zoom-width)/2, (fitted.height()*zoom-height)/2


def exterior(view, width, height, framing=(1., 0., 0.)):
    """Fit one continuous landscape behind all panes. Still photos are cropped
    here, animated plates are framed after their motion in scenery.cpp."""
    path = view_path(view)
    scene = _ANIMATED.get(view)
    if not path.is_file():
        raise ValueError('The window image is missing. Choose another view.')
    # A slider edit restarts the preview. Reuse small fitted library plates
    # across restarts. A user's own photo needs a fresh version check.
    read = _preview if view in VIEWS and max(width, height) <= 900 else _fit
    image = read(path, width, height, bool(scene), None if scene else framing)
    return (QImage(image), scene.index if scene else 0, scene.strength if scene else 0.,
            scene.atmosphere if scene else 0.)


def _read(path, modified):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    if bytes(reader.format()).lower() not in (b'png', b'jpeg', b'jpg'):
        raise ValueError('Choose a JPEG or PNG for the window.')
    image = reader.read()
    if image.isNull():
        raise ValueError('Could not read the window image. Choose another view.')
    return image


_last_photo = lru_cache(maxsize=1)(_read)


def _fit(path, width, height, animated, framing):
    # During drags reuse the last decoded still, including a user image, only
    # while it remains unchanged. Large frames bypass the cache.
    read = _last_photo if not animated and max(width, height) <= 900 else _read
    image = read(path, path.stat().st_mtime_ns)
    if animated:
        image = image.scaled(width, height, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    else:
        # Crop before scaling so a very narrow panorama cannot allocate a
        # huge offscreen image. Honour camera orientation before this step.
        crop = QSize(width, height).scaled(image.size(), Qt.KeepAspectRatio)
        zoom, x, y = framing
        if not (1 <= zoom <= 4 and -1 <= x <= 1 and -1 <= y <= 1):
            raise ValueError('Invalid window zoom or position.')
        cw, ch = max(1, round(crop.width()/zoom)), max(1, round(crop.height()/zoom))
        left = int((image.width()-cw)*(1-x)/2)
        top = int((image.height()-ch)*(1-y)/2)
        image = image.copy(left, top, cw, ch)
        image = image.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if image.isNull():
        raise ValueError('Could not prepare the window image.')
    return image.convertToFormat(QImage.Format_RGBA8888)


# Hold every window plate of a typical project (often five or more views).
# Fewer entries than views evict each other in turn, so every playback start
# decoded all plates again. Fitted plates of up to 900 px are small.
_preview = lru_cache(maxsize=16)(_fit)
