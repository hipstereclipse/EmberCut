"""Local listening suggestions. A suggestion never becomes part of a clip until applied."""
from functools import lru_cache
from pathlib import Path


# A few contrasting choices for the same picture, in listening order.
_PAIRINGS = (
    # 2D originals and layered scenes, then furnished room keys.
    ('fireside first_snow acoustic', 'room chalet nordic snowwood fjordlodge', 'larch fireplace retreat whiteout tabby'),
    ('snowfall fireside slowburn', 'cabin snowbarn mariner', ''),
    ('fireside midnight_keys blue_hour', 'piano musicroom', ''),
    ('sonatas quartets lounge', 'palazzo manor', 'estate'),
    ('goldberg study letters', 'libraryhall', 'library archive inkfire'),
    ('study rainy_day goldberg', 'study studio', 'writer lesson'),
    ('counterpoint mystery study', 'chapel', 'gambit match scriptorium'),
    ('cafe brunch sunday', 'bakery linen', 'bakery breakfast morning sunny'),
    ('rainy_day letters lounge', 'brownstone montmartre', ''),
    ('city_beats night_bus funk', 'loft penthouse midtown', 'skyline loft'),
    ('blue_hour neon hip_hop', 'executive aerie', 'listening'),
    ('night_bus city_beats dreamwave', 'newsroom', ''),
    ('morning_keys sunday forest', 'conservatory atrium jardin', 'glasshouse botanist florist orchard'),
    ('lanterns meditation rainy_day', 'tea ryokan kyotohall garden', 'tea haiku'),
    ('bedtime rain_sleep fireside', 'bedchamber', 'sleep'),
    ('deep_space starlight mystery', 'tower observatory arches', 'observatory astronomer moons'),
    ('starlight solstice dreamwave', 'peaks aurora tarn fjord', 'solstice'),
    ('forest starlight summer', 'fireflies redwoods', 'foxhide'),
    ('sunrise acoustic morning_keys', 'dawn highlands larches', 'easter trail midsummer'),
    ('desert slowburn country', 'desert dunes adobe hacienda', ''),
    ('summer coast_road sunshine', 'lagoon rose boathouse', 'coast lagoon belvedere'),
    ('coast_road highlands rain_sleep', 'coast skerries captain', 'monsoon'),
    ('highlands acoustic fireside', 'crofter shire', 'patrick'),
    ('tavern highlands adventure', 'inn longhall keep', ''),
    ('quest adventure gothic', 'winterhall elven citadel', 'abbey palace foyer stairhall'),
    ('mystery haunted gothic', 'dungeon', 'halloween haunted apothecary'),
    ('carols snowfall fireside', 'noel parlor village solstice bulbs', 'yuletide silver woodland sugarplum banquet storybook advent stocking'),
    ('brunch quartets morning_keys', 'bellagio comokitchen', 'suite'),
    ('quartets meditation sonatas', 'comobath', ''),
    ('first_snow acoustic cafe', 'alpinekitchen', ''),
    ('snowfall bedtime starlight', 'alpinebath', ''),
    ('coast_road sunday sunrise', 'surkitchen', ''),
    ('lounge_synth meditation acoustic', 'surbath', ''),
    ('rainy_day lanterns forest', 'kyotokitchen', ''),
    ('meditation rain_sleep lanterns', 'kyotobath', ''),
    ('lounge cafe quartets', 'pariskitchen', ''),
    ('blue_hour letters midnight_keys', 'parisbath', ''),
    ('lounge_synth meditation summer', 'riad', 'diwali ramadan eid lunar'),
    ('quartets concert letters', '', 'wedding snowball'),
    ('lounge letters blue_hour', '', 'valentine'),
    ('house_party funk neon', '', 'newyear'),
    ('slowburn garage prog', '', 'vinyl'),
    ('blue_hour midnight_keys lounge', '', 'concierge'),
    ('fireside highlands rain_sleep', '', 'beacon'),
    ('acoustic country sunday', '', 'thanksgiving harvest reunion'),
    ('mystery adventure rain_sleep', '', 'charts'),
    ('starlight bedtime forest', '', 'glimmers'),
    ('meditation bedtime elegy', '', 'stillness vigil'),
    ('lounge_synth meditation quartets', '', 'sundown porcelain'),
    ('funk house_party sunshine', '', 'birthday'),
    ('letters acoustic quartets', '', 'hanukkah kwanzaa collector'),
    ('midnight_keys lounge blue_hour', '', 'sunburst'),
    ('brunch summer coast_road', '', 'riviera'),
    ('quartets letters sonatas', '', 'marais'),
    ('acoustic country fireside', '', 'prairie'),
    ('deep_space dreamwave meditation', '', 'tidal'),
    ('sunday rainy_day slowburn', '', 'matinee'),
    ('bedtime snowfall first_snow', '', 'duvet'),
)
PICTURES = {key: tuple(picks.split()) for picks, pictures, _ in _PAIRINGS for key in pictures.split()}
ROOMS = {key: tuple(picks.split()) for picks, _, rooms in _PAIRINGS for key in rooms.split()}

