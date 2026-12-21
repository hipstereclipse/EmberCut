"""Direction-based landscape and weather shared by the interactive and draft cameras."""
import ctypes
from functools import lru_cache
from math import pi
from pathlib import Path
from threading import current_thread, main_thread

import numpy as np
from PySide6.QtGui import QImage

from room_data import VIEWS, WEATHER, weather_field, weather_light
import room_sky


ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=3)
def _landscape(stem):
    if stem not in VIEWS:
        raise ValueError('Choose an available outside view.')
    image = QImage(str(ROOT/'scenes'/(stem+'.png'))).convertToFormat(QImage.Format_RGB32)
    if image.isNull():
        raise ValueError(f'Could not load the outside view for {VIEWS[stem]}.')
    return image


@lru_cache(maxsize=3)
def _coverage(stem):
    from room_horizons import mask
    return mask(stem,_landscape(stem))


@lru_cache(maxsize=3)
def _matched(stem,palette):
    from room_terrain import match
    return match(stem,_landscape(stem),_coverage(stem),palette)


class _Firmament(ctypes.Structure):
    _fields_ = [('settings', ctypes.c_float * 42), ('stars', ctypes.c_void_p)]


class _Sky(ctypes.Structure):
    _fields_ = [('settings', ctypes.c_float * 13), ('cache', ctypes.c_void_p),
                ('field', ctypes.c_void_p), ('size', ctypes.c_int), ('sky',_Firmament)]


@lru_cache(maxsize=1)
def _projection(width, height, source_key, settings):
    # Zero means this direction has never been visible. A moving object can
    # reveal new pixels, without discarding those behind its old position.
    return np.zeros((height,width),np.uint32)


def sky_ray(room,view,x,y):
    """Undo this shot's pan and zoom at a centred, image-relative point."""
    camera = room['cameras'][room['active']]
    dx = (x-camera.get('sky_x',0))*view.w
    dy = (y-camera.get('sky_y',0))*view.h
    return view.front + (dx*view.right-dy*view.up)/(view.scale*camera.get('sky_zoom',1))


def fill(image, room, view, ids, renderer, phase=0., elapsed=0.):
    """Project into visible openings only, leaving every interior pixel untouched."""
    w,h = image.width(), image.height()
    if (image.format() != QImage.Format_RGB32 or image.bytesPerLine() != 4*w or
            (ids is not None and (ids.shape != (h,w) or ids.dtype != np.int32 or not ids.flags.c_contiguous))):
        raise ValueError('Incompatible camera visibility buffer.')
    kind = WEATHER.index(room.get('weather','Clear'))
    if (ids is None or kind>4 or room_sky.preset(room)) and not renderer.sky_fields:
        raise RuntimeError('Update the Embercut placement renderer to use custom skies and weather.')
    _, sky = weather_light(room)
    strength = 3.2 * room['daylight'] * sky * 2**room['exposure']
    projection = [*view.front,*view.right,*view.up,view.scale] if ids is not None else [0.]*9+[w/(2*pi)]
    args = np.array([*projection,
                     kind,room.get('intensity',.6),strength],np.float32)
    if (len(args) != 13 or not np.isfinite(args).all() or args[9] <= 0
            or not 0 <= args[11] <= 1 or args[12] < 0):
        raise ValueError('Invalid projection.')
    camera = room['cameras'][room['active']]
    frame = None
    if room_sky.framed(camera):
        if not hasattr(renderer,'framed_sky'):
            raise RuntimeError('Update the Embercut placement renderer to reframe the sky.')
        for key,(low,high) in room_sky.FRAMING.items():
            if key in camera and not low <= camera[key] <= high:
                raise ValueError('Invalid sky framing.')
        zoom = camera.get('sky_zoom',1)
        correction = zoom*sky_ray(room,view,0,0)-view.front
        frame = (ctypes.c_float * 7)(*view.front,*correction,zoom)
    src = _landscape(room['outside'])
    pixels = np.frombuffer(image.bits(),np.uint32)
    source = np.frombuffer(src.constBits(),np.uint32)
    sky = _Sky((ctypes.c_float * 13).from_buffer(args))
    spec = room_sky.preset(room)
    if ids is not None and (spec or weather_field(room) or room.get('garden')) and not np.any(ids==-1):
        return
    if spec:
        source = _matched(room['outside'],room_sky.palette(room))
        settings = room_sky.settings(room,elapsed)
        sky.sky.settings = (ctypes.c_float * 42)(*settings)
        if not spec.day:
            from room_stars import atlas
            stars = atlas()
            sky.sky.stars = stars.ctypes.data
    if weather_field(room):
        from room_weather import field
        layer = field(room['weather'],room.get('intensity',.6),args[9],phase)
        sky.field = np.frombuffer(layer.constBits(),np.uint32).ctypes.data
        sky.size = layer.width()
    sky_args = (w,h,pixels.ctypes.data,ids.ctypes.data if ids is not None else None,
                ctypes.byref(sky),src.width(),src.height(),source.ctypes.data)
    garden = None
    if room.get('garden'):
        import room_garden
        if not hasattr(renderer, 'garden'):
            raise RuntimeError('Update the Embercut placement renderer to use plants and wildlife.')
        overlay = room_garden.plate(room,view if ids is not None else None,w,h,elapsed,ids)
        if overlay is not None:
            garden = np.frombuffer(overlay.constBits(),np.uint32)
    # One bounded UI cache. Background draft jobs read only the source image.
    # A moving branch or a relocated animal invalidates the cached view.
    if (ids is not None and garden is None and not phase and not elapsed
            and current_thread() is main_thread() and w*h <= 1920*1080):
        key = args.tobytes()+bytes(sky.sky.settings)+(bytes(frame) if frame is not None else b'')
        cache = _projection(w,h,src.cacheKey(),key)
        sky.cache = cache.ctypes.data
    if frame is not None:
        renderer.framed_sky(*sky_args,garden.ctypes.data if garden is not None else None,frame)
    elif garden is not None:
        renderer.garden(*sky_args,garden.ctypes.data)
    else:
        renderer.sky(*sky_args)


def panorama(room,path,dimensions=(16,9)):
    """Give Cycles glossy rays a complete environment at the opening instant."""
    from room_view import _renderer, Projection
    image = QImage(2048,1024,QImage.Format_RGB32)
    fill(image,room,Projection(room,'camera',*dimensions),None,_renderer())
    if not image.save(str(path)):
        raise OSError('Could not save the sky for reflections.')
