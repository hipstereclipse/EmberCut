"""Render each shot once to durable media. Playback and export use normal V clips."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from PySide6.QtGui import QImage, QImageReader
from PySide6.QtCore import QSize, Qt
from room_data import editable, validate
from util import DATA, ROOT, baseproject


def blender():
    custom = os.environ.get('EMBERCUT_BLENDER')
    if custom:
        return custom if Path(custom).is_file() else None
    found = shutil.which('blender')
    if found:
        return found
    if os.name == 'nt':
        root = Path(os.environ.get('ProgramFiles', r'C:\Program Files'))/'Blender Foundation'
        return next((str(p) for p in sorted(root.glob('Blender */blender.exe'),reverse=True)), None)
    mac = Path('/Applications/Blender.app/Contents/MacOS/Blender')
    return str(mac) if mac.is_file() else None


def fingerprint(room, width, height, samples):
    # A retitle or tweak to a different camera does not invalidate this shot.
    setup = dict(room, active=0, cameras=[dict(room['cameras'][room['active']], name='shot')], name='')
    for key in ('look','grade','fire_loop'):
        setup.pop(key,None)
    h = hashlib.sha256(json.dumps([setup, width, height, samples], sort_keys=True,
                                  allow_nan=False).encode())
    files=['room_models.py', 'room_shelving.py', 'room_heritage.py', 'room_data.py', 'room_curves.py']
    files+=['room_mesh.py', 'room_armor.py', 'room_furnishings.py', 'room_table_mesh.py']
    files+=['room_detail.py', 'room_seasonal.py', 'room_shelf_mesh.py', 'room_tabletop.py', 'room_wall.py']
    files+=['room_pillows.py', 'room_throws.py', 'room_throw_fit.py', 'room_tree.py', 'room_holidays.py']
    files+=['room_shading.py','room_cycles.py'] if samples else ['room_view.py','room_outside.py']
    if not samples:
        files.append('windows/bin/embercut_room.dll' if os.name=='nt' else 'room_view.cpp')
    for file in files:
        h.update((ROOT/file).read_bytes())
    files = {Path(o['path']) for o in room['objects'] if o['kind']=='glb'}
    files.add(ROOT/'scenes'/(room['outside']+'.png'))
    if any(o["kind"]=="art" for o in room["objects"]):
        files.add(ROOT/"scenes/highlands.png")
    if any(o['kind'] in ('globe','atlas') or 'curios' in o.get('rows',()) for o in room['objects']):
        files.add(ROOT/'scenes/globe.png')
    for path in sorted(files):
        info = path.stat()
        h.update(str((info.st_size,info.st_mtime_ns)).encode())
    return h.hexdigest()[:32]


def trace(room, path, width, height, samples, job, extra=()):
    executable = blender()
    if not executable:
        raise RuntimeError('Install Blender 4.2 or later for Cycles, or set EMBERCUT_BLENDER to the executable. '
                           'You can still save a room and use Draft.')
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        src, png = Path(temp)/'scene.json', Path(temp)/'shot.png'
        src.write_text(json.dumps(room, allow_nan=False), encoding='utf8')
        command = [executable, '--background', '-noaudio', '--factory-startup', '--disable-autoexec',
                   '--threads', str(max(1, (os.cpu_count() or 4)-2)), '--python-exit-code', '1',
                   '--python', str(ROOT/'room_cycles.py'), '--', str(src), str(png),
                   str(width), str(height), str(samples)]
        targets = [(png,path)]
        for n,(index,destination) in enumerate(extra,start=1):
            command.append(str(index))
            targets.append((Path(temp)/f'shot-{n}.png',destination))
        completed = 0
        flags = {'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen(command, cwd=temp, stdout=log, stderr=subprocess.STDOUT,
                                       env=dict(os.environ, ALSOFT_DRIVERS='null'), **flags)
            try:
                while process.poll() is None:
                    if job.cancel:
                        raise RuntimeError('Render canceled.')
                    if extra and completed<len(targets) and targets[completed][0].is_file():
                        completed+=1
                        job.events.progress.emit(.90*completed/len(targets))
                    time.sleep(.12)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            if process.returncode or any(QImageReader(str(file)).size()!=QSize(width,height) for file,_ in targets):
                log.seek(max(0,log.tell()-1200))
                raise RuntimeError('Cycles could not render this shot.\n'+log.read().decode(errors='replace'))
        for file,destination in targets:
            os.replace(file,destination)


def _prepare(room,width,height,job,directory):
    validate(room,files=True)
    if job.cancel:
        raise RuntimeError('Render canceled.')
    if not 1 <= width <= 8192 or not 1 <= height <= 8192:
        raise ValueError('Invalid room render size.')
    directory = Path(directory or DATA/'Rooms')
    directory.mkdir(parents=True,exist_ok=True)
    return directory


def frame(room, width, height, samples, job, directory=None):
    directory = _prepare(room,width,height,job,directory)
    digest = fingerprint(room,width,height,samples)
    path = directory/f'Room-{digest}.png'
    if QImageReader(str(path)).size()!=QSize(width,height):
        if samples:
            trace(room,path,width,height,samples,job)
        else:
            from room_view import draw, Projection
            room = editable(deepcopy(room))
            # Retain thin details such as quills and gilt spine tooling on
            # saved draft plates. Bound the temporary buffer to a 4K frame.
            factor = 2 if max(width,height)<=2048 and width*height<=2048*1080 else 1
            image,_ = draw(room,Projection(room,'camera',width*factor,height*factor),'camera')
            if factor>1:
                image = image.scaled(width,height,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
            with tempfile.TemporaryDirectory(dir=directory) as temp:
                draft = Path(temp)/'draft.png'
                if not image.save(str(draft)):
                    raise OSError('Could not save the draft render.')
                os.replace(draft,path)
    from room_look import finish
    return finish(path,room)


def shots(room, indices, dimensions, samples, duration, job, directory=None):
    """Build a self-contained timeline edit. The caller commits only on success."""
    project = baseproject(room['name'])
    project.update(width=dimensions[0], height=dimensions[1])
    # Import models, build meshes and set up the ray tracer once for all uncached angles.
    plates=[]
    if samples and len(indices)>1:
        from room_look import finish
        directory=_prepare(room,*dimensions,job,directory)
        missing={}
        for index in indices:
            key=fingerprint(dict(room,active=index),*dimensions,samples)
            path=directory/f'Room-{key}.png'
            plates.append(path)
            if QImageReader(str(path)).size()!=QSize(*dimensions):
                missing[path]=index
        if missing:
            (first,index),*others=missing.items()
            trace(dict(room,active=index),first,*dimensions,samples,job,
                  [(camera,path) for path,camera in others])
    for i,index in enumerate(indices):
        if job.cancel:
            raise RuntimeError('Render canceled.')
        shot = deepcopy(room)
        shot['active'] = index
        path = finish(plates[i],shot) if plates else frame(shot,*dimensions,samples,job,directory)
        if shot.get('fire_loop'):
            from room_fire import animate
            path=animate(shot,path,*dimensions,job)
        project['clips'].append(dict(name=f"{room['name']} · {room['cameras'][index]['name']}",
                     track='V1',start=i*duration,duration=duration,path=path,room3d=shot,room_samples=samples))
        if path not in project['media']:
            project['media'].append(path)
        progress=(i+1)/len(indices)
        job.events.progress.emit(.90+.1*progress if plates else progress)
    if job.cancel:
        raise RuntimeError('Render canceled.')
    return project
