"""Offline animated scenes. Stable IDs belong to clips, never to library order."""
from dataclasses import dataclass
from functools import lru_cache
import math
from uuid import uuid4
from pathlib import Path

try:
    from .mantel_fits import FITS, PREVIOUS_FITS
    from . import aurora_palette
except ImportError:
    from mantel_fits import FITS, PREVIOUS_FITS
    import aurora_palette

ART = Path(__file__).resolve().parent / 'scenes'
SECONDS = 16
# Saved scenes store the index. Append new kinds only (weather_scene.hpp).
WEATHER = ('Clear', 'Snow', 'Rain', 'Fog', 'Blizzard', 'Storm', 'Drizzle', 'Sleet', 'Hail',
           'Dust motes', 'Fireflies', 'Falling leaves', 'Petals')
# Outside stays behind the glass. In the room fills the picture behind traced
# foreground shapes. In front passes over everything in the picture.
WEATHER_DEPTHS = ('Outside', 'In the room', 'In front')
MAX_WEATHER = 4
AURORAS = aurora_palette.NAMES
PATTERNS = ('Twinkle', 'Waves', 'Chase')
TUB_FINISHES = ('Original', 'Pearl', 'Graphite', 'Bronze')
WATER_TINTS = ('Clear', 'Lagoon', 'Mineral', 'Rose')
BUBBLE_STYLES = ('Effervescence', 'Foam', 'Spa jets')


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
    keywords: str = ''
    tub: str = ''

    @property
    def fireplace(self):
        return self.key in HEARTHS

    @property
    def kitchen(self):
        return self.group == 'Kitchens'

    @property
    def estate(self):
        return self.kitchen or bool(self.tub)

    @property
    def windows(self):
        return self.fireplace or self.key == 'parlor' or self.estate

    @property
    def path(self):
        return ART / (self.key + '.png')

    @property
    def lights(self):
        return self.group == 'Christmas' or self.key == 'noel'

    @property
    def uses_seed(self):
        return bool(self.primary) and self.key not in ('lagoon', 'bellagio', 'skerries')

    def clip(self):
        return dict(name=self.name, track='V1', start=0, duration=SECONDS, path=str(self.path),
                    scene=self.key, animation=settings({'scene': self.key}))


_ESTATE = 'private estate luxury scenic view interior stone '
_KITCHEN = _ESTATE + 'cooking island hot drink mug cup steam '
_BATH = _ESTATE + 'spa soaking baths bathtubs bubbles foam jets steam '

