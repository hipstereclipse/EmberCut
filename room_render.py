"""Render each shot once to durable media. Playback and export use normal V clips."""
from copy import deepcopy
from contextlib import contextmanager
import math
import room_life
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
from room_data import editable, outdoor_motion, outdoor_plate, validate
import room_sky
import rug_catalog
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
    for key in ('look','grade','fire_loop','weather_loop'):
        setup.pop(key,None)
    h = hashlib.sha256(json.dumps([setup, width, height, samples], sort_keys=True,
                                  allow_nan=False).encode())
    files=['room_models.py', 'room_shelving.py', 'room_heritage.py', 'room_data.py', 'room_curves.py']
    files+=['room_sofas.py', 'room_mantels.py', 'room_mesh.py', 'room_armor.py', 'room_furnishings.py', 'room_table_mesh.py']
    if any(o['kind']=='fireplace' for o in room['objects']):
        files+=['room_mantel_masonry.py', 'room_mantel_moderne.py', 'room_mantel_tile.py',
                'room_mantel_relief.py','room_mantel_home.py','room_mantel_ranch.py',
                'room_mantel_shelves.py','room_mantel_linings.py']
    files+=['room_detail.py', 'room_seasonal.py', 'room_shelf_mesh.py', 'room_tabletop.py', 'room_wall.py']
    files+=['room_stairs.py','room_balconies.py','room_rails.py','room_chandelier.py']
    files+=['room_pillows.py', 'room_throws.py', 'room_throw_fit.py', 'room_tree.py', 'room_holidays.py']
    files+=['room_carving.py','room_evergreen.py','room_keepsakes.py','room_halloween.py']
    files+=['room_shading.py','room_cycles.py'] if samples else ['room_view.py','room_outside.py','room_prints.py']
    if any(o['kind']=='rug' for o in room['objects']):
        files.append('room_rugs.py')
        if samples:
            files.append('room_rug_fibres.py')
    if any(o['kind'] in room_life.MODELS for o in room['objects']):
        files+=['animation_cues.py','room_life.py','room_mammals.py','room_birds.py','room_botanical.py','room_butterflies.py',
                'room_coats.py','room_fur.py','room_render.py','room_weather_loop.py']
    if room.get('garden'):
        files+=['room_garden.py','nature.py','botany.py','wildlife.py']
    if outdoor_plate(room):
        files+=['room_weather.py','room_sky.py','room_horizons.py','room_terrain.py','room_weather_loop.py',
                'room_stars.py','room_stars.csv.gz']
        if samples:
            files+=['room_view.py','room_outside.py']
    if not samples or outdoor_plate(room):
        files += (['windows/bin/embercut_room.dll'] if os.name=='nt' else
                  ['room_view.cpp','room_sky.hpp','room_surfaces_draft.hpp','room_prints.hpp'])
    for file in files:
        h.update((ROOT/file).read_bytes())
    files = {Path(o['path']) for o in room['objects'] if o['kind']=='glb'}
    if any(o['kind']=='fireplace' for o in room['objects']):
        import room_mantels
        scans = {name for o in room['objects'] if o['kind']=='fireplace' for name in room_mantels.textures(o)}
        if samples and 'rock_01' in scans:
            scans.add('rock_01_disp')
        files.update(room_mantels.MAP_DIR/(name+'.jpg') for name in scans)
    files.update(rug_catalog.texture_path(o['rug_pattern']) for o in room['objects']
                 if o['kind']=='rug' and o.get('rug_pattern') in rug_catalog.DESIGNS)
    files.add(ROOT/'scenes'/(room['outside']+'.png'))
    if room.get('garden'):
        import nature
        files.update(Path(nature.asset(obj['key'])) for obj in room['garden'])
    if any(o["kind"]=="art" for o in room["objects"]):
        files.add(ROOT/"scenes/highlands.png")
    if any(o['kind'] in ('globe','atlas') or 'curios' in o.get('rows',()) for o in room['objects']):
        files.add(ROOT/'scenes/globe.png')
    for path in sorted(files):
        info = path.stat()
        h.update(str((info.st_size,info.st_mtime_ns)).encode())
    return h.hexdigest()[:32]


