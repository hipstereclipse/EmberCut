"""Editable room documents. Coordinates are metres, +Z up and +Y north."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import struct

import exterior_views
import room_mantels
from room_models import MODELS, SHELVES, DECOR, FABRICS, UPHOLSTERED
from room_holidays import ELEVATIONS
import room_pillows
import room_throws
import room_sofas
from room_shelving import ARRANGEMENTS
import room_arrange
import room_balconies
import room_curves
import room_rugs
import room_stairs
import room_life
import room_sky
import room_surfaces

WOODS = {'original':'#976036', 'oak':'#b48755', 'walnut':'#70452b', 'ash':'#d9bf95',
         'ebony':'#352921', 'rosewood':'#773634', 'mahogany':'#85472b', 'driftwood':'#928a79',
         'cherry':'#a75b38', 'lacquer':'#461817', 'pine':'#cf9e60', 'maple':'#dfbb84'}
LOOKS = ('Neutral','Natural film','Amber print','Blue hour','Silver screen')
# Direct sun and diffuse sky at full strength. Keep the five original
# presets in native renderer order. Both renderers use the same lighting.
WEATHER_LIGHT = {
    'Clear': (1.,1.), 'Rain': (.34,.76), 'Snow': (.46,.95), 'Fog': (.12,.88),
    'Storm': (.04,.36), 'Hurricane': (.015,.23), 'Blizzard': (.07,.74),
    'Falling leaves': (.83,.94), 'Cherry blossoms': (.91,.98), 'Fireflies': (.02,.17),
}
WEATHER = tuple(WEATHER_LIGHT)
WEATHER_FIELDS = ('Hurricane','Blizzard','Falling leaves','Cherry blossoms','Fireflies')


def weather_light(room):
    sun, sky = WEATHER_LIGHT[room.get('weather','Clear')]
    amount = room.get('intensity',.6)
    direct,fill = 1-(1-sun)*amount, 1-(1-sky)*amount
    if (spec:=room_sky.preset(room)) and not spec.day:
        return direct*.035, fill*.34
    return direct,fill


def weather_field(room):
    return room.get('weather') in WEATHER_FIELDS and room.get('intensity',.6)>0


def weather_animated(room):
    """Petals, leaves and fireflies move unless the user switched motion off."""
    return room.get('weather_loop', True)


def outdoor_plate(room):
    return bool(room_sky.preset(room) or weather_field(room) or room.get('garden')
                or room_sky.framed(room['cameras'][room['active']]))


def outdoor_motion(room):
    return (room_sky.moving(room) or (weather_field(room) and weather_animated(room))
            or any(obj['state'] != 'still' for obj in room.get('garden', ())))


VIEWS = {'larches': 'Golden larches', 'highlands': 'Carpathian dawn',
         'garden': 'Kyoto in rain', 'lagoon': 'South Seas', 'fjord': 'Midnight fjord',
         'snowwood': 'Cabin in the pines', 'tarn': 'Starlit Rockies',
         'midtown': 'Midtown after dark', 'bellagio': 'Lake Como', 'redwoods': 'Redwoods',
         'skerries': 'Hebrides lighthouse', 'arches': 'Milky Way arch', 'dunes': 'Sunset dunes',
         **exterior_views.VIEWS}
FLOORS = {'oak': '#b07d54', 'walnut': '#79523a', 'marble': '#d1cabe', 'concrete': '#96918a',
          'parquet': '#ae7047', 'aged': '#613f2a', 'flagstone': '#857e72'}
SHAPES = {
    'Rectangle': [[0, 0], [7, 0], [7, 5.6], [0, 5.6]],
    'L-shaped': [[0, 0], [4.7, 0], [4.7, 1.1], [7, 1.1], [7, 5.6], [0, 5.6]],
    'Bay': [[0, 0], [7, 0], [7, 2.4], [7.8, 3.2], [7.8, 4.1], [7, 4.9], [7, 5.6], [0, 5.6]],
    'Chamfered': [[1, 0], [6, 0], [7, 1], [7, 4.6], [6, 5.6], [1, 5.6], [0, 4.6], [0, 1]],
}
OPENINGS = ('window', 'door', 'glassdoor', 'opening')


def area(poly):
    return .5 * sum(x*v - y*u for (x, y), (u, v) in zip(poly, poly[1:] + poly[:1]))


def contains(poly, x, y):
    inside = False
    for (a, b), (c, d) in zip(poly, poly[1:] + poly[:1]):
        if (b > y) != (d > y) and x < (c-a)*(y-b)/(d-b)+a:
            inside = not inside
    return inside


def validate_outline(poly):
    if not 3 <= len(poly) <= 80 or area(poly) < 1:
        raise ValueError('Keep at least 1 m² of floor and 3 to 80 corners.')

    def side(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

    edges = list(zip(poly, poly[1:] + poly[:1]))
    for i, (a, b) in enumerate(edges):
        if math.dist(a, b) < .25:
            raise ValueError('Walls must be at least 25 cm long.')
        prev = poly[i-1]
        if abs(side(prev, a, b)) < 1e-8 and sum((x-y)*(z-y) for x,y,z in zip(prev,a,b)) > 0:
            raise ValueError('Walls cannot double back.')
        for j, (c, d) in enumerate(edges[:i]):
            if j == i-1 or (i == len(poly)-1 and j == 0):
                continue
            if any(max(a[k], b[k]) < min(c[k], d[k]) or
                   max(c[k], d[k]) < min(a[k], b[k]) for k in range(2)):
                continue
            if side(a,b,c)*side(a,b,d) <= 0 and side(c,d,a)*side(c,d,b) <= 0:
                raise ValueError('Keep walls from crossing or touching.')


def project_wall(poly, x, y, width=0, edge=None, curves=None):
    """Nearest valid point for a fixture with an allowance for the frame."""
    best = None
    for i, ((ax, ay), (bx, by)) in enumerate(zip(poly, poly[1:] + poly[:1])):
        if (edge is not None and i != edge) or (curves and curves.get(str(i))):
            continue
        length = math.hypot(bx-ax, by-ay)
        pad = .05 + width/2
        if length < 2 * pad:
            continue
        u, v = (bx-ax)/length, (by-ay)/length
        t = max(pad, min(length-pad, (x-ax)*u + (y-ay)*v))
        px, py = ax+u*t, ay+v*t
        candidate = (math.hypot(x-px, y-py), i, px, py, math.degrees(math.atan2(-v, -u)))
        if best is None or candidate < best:
            best = candidate
    if best is None:
        raise ValueError('Choose a longer wall or reduce the width.')
    return best


def place(room, obj, x, y, edge=None):
    if obj['kind'] in OPENINGS:
        _, wall, x, y, angle = project_wall(room['outline'], x, y, obj['w'], edge, room.get('curves'))
        obj.update(wall=wall, angle=angle)
    obj.update(x=x, y=y)


def change_outline(room, poly, preserve_edges=False):
    validate_outline(poly)
    if not preserve_edges:
        room.pop('curves',None)
    room['outline'] = poly
    for obj in room['objects']:
        if not preserve_edges:
            obj.pop('bay',None)
        if obj['kind'] in OPENINGS:
            place(room, obj, obj['x'], obj['y'], obj['wall'] if preserve_edges else None)
    check_openings(room)


def check_openings(room):
    openings = [o for o in room['objects'] if o['kind'] in OPENINGS]
    for i, a in enumerate(openings):
        for b in openings[:i]:
            if (a['wall'] == b['wall'] and min(a['z']+a['h'], b['z']+b['h'])+.05 > max(a['z'], b['z'])
                    and math.hypot(a['x']-b['x'], a['y']-b['y']) < (a['w']+b['w'])/2+.05):
                raise ValueError('Leave 5 cm between window and door frames.')


def model(kind, x, y, angle=0, **options):
    name, _, w, d, h, color = MODELS[kind]
    if kind=='fireplace' and options.get('hearth_style') in room_mantels.STYLES:
        name = options['hearth_style']
        color = room_mantels.STYLES[name][0]
    z = {'window': .65, 'art': 1.25, 'mirror': 1.15, **ELEVATIONS}.get(kind, 0.)
    if kind in room_balconies.MODELS:
        z = (3.24 if kind=='balcony_twin' else room_stairs.RISE)-room_balconies.DECK
    obj = dict(kind=kind, name=name, w=w, d=d, h=h, x=x, y=y, z=z,
               color=color, angle=angle, wall=-1, power=1.)
    if kind in room_life.MODELS:
        obj.update(room_life.options(kind))
    if kind in room_sofas.MODELS:
        obj.update(room_sofas.THROWS.get(kind, {}))
        obj['textile'] = room_sofas.TEXTILES[kind]
    obj.update(options)
    return obj


def default_room(furnished=True):
    room = dict(version=1, name='Larch House', outline=[v[:] for v in SHAPES['Rectangle']],
                height=3.1, wall='#e0d7c5', floor='oak', outside='larches',
                ambient=1., sun=1.5, daylight=1., azimuth=200., altitude=17., warmth=.80,
                exposure=0., weather='Clear', intensity=.6, look='Natural film', grade=.75, objects=[], cameras=[
                    dict(name='Wide', x=2.1, y=.38, z=1.4, tx=3.45, ty=4.7, tz=1.22, lens=23.),
                    dict(name='Hearth', x=5.55, y=1.35, z=1.16, tx=3.3, ty=5.55, tz=1.18, lens=36., aperture=4)
                ], active=0)
    if furnished:
        room['objects'] = [
            model('window', 0, 3.35, w=3.3, h=2.18, z=.48),
            model('window', 1.38, 5.6, w=1.72, h=2.18, z=.48),
            model('door', 7, 1.65),
            model('curtains', .2, 3.35, 90, z=.014),
            model('fireplace', 3.72, 5.21),
            model('art', 3.72, 5.565, z=1.62, w=1.38, h=.92),
            model('shelf', 5.93, 5.38, w=1.57, h=2.62),
            model('rug', 3.46, 3.07, w=2.86, d=2.58),
            model('sofa', 5.55, 3.08, -90),
            model('chair', 2.05, 3.4, 62, color='#916349'),
            model('table', 3.85, 3., -8, z=.018),
            model('books', 3.64, 2.98, -12, z=.408),
            model('vase', 4.16, 3.05, z=.408),
            model('lamp', 5.02, 4.57), model('plant', .69, 4.85),
            model('side', 1.92, 2.47), model('candle', 1.92, 2.47, z=.51),
        ]
        for obj in room['objects']:
            place(room, obj, obj['x'], obj['y'])
        for child,base in ((11,10),(12,10),(16,15)):
            room['objects'][child]['support']=[base,0]
    return room_pillows.expand(room)


def glb_header(path):
    """Read only the JSON chunk. Reject remote or external resources."""
    path = Path(path)
    if path.suffix.lower() != '.glb' or not path.is_file():
        raise ValueError(f'Missing GLB model — {path.name}')
    length = path.stat().st_size
    if not 28 <= length <= 512*1024**2:
        raise ValueError('Choose a self-contained GLB up to 512 MB.')
    try:
        with path.open('rb') as src:
            magic, version, size, count, kind = struct.unpack('<4sIII4s', src.read(20))
            if ((magic, version, size, kind) != (b'glTF', 2, length, b'JSON')
                    or count % 4 or count > min(16*1024**2, length-28)):
                raise ValueError('Invalid GLB 2.0 file.')
            data = json.loads(src.read(count).decode('utf8'))
            n, chunk_type = struct.unpack('<I4s', src.read(8))
    except (struct.error, UnicodeError, json.JSONDecodeError, RecursionError) as ex:
        raise ValueError('Invalid GLB 2.0 file.') from ex
    if (chunk_type != b'BIN\0' or n % 4 or n+count+28 != length or
            not isinstance(data, dict) or not data.get('meshes')):
        raise ValueError('Choose a GLB with embedded mesh data.')
    for key in ('meshes', 'buffers', 'images', 'bufferViews'):
        values = data.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, dict) for v in values):
            raise ValueError('Invalid GLB resources.')
        if any('uri' in v for v in values):
            raise ValueError('Use a self-contained GLB with embedded images and buffers.')
    if len(data.get('buffers', [])) != 1:
        raise ValueError('The GLB needs one embedded buffer.')
    size = data['buffers'][0].get('byteLength')
    if type(size) is not int or not 0 < size <= n <= size+3:
        raise ValueError('Incorrect GLB buffer length.')
    for view in data.get('bufferViews', []):
        start, count_bytes = view.get('byteOffset', 0), view.get('byteLength')
        if (view.get('buffer') != 0 or type(start) is not int or type(count_bytes) is not int
                or start < 0 or count_bytes <= 0 or start+count_bytes > size):
            raise ValueError('Invalid GLB buffer view.')
    return data, count+28


def validate(room, files=False):
    """Validate a scene before displaying it or passing data to native code."""
    def number(v, lo, hi):
        if type(v) not in (float, int) or not lo <= v <= hi:
            raise ValueError(f'Expected a number from {lo} to {hi}.')
    def color(v):
        if not re.fullmatch('#[a-fA-F0-9]{6}', v):
            raise ValueError('Invalid finish color.')
    def name(d):
        if not isinstance(d['name'], str) or not 1 <= len(d['name'].strip()) <= 128:
            raise ValueError('Choose a name of up to 128 characters.')
    try:
        if room['version'] != 1 or room['outside'] not in VIEWS or room['floor'] not in FLOORS:
            raise ValueError('Unsupported room version, view or surface.')
        name(room)
        color(room['wall'])
        number(room['height'], 1.8, 36)
        if room.get('weather','Clear') not in WEATHER or room.get('look','Neutral') not in LOOKS:
            raise ValueError('Unknown weather or camera look.')
        number(room.get('fire_offset',0.),0,43200*4)
        if type(room.get('fire_loop',False))!=bool:
            raise ValueError('Invalid hearth animation option.')
        if type(room.get('weather_loop',False))!=bool:
            raise ValueError('Invalid weather animation option.')
        if type(room.get('model_motion',True))!=bool:
            raise ValueError('Invalid 3D animation option.')
        number(room.get('cue_offset',0.),0,43200*4)
        if room.get('yard','auto') not in room_life.GROUND:
            raise ValueError('Unknown outdoor ground.')
        room_sky.validate(room,number,color)
        if 'garden' in room:
            import room_garden
            room_garden.validate(room['garden'],number)
        number(room.get('grade',.75),0,1)
        number(room.get('intensity',.6),0,1)
        for key in ('sun','ambient','daylight'):
            number(room[key], 0, 3)
        number(room['warmth'], 0, 1)
        number(room['azimuth'], 0, 360)
        number(room['altitude'], 1, 89)
        number(room['exposure'], -5, 5)
        poly = room['outline']
        if not isinstance(poly, list) or not 3 <= len(poly) <= 80:
            raise ValueError('Choose a floor plan with 3 to 80 corners.')
        for x, y in poly:
            number(x, -100, 100)
            number(y, -100, 100)
        validate_outline(poly)
        room_curves.validate_curves(room)
        # The three pillows in a legacy sofa used to be part of one object.
        # Bound the input up front, then count only validated attachments below.
        if not isinstance(room['objects'], list) or len(room['objects']) > 4*500:
            raise ValueError('A room can have up to 500 objects.')
        paths = set()
        for obj in room['objects']:
            name(obj)
            color(obj['color'])
            kind = obj['kind']
            if kind == 'glb':
                if type(obj.get('is_sofa',False)) is not bool:
                    raise ValueError('Invalid sofa setting.')
                if not isinstance(obj.get('credit',''),str):
                    raise ValueError('Invalid model credit.')
                p = Path(obj['path'])
                if not p.is_absolute() or p.suffix.lower() != '.glb':
                    raise ValueError('A local GLB model is required.')
                if files and p not in paths:
                    glb_header(p)
                    paths.add(p)
            elif kind not in MODELS:
                raise ValueError('Unknown furniture model.')
            if kind in room_life.MODELS:
                room_life.validate(obj,number)
            for key, (label, choices) in DECOR.get(kind, {}).items():
                if key in obj and obj[key] not in choices:
                    raise ValueError(f'Invalid {label.lower()} option.')
            if kind in room_stairs.MODELS:
                number(obj['h'],room_stairs.GUARD+.6,40)
                if 'steps' in obj and (type(obj['steps'])!=int or not 8<=obj['steps']<=28):
                    raise ValueError('Choose 8 to 28 steps or automatic spacing.')
                for key in room_stairs.COLORS:
                    if key in obj:
                        color(obj[key])
            if kind in (*room_throws.SOFAS,'glb'):
                for key in room_throws.COLORS:
                    if key in obj:
                        color(obj[key])
            if kind in room_pillows.SEATS and obj.get('pillows','Original') not in room_throws.OPTIONS['pillows'][1]:
                raise ValueError('Invalid pillow arrangement.')
            if kind=='fireplace':
                for key in room_mantels.TINTS:
                    if key in obj:
                        color(obj[key])
            if kind=='rug' and 'rug_trim' in obj:
                color(obj['rug_trim'])
            if 'rug_outline' in obj:
                if kind!='rug':
                    raise ValueError('Only rugs have a rug outline.')
                room_rugs.validate_outline(obj['rug_outline'])
            if kind == 'pillow':
                if obj.get('pillow_style','Square') not in room_pillows.CUTS or obj.get('pattern','Solid') not in room_pillows.PATTERNS:
                    raise ValueError('Unknown pillow shape or pattern.')
                number(obj.get('incline',0),0,90)
                number(obj.get('tilt',0),-45,45)
                color(obj.get('trim',room_pillows.TRIM))
            if kind == 'glb':
                number(obj.get('seat_height',.52),.01,1.)
                if type(obj.get('loose_pillow',False))!=bool:
                    raise ValueError('Invalid pillow setting.')
            for key in ('x','y'):
                number(obj[key], -100, 100)
            number(obj['z'], 0, 40)
            number(obj.get('spin',0),-360,360)
            number(obj.get('taper',0),-.85,1.5)
            number(obj.get('lean',0),-3,3)
            rows=obj.get('shelves',0)
            if type(rows)!=int or not 0<=rows<=24 or type(obj.get('stocked',True))!=bool:
                raise ValueError('Invalid shelf settings.')
            if obj.get('textile','fabric') not in FABRICS:
                raise ValueError('Unknown upholstery.')
            if obj.get('finish','original') not in WOODS:
                raise ValueError('Unknown wood finish.')
            styles=obj.get('rows',[])
            if not isinstance(styles,list) or len(styles)>(rows or 6) or any(s not in ARRANGEMENTS for s in styles):
                raise ValueError('Unknown shelf arrangement.')
            if 'collection' in obj and obj['collection'] not in room_arrange.COLLECTIONS:
                raise ValueError('Unknown shelf collection.')
            if type(obj.get('seed',0))!=int or not 0<=obj.get('seed',0)<10000:
                raise ValueError('Invalid furniture variation.')
            if 'bay' in obj:
                bay=obj['bay']
                if (kind not in SHELVES or not isinstance(bay,list) or len(bay)!=3
                        or not all(type(i)==int for i in bay)
                        or not 0<=bay[0]<len(poly) or not 0<=bay[1]<bay[2]<=48):
                    raise ValueError('Invalid bookcase wall.')
            empty=obj.get('empty',[])
            if not isinstance(empty,list) or any(type(i)!=int or not 0<=i<(rows or 6) for i in empty):
                raise ValueError('Invalid empty shelf level.')
            for key in ('w','d','h'):
                number(obj[key], .001, 40)
            number(obj['power'], 0, 3)
            if 'fire' in obj:
                if kind not in ('fireplace','stove'):
                    raise ValueError('Choose a hearth for fire settings.')
                import room_fire_settings
                room_fire_settings.validate(obj['fire'])
            number(obj['angle'], -360, 360)
            if kind in OPENINGS:
                if type(obj['wall']) != int or obj['z']+obj['h'] > room['height']+.0001:
                    raise ValueError('Keep the opening below the ceiling.')
                distance, _, _, _, angle = project_wall(poly, obj['x'], obj['y'], obj['w'], obj['wall'],room.get('curves'))
                if distance > .0001 or abs((angle-obj['angle']+180)%360-180) > .001:
                    raise ValueError('Attach the opening to a wall.')
        check_openings(room)
        room_surfaces.validate(room['objects'])
        if len(room['objects']) > 500:
            included = {}
            for item in room['objects']:
                if item['kind']=='pillow' and 'support' in item:
                    index = item['support'][0]
                    if room['objects'][index]['kind'] in room_pillows.SEATS:
                        included[index] = min(3, included.get(index,0)+1)
            if len(room['objects'])-sum(included.values()) > 500:
                raise ValueError('A room can have up to 500 objects plus three pillows per built-in seat.')
        cameras = room['cameras']
        if (not isinstance(cameras, list) or not 1 <= len(cameras) <= 24
                or type(room['active']) != int or not 0 <= room['active'] < len(cameras)):
            raise ValueError('A room needs 1 to 24 cameras and an active shot.')
        for cam in cameras:
            name(cam)
            for key in ('x','y','tx','ty'):
                number(cam[key], -100, 100)
            for key in ('z','tz'):
                number(cam[key], 0, 40)
            number(cam['lens'], 10, 180)
            for key,bounds in room_sky.FRAMING.items():
                if key in cam:
                    number(cam[key], *bounds)
            if cam.get('aperture',0) not in (0,1.4,2,2.8,4,5.6,8,11,16):
                raise ValueError('Unknown camera aperture.')
            if math.hypot(cam['x']-cam['tx'], cam['y']-cam['ty']) < .05:
                raise ValueError('Move the camera target away from the lens.')
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise ValueError('Invalid or incomplete 3D room.') from exc
    return room


def editable(room, files=False):
    """Upgrade a private document copy only after checking its source values."""
    return validate(room_pillows.expand(validate(room, files=files)))


def library_room():
    """Two storeys of books, a glazed terrace and a furnished writing desk."""
    room=default_room(False)
    room.update(name='The Meridian Library',height=6.65,outline=[[0,0],[9.6,0],[9.6,8.4],[0,8.4]],
                curves={'0':1.4},floor='parquet',wall='#918f7b',outside='highlands',weather='Fog',
                intensity=.13,ambient=.64,daylight=.67,sun=1.55,azimuth=181,altitude=21,warmth=.74,
                cameras=[dict(name='Reading hall',x=3.56,y=-.12,z=1.83,tx=5.05,ty=6.3,tz=2.51,lens=20),
                         dict(name='Cartographer',x=4.,y=2.05,z=1.49,tx=4.88,ty=4.36,tz=1.01,lens=48,aperture=4),
                         dict(name='Upper stacks',x=7.04,y=6.95,z=4.64,tx=2.91,ty=3.75,tz=2.5,lens=26)])
    objects=room['objects']
    def add(kind,*args,**kwargs):
        obj=model(kind,*args,**kwargs)
        place(room,obj,obj['x'],obj['y'])
        objects.append(obj)
        return len(objects)-1
    for y in (2.35,6.04):
        add('window',0,y,w=2.84,z=.62,h=5.43)
    add('glassdoor',4.72,8.4,w=2.56,h=3.04)
    add('window',4.72,8.4,w=2.56,z=3.37,h=2.66)
    add('balcony',4.72,9.33,180,w=4.35)
    for i,x in enumerate((1.05,2.58,6.91,8.43)):
        add('shelf',x,8.16,w=1.5,d=.45,h=6.45,shelves=18,color=f'#{0x61341e+i%2:06x}')
    for y in (2.37,5.95):
        add('gallery',8.82,y,-90,z=3.25,d=1.55,w=3.58)
    for y in (1.55,3.32,5.09,6.86):
        for z in (0.,3.25):
            add('shelf',9.37,y,-90,z=z,w=1.72,d=.43,h=3.04,shelves=8,color=f'#{0x58331e+int(y)%2:06x}')
    add('ladder',6.57,7.55,0)
    add('blackboard',9.09,3.32,-90,z=1.28)
    add('rug',4.54,4.12,w=4.16,d=3.17,color='#80402e')
    desk=add('desk',4.55,4.31,-8,w=2.28,d=1.06,z=.018)
    for kind,u,v,a in [('globe',.65,.04,12),('atlas',-.16,-.14,14),('inkwell',.2,.22,-15),
                       ('tablelamp',-.83,.15,0)]:
        x,y=room_surfaces.world(objects[desk],u,v)
        k=add(kind,x,y,a)
        room_surfaces.attach(room,objects[k],desk,0,x,y,True)
    add('chair',3.74,5.33,14,color='#5e3d29')
    add('sofa',1.63,3.92,90,color='#2b594c')
    add('plant',.79,7.38,h=2.57)
    add('lamp',2.27,6.45)
    add('ladder',7.73,5.42,-90)
    for y in (3.12,6.2):
        add('pendant',3.1,y,z=4.95,h=1.7,d=.63,w=.63,power=1.1)
    book_wall(room,0)
    return validate(room_pillows.expand(room))


def edit_corner(room,poly,index,insert):
    """Reindex untouched curves after adding/removing a corner."""
    validate_outline(poly)
    curves={}
    n=len(room['outline'])
    for k,v in room.get('curves',{}).items():
        i=int(k)
        if i==(index-1)%n or (not insert and i==index):
            continue
        curves[str(i if i<index else i+(1 if insert else -1))]=v
    room.update(outline=poly,curves=curves)
    for obj in room['objects']:
        if 'bay' in obj:
            edge=obj['bay'][0]
            if edge==(index-1)%n or (not insert and edge==index):
                obj.pop('bay')
            elif edge>=index:
                obj['bay'][0]+=1 if insert else -1
        if obj['kind'] in OPENINGS:
            place(room,obj,obj['x'],obj['y'])


def book_wall(room,edge,depth=.42):
    """Fit bays to a straight or curved wall, measuring width at the shelf fronts."""
    if any(o['kind'] in OPENINGS and o['wall']==edge for o in room['objects']):
        raise ValueError('Choose a solid wall without doors or windows.')
    length=room_curves.length(room,edge)
    if length<.9:
        raise ValueError('Choose a wall at least 90 cm long.')
    count=max(1,min(48,round(length/1.52)))
    height=room['height']-.075
    if any(o.get('bay',[-1])[0]==edge for o in room['objects']):
        raise ValueError('This wall already has bookcases. Select a bay to change the run.')
    for i in range(count):
        room['objects'].append(model('shelf',d=depth,h=height,bay=[edge,i,count],seed=i+1,
                              **room_arrange.layout(room,edge,i,count,depth),
                              color=f'#{0x60361d+i%3:06x}',shelves=min(24,max(1,round(height/.36)))))


def archive_room():
    """A furnished example with an editable, curved run of Gothic bookcases."""
    from copy import deepcopy
    room=library_room()
    before=deepcopy(room)
    room.update(name='Grand Archive',wall='#8c8474',ambient=.76,daylight=.85,
                azimuth=195,altitude=18,warmth=.64,curves={'0':2.45})
    objects=room['objects']
    for i,obj in enumerate(objects):
        if obj['kind']=='shelf':
            design='gothic' if 'bay' in obj or obj['y']>8 else 'shelf'
            obj.update(kind=design,name=MODELS[design][0],finish='walnut',seed=i+1)
            room_arrange.set_collection(obj,('Rare books','Medieval scriptorium','Astronomer’s study',
                                              'Rare books','Collectors’ gallery')[i%5])
        elif obj['kind']=='desk':
            obj.update(kind='librarytable',name=MODELS['librarytable'][0],
                       finish='rosewood',h=MODELS['librarytable'][4])
        elif obj['kind']=='pendant':
            obj.update(x=4.8,w=.52,d=.52,h=1.25,z=5.4)
        elif obj['kind']=='ladder' and obj['y']>7:
            obj.update(x=7.65)
        elif obj['kind']=='lamp':
            # Stand beside the sofa, clear of the new full-height pillar.
            obj.update(x=1.89,y=5.57)
    for x in (2.05,7.43):
        for y in (1.22,6.65):
            objects.append(model('pillar',x,y,h=room['height'],w=.83,d=.83))
    objects.extend([model('armor',2.87,7.21,-23),model('armor',6.61,7.21,23),
                    model('clockcase',.93,.86,124),model('armillary',2.18,-.57,148,w=.86,d=.86,h=1.48)])
    room_arrange.fit_runs(room,before)
    room_surfaces.follow(room,before)
    room['cameras']=[
        dict(name='Great hall',x=4.59,y=-1.39,z=1.8,tx=4.83,ty=6.5,tz=2.39,lens=22),
        dict(name='Knight’s watch',x=4.85,y=4.91,z=1.42,tx=2.97,ty=7.28,tz=1.29,lens=38,aperture=2.8),
        dict(name='Rotunda',x=5.86,y=5.9,z=3.8,tx=4.21,ty=-.4,tz=2.21,lens=21)]
    return validate(room)