# These numeric IDs also select the native renderer's per-photograph geometry.
SCENES = (
    Scene(15, 'chalet', 'Glacier chalet', 'Cabins & retreats', '', '', 0, 0, 1, .72),
    Scene(16, 'noel', 'Christmas hearth', 'Cabins & retreats', 'Christmas lights', '', .68, 0, 1, .70),
    Scene(17, 'study', 'Rainy library', 'City & office', '', '', 0, 0, 2, .73),
    Scene(18, 'adobe', 'Santa Fe sunset', 'Cabins & retreats', '', '', 0, 0),
    Scene(19, 'nordic', 'Birch hideaway', 'Cabins & retreats', '', '', 0, 0, 1, .41),
    Scene(20, 'inn', 'Old stone inn', 'Cabins & retreats', '', '', 0, 0, 3, .37),
    Scene(21, 'coast', 'Keeper’s cottage', 'Cabins & retreats', '', '', 0, 0, 2, .78),
    Scene(22, 'manor', 'Autumn château', 'Cabins & retreats', '', '', 0, 0, 3, .32),
    Scene(23, 'tea', 'Bamboo retreat', 'Cabins & retreats', '', '', 0, 0, 2, .62),
    Scene(24, 'loft', 'Manhattan loft', 'City & office', '', '', 0, 0, 1, .52),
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
    Scene(33, 'captain', 'Captain’s quarters', 'Cabins & retreats', '', '', 0, 0, 5, .74),
    Scene(35, 'conservatory', 'Garden orangery', 'Cabins & retreats', '', '', 0, 0, 2, .58),
    Scene(37, 'crofter', 'Hebrides fireside', 'Close to the fire', '', '', 0, 0, 2, .54),
    Scene(38, 'linen', 'Provence morning', 'Close to the fire', '', '', 0, 0),
    Scene(39, 'ryokan', 'Autumn ryokan', 'Cabins & retreats', '', '', 0, 0, 2, .59),
    Scene(40, 'mariner', 'Fjord boathouse', 'Close to the fire', '', '', 0, 0, 1, .45),
    Scene(41, 'piano', 'Central Park piano', 'City & office', '', '', 0, 0, 1, .64),
    Scene(42, 'newsroom', 'City desk at midnight', 'City & office', '', '', 0, 0, 2, .77),
    Scene(43, 'chapel', 'Stone monastery', 'Close to the fire', '', '', 0, 0),
    Scene(44, 'dungeon', 'Castle guardroom', 'Castles & fantasy', '', '', 0, 0, 5, .58),
    Scene(45, 'observatory', 'Prague attic', 'City & office', '', '', 0, 0, 1, .58),
    Scene(46, 'jardin', 'Marrakesh riad', 'Close to the fire', '', '', 0, 0),
    Scene(47, 'desert', 'Joshua Tree', 'Close to the fire', '', '', 0, 0),
    Scene(48, 'bakery', 'Tyrolean kitchen', 'Close to the fire', '', '', 0, 0, 1, .56),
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
    Scene(49, 'midtown', 'Midtown after dark', 'City & countryside', 'City lights', '', .73, 0, 1, .27),
    Scene(50, 'montmartre', 'Paris rooftops', 'City & countryside', 'City lights', '', .71, 0, 2, .42),
    Scene(51, 'citadel', 'Bavarian citadel', 'City & countryside', 'Valley fog', '', .61, 0),
    Scene(52, 'snowwood', 'Cabin in the pines', 'City & countryside', 'Forest mist', '', .44, 0, 1, .67),
    Scene(53, 'skerries', 'Hebrides lighthouse', 'Land & water', 'Sea swell', 'Beacon', .78, .78, 2, .44),
    Scene(54, 'bellagio', 'Lake Como', 'Land & water', 'Wavelets', 'Sun glitter', .61, .33),
    Scene(55, 'atrium', 'Glasshouse lounge', 'Wide rooms', '', '', 0, 0, 0, .36),
    Scene(56, 'libraryhall', 'Oxford gallery', 'Wide rooms', '', '', 0, 0, 1, .35),
    Scene(57, 'fjordlodge', 'Fjord great room', 'Wide rooms', '', '', 0, 0, 1, .45),
    Scene(58, 'palazzo', 'Lake Como salon', 'Wide rooms', '', '', 0, 0, 0, .25),
    Scene(59, 'aerie', 'Manhattan sky lounge', 'Wide rooms', '', '', 0, 0, 2, .38),
    Scene(60, 'kyotohall', 'Kyoto maple hall', 'Wide rooms', '', '', 0, 0, 3, .24),
    Scene(61, 'hacienda', 'Sonoran hacienda', 'Wide rooms', '', '', 0, 0, 0, .21),
    Scene(62, 'longhall', 'Highland banquet hall', 'Wide rooms', '', '', 0, 0, 3, .37),
    Scene(63, 'boathouse', 'Cape Cod boathouse', 'Wide rooms', '', '', 0, 0, 0, .24),
    Scene(64, 'musicroom', 'Paris music room', 'Wide rooms', '', '', 0, 0, 2, .42),
    Scene(65, 'riad', 'Atlas garden riad', 'Wide rooms', '', '', 0, 0, 0, .3),
    Scene(66, 'snowbarn', 'Moonlit mountain barn', 'Wide rooms', '', '', 0, 0, 1, .55),
    Scene(67, 'comokitchen', 'Lake Como kitchen', 'Kitchens', 'Steam', '', .35, 0,
          keywords=_KITCHEN + 'Italian villa Italy Calacatta marble olive lemon walnut brass arch cypress coffee'),
    Scene(68, 'comobath', 'The marble oval', 'Bathrooms', 'Water ripples', 'Bubbles', .65, .27,
          keywords=_BATH + 'Italian villa Italy Lake Como carved Calacatta freestanding brass arch cypress',
          tub='Fluted marble oval'),
    Scene(69, 'alpinekitchen', 'Alpine kitchen', 'Kitchens', 'Steam', '', .35, 0, 1, .42,
          keywords=_KITCHEN + 'Swiss Alps Switzerland Matterhorn mountain chalet winter soapstone granite bread coffee'),
    Scene(70, 'alpinebath', 'Copper in the Alps', 'Bathrooms', 'Water ripples', 'Bubbles', .65, .27, 1, .42,
          keywords=_BATH + 'Swiss alpine Switzerland Matterhorn mountain chalet winter freestanding',
          tub='Hammered copper slipper'),
    Scene(71, 'surkitchen', 'Big Sur kitchen', 'Kitchens', 'Steam', '', .35, 0,
          keywords=_KITCHEN + 'California Pacific ocean coast sea cliffs walnut granite cypress coffee'),
    Scene(72, 'surbath', 'Pacific stone bath', 'Bathrooms', 'Water ripples', 'Bubbles', .65, .27,
          keywords=_BATH + 'Big Sur California ocean coast sea cliffs sunset sculptural freestanding',
          tub='Carved travertine bowl'),
    Scene(73, 'kyotokitchen', 'Kyoto kitchen', 'Kitchens', 'Steam', '', .35, 0, 2, .31,
          keywords=_KITCHEN + 'Japanese maple autumn garden hinoki wood tea pond fall leaves'),
    Scene(74, 'kyotobath', 'Maple garden ofuro', 'Bathrooms', 'Water ripples', 'Bubbles', .65, .15, 2, .31,
          keywords=_BATH + 'Kyoto Japanese autumn fall leaves pond wood cypress deep',
          tub='Round hinoki ofuro'),
    Scene(75, 'pariskitchen', 'Paris kitchen', 'Kitchens', 'Steam', '', .35, 0,
          keywords=_KITCHEN + 'French France city skyline Eiffel Tower dusk marble gold copper croissant coffee'),
    Scene(76, 'parisbath', 'Paris clawfoot bath', 'Bathrooms', 'Water ripples', 'Bubbles', .65, .27,
          keywords=_BATH + 'French France city skyline Eiffel Tower dusk blue hour marble gold freestanding claw foot',
          tub='Enamel clawfoot'),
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

    def number(key, default, low=0, high=1, source=raw):
        try:
            value = float(source.get(key, default))
        except (TypeError, ValueError, OverflowError):
            return default
        return min(high, max(low, value)) if math.isfinite(value) else default

    view = raw.get('view')
    if not (scene and scene.windows and isinstance(view, str) and view):
        view = 'original'
    data = dict(view=view, strength=number('strength', scene.strength, 0, 1.5 if scene.kitchen else 1)
                if scene and scene.primary else 0,
                weather=int(number('weather', scene.weather if scene else 0, 0, len(WEATHER)-1)),
                intensity=number('intensity', scene.intensity if scene else 0),
                atmosphere=number('atmosphere', scene.atmosphere) if scene and scene.secondary else 0,
                mode=int(number('mode', 0, 0, len(PATTERNS)-1)) if scene and scene.lights else 0,
                seed=int(number('seed', 73, 1, 65535)))
    # Extra keys only when used, so older scenes keep their exact settings.
    depth = int(number('weather_depth', 0, 0, len(WEATHER_DEPTHS)-1))
    wind = round(number('weather_wind', 0, -1, 1), 3)
    if depth:
        data['weather_depth'] = depth
    if wind:
        data['weather_wind'] = wind
    extra = []
    more = raw.get('weather_layers')
    for item in more if isinstance(more, list) else ():
        if len(extra) >= MAX_WEATHER-1:
            break
        if not isinstance(item, dict):
            continue
        kind = int(number('weather', 0, 0, len(WEATHER)-1, item))
        if kind:
            extra.append(dict(weather=kind, intensity=number('intensity', .55, 0, 1, item),
                              depth=int(number('depth', 0, 0, len(WEATHER_DEPTHS)-1, item)),
                              wind=round(number('wind', 0, -1, 1, item), 3)))
    if extra:
        data['weather_layers'] = extra
    if scene and scene.tub:
        data.update(tub_finish=int(number('tub_finish', 0, 0, len(TUB_FINISHES)-1)),
                    water_tint=int(number('water_tint', 0, 0, len(WATER_TINTS)-1)),
                    bubble_style=int(number('bubble_style', 0, 0, len(BUBBLE_STYLES)-1)),
                    steam=number('steam', .22, 0, 1.5), reflection=number('reflection', .66))
    if scene and scene.estate:
        data['steam_seconds'] = number('steam_seconds', 0., 0., 43200.)
    if scene and scene.windows:
        data.update(aurora=int(number('aurora', 0, 0, len(AURORAS)-1)),
                    aurora_strength=number('aurora_strength', .72))
        if data['aurora'] == aurora_palette.CUSTOM_INDEX:
            data['aurora_colors'] = aurora_palette.spec(data['aurora'], raw.get('aurora_colors'))
        if view != 'original':
            for key, default, low, high in (('view_zoom', 1, 1, 4), ('view_x', 0, -1, 1), ('view_y', 0, -1, 1)):
                value = number(key, default, low, high)
                if value != default:
                    data[key] = value
    return data


def weather_layers(settings):
    """Every layer as [kind, amount, depth, wind]. The first is the scene's own
    weather, which timeline cues can animate."""
    return [[int(settings.get('weather', 0)), float(settings.get('intensity', 0)),
             int(settings.get('weather_depth', 0)), float(settings.get('weather_wind', 0))],
            *([int(x['weather']), float(x['intensity']), int(x['depth']), float(x['wind'])]
              for x in settings.get('weather_layers', ()))]


def weather_active(settings):
    return any(kind and amount for kind, amount, _, _ in weather_layers(settings))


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
    'shire': Hearth(450, 257, 221, 'birch', 'log-cabin-fire', -.038),
    'elven': Hearth(130, 286, 217, 'birch', 'quiet-hearth', .063),
    'penthouse': Hearth(555, 252, 182, 'oak', 'close-to-the-fire', -.097),
    'brownstone': Hearth(99, 327, 197, 'pine', 'brick-hearth', .115, -3),
    'executive': Hearth(500, 261, 190, 'tavern', 'fire-on-the-grate', -.048),
    'studio': Hearth(107, 237, 186, 'oak', 'cabin-embers', .052),
    'captain': Hearth(522, 308, 170, 'embers', 'cast-iron-woodstove', -.084),
    'winterhall': Hearth(324, 265, 232, 'pine', 'carolina-pine'),
    'conservatory': Hearth(148, 293, 253, 'birch', 'cabin-embers', .09),
    'crofter': Hearth(209, 288, 442, 'oak', 'close-to-the-fire', .061),
    'linen': Hearth(519, 274, 353, 'birch', 'quiet-hearth', -.034),
    'ryokan': Hearth(89, 267, 248, 'oak', 'cabin-embers', .073),
    'mariner': Hearth(428, 302, 364, 'birch', 'brick-hearth', -.102, 2),
    'piano': Hearth(493, 292, 316, 'oak', 'aachen-fireside', -.085),
    'newsroom': Hearth(159, 296, 258, 'pine', 'rolling-flame', .11, -3),
    'chapel': Hearth(435, 304, 283, 'oak', 'log-cabin-fire', -.012),
    'dungeon': Hearth(202, 295, 431, 'birch', 'close-to-the-fire', -.02),
    'observatory': Hearth(490, 267, 329, 'pine', 'carolina-pine', -.084),
    'jardin': Hearth(138, 301, 357, 'oak', 'log-cabin-fire', .085),
    'desert': Hearth(520, 232, 343, 'birch', 'cabin-embers', -.055),
    'bakery': Hearth(153, 252, 410, 'pine', 'rolling-flame', .055),
    'bedchamber': Hearth(506, 264, 302, 'oak', 'log-cabin-fire', -.11, 2),
    'atrium': Hearth(225, 254, 81, 'birch', 'aachen-fireside'),
    'libraryhall': Hearth(491.5, 247, 101, 'oak', 'quiet-hearth', -.04, 3),
    'fjordlodge': Hearth(168, 236, 69, 'pine', 'log-cabin-fire', .036, -2),
    'palazzo': Hearth(425.5, 241, 99, 'pine', 'log-cabin-fire'),
    'aerie': Hearth(480.5, 232.5, 104, 'oak', 'aachen-fireside', -.022, .5),
    'kyotohall': Hearth(191, 240, 87, 'embers', 'quiet-hearth', .038, -.75),
    'hacienda': Hearth(424, 218.5, 101, 'pine', 'carolina-pine'),
    'longhall': Hearth(254.5, 240.5, 103, 'oak', 'close-to-the-fire'),
    'boathouse': Hearth(174.5, 221, 113, 'birch', 'quiet-hearth', .058, -1),
    'musicroom': Hearth(545, 241.5, 67, 'birch', 'quiet-hearth', -.10, 5.5),
    'riad': Hearth(224, 234, 113, 'birch', 'brick-hearth'),
    'snowbarn': Hearth(449, 209, 111, 'oak', 'log-cabin-fire', -.015),
}