@contextmanager
def _cycles(room, path, width, height, samples, args):
    executable = blender()
    if not executable:
        raise RuntimeError('Install Blender 4.2 or later for Cycles, or set EMBERCUT_BLENDER to the executable. '
                           'You can still save a room and use Draft.')
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        src, png = Path(temp)/'scene.json', Path(temp)/'shot.png'
        if outdoor_plate(room):
            from room_outside import panorama
            panorama(room,Path(temp)/'outside.png',(width,height))
        src.write_text(json.dumps(room, allow_nan=False), encoding='utf8')
        command = [executable, '--background', '-noaudio', '--factory-startup', '--disable-autoexec',
                   '--threads', str(max(1, (os.cpu_count() or 4)-2)), '--python-exit-code', '1',
                   '--python', str(ROOT/'room_cycles.py'), '--', str(src), str(png),
                   str(width), str(height), str(samples)]
        command.extend(args)
        flags = {'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen(command, cwd=temp, stdout=log, stderr=subprocess.STDOUT,
                                       env=dict(os.environ, ALSOFT_DRIVERS='null'), **flags)
            try:
                def fail():
                    log.seek(max(0,log.tell()-1600))
                    raise RuntimeError('Cycles could not render this shot.\n'+log.read().decode(errors='replace'))
                yield process,png,fail
                if process.wait():
                    fail()
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


def trace(room, path, width, height, samples, job, extra=()):
    with _cycles(room,path,width,height,samples,[str(index) for index,_ in extra]) as (process,png,fail):
        targets=[(png,path)]+[(png.with_name(f'shot-{i}.png'),dest) for i,(_,dest) in enumerate(extra,1)]
        completed=0
        while process.poll() is None:
            if job.cancel:
                raise RuntimeError('Render canceled.')
            if extra and completed<len(targets) and targets[completed][0].is_file():
                completed+=1
                job.events.progress.emit(.90*completed/len(targets))
            time.sleep(.12)
        if process.returncode or any(QImageReader(str(file)).size()!=QSize(width,height) for file,_ in targets):
            fail()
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


