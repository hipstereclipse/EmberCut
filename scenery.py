"""Offline animated scenes. Stable IDs belong to clips, never to library order."""
from dataclasses import dataclass
import math
from uuid import uuid4
from pathlib import Path

ART = Path(__file__).resolve().parent / 'scenes'
SECONDS = 16
WEATHER = ('Clear', 'Snow', 'Rain', 'Fog', 'Blizzard', 'Storm')
PATTERNS = ('Twinkle', 'Waves', 'Chase')


@dataclass(frozen=True)
class Scene:
    index: int
    key: str
    name: str
    group: str
    primary: str
    secondary: str
    strength: float
    atmosphere: float
    weather: int = 0
    intensity: float = .55

    @property
    def fireplace(self):
        return self.index >= 15

    @property
    def windows(self):
        return self.fireplace or self.key == 'parlor'

    @property
    def path(self):
        return ART / (self.key + '.png')

    @property
    def lights(self):
        return self.group == 'Christmas' or self.key == 'noel'

    def clip(self):
        return dict(name=self.name, track='V1', start=0, duration=SECONDS, path=str(self.path),
                    scene=self.key, animation=settings({'scene': self.key}))


# These numeric IDs also select the native renderer's per-photograph geometry.
SCENES = (
    Scene(15, 'chalet', 'Glacier chalet', 'Fireplaces', '', '', 0, 0, 1, .72),
    Scene(16, 'noel', 'Christmas hearth', 'Fireplaces', 'Christmas lights', '', .68, 0, 1, .70),
    Scene(17, 'study', 'Rainy library', 'Fireplaces', '', '', 0, 0, 2, .73),
    Scene(18, 'adobe', 'Santa Fe sunset', 'Fireplaces', '', '', 0, 0),
    Scene(19, 'nordic', 'Birch hideaway', 'Fireplaces', '', '', 0, 0, 1, .41),
    Scene(20, 'inn', 'Old stone inn', 'Fireplaces', '', '', 0, 0, 3, .37),
    Scene(21, 'coast', 'Keeper’s cottage', 'Fireplaces', '', '', 0, 0, 2, .78),
    Scene(22, 'manor', 'Autumn château', 'Fireplaces', '', '', 0, 0, 3, .32),
    Scene(23, 'tea', 'Bamboo retreat', 'Fireplaces', '', '', 0, 0, 2, .62),
    Scene(24, 'loft', 'Manhattan loft', 'Fireplaces', '', '', 0, 0, 1, .52),
    Scene(25, 'keep', 'Castle great hall', 'Castles & fantasy', '', '', 0, 0, 1, .68),
    Scene(26, 'tower', 'Astronomer’s tower', 'Castles & fantasy', '', '', 0, 0),
    Scene(27, 'shire', 'Hillside burrow', 'Castles & fantasy', '', '', 0, 0, 2, .51),
    Scene(28, 'elven', 'Woodland palace', 'Castles & fantasy', '', '', 0, 0, 3, .24),
    Scene(34, 'winterhall', 'Dragon hall', 'Castles & fantasy', '', '', 0, 0, 1, .76),
    Scene(36, 'bedchamber', 'Highland castle', 'Castles & fantasy', '', '', 0, 0, 2, .54),
    Scene(29, 'penthouse', 'Manhattan penthouse', 'City & office', '', '', 0, 0, 1, .36),
    Scene(30, 'brownstone', 'Brooklyn brownstone', 'City & office', '', '', 0, 0, 2, .68),
    Scene(31, 'executive', 'Art Deco office', 'City & office', '', '', 0, 0, 2, .61),
    Scene(32, 'studio', 'Architect’s studio', 'City & office', '', '', 0, 0, 3, .33),
    Scene(33, 'captain', 'Captain’s quarters', 'Fireplaces', '', '', 0, 0, 5, .74),
    Scene(35, 'conservatory', 'Garden orangery', 'Fireplaces', '', '', 0, 0, 2, .58),
    Scene(8, 'highlands', 'Carpathian dawn', 'Forests', 'Tree sway', 'Valley mist', .68, .56),
    Scene(9, 'larches', 'Golden larches', 'Forests', 'Tree sway', 'Drifting pollen', .60, .30),
    Scene(10, 'redwoods', 'Redwood cathedral', 'Forests', 'Sunlit mist', 'Forest motes', .58, .58),
    Scene(11, 'fireflies', 'Firefly meadow', 'Forests', 'Fireflies', 'Ground mist', .72, .36),
    Scene(1, 'arches', 'Milky Way arch', 'Night skies', 'Star twinkle', 'Shooting stars', .72, .58),
    Scene(2, 'tarn', 'Starlit Rockies', 'Night skies', 'Star twinkle', 'Lake ripples', .72, .56),
    Scene(3, 'fjord', 'Midnight fjord', 'Night skies', 'Star twinkle', 'Aurora & water', .67, .70),
    Scene(4, 'parlor', 'Christmas Eve', 'Christmas', 'Tree lights', '', .72, 0, 1, .64),
    Scene(5, 'village', 'Advent square', 'Christmas', 'Festive lights', '', .67, 0, 1, .48),
    Scene(6, 'bulbs', 'Vintage lights', 'Christmas', 'String lights', '', .65, 0),
    Scene(7, 'solstice', 'Solstice fir', 'Christmas', 'Tree lights', '', .76, 0, 1, .62),
    Scene(12, 'lagoon', 'South Seas lagoon', 'Land & water', 'Wavelets', 'Sun glitter', .60, .55),
    Scene(13, 'garden', 'Kyoto in rain', 'Land & water', 'Pond ripples', '', .60, 0, 2, .51),
    Scene(14, 'dunes', 'Namib sunrise', 'Land & water', 'Sand haze', 'Blowing sand', .66, .52),
)
BY_NAME = {s.name: s for s in SCENES}
BY_KEY = {s.key: s for s in SCENES}