WINDOW_IDS = frozenset(scene.index for scene in SCENES if scene.windows)


# Fire inserts are sized to the opening alone. For tall carved chimney
# breasts and low, broad lintels, a complete surround needs its own fit.
# Centre, hearth floor, square size, skew and rotation in 640 × 360 space.
_SURROUNDS = {
    'inn': (312, 276, 362, 0, 0),
    'keep': (116, 298, 327, .115, 5),
    'tower': (536, 305, 330, -.112, -4),
    'shire': (448, 257, 253, -.052, -1),
    'elven': (126, 288, 290, .073, 1),
    'brownstone': (96, 325, 317, .105, -3),
    'executive': (502, 262, 235, -.049, 0),
    'captain': (519, 308, 292, -.059, 1),
    'conservatory': (140, 294, 322, .10, 1),
    'crofter': (209, 291, 365, .064, 0),
    'newsroom': (156, 296, 389, .108, -1),
    'dungeon': (201, 296, 369, -.02, 0),
    'bakery': (146, 255, 347, .06, 0),
    'libraryhall': (491, 247, 123, -.057, 1),
    'aerie': (481, 232, 122, -.023, .5),
    'boathouse': (173, 220, 133, .056, -1),
    'musicroom': (545, 241, 97, -.086, 4),
    'riad': (222, 234, 134, 0, 0),
    'snowbarn': (448, 209, 138, -.015, 0),
}


