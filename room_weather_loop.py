"""Composite a still, a weather loop, or a continuous sky for a full camera shot."""
import hashlib
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PySide6.QtGui import QImage, QPainter

import engine
import room_data
import room_look
import room_outside
import room_sky
import room_view


FPS, SECONDS = 24, 6


def _check(job):
    if job.cancel:
        raise engine.Cancelled('Render canceled.')


def _valid(path, width, height, count):
    try:
        info = engine.probe(path)
        return (info['video'] and not info['audio'] and
                (info['width'],info['height']) == (width,height) and
                abs(info['duration']-count/FPS) < .5/FPS)
    except (ValueError, OSError):
        return False


def _composite(image,room,view,plate,ids,renderer,frame):
    phase = (frame % (FPS*SECONDS))/(FPS*SECONDS) if room_data.weather_animated(room) else 0.
    if room_sky.moving(room) or room.get('garden'):
        room_outside.fill(image,room,view,ids,renderer,phase=phase,elapsed=frame/FPS)
    else:
        room_outside.fill(image,room,view,ids,renderer,phase=phase)
    with QPainter(image) as painter:
        painter.drawImage(0,0,plate)


def _load(source):
    plate = QImage(str(source)).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    if plate.isNull():
        raise ValueError('Could not read the room plate.')
    pixels = np.frombuffer(plate.constBits(),np.uint32).reshape(plate.height(),plate.width())
    ids = np.empty(pixels.shape,np.int32)
    np.less(pixels,0xff000000,out=ids)
    ids *= -1
    return plate,ids


def still(room,source):
    dest = source.with_name(source.stem+'-outside.png')
    if not dest.exists():
        plate,ids = _load(source)
        if not ids.any():
            return source
        image = QImage(plate.size(),QImage.Format_RGB32)
        view = room_view.Projection(room,'camera',image.width(),image.height())
        _composite(image,room,view,plate,ids,room_view._renderer(),0)
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            tmp = Path(temp)/'still.png'
            if not image.save(str(tmp)):
                raise OSError('Could not save the outdoor view.')
            os.replace(tmp,dest)
    return dest


def _encode(movie, room, plate, ids, job, count, progress, pose=None, dimensions=None):
    width, height = dimensions or (plate.width(), plate.height())
    view = room_view.Projection(room,'camera',width,height)
    renderer = room_view._renderer()
    image = QImage(width,height,QImage.Format_RGB32)
    grade = room.get('look','Neutral') != 'Neutral' and room.get('grade',.75)
    command = [engine._tool('ffmpeg'), '-nostdin', '-v', 'error', '-f', 'rawvideo',
               '-pix_fmt', 'bgra', '-s', f'{width}x{height}', '-r', str(FPS), '-i', '-',
               '-vf', 'scale=out_color_matrix=bt709', '-color_primaries', 'bt709',
               '-color_trc', 'bt709', '-colorspace', 'bt709', '-pix_fmt',
               'yuv444p' if width%2 or height%2 else 'yuv420p',
               '-c:v', 'libx264', '-threads', '6', '-preset', 'fast', '-crf', '16',
               '-movflags', '+faststart', str(movie)]
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(command,stdin=subprocess.PIPE,stderr=log)
        try:
            for i in range(count):
                _check(job)
                # Every pixel is replaced each frame. At the window edges, blend
                # against the new sky using the original subpixel coverage.
                if pose:
                    plate,ids=pose(i)
                if ids is None or (pose and not ids.any()):
                    frame=plate
                else:
                    _composite(image,room,view,plate,ids,renderer,i)
                    frame=image
                if grade:
                    frame=room_view.grade_motion(frame,room)
                if frame.format() != QImage.Format_RGB32:
                    frame = frame.convertToFormat(QImage.Format_RGB32)
                process.stdin.write(frame.constBits())
                if progress and (pose or i%6==0):
                    progress((i+1)/count)
            process.stdin.close()
            while process.poll() is None:
                _check(job)
                try:
                    process.wait(.1)
                except subprocess.TimeoutExpired:
                    pass
            if process.returncode:
                raise BrokenPipeError()
        except BrokenPipeError as exc:
            log.seek(max(0,log.tell()-1200))
            error = log.read().decode(errors='replace').strip()
            raise RuntimeError(error or 'FFmpeg could not encode the weather.') from exc
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            try:
                process.stdin.close()
            except BrokenPipeError:
                pass


def animate(room, source, width, height, job, duration=SECONDS, progress=None):
    """Return a cached silent MP4, or the finished still when no sky is visible."""
    _check(job)
    source = Path(source)
    # The plate name already fingerprints the camera, weather, view and renderer.
    # Include the film stock here because grading follows the sky composite.
    look = room.get('look','Neutral')
    stat = source.stat()
    count = max(1,math.ceil(FPS*duration)) if room_sky.moving(room) else FPS*SECONDS
    key = (stat.st_mtime_ns,stat.st_size,width,height,look,room.get('grade',.75),count,
           room_data.weather_animated(room),room.get('sky_offset'),
           room_look.STOCKS.get(look))
    digest = hashlib.sha256(Path(__file__).read_bytes())
    digest.update(repr(key).encode())
    target = source.with_name(f'{source.stem}-weather-{digest.hexdigest()[:16]}.mp4')
    if target.is_file() and _valid(target,width,height,count):
        return str(target)

    plate,ids = _load(source)
    if (plate.width(),plate.height()) != (width,height):
        raise ValueError('Could not read the room plate at the requested size.')
    # Derive visibility once from the actual rendered geometry, including glass,
    # depth of field and fine foliage. Only -1 pixels need sky shading.
    if not ids.any():
        return room_look.finish(source,room)
    if (room.get('garden') and not room_sky.moving(room)
            and not (room_data.weather_animated(room) and room_data.weather_field(room))):
        # A second camera may face a different window with no moving objects.
        import room_garden
        view = room_view.Projection(room,'camera',width,height)
        if not room_garden.visible(room['garden'],view,ids):
            return room_look.finish(still(room,source),room)
    with tempfile.TemporaryDirectory(dir=source.parent) as temp:
        movie = Path(temp)/'weather.mp4'
        _encode(movie,room,plate,ids,job,count,progress)
        _check(job)
        if not _valid(movie,width,height,count):
            raise RuntimeError('Could not verify the weather loop.')
        _check(job)
        os.replace(movie,target)
    return str(target)
