"""Direction-based landscape and weather shared by the interactive and draft cameras."""
import ctypes
from functools import lru_cache
from pathlib import Path
from threading import current_thread, main_thread

import numpy as np
from PySide6.QtGui import QImage

from room_data import VIEWS


ROOT = Path(__file__).resolve().parent
# Native weather ID, direct sunlight and diffuse skylight at full intensity.
# Keep in sync with the Blender material in room_shading.weather_light.
_WEATHER = {'Clear': (0,1.,1.), 'Rain': (1,.34,.76), 'Snow': (2,.46,.95),
            'Fog': (3,.12,.88), 'Storm': (4,.04,.36)}


def weather_light(room):
    _, sun, sky = _WEATHER[room.get('weather','Clear')]
    amount = room.get('intensity',.6)
    return 1-(1-sun)*amount, 1-(1-sky)*amount


@lru_cache(maxsize=3)
def _landscape(stem):
    if stem not in VIEWS:
        raise ValueError('Choose an available outside view.')
    image = QImage(str(ROOT/'scenes'/(stem+'.png'))).convertToFormat(QImage.Format_RGB32)
    if image.isNull():
        raise ValueError(f'Could not load the outside view for {VIEWS[stem]}.')
    return image


class _Sky(ctypes.Structure):
    _fields_ = [('settings', ctypes.c_float * 13), ('cache', ctypes.c_void_p)]


@lru_cache(maxsize=1)
def _projection(width, height, source_key, settings):
    # Zero means this direction has never been visible. A moving object can
    # reveal new pixels, without discarding those behind its old position.
    return np.zeros((height,width),np.uint32)


def fill(image, room, view, ids, renderer):
    """Project into visible openings only, leaving every interior pixel untouched."""
    w,h = image.width(), image.height()
    if (image.format() != QImage.Format_RGB32 or image.bytesPerLine() != 4*w
            or ids.shape != (h,w) or ids.dtype != np.int32 or not ids.flags.c_contiguous):
        raise ValueError('Incompatible camera visibility buffer.')
    kind = _WEATHER[room.get('weather','Clear')][0]
    _, sky = weather_light(room)
    strength = 3.2 * room['daylight'] * sky * 2**room['exposure']
    args = np.array([*view.front,*view.right,*view.up,view.scale,
                     kind,room.get('intensity',.6),strength],np.float32)
    if (len(args) != 13 or not np.isfinite(args).all() or args[9] <= 0
            or not 0 <= args[11] <= 1 or args[12] < 0):
        raise ValueError('Invalid projection.')
    src = _landscape(room['outside'])
    pixels = np.frombuffer(image.bits(),np.uint32)
    source = np.frombuffer(src.constBits(),np.uint32)
    sky = _Sky((ctypes.c_float * 13).from_buffer(args),None)
    # One bounded UI cache. Background draft jobs read only the source image.
    if current_thread() is main_thread() and w*h <= 1920*1080:
        cache = _projection(w,h,src.cacheKey(),args.tobytes())
        sky.cache = cache.ctypes.data
    renderer.sky(w,h,pixels.ctypes.data,ids.ctypes.data,ctypes.byref(sky),
                 src.width(),src.height(),source.ctypes.data)