def variant(key, prop):
    # Only registered built-in keys can select a local room plate.
    if prop in FITS.get(key, {}):
        path = ART/'mantels'/f'{key}-{prop}.png'
        if path.is_file():
            return path


def _old_box(key):
    box = HEARTHS[key]
    if key in _SURROUNDS:
        x, floor, size, skew, rotation = _SURROUNDS[key]
        return Hearth(x, floor, size, box.wood, box.sound, skew, rotation)
    return box


def _matches_pose(layer, pose):
    return all(math.isclose(layer.get(k, 0), v, abs_tol=1e-6) for k, v in pose.items())


def fit_mantel(base, fire, choice, layers=()):
    """Follow a preset's masonry while preserving any hand-positioned layer."""
    current = fire.get('prop')
    if not base or current == choice:
        return
    previous = placement(base, current)
    if previous and _matches_pose(fire, previous):
        fire.update(placement(base, choice))
        for item in room_layers(base, layers):
            if item.get('decoration') and _matches_pose(item, shelf_pose(base, current)):
                item.update(shelf_pose(base, choice))


# Clear the lintel at the top of a pine flare. These values keep the
# stack on its sill. HEARTHS still describes the previous factory pose
# for reopening older projects without touching hand-placed inserts.
_INSERT_FITS = {
    'tower': (539, 301, 181),
    'observatory': (474, 266, 300), 'jardin': (135, 301, 326),
    'chalet': (209, 257, 264), 'manor': (442, 298, 330),
    'loft': (189, 274, 280), 'nordic': (484, 255, 277),
    'atrium': (225, 254, 75), 'fjordlodge': (168, 236, 62),
    'palazzo': (425.5, 241, 88), 'aerie': (480.5, 232.5, 86),
    'kyotohall': (191, 240, 65), 'hacienda': (424, 218.5, 84),
    'longhall': (254.5, 240.5, 83), 'boathouse': (174.5, 221, 103),
    'riad': (224, 234, 99), 'snowbarn': (449, 209, 94),
}


