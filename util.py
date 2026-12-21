import json, os, re, tempfile, math, uuid
from pathlib import Path
from PySide6.QtCore import QStandardPaths
from style import ROOT, EXAMPLE
import equalizer

DATA = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation))/'Embercut'
LIB=ROOT/'library'
ALLOW = '*.mp4 *.mkv *.avi *.mov *.webm *.mp3 *.m4a *.wav *.flac *.aac *.ogg *.opus *.png *.jpeg *.jpg *.webp *.bmp *.gif'
def fresh(stem,ext):
    DATA.mkdir(parents=True,exist_ok=True)
    slug=re.sub(r'[^\w -]','',stem).strip()[:55] or 'Media'
    return str(DATA/(slug+' '+uuid.uuid4().hex[:6]+'.'+ext))
def stock():
    rows=json.loads((LIB/'index.json').read_text(encoding='utf-8'))
    # Some installations already have extra recordings outside the published packs.
    extra=LIB/'score_tracks.json'
    if extra.is_file() and any((LIB/name).is_dir() for name in
                               ('sessions','minstrels','keyboard','recital','festival','encore')):
        rows.extend(json.loads(extra.read_text(encoding='utf-8')))
    return [{**r,'path':str(LIB/r['file'])} for r in rows if (LIB/r['file']).is_file()]
def savejson(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
            temporary=Path(f.name)
            json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary,path)
    except Exception:
        if temporary is not None:temporary.unlink(missing_ok=True)
        raise
def baseproject(name='Untitled film'):
    return dict(title=name,width=1920,height=1080,fps=24,quality='High',clips=[],media=[],markers=[],mix={},description='',tags='',prompt='')
def demo():
    p=baseproject('Christmas at the Castle')
    v=str(EXAMPLE/'studio/Hall.mp4')
    a=str(LIB/'recordings/quiet-hearth.flac')
    p.update(width=2560,height=1440,media=[v,a],clips=[
        dict(name='Winter Hearth',path=v,start=0,duration=480,track='V1'),
        dict(name='Quiet Hearth',path=a,start=0,duration=480,track='A1',bed=True)],
        description='Settle in beside a crackling log fire in a medieval castle. Watch snow fall on the moonlit village as the candlelight dances on the stone walls. Original animation with AI-assisted artwork and a CC0 fireplace recording by visionear.',
        tags='medieval Christmas, fireplace, snowfall, castle ambience, cozy winter, sleep sounds')
    return p
def loadproject(path):
    p=baseproject()
    raw=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(raw,dict) or not isinstance(raw.get('clips'),list):raise ValueError('Select an Embercut project.')
    p.update(raw)
    # Only the bundled examples have paths relative to their project folder.
    # Normal user projects keep their original absolute-path validation.
    if Path(path).resolve().parent == EXAMPLE:
        import behavior, scenery
        artwork = {behavior.surround(key) for key in behavior.MANTELS}
        artwork.update(scene.path for scene in scenery.SCENES)
        artwork.update(scenery.ART / 'decor' / (key + '.png') for key in scenery.DECOR if key)
        def example_path(value):
            if Path(value).is_absolute():
                return value
            resolved = (EXAMPLE / value).resolve()
            if not (resolved.is_relative_to(LIB) or resolved.is_relative_to(EXAMPLE / 'studio')
                    or resolved in artwork):
                raise ValueError('This example must use bundled media.')
            return str(resolved)
        p['media'] = [example_path(item) for item in p['media']]
        for clip in p['clips']:
            if clip.get('path'):
                clip['path'] = example_path(clip['path'])
    return validate_project(p)