def frame(room, width, height, samples, job, directory=None, *, plate=False):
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
            image,_ = draw(room,Projection(room,'camera',width*factor,height*factor),'camera',
                           transparent=outdoor_plate(room))
            if factor>1:
                image = image.scaled(width,height,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
            with tempfile.TemporaryDirectory(dir=directory) as temp:
                draft = Path(temp)/'draft.png'
                if not image.save(str(draft)):
                    raise OSError('Could not save the draft render.')
                os.replace(draft,path)
    return str(path) if plate else _finish(path,room)


def _finish(path,room):
    from room_look import finish
    if outdoor_plate(room):
        from room_weather_loop import still
        path=still(room,Path(path))
    return finish(path,room)


def preview_settings(dimensions, samples):
    """Keep a more detailed material check available on Fine and Studio."""
    if not samples:
        limit, passes = 800, 0
    elif samples <= 12:
        limit, passes = 640, 3
    else:
        limit, passes = 800, 8
    scale = min(1., limit / max(dimensions))
    w, h = (max(1, round(n * scale)) for n in dimensions)
    return w, h, passes


# Neutral, composited images only. A new builder can reuse a recently closed
# one's proofs, but these reduced images never become timeline source media.
_previews = {}


def preview(room, dimensions, samples, job):
    """Show an existing shot when possible, otherwise render a small still."""
    validate(room, files=True)
    if job.cancel:
        raise RuntimeError('Render canceled.')
    w, h, passes = preview_settings(dimensions, samples)
    neutral = dict(room, look='Neutral')
    key = fingerprint(room, w, h, passes)
    if samples:
        # Reopening a finished shot should not start Blender just to inspect
        # it. Use the ungraded source and fill transparent windows first.
        full = fingerprint(room, *dimensions, samples)
        plate = DATA / 'Rooms' / f'Room-{full}.png'
        if QImageReader(str(plate)).size() == QSize(*dimensions):
            reader = QImageReader(_finish(plate, neutral))
            reader.setScaledSize(QSize(w, h))
            image = reader.read()
            if not image.isNull():
                return image
    if key in _previews:
        return _previews[key]
    if passes:
        with tempfile.TemporaryDirectory() as tmp:
            image = QImage(frame(neutral, w, h, passes, job, tmp))
    else:
        from room_view import draw, Projection
        image, _ = draw(neutral, Projection(neutral, 'camera', w, h), 'camera')
    if image.isNull():
        raise RuntimeError('Could not read the rendered preview.')
    if len(_previews) >= 4:
        _previews.pop(next(iter(_previews)))
    _previews[key] = image
    return image


def motion_frames(room, duration):
    """Return the encoded frame count and number of distinct Cycles poses."""
    from room_weather_loop import FPS
    count = max(1, math.ceil(FPS * duration))
    if room_life.has_cues(room):
        # A one-off cue can interrupt a loop at any point in the shot.
        return count, count
    if not room_sky.moving(room):
        count = min(count, round(room_life.period(room) * FPS))
    # Double and triple speed repeat sooner. Keep the complete weather,
    # fire and sky clock even when every actor has already looped.
    periods = {round(room_life.PERIOD * FPS / obj.get('pace', 1))
               for obj in room['objects'] if room_life.moving(obj)}
    return count, min(count, math.lcm(*periods))


def render_motion(room,width,height,samples,job,directory,duration,progress):
    from room_weather_loop import _check, _valid, _encode, _load, FPS
    import room_view
    import room_look
    directory=_prepare(room,width,height,job,directory)
    count,unique=motion_frames(room,duration)
    key=fingerprint(room,width,height,samples)
    grade=room.get('look','Neutral')
    opts=(count,grade,room_look.STOCKS.get(grade),room.get('grade',.75),room.get('weather_loop',True))
    digest=hashlib.sha256(repr(opts).encode()).hexdigest()[:16]
    target=directory/f'Room-{key}-motion-{digest}.mp4'
    if target.is_file() and _valid(target,width,height,count):
        return str(target)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        movie=Path(tmp)/'scene.mp4'
        if samples:
            # A single persistent Cycles scene updates vertex buffers and
            # hair roots. Read each plate only after Blender has renamed it.
            args=['--poses',str(unique)]
            with _cycles(room,movie,width,height,samples,args) as (process,png,fail):
                def pose(i):
                    source=png.with_name(f'pose-{i%unique}.png')
                    while not source.exists():
                        _check(job)
                        if process.poll() is not None and not source.exists():
                            fail()
                        time.sleep(.06)
                    image,ids=_load(source)
                    if image.size()!=QSize(width,height):
                        fail()
                    if i+unique>=count:
                        source.unlink()
                    return image,ids
                _encode(movie,room,None,None,job,count,progress,pose,(width,height))
        else:
            # Draft uses a true depth test for every pose. Reuse static
            # furniture, supersample the small subjects and their silhouettes.
            factor=2 if max(width,height)<=1100 else 1
            view=room_view.Projection(room,'camera',width*factor,height*factor)
            cache=room_view.ViewCache()
            def pose(i):
                image,_=room_view.draw(room,view,'camera',cache=cache,elapsed=i/FPS)
                if factor>1:
                    image=image.scaled(width,height,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                return image,None
            _encode(movie,room,None,None,job,count,progress,pose,(width,height))
        _check(job)
        if not _valid(movie,width,height,count):
            raise RuntimeError('Could not verify the 3D animation.')
        os.replace(movie,target)
    return str(target)


def cue_starts(room, duration):
    """Split at the first rendered frame on or after each cue boundary."""
    from room_weather_loop import FPS
    origin = room.get('cue_offset', 0.)
    cuts = {0.}
    for obj in room['objects']:
        for cue in room_life.cues(obj):
            for boundary in (cue['start'], cue['start'] + cue['duration']):
                t = math.ceil((boundary-origin-1e-7)*FPS) / FPS
                if 0 < t < duration:
                    cuts.add(t)
    return sorted(cuts)


def interval_plate(room, start):
    """Keep each action's phase relative to its cue, even when it resumes."""
    plate = dict(room, objects=list(room['objects']))
    for index, obj in enumerate(room['objects']):
        if obj['kind'] not in room_life.MODELS or not obj.get('cues'):
            continue
        cue = room_life.active(obj, room.get('cue_offset', 0.)+start)
        pose = dict(obj)
        pose.pop('cues')
        if cue:
            pose['action'] = cue['state']
            pose['phase'] = (-cue['start']*obj.get('pace',1)) % room_life.PERIOD
        plate['objects'][index] = pose
    return plate


def render_intervals(room, dimensions, samples, job, directory, duration, report):
    """Keep an overnight shot with one short action bounded by its distinct loops."""
    cuts = cue_starts(room, duration)
    segments = []
    for n, start in enumerate(cuts):
        plate = interval_plate(room, start)
        if job.cancel:
            raise RuntimeError('Render canceled.')
        def progress(f):
            report((n+f)/len(cuts))
        if room_life.animated(plate):
            path = render_motion(plate,*dimensions,samples,job,directory,room_life.period(plate),progress)
        elif outdoor_motion(plate):
            from room_weather_loop import animate
            still = frame(plate,*dimensions,samples,job,directory,plate=True)
            path = animate(plate,still,*dimensions,job,room_life.PERIOD,progress)
        else:
            path = frame(plate,*dimensions,samples,job,directory)
        if not segments or segments[-1]['path'] != path:
            segments.append(dict(start=start, path=path))
        progress(1.)
    return segments


def shots(room, indices, dimensions, samples, duration, job, directory=None):
    """Build a self-contained timeline edit. The caller commits only on success."""
    validate(room, files=True)
    project = baseproject(room['name'])
    project.update(width=dimensions[0], height=dimensions[1])
    # Import models, build meshes and set up the ray tracer once for all uncached angles.
    plates=[]
    animated=room.get('model_motion',True) and room_life.animated(room)
    # A reframed camera needs its own panorama for reflections.
    if (samples and len(indices)>1 and not animated and not room.get('fire_loop')
            and not any(room_sky.framed(room['cameras'][i]) for i in indices)):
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
        if i and animated and room_life.has_cues(shot):
            shot['cue_offset'] = room.get('cue_offset',0.)+i*duration
        if i and room_sky.moving(shot):
            shot['sky_offset'] = room_sky.value(shot,'sky_offset')+i*duration*room_sky.value(shot,'sky_speed')/3600
        design = shot
        poses = []
        if shot.get('fire_loop'):
            import room_fire
            if i:
                design['fire_offset'] = room.get('fire_offset',0.) + i*duration
            shot, poses = room_fire.prepare(design,*dimensions)
        def report(fraction):
            progress=(i+fraction)/len(indices)
            job.events.progress.emit(.90+.1*progress if plates else progress)
        segments = []
        timed = animated and room_life.has_cues(shot)
        if timed and duration > room_life.period(shot) and not room_sky.moving(shot):
            segments = render_intervals(shot, dimensions, samples, job, directory, duration, report)
            path = segments[0]['path']
        elif animated:
            path=render_motion(shot,*dimensions,samples,job,directory,duration,report)
        elif outdoor_motion(shot):
            from room_weather_loop import animate
            plate = plates[i] if plates else frame(shot,*dimensions,samples,job,directory,plate=True)
            path=animate(shot,plate,*dimensions,job,duration,report)
        else:
            path = _finish(plates[i],shot) if plates else frame(shot,*dimensions,samples,job,directory)
        project['clips'].append(dict(name=f"{room['name']} · {room['cameras'][index]['name']}",
                     track='V1',start=i*duration,duration=duration,path=path,room3d=design,room_samples=samples))
        if poses:
            project['clips'][-1]['room_fires'] = poses
        if timed:
            project['clips'][-1]['room_span'] = duration
        if segments:
            project['clips'][-1]['room_segments'] = segments
        for source in [path] + [segment['path'] for segment in segments]:
            if source not in project['media']:
                project['media'].append(source)
        progress=(i+1)/len(indices)
        job.events.progress.emit(.90+.1*progress if plates else progress)
    if job.cancel:
        raise RuntimeError('Render canceled.')
    return project


def source_duration(clip):
    """One-off events use the untrimmed source clock, even after a split."""
    return clip.get('offset',0.) + clip['duration'] * clip.get('speed',1.)