_FIRST_INSERTS = _INSERT_FITS.copy()
_INSERT_FITS.update({
    'observatory': (466, 268, 270), 'jardin': (126, 302, 271),
    'tea': (241, 264, 241), 'coast': (203, 272, 268),
    'noel': (319, 272, 256), 'linen': (523, 274, 264),
    'winterhall': (324, 265, 206), 'loft': (189, 274, 260),
    'tower': (542, 301, 169), 'keep': (116, 295, 187),
    'chalet': (209, 257, 256), 'study': (493, 274, 261),
    'adobe': (188, 275, 247), 'nordic': (484, 255, 261),
    'manor': (442, 298, 306), 'desert': (520, 232, 316),
    'atrium': (225, 254, 70), 'fjordlodge': (168, 236, 57),
    'palazzo': (424, 241, 83), 'aerie': (480.5, 232.5, 78),
    'kyotohall': (191, 240, 62), 'hacienda': (424, 218.5, 78),
    'longhall': (254.5, 240.5, 79), 'boathouse': (174.5, 221, 97),
    'riad': (224, 234, 93), 'snowbarn': (449, 209, 90),
    'elven': (130, 286, 191),
    'brownstone': (99, 327, 183), 'studio': (107, 237, 173),
    'executive': (498, 261, 182), 'conservatory': (150, 293, 239),
    'crofter': (216, 288, 424), 'bedchamber': (508, 264, 268),
    'libraryhall': (492, 247, 90), 'musicroom': (544, 241.5, 63),
    'shire': (450, 257, 193), 'captain': (521, 308, 157),
    'ryokan': (95, 267, 238), 'mariner': (422, 302, 353),
    'piano': (490, 292, 302), 'chapel': (432, 304, 267),
})