def validate_project(p):
    """Validate and normalize an in-memory project before it reaches the editor."""
    if any(type(p.get(key)) is not int for key in ('width','height','fps')):
        raise ValueError('Invalid video settings.')
    if not isinstance(p.get('title'),str) or not isinstance(p.get('mix'),dict):
        raise ValueError('Invalid project title or mixer.')
    if not isinstance(p.get('markers'),list) or any(type(t) not in (int,float) or not 0<=t<=86400 for t in p['markers']):
        raise ValueError('Invalid marker position.')
    if not isinstance(p.get('media'),list) or any(not isinstance(path,str) for path in p['media']):
        raise ValueError('Invalid media bin.')
    for track,m in p['mix'].items():
        if track not in TRACKS or not isinstance(m,dict) or type(m.get('level',1)) not in (int,float) or not math.isfinite(m.get('level',1)):
            raise ValueError('Invalid mixer track.')
    if not 32<=int(p['width'])<=8192 or not 32<=int(p['height'])<=8192 or not 1<=int(p['fps'])<=60:raise ValueError('Invalid video settings')
    if 'color_grade' in p:
        import color_grade
        color_grade.settings(p['color_grade'])
    for c in p['clips']:
        if not isinstance(c,dict) or not isinstance(c.get('name',''),str):
            raise ValueError('Invalid timeline clip name.')
        if c.get('track') not in TRACKS or not (0<=c['start']<=43200 and 0<c['duration']<=43200):raise ValueError('Invalid timeline clip')
        if c.get('layer') and (c['track']!='T1' or c['layer'] not in ('prop','text','image')):
            raise ValueError('Invalid scene layer.')
        if (c['track']!='T1' or c.get('layer')) and not Path(c.get('path','')).is_absolute():raise ValueError('A local media file is required.')
        if 'foreground_masks' in c or 'foreground_ignore' in c or 'in_front' in c:
            import occlusion
            occlusion.validate(c)
        if 'animal_path' in c:
            import animal_routes
            animal_routes.validate(c)
        if 'motion_path' in c:
            import motion_path
            motion_path.validate(c)
        if 'outside_scene' in c and not isinstance(c['outside_scene'],str):
            raise ValueError('Invalid outside layer.')
        if 'window_panes' in c:
            panes=c['window_panes']
            if (not c['track'].startswith('V') or not isinstance(panes,list) or len(panes)>64
                    or any(not isinstance(r,list) or len(r)!=4 or
                           any(type(v) not in (int,float) or not 0<=v<=1 for v in r) or
                           min(r[2:])<=0 or r[0]+r[2]>1.000001 or r[1]+r[3]>1.000001 for r in panes)):
                raise ValueError('Invalid window mask.')
        if 'room3d' in c:
            import room_data
            if c['track'] not in ('V1','V2'):
                raise ValueError('A 3D shot needs a video track.')
            room_data.validate(c['room3d'])
        if 'room_span' in c:
            if not c.get('room3d') or type(c['room_span']) not in (float,int) or not 0<c['room_span']<=172800:
                raise ValueError('Invalid 3D motion duration.')
        if 'room_segments' in c:
            parts = c['room_segments']
            if not c.get('room_span') or not isinstance(parts, list) or not parts:
                raise ValueError('Invalid 3D animation.')
            last = -1
            for part in parts:
                if (not isinstance(part,dict) or not isinstance(part.get('path'),str)
                        or not Path(part['path']).is_absolute() or type(part.get('start')) not in (int,float)
                        or not last < part['start'] < c['room_span']):
                    raise ValueError('Invalid 3D animation interval.')
                last = part['start']
            if parts[0]['start'] != 0 or parts[0]['path'] != c['path']:
                raise ValueError('Invalid opening frame for 3D animation.')
        if 'room_fires' in c:
            import room_fire
            room_fire.validate(c)
        if 'fire_fit' in c:
            import behavior, fire_fit
            if c.get('layer') != 'prop' or c.get('prop') not in behavior.HEARTHS:
                raise ValueError('Only fireplaces can have a fire outline.')
            fire_fit.validate(c['fire_fit'])
        if 'eq' in c:equalizer.apply(c,c['eq'])
        for song in c.get('playlist') or []:
            if isinstance(song,dict) and 'eq' in song:equalizer.apply(song,song['eq'])
        if c.get('burn'):
            import behavior
            burn=c['burn']
            if (c.get('prop') not in behavior.HEARTHS or c.get('layer')!='prop'
                    or not isinstance(burn,dict) or burn.get('wood') not in behavior.FIREWOOD
                    or not .5<=c.get('speed',1)<=2):
                raise ValueError('Invalid fireplace settings.')
            if behavior.burn_times(burn)[-1]>43200.0005:
                raise ValueError('Fire schedule exceeds 12 hours.')
            for key in ('ignite','blaze','collapse','coals','cool'):
                burn[key]=float(burn[key])
    import scenery
    scenery.refresh_fits(p["clips"])
    import motion
    motion.validate(p)
    return p
TRACKS=['T1','V2','V1','A1','A2','A3','A4','A5']
def mixed(p):
    clips=[]
    for c in p['clips']:
        m=p['mix'].get(c['track'],{})
        clips.append({**c,'hidden':bool(c.get('hidden') or m.get('off')),
            'volume':min(2,c.get('volume',1)*m.get('level',1))})
    return {**p,'clips':clips}