# A seasonal arrangement can tell a different story from its source picture.
ARRANGEMENTS = {
    'mix_afterglow': ('mystery', 'deep_space', 'desert'),
    'mix_gala': ('quartets', 'midnight_keys', 'letters'),
    'mix_stonebridge': ('starlight', 'deep_space', 'desert'),
    'mix_bluehour': ('solstice', 'dreamwave', 'meditation'),
    'mix_midwinter': ('snowfall', 'forest', 'carols'),
    'mix_maplepond': ('meditation', 'lanterns', 'morning_keys'),
    'mix_sprucewalk': ('carols', 'first_snow', 'acoustic'),
    'mix_foxrun': ('forest', 'snowfall', 'fireside'),
    'mix_fjordlodge': ('solstice', 'fireside', 'starlight'),
    'mix_keep': ('highlands', 'tavern', 'gothic'),
    'mix_longhall': ('highlands', 'quest', 'mystery'),
    'mix_dungeon': ('gothic', 'mystery', 'rain_sleep'),
    'mix_hacienda': ('slowburn', 'desert', 'acoustic'),
    'mix_dunes': ('sunrise', 'desert', 'meditation'),
    'mix_midtown': ('night_bus', 'blue_hour', 'city_beats'),
    'mix_citadel': ('quest', 'forest', 'gothic'),
    'mix_bellagio': ('summer', 'brunch', 'quartets'),
    'mix_montmartre': ('rainy_day', 'midnight_keys', 'letters'),
    'mix_bulbs': ('carols', 'ragtime', 'first_snow'),
    'mix_dog': ('fireside', 'first_snow', 'bedtime'),
    'mix_fox': ('snowfall', 'starlight', 'forest'),
    'mix_robin': ('morning_keys', 'sunday', 'cafe'),
    'mix_deer': ('forest', 'acoustic', 'starlight'),
    'mix_mallard': ('lanterns', 'meditation', 'rainy_day'),
    'mix_rabbit': ('rainy_day', 'brunch', 'morning_keys'),
    'mix_squirrel': ('highlands', 'study', 'acoustic'),
    'mix_owl': ('tavern', 'mystery', 'midnight_keys'),
    'mix_study': ('first_snow', 'fireside', 'study'),
    'mix_brownstone': ('sunday', 'brunch', 'cafe'),
    'mix_captain': ('mystery', 'adventure', 'highlands'),
    'mix_desert': ('deep_space', 'desert', 'starlight'),
    'mix_penthouse': ('blue_hour', 'midnight_keys', 'letters'),
    'mix_ryokan': ('lanterns', 'first_snow', 'snowfall'),
    'mix_winterhall': ('carols', 'tavern', 'solstice'),
    'mix_manor': ('quartets', 'acoustic', 'country'),
    'mix_inn': ('haunted', 'gothic', 'mystery'),
    'mix_chapel': ('morning_keys', 'sunrise', 'quartets'),
    'mix_observatory': ('ragtime', 'brunch', 'house_party'),
    'mix_elven': ('letters', 'lounge', 'sonatas'),
    'mix_redwoods': ('forest', 'rain_sleep', 'meditation'),
}
# Existing local art gives each selection a consistent cover, even without a project.
COVERS = dict(
    fireside='piano', goldberg='libraryhall', morning_keys='linen', midnight_keys='musicroom',
    sonatas='palazzo', counterpoint='chapel', snowfall='chalet', bedtime='bedchamber',
    letters='study', ragtime='brownstone', study='studio', cafe='bakery', rainy_day='montmartre',
    first_snow='snowwood', city_beats='loft', summer='lagoon', night_bus='newsroom',
    haunted='dungeon', lanterns='ryokan', sunday='conservatory', coast_road='boathouse',
    slowburn='coast', garage='inn', prog='winterhall', lounge='penthouse', brunch='atrium',
    blue_hour='executive', highlands='highlands', tavern='longhall', acoustic='shire',
    country='snowbarn', desert='adobe', quartets='manor', sunrise='dunes', concert='keep',
    elegy='crofter', rain_sleep='tea', forest='redwoods', starlight='tarn', deep_space='arches',
    meditation='garden', lounge_synth='riad', neon='midtown', arcade='bulbs', dreamwave='fjord',
    quest='elven', mystery='observatory', gothic='citadel', adventure='captain', carols='noel',
    solstice='solstice', funk='aerie', sunshine='bellagio', house_party='parlor', hip_hop='tower',
    by_the_fire='snowbarn', marina='mariner', twilight='skerries', keyboard='piano',
    strings='kyotohall', orchestra='larches', memorial='chapel', record_shop='brownstone',
    december='village', crossing='hacienda', knights='keep', sleigh='noel', detour='loft',
    road='desert', hush='nordic', still_water='fjordlodge',
)