# Perspective across the inset image and its roll are measured together.
# These close side views have a visibly sloped stone threshold.
_FIRE_ANGLES = {'observatory': (-.12, 2), 'jardin': (.118, -2)}


def placement(clip, prop='inset'):
    scene = spec_for(clip)
    if not scene or not scene.fireplace:
        return {}
    box = HEARTHS[scene.key]
    fit = (_INSERT_FITS.get(scene.key) if prop == 'inset' else
           FITS[scene.key][prop] if variant(scene.key, prop) else None)
    if fit:
        x, floor, size = fit
        skew, rotation = _FIRE_ANGLES.get(scene.key, (box.skew, box.rotation))
        box = Hearth(x, floor, size, box.wood, box.sound, skew, rotation)
    elif prop != 'inset':
        box = _old_box(scene.key)
    return _pose(clip, box)


def _pose(clip, box):
    x = box.centre/640
    direction = -1 if clip.get('mirror') else 1
    return dict(x=1-x if direction<0 else x, y=(box.floor-.30*box.size)/360, w=box.size/640,
                rotation=direction*box.rotation, skew=direction*box.skew)


@lru_cache(maxsize=1)
def _recordings():
    import util
    return {r['file']: r for r in util.stock() if r['file'].startswith('recordings/')}


def fireplace_project(clip, wood=None, decor=""):
    """Use the full recording so its loop closes with the fire and weather."""
    import props
    import util
    scene = spec_for(clip)
    box = HEARTHS[scene.key]
    sound = _recordings()['recordings/'+box.sound+'.flac']
    duration = sound['duration']
    p = util.baseproject(scene.name)
    p.update(media=[clip['path'], sound['path']],
             description='An animated hearth with a stereo fire recording. Created with AI-assisted room artwork.',
             tags='fireplace, ambience, fire sounds, '+scene.name)
    tag = uuid4().hex
    p['clips'] = [
        dict(clip, duration=duration, scene_id=tag),
        dict(track='A1', name=sound['name'], path=sound['path'], duration=duration, start=0,
             bed=True, muted=wood == 'empty'),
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
    'nordic': (484, 62, 233, 0), 'inn': (311, 58, 277, 0),
    'coast': (203, 66, 259, 0), 'manor': (437, 122, 245, 0),
    'tea': (242, 91, 247, 0), 'loft': (188, 103, 228, 0),
    'keep': (123, 86, 185, 22), 'tower': (532, 100, 185, -21),
    'shire': (454, 100, 180, -7), 'elven': (131, 115, 154, 6),
    'penthouse': (549, 140, 140, -6), 'brownstone': (108, 120, 166, 7),
    'executive': (508, 103, 137, -4), 'studio': (105, 107, 137, 10),
    'captain': (517, 118, 169, -4), 'winterhall': (323, 104, 221, 0),
    'crofter': (216, 46, 205, 5), 'linen': (510, 73, 214, -5),
    'ryokan': (96, 116, 168, 8), 'mariner': (403, 57, 188, -13),
    'piano': (500, 80, 230, -6), 'newsroom': (207, 45, 160, 8),
    'chapel': (435, 136, 226, 0), 'dungeon': (202, 54, 232, 2),
    'observatory': (483, 67, 230, -8), 'jardin': (134, 51, 197, 4),
    'desert': (518, 83, 170, -10), 'bakery': (545, 205, 166, 0),
    'conservatory': (148, 85, 201, 12), 'bedchamber': (491, 64, 199, -18),
    'atrium': (224, 205, 76, 0),
    'libraryhall': (489, 167, 83, -6),
    'fjordlodge': (167, 191, 72, 3),
    'palazzo': (426, 186, 86, 0),
    'aerie': (481, 179, 94, -2),
    'kyotohall': (189, 202, 71, 2),
    'hacienda': (425, 163, 99, 0),
    'longhall': (254, 181, 92, 0),
    'boathouse': (173, 140, 111, 4),
    'musicroom': (545, 182, 74, -2.5),
    'riad': (221, 160, 114, 0),
    'snowbarn': (447, 149, 121, -1.5),
}