def spec_for(clip):
    key = clip.get('scene')
    return BY_KEY.get(key) if isinstance(key, str) else None


def settings(clip):
    """Only bounded numeric values cross into the native compositor."""
    scene = spec_for(clip)
    raw = clip.get('animation')
    raw = raw if isinstance(raw, dict) else {}

    def number(key, default, low=0, high=1):
        try:
            value = float(raw.get(key, default))
        except (TypeError, ValueError, OverflowError):
            return default
        return min(high, max(low, value)) if math.isfinite(value) else default

    view = raw.get('view')
    if not (scene and scene.windows and isinstance(view, str) and view):
        view = 'original'
    return dict(view=view, strength=number('strength', scene.strength) if scene and scene.primary else 0,
                weather=int(number('weather', scene.weather if scene else 0, 0, len(WEATHER)-1)),
                intensity=number('intensity', scene.intensity if scene else 0),
                atmosphere=number('atmosphere', scene.atmosphere) if scene and scene.secondary else 0,
                mode=int(number('mode', 0, 0, len(PATTERNS)-1)) if scene and scene.lights else 0,
                seed=int(number('seed', 73, 1, 65535)))


# Centre of the hearth, floor and size of the square fire plate, measured
# on a 640 × 360 proof. All four log animations share the same baseline.
@dataclass(frozen=True)
class Hearth:
    centre: float
    floor: float
    size: float
    wood: str
    sound: str
    skew: float = 0
    rotation: float = 0


HEARTHS = {
    'chalet': Hearth(209, 257, 294, 'oak', 'log-cabin-fire'),
    'noel': Hearth(319, 272, 287, 'birch', 'quiet-hearth'),
    'study': Hearth(496, 274, 278, 'tavern', 'fire-on-the-grate'),
    'adobe': Hearth(188, 275, 266, 'pine', 'carolina-pine'),
    'nordic': Hearth(484, 255, 300, 'birch', 'cabin-embers'),
    'inn': Hearth(313, 273, 443, 'oak', 'close-to-the-fire'),
    'coast': Hearth(203, 272, 310, 'tavern', 'brick-hearth'),
    'manor': Hearth(442, 298, 358, 'oak', 'aachen-fireside'),
    'tea': Hearth(241, 264, 280, 'embers', 'cast-iron-woodstove'),
    'loft': Hearth(189, 274, 305, 'pine', 'rolling-flame'),
    'keep': Hearth(122, 295, 214, 'pine', 'rolling-flame', .076),
    'tower': Hearth(543, 303, 191, 'oak', 'aachen-fireside', -.087),
    'shire': Hearth(446, 257, 221, 'birch', 'log-cabin-fire', -.038),
    'elven': Hearth(130, 286, 217, 'birch', 'quiet-hearth', .063),
    'penthouse': Hearth(555, 252, 182, 'oak', 'close-to-the-fire', -.097),
    'brownstone': Hearth(99, 327, 197, 'pine', 'brick-hearth', .115, -3),
    'executive': Hearth(500, 261, 190, 'tavern', 'fire-on-the-grate', -.048),
    'studio': Hearth(107, 237, 186, 'oak', 'cabin-embers', .052),
    'captain': Hearth(522, 308, 170, 'embers', 'cast-iron-woodstove', -.084),
    'winterhall': Hearth(324, 265, 232, 'pine', 'carolina-pine'),
    'conservatory': Hearth(148, 293, 253, 'birch', 'cabin-embers', .09),
    'bedchamber': Hearth(506, 264, 302, 'oak', 'log-cabin-fire', -.11, 2),
}


