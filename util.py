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
    return [{**r,'path':str(LIB/r['file'])} for r in rows if (LIB/r['file']).is_file()]
def savejson(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)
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
    import behavior
    p=baseproject()
    raw=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(raw,dict) or not isinstance(raw.get('clips'),list):raise ValueError('Select an Embercut project.')
    p.update(raw)
    # Only the bundled examples have paths relative to their project folder.
    # Normal user projects keep their original absolute-path validation.
    if Path(path).resolve().parent == EXAMPLE:
        import scenery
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
    if not 32<=int(p['width'])<=8192 or not 32<=int(p['height'])<=8192 or not 1<=int(p['fps'])<=60:raise ValueError('Invalid video settings')
    for c in p['clips']:
        if c['track'] not in TRACKS or not (0<=c['start']<=43200 and 0<c['duration']<=43200):raise ValueError('Invalid timeline clip')
        if c.get('layer') and (c['track']!='T1' or c['layer'] not in ('prop','text','image')):
            raise ValueError('Invalid scene layer.')
        if (c['track']!='T1' or c.get('layer')) and not Path(c.get('path','')).is_absolute():raise ValueError('A local media file is required.')
        if 'room3d' in c:
            import room_data
            if c['track'] not in ('V1','V2'):
                raise ValueError('A 3D shot needs a video track.')
            room_data.validate(c['room3d'])
        if 'eq' in c:equalizer.apply(c,c['eq'])
        for song in c.get('playlist') or []:
            if isinstance(song,dict) and 'eq' in song:equalizer.apply(song,song['eq'])
        if c.get('burn'):
            burn=c['burn']
            if (c.get('prop') not in behavior.HEARTHS or c.get('layer')!='prop'
                    or not isinstance(burn,dict) or burn.get('wood') not in behavior.FIREWOOD
                    or not .5<=c.get('speed',1)<=2):
                raise ValueError('Invalid fireplace settings.')
            if behavior.burn_times(burn)[-1]>43200.0005:
                raise ValueError('Fire schedule exceeds 12 hours.')
            for key in ('ignite','blaze','collapse','coals','cool'):
                burn[key]=float(burn[key])
    return p
TRACKS=['T1','V2','V1','A1','A2','A3','A4','A5']
def mixed(p):
    clips=[]
    for c in p['clips']:
        m=p['mix'].get(c['track'],{})
        clips.append({**c,'hidden':bool(c.get('hidden') or m.get('off')),
            'volume':min(2,c.get('volume',1)*m.get('level',1))})
    return {**p,'clips':clips}