def shelf_pose(clip, prop):
    fire = placement(clip, prop)
    if prop != 'inset' and not variant(clip['scene'], prop):
        return _replacement_shelf(fire)
    return _room_shelf(clip, fire, MANTELS[clip['scene']])


def _room_shelf(clip, fire, measurements):
    x, shelf, width, angle = measurements
    mirror = clip.get('mirror')
    return dict(w=width/640, x=1-x/640 if mirror else x/640, y=(shelf-width*.065)/360,
                rotation=-angle if mirror else angle, skew=fire['skew'])


def _replacement_shelf(fire):
    # Replacement surrounds share a shelf near the top of the square.
    # Its slope combines the layer's roll and the perspective gradient.
    k = fire['skew']/.44
    lift = .35 * fire['w']
    angle = math.radians(fire['rotation'])
    return dict(x=fire['x']+lift*math.sin(angle),
                y=max(0., fire['y']-lift*math.cos(angle)*640/360),
                w=.86*fire['w'], rotation=fire['rotation']+math.degrees(math.atan(.7*k)),
                skew=fire['skew'])


def refresh_fits(clips):
    """Update only previous factory coordinates in a re-opened project."""
    import behavior
    by_room = {}
    for layer in clips:
        tag = layer.get('scene_id')
        if isinstance(tag, str) and tag and layer.get('track') == 'T1':
            by_room.setdefault(tag, []).append(layer)
    for base in clips:
        tag = base.get('scene_id')
        if not isinstance(tag, str) or tag not in by_room or not spec_for(base):
            continue
        key = base['scene']
        if key not in HEARTHS:
            continue
        linked = by_room[tag]
        for fire in linked:
            prop = fire.get('prop')
            if prop not in behavior.HEARTHS or not (
                    base['start'] <= fire['start'] < base['start']+base['duration']):
                continue
            original = HEARTHS[key]
            first = (_FIRST_INSERTS.get(key, (original.centre, original.floor, original.size)) if prop == 'inset'
                     else PREVIOUS_FITS.get(key, {}).get(prop))
            if first:
                earlier = _pose(base, Hearth(*first, '', '', original.skew, original.rotation))
                if _matches_pose(fire, earlier):
                    fire.update(placement(base, prop))
                    old_shelf = _room_shelf(base, earlier, MANTELS[key])
                    for item in linked:
                        if item.get('decoration') and _matches_pose(item, old_shelf):
                            item.update(shelf_pose(base, prop))
                    continue
            if key == 'chapel':
                # The narrower masonry now leaves wall on both sides.
                old = Hearth(476, 298, 362, '', '', -.012)
            elif prop == 'inset' and key == 'shire':
                old = Hearth(446, 257, 221, '', '', -.038)
            elif prop == 'inset' and key in _INSERT_FITS:
                old = HEARTHS[key]
            elif variant(key, prop):
                old = _old_box(key)
            else:
                continue
            previous = _pose(base, old)
            if not _matches_pose(fire, previous):
                continue
            fire.update(placement(base, prop))
            if prop != 'inset':
                old_shelf = _replacement_shelf(previous)
            elif key == 'chapel':
                old_shelf = _room_shelf(base, previous, (472, 92, 242, -1))
            else:
                continue
            for item in linked:
                if item.get('decoration') and _matches_pose(item, old_shelf):
                    item.update(shelf_pose(base, prop))