def room_scores(room):
    from room_starters import STARTERS
    key = next((k for k, row in STARTERS.items() if row[0] == room.get('name')), None)
    if key in ROOMS:
        return ROOMS[key]
    if any(o['kind'] in ('fireplace', 'stove') for o in room['objects']):
        return PICTURES['room']
    return PICTURES.get(room.get('outside'), ())


def for_picture(project, seconds):
    """Follow the picture under the playhead even when a sound or prop is selected."""
    videos = [c for c in project.get('clips', ()) if c['track'] in ('V1','V2')
              and not c.get('hidden') and not project.get('mix', {}).get(c['track'], {}).get('off')]
    if not videos:
        return '', ()
    active = [c for c in videos if c['start'] <= seconds < c['start'] + c['duration']]
    clip = max(active, key=lambda c: c['track']) if active else min(videos, key=lambda c: abs(seconds-c['start']))
    if room := clip.get('room3d'):
        return room['name'], room_scores(room)
    key = clip.get('scene') or clip.get('room') or Path(clip.get('path') or '').stem
    picks = ARRANGEMENTS.get(str(clip.get('starter')), PICTURES.get(str(key), ()))
    return clip.get('name',''), picks


# Each fallback is a separate, complete program. Keep the suggested title
# on scene and room cards in sync with the arrangements a user can play.
_BY_STYLE = {
    'Classical piano': ('keyboard', 'strings', 'by_the_fire'),
    'Piano': ('keyboard', 'by_the_fire', 'twilight'),
    'Lo-fi': ('record_shop', 'marina', 'by_the_fire'),
    'Indie': ('slowburn', 'road', 'marina'),
    'Jazz': ('record_shop', 'marina', 'twilight'),
    'Folk & country': ('knights', 'by_the_fire', 'twilight'),
    'Classical': ('strings', 'orchestra', 'memorial', 'by_the_fire'),
    'Ambient': ('hush', 'still_water', 'crossing', 'twilight'),
    'Electronic': ('detour', 'marina', 'twilight'),
    'Cinematic': ('road', 'knights', 'orchestra', 'twilight'),
    'Holiday': ('december', 'sleigh', 'by_the_fire'),
    'Pop & groove': ('record_shop', 'detour', 'marina'),
}


@lru_cache(maxsize=1)
def _installed():
    # The gallery builds many cards at launch. Media packs load on restart.
    from score_sets import SCORES
    from util import stock
    files = {r['file'] for r in stock() if r['kind'] == 'Music'}
    return {score.key for score in SCORES if files.issuperset(score.files)}


def playable(picks, available=None):
    from score_sets import BY_KEY
    if not picks:
        return ()
    if available is None:
        available = _installed()
    alternatives = [alt for key in picks for alt in _BY_STYLE.get(BY_KEY[key].group, ())]
    order = dict.fromkeys([*picks, *alternatives, 'by_the_fire', 'marina', 'twilight'])
    return tuple(key for key in order if key in available)[:3]