def placement(clip):
    scene = spec_for(clip)
    if not scene or not scene.fireplace:
        return {}
    box = HEARTHS[scene.key]
    x = box.centre/640
    direction = -1 if clip.get('mirror') else 1
    return dict(x=1-x if direction<0 else x, y=(box.floor-.30*box.size)/360, w=box.size/640,
                rotation=direction*box.rotation, skew=direction*box.skew)


def fireplace_project(clip, wood=None, decor=""):
    """Use the full recording so its loop closes with the fire and weather."""
    import props
    import util
    scene = spec_for(clip)
    box = HEARTHS[scene.key]
    sound = next(row for row in util.stock() if row['file'] == 'recordings/'+box.sound+'.flac')
    duration = sound['duration']
    p = util.baseproject(scene.name)
    p.update(media=[clip['path'], sound['path']],
             description='An animated hearth with a stereo fire recording. Created with AI-assisted room artwork.',
             tags='fireplace, ambience, fire sounds, '+scene.name)
    tag = uuid4().hex
    p['clips'] = [
        dict(clip, duration=duration, scene_id=tag),
        dict(track='A1', name=sound['name'], path=sound['path'], duration=duration, start=0, bed=True),
        dict(track='T1', name='Firebox insert', layer='prop', prop='inset', start=0, scene_id=tag,
             duration=duration, path=str(props.asset('inset')), wood=wood or box.wood,
             opacity=1., smoke='none', **placement(clip),
             firelight=dict(enabled=True, light=1.05, flicker=.61, radius=1.16,
                            shadows=.64, density=.09, sparks=.12, seed=289+scene.index))]
    if decor:
        set_decor(p['clips'][0], p['clips'], decor)
        p['media'].append(p['clips'][-1]['path'])
    return p


DECOR = {'': 'No extra décor', 'yule': 'Christmas', 'harvest': 'Thanksgiving',
         'halloween': 'Halloween', 'spring': 'Easter', 'midnight': 'New Year’s Eve',
         'rose': 'Valentine’s Day'}
# Shelf centre, y, span and angle in the same proof space as the hearth.
MANTELS = {
    'chalet': (207, 92, 277, 0), 'noel': (317, 89, 324, 0),
    'study': (498, 112, 225, -2), 'adobe': (485, 225, 202, 0),
    'nordic': (484, 62, 233, 0), 'inn': (311, 48, 305, 0),
    'coast': (203, 66, 259, 0), 'manor': (437, 122, 245, 0),
    'tea': (242, 91, 247, 0), 'loft': (188, 103, 228, 0),
    'keep': (123, 86, 185, 22), 'tower': (532, 100, 185, -21),
    'shire': (454, 100, 180, -7), 'elven': (131, 115, 154, 6),
    'penthouse': (549, 140, 140, -6), 'brownstone': (108, 120, 166, 7),
    'executive': (508, 103, 137, -4), 'studio': (105, 107, 137, 10),
    'captain': (517, 118, 169, -4), 'winterhall': (323, 104, 221, 0),
    'conservatory': (148, 85, 201, 12), 'bedchamber': (491, 64, 199, -18),
}


def decoration(clip, key):
    x, shelf, width, angle = MANTELS[clip['scene']]
    mirror = clip.get('mirror')
    return dict(track='T1', layer='image', name=DECOR[key]+' garland',
                start=clip['start'], duration=clip['duration'],
                path=str(ART/'decor'/(key+'.png')), decoration=key,
                scene_id=clip['scene_id'], opacity=.97, w=width/640,
                x=1-x/640 if mirror else x/640, y=(shelf-width*.065)/360,
                rotation=-angle if mirror else angle, skew=placement(clip)['skew'])


def room_layers(clip, layers):
    """Only edit layers owned by this placement, even in repeated rooms."""
    return [c for c in layers if clip.get('scene_id') and c.get('scene_id') == clip['scene_id']
            and c.get('track') == 'T1']


def set_decor(clip, layers, key):
    previous = next((c for c in room_layers(clip, layers) if c.get('decoration')), None)
    if previous:
        if not key:
            layers.remove(previous)
        elif key != previous['decoration']:
            new = decoration(clip, key)
            # Switching holidays retains hand-positioned decorations.
            previous.update({k: new[k] for k in ('name', 'path', 'decoration')})
    elif key:
        layers.append(decoration(clip, key))