def decoration(clip, key, prop='inset'):
    return dict(track='T1', layer='image', name=DECOR[key]+' garland',
                start=clip['start'], duration=clip['duration'],
                path=str(ART/'decor'/(key+'.png')), decoration=key,
                scene_id=clip['scene_id'], opacity=.97, **shelf_pose(clip, prop))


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
        prop = next((c['prop'] for c in room_layers(clip, layers) if c.get('prop')), 'inset')
        layers.append(decoration(clip, key, prop))


def sampler():
    """Construct a portable copy of the example using this installation's media."""
    import util
    p = util.baseproject('Embercut by firelight')
    p.update(width=1280, height=720, description='Twelve editable shots with original AI-generated '
             'backgrounds and local sound recordings. Select V1 for the view or T1 for the fire and garland.')
    stock = {r['file']: r for r in util.stock()}

    def shot(key, *, decor='', view='original', wood=None, mirror=False, ambient=None, **motion):
        scene = BY_KEY[key]
        clip = scene.clip()
        clip['animation'].update(view=view, **motion)
        if mirror:
            clip['mirror'] = True
        layers = fireplace_project(clip, wood, decor)['clips'] if scene.fireplace else [clip]
        if ambient:
            sound = stock[ambient+'.flac']
            layers.append(dict(track='A2', name=sound['name'], path=sound['path'],
                               volume=.31 if scene.fireplace else .65))
        start = p['clips'][-1]['start']+4 if p['clips'] else 0
        for layer in layers:
            layer.update(start=start, duration=4, fade=.25 if layer['track'].startswith('A') else .125)
            if layer['path'] not in p['media']:
                p['media'].append(layer['path'])
        p['clips'].extend(layers)

    shot('crofter', ambient='ambience/drops-on-the-window')
    shot('highlands', ambient='wind/willow-leaves', strength=.93)
    shot('shire', view='highlands', weather=0, ambient='wind/willow-leaves')
    shot('keep', decor='yule', view='peaks', intensity=.87)
    shot('penthouse', mirror=True, weather=1, intensity=.80)
    shot('executive', ambient='ambience/drops-on-the-window', intensity=.90)
    shot('tower', view='fjord')
    shot('arches', ambient='wind/the-open-moor', strength=.96)
    shot('observatory', decor='midnight', view='village')
    shot('bulbs', mode=1, ambient='wind/pines-under-snow', strength=.90)
    shot('parlor', view='solstice', ambient='wind/pines-under-snow', intensity=.92)
    shot('noel', wood='oak', intensity=.75)
    return p
