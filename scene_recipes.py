"""Finished, editable 2D arrangements built on the original scene plates.

The chooser needs only metadata and the small rendered poster. Media, motion
programs, linked layers and sound beds are resolved afresh on selection.
"""
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable, NamedTuple
from uuid import uuid4

import scenery
import starter_details
import scene_motion
import scene_estates
import util
from starters import Starter


class Piece(NamedTuple):
    """Center x, supporting surface y and width in a 640 × 360 proof."""
    key: str
    x: float
    floor: float
    width: float
    exposure: float = .78
    state: str = ''
    season: str = ''
    outside: bool = False
    flip: bool = False


class Glow(NamedTuple):
    power: float
    light: float
    radius: float
    flicker: float
    shadows: float
    sparks: float
    ember_glow: float


READ = Glow(.81, .86, 1.12, .42, .64, .07, .92)
BANKED = Glow(.59, .72, 1.28, .33, .52, .03, 1.16)
DAY = Glow(.76, .52, .91, .52, .48, .05, .95)
BLAZE = Glow(1.07, 1.17, 1.35, .67, .76, .31, 1.08)
WIDE = Glow(1.02, 1.08, 1.51, .55, .67, .12, 1.04)


class Fire(NamedTuple):
    wood: str
    level: float
    glow: Glow
    surround: str = 'inset'
    garland: str = ''


@dataclass(frozen=True)
class SceneMix:
    key: str
    name: str
    detail: str
    view: str
    weather: str
    intensity: float
    fire: Fire | None
    beds: tuple[tuple[str, float], ...]
    props: tuple[Piece, ...] = ()
    strength: float = 0.
    atmosphere: float = 0.
    aurora: str = 'Off'
    aurora_strength: float = .55
    lights: str = 'Twinkle'
    brightness: float = 0.
    slug: str = ''
    estate: tuple[tuple[str, float], ...] = ()
    staging: Callable[[dict, list, list], None] | None = None


# The stock fire recordings are about -22 LUFS. The outdoor beds sit near
# -24 LUFS. Leave room for the music queue on A3 and keep small details low.
# The first three fires start fully alight. The last two catch on camera.
SLOW_BURNS = (
    SceneMix('dungeon', 'Last watch at the sea gate',
             'A storm breaks on the rocks as the birch logs collapse into red coals.',
             'original', 'Storm', .66, Fire('birch', .61, BLAZE),
             (('long-beach', .37), ('beyond-the-thunder', .31)),
             (Piece('light-033', 555, 328, 48, .51),)),
    SceneMix('fjordlodge', 'Aurora at the lodge',
             'An ice-blue aurora glides across the fjord as the pine fire settles.',
             'fjord', 'Clear', 0, Fire('pine', .5, WIDE),
             (('wind/pines-under-snow', .34), ('sheltered-bay', .19)),
             aurora='Ice blue', aurora_strength=.74, brightness=-.07),
    SceneMix('keep', 'After the banquet',
             'Two tapers flicker in a draft as the oak fire burns down and snow covers the hills.',
             'original', 'Snow', .61, Fire('oak', .46, READ),
             (('wind/through-the-shutters', .36), ('soundscapes/night-watch', .19)),
             (Piece('light-012', 361, 247, 16, .63), Piece('light-012', 385, 247, 12, .65))),
    SceneMix('hacienda', 'Cedar at sundown',
             'Cedar catches in the tiled fireplace. Crickets start up on the desert terrace.',
             'original', 'Clear', 0, Fire('cedar', .5, READ),
             (('orchard-at-dusk', .44), ('wind/the-open-moor', .18))),
    SceneMix('longhall', 'The highland vigil',
             'The first flames rise above the hickory as mist rolls over the moor.',
             'highlands', 'Fog', .71, Fire('hickory', .56, WIDE),
             (('wind/the-open-moor', .45), ('wind/eaves-at-midnight', .17)),
             (Piece('light-030', 104, 284, 35, .6), Piece('light-030', 538, 284, 35, .6))),
)

# Each camera move returns to the opening frame. Light and sound have their
# own curves on the clips so appending a scene never changes the rest of the cut.
CHANGING_LIGHT = (
    SceneMix('dunes', 'First light on the dunes',
             'The camera follows the curve of a dune as a gust lifts sand into the sunrise.',
             'original', 'Clear', 0, None, (('wind/the-open-moor', .55), ('above-the-clouds', .31)),
             strength=.73, atmosphere=.65),
    SceneMix('midtown', 'Last train uptown',
             'A train passes below the lights of Manhattan. Snow drifts across the skyline.',
             'original', 'Snow', .36, None, (('traffic-below', .45), ('late-train-home', .36)),
             strength=.92),
    SceneMix('bellagio', 'Across the lake',
             'Sunlight glitters on Lake Como as the camera draws close to the bell tower.',
             'original', 'Clear', 0, None, (('sheltered-bay', .68), ('across-the-harbor', .35)),
             strength=.68, atmosphere=.77),
    SceneMix('citadel', 'Mist below the castle',
             'The forest darkens as a bank of fog creeps between the hills.',
             'original', 'Fog', .23, None, (('beneath-the-canopy', .43), ('wind/path-on-the-ridge', .54)),
             strength=.95),
    SceneMix('montmartre', 'Rain over Paris',
             'A shower sweeps across the zinc roofs. The last light catches on the tower.',
             'original', 'Rain', .6, None, (('a-tin-roof-in-spring', .58), ('traffic-below', .25)),
             strength=.83),
    SceneMix('bulbs', 'Lights on the bough',
             'A chase of colored bulbs and a gentle camera move along the needles of a fir.',
             'original', 'Clear', 0, None, (('wind/pines-under-snow', .38), ('wind/snowdrift', .18)),
             strength=.87, lights='Chase'),
)

READING = (
    SceneMix('study', 'Snowbound with a book',
             'A ticking clock and a low cherry fire keep time with the turning pages.',
             'snowwood', 'Snow', .52, Fire('cherry', .49, READ),
             (('paper-and-ink', .21), ('quiet-study', .11)),
             (Piece('curios-015', 497, 104, 41, .59), Piece('cat', 355, 322, 97))),
    SceneMix('executive', 'Night editor',
             'Rain taps on the glass as the night editor types the final draft.',
             'midtown', 'Rain', .68, Fire('oak', .4, READ, 'artdeco'),
             (('drops-on-the-window', .53), ('the-letter-desk', .16)),
             (Piece('tech-001', 283, 213, 44, .56), Piece('kitchen-015', 108, 212, 22, .65))),
    SceneMix('newsroom', 'The last edition',
             'A box camera rests by the proofs as a thunderstorm rolls past the office.',
             'montmartre', 'Storm', .51, Fire('cedar', .54, BLAZE),
             (('beyond-the-thunder', .39), ('paper-and-ink', .19)),
             (Piece('tech-013', 412, 286, 51, .49, 'still'),)),
    SceneMix('studio', 'Tracing the ridgeline',
             'Mist unravels through the pines beyond a country drafting studio.',
             'highlands', 'Fog', .29, Fire('birch', .42, DAY),
             (('wind/path-on-the-ridge', .43), ('paper-and-ink', .23)),
             (Piece('curios-055', 81, 98, 28, .68), Piece('kitchen-013', 545, 205, 22, .69))),
    SceneMix('brownstone', 'Sunday crossword',
             'Tea steams on the table while a cat naps through a passing shower.',
             'original', 'Rain', .35, Fire('hickory', .47, BANKED),
             (('drops-on-the-window', .55), ('soundscapes/ginger-cat', .25)),
             (Piece('cat', 497, 244, 94), Piece('kitchen-000', 573, 339, 49, .67))),
    SceneMix('tower', 'The star atlas',
             'Cold stars hang over the lake beyond the astronomer’s maps.',
             'tarn', 'Clear', 0, Fire('hickory', .46, BANKED),
             (('wind/eaves-at-midnight', .29), ('paper-and-ink', .16)),
             (Piece('beeswax', 527, 97, 28),),
             aurora='Violet', aurora_strength=.39),
    SceneMix('libraryhall', 'The rare book room',
             'Rain streaks the leaded windows while a reader turns pages by lamplight.',
             'citadel', 'Rain', .57, Fire('oak', .38, WIDE),
             (('drops-on-the-window', .41), ('paper-and-ink', .18)),
             (Piece('light-000', 468, 167, 12, .74), Piece('light-000', 512, 163, 12, .74))),
    SceneMix('shire', 'Letters from the hill',
             'Birdsong and rustling leaves drift in through the round window of a hillside study.',
             'highlands', 'Clear', 0, Fire('cherry', .51, DAY),
             (('marsh-at-daybreak', .36), ('wind/willow-leaves', .39)),
             (Piece('curios-046', 443, 93, 25, .69), Piece('cat', 262, 307, 102))),
)

MORNING = (
    SceneMix('linen', 'Breakfast in Provence',
             'Coffee steams on the console in a shaft of light. Birds call among the trees.',
             'original', 'Clear', 0, Fire('cherry', .37, DAY),
             (('marsh-at-daybreak', .49), ('wind/willow-leaves', .27)),
             (Piece('kitchen-010', 281, 206, 24, .94),)),
    SceneMix('bakery', 'First batch at dawn',
             'A pot simmers beside the bread oven in a mountain kitchen.',
             'larches', 'Fog', .13, Fire('cedar', .62, BLAZE),
             (('soundscapes/castle-kitchen', .29), ('wind/path-on-the-ridge', .18)),
             (Piece('kitchen-046', 291, 251, 82, .67, 'simmer'),)),
    SceneMix('kyotohall', 'Tea after the rain',
             'Mist gathers over the maple pond. The last drops fall from the eaves.',
             'garden', 'Fog', .21, Fire('cherry', .34, WIDE),
             (('between-showers', .43), ('temple-courtyard', .29)),
             (Piece('kitchen-035', 553, 241, 27, .65), Piece('kitchen-005', 592, 242, 19, .62))),
    SceneMix('jardin', 'Mint tea in the courtyard',
             'Water spills into a courtyard fountain beside a tray of fresh mint tea.',
             'original', 'Clear', 0, Fire('cedar', .42, DAY),
             (('fountain-court', .59), ('porch-in-june', .17)),
             (Piece('kitchen-026', 372, 312, 57, .67),
              Piece('kitchen-009', 425, 317, 38, .59),
              Piece('kitchen-009', 330, 319, 40, .61))),
    SceneMix('boathouse', 'Postcard from Como',
             'A camera and packed basket wait by the door for a morning on the lake.',
             'bellagio', 'Clear', 0, Fire('birch', .28, DAY),
             (('sheltered-bay', .61), ('across-the-harbor', .26)),
             (Piece('home-071', 467, 285, 76, .73), Piece('tech-010', 466, 246, 24, .72, 'still'))),
    SceneMix('conservatory', 'Greenhouse shower',
             'The glass roof taps with rain above the ferns and flowering pots.',
             'original', 'Rain', .88, Fire('oak', .38, READ),
             (('a-tin-roof-in-spring', .54), ('beneath-the-canopy', .28)),
             (Piece('curios-066', 473, 275, 53, .54), Piece('curios-056', 508, 284, 38, .61))),
    SceneMix('ryokan', 'First snow in Kyoto',
             'A single cup, a steaming pot and snow on the firs beyond a tatami room.',
             'snowwood', 'Snow', .48, Fire('birch', .46, READ),
             (('wind/pines-under-snow', .46), ('wind/through-the-shutters', .22)),
             (Piece('kitchen-032', 529, 247, 62, .49),)),
    SceneMix('tea', 'Bamboo and river stones',
             'Hot tea and red coals beside the sound of running water and distant bells.',
             'original', 'Fog', .26, Fire('embers', .34, BANKED),
             (('river-stones', .55), ('temple-courtyard', .25)),
             (Piece('kitchen-035', 520, 259, 52, .61),)),
)

COMPANY = (
    SceneMix('piano', 'Nocturne by the fire',
             'Rain taps the tall window beside the piano, high above the city traffic.',
             'midtown', 'Rain', .32, Fire('cherry', .42, READ),
             (('drops-on-the-window', .37), ('traffic-below', .14))),
    SceneMix('loft', 'Loft radio hour',
             'An old valve radio warms up to the hush of traffic and winter rain.',
             'original', 'Rain', .54, Fire('hickory', .47, READ),
             (('drops-on-the-window', .28), ('traffic-below', .26)),
             (Piece('tech-000', 250, 97, 47, .57, 'signal'), Piece('curios-095', 128, 97, 39, .55, 'still'))),
    SceneMix('musicroom', 'The lake recital',
             'A grand piano overlooks the lake from a sunlit rococo salon.',
             'bellagio', 'Clear', 0, Fire('cherry', .25, WIDE),
             (('sheltered-bay', .39), ('wind/willow-leaves', .24))),
    SceneMix('palazzo', 'Beneath the chandeliers',
             'The last sunlight falls across the ballroom floor high above the rooftops.',
             'montmartre', 'Clear', 0, Fire('birch', .35, WIDE, 'rocaille'),
             (('traffic-below', .17), ('wind/through-the-shutters', .18))),
    SceneMix('aerie', 'Midnight listening room',
             'A quiet hum and distant traffic drift through the lounge as the city slows below.',
             'midtown', 'Clear', 0, Fire('oak', .33, WIDE),
             (('traffic-below', .31), ('night-shift', .17))),
    SceneMix('atrium', 'Garden reception',
             'An afternoon breeze stirs the garden beyond the glass roof.',
             'garden', 'Clear', 0, Fire('birch', .32, WIDE),
             (('wind/willow-leaves', .48), ('fountain-court', .29))),
    SceneMix('riad', 'Lanterns in the riad',
             'Lanterns glow on the rug as insects begin to sing in the courtyard.',
             'dunes', 'Clear', 0, Fire('cedar', .36, WIDE, 'alhambra'),
             (('orchard-at-dusk', .37), ('fountain-court', .39)),
             (Piece('light-038', 526, 272, 36, .68), Piece('light-038', 551, 279, 25, .72))),
    SceneMix('penthouse', 'Two seats above Paris',
             'Two cups cool by the window as light rain falls across the city.',
             'montmartre', 'Rain', .23, Fire('cherry', .38, READ),
             (('drops-on-the-window', .43), ('traffic-below', .18)),
             (Piece('kitchen-006', 226, 267, 28, .78), Piece('kitchen-006', 294, 271, 28, .76))),
)

EVENING = (
    SceneMix('chalet', 'Under the northern lights',
             'The last logs catch in the grate while a green aurora drifts behind the chalet.',
             'tarn', 'Clear', 0, Fire('hickory', .57, BLAZE),
             (('wind/pines-under-snow', .34), ('wind/eaves-at-midnight', .18)),
             aurora='Emerald', aurora_strength=.85),
    SceneMix('nordic', 'Dozing by the lake',
             'A cat purrs on the rug as the first stars come out over the water.',
             'tarn', 'Clear', 0, Fire('embers', .31, BANKED),
             (('sheltered-bay', .36), ('soundscapes/ginger-cat', .24)),
             (Piece('cat', 383, 353, 105),), brightness=-.06),
    SceneMix('captain', 'The midnight watch',
             'Timbers creak in a heavy swell. The captain’s compass and charts glow by oil light.',
             'skerries', 'Storm', .8, Fire('cedar', .42, READ),
             (('soundscapes/below-decks', .57), ('beyond-the-thunder', .39)),
             (Piece('home-177', 137, 283, 40, .52, 'wobble'),)),
    SceneMix('bedchamber', 'The sleeping keep',
             'The house has gone quiet. A few coals glow under the distant call of owls.',
             'citadel', 'Fog', .48, Fire('embers', .32, BANKED),
             (('soundscapes/night-watch', .24), ('wind/eaves-at-midnight', .27)),
             (Piece('light-010', 263, 200, 26, .64), Piece('light-010', 285, 200, 19, .57))),
    SceneMix('coast', 'Light in the squall',
             'A beacon cuts through a swell of rain on the coast. A lantern stands ready.',
             'skerries', 'Storm', .66, Fire('hickory', .57, BLAZE),
             (('long-beach', .42), ('beyond-the-thunder', .36)),
             (Piece('light-035', 428, 294, 56, .65),)),
    SceneMix('mariner', 'Harbor at blue hour',
             'An oil lamp glows on the sill above the sheltered harbor.',
             'fjord', 'Clear', 0, Fire('birch', .47, READ),
             (('across-the-harbor', .37), ('sheltered-bay', .29)),
             (Piece('light-095', 83, 205, 36, .55),), brightness=-.04),
    SceneMix('desert', 'Dark sky lodge',
             'A low fire warms a reading chair under the Milky Way.',
             'arches', 'Clear', 0, Fire('hickory', .39, BANKED),
             (('orchard-at-dusk', .33), ('wind/the-open-moor', .21)),
             (Piece('kitchen-015', 45, 346, 42, .68),), brightness=-.09),
    SceneMix('crofter', 'The rain will pass',
             'A storm eases into drizzle over the headland. An oil lamp burns beside the window.',
             'original', 'Rain', .42, Fire('oak', .45, READ),
             (('lanterns-in-the-mist', .57), ('wind/sea-grass', .27)),
             (Piece('light-095', 544, 234, 53, .65),)),
)

CELEBRATIONS = (
    SceneMix('winterhall', 'A feast in the snow',
             'Lanterns and pine dress the dragon hall as snow blows past the narrow windows.',
             'snowwood', 'Blizzard', .58, Fire('hickory', .62, BLAZE, garland='yule'),
             (('wind/through-the-shutters', .39), ('soundscapes/castle-kitchen', .15)),
             (Piece('light-035', 72, 251, 47, .68), Piece('light-035', 568, 251, 47, .68))),
    SceneMix('noel', 'Christmas morning',
             'A sleeping cat, ribboned boxes and a slow ripple of light under the tree.',
             'village', 'Snow', .38, Fire('cherry', .49, READ),
             (('soundscapes/ginger-cat', .26), ('wind/snowdrift', .24)),
             (Piece('cat', 397, 339, 119),), strength=.68, lights='Waves'),
    SceneMix('manor', 'Harvest gathering',
             'Pumpkins line the mantel and the sounds of supper escape the kitchen.',
             'larches', 'Fog', .21, Fire('hickory', .56, READ, garland='harvest'),
             (('soundscapes/castle-kitchen', .27), ('wind/willow-leaves', .25))),
    SceneMix('parlor', 'Waiting for Santa',
             'A toy train waits beside the chair. Snow falls outside the Christmas window.',
             'solstice', 'Snow', .71, None,
             (('wind/pines-under-snow', .55), ('quiet-study', .15)),
             (Piece('home-137', 384, 332, 96, .58, 'still'), Piece('kitchen-011', 397, 225, 21, .71)),
             strength=.89, lights='Waves'),
    SceneMix('inn', 'All Hallows at the inn',
             'Jack-o’-lanterns glow over the hearth while owls call through the mist.',
             'citadel', 'Fog', .51, Fire('oak', .55, BLAZE, garland='halloween'),
             (('soundscapes/night-watch', .35), ('wind/eaves-at-midnight', .31)),
             (Piece('light-015', 81, 236, 33, .68), Piece('light-015', 55, 236, 23, .7))),
    SceneMix('chapel', 'Easter bells',
             'Pastel flowers line the mantel as bells ring through the olive grove.',
             'original', 'Clear', 0, Fire('birch', .38, DAY, garland='spring'),
             (('temple-courtyard', .44), ('wind/willow-leaves', .24)),
             (Piece('light-000', 128, 297, 33, .89), Piece('light-000', 156, 286, 30, .87))),
    SceneMix('observatory', 'New Year in the attic',
             'A gold garland catches the light as snow falls on the rooftops.',
             'montmartre', 'Snow', .44, Fire('cedar', .54, READ, garland='midnight'),
             (('quiet-study', .15), ('wind/snowdrift', .24)),
             (Piece('cat', 274, 323, 106),)),
    SceneMix('elven', 'Valentine in the valley',
             'The valley falls quiet beyond the tall windows and the rose-covered mantel.',
             'highlands', 'Fog', .22, Fire('cherry', .39, DAY, garland='rose'),
             (('wind/willow-leaves', .35), ('porch-in-june', .19))),
)

OUTDOORS = (
    SceneMix('skerries', 'Gale warning',
             'Heavy swells break beneath the lighthouse as a thunderstorm crosses the water.',
             'original', 'Storm', .83, None, (('long-beach', .69), ('beyond-the-thunder', .52)),
             strength=.94, atmosphere=.93),
    SceneMix('lagoon', 'A quiet anchorage',
             'The lagoon barely stirs in the sea breeze. Listen for the water along the shore.',
             'original', 'Clear', 0, None, (('sheltered-bay', .72), ('wind/sea-grass', .41)),
             strength=.39, atmosphere=.31),
    SceneMix('tarn', 'Meteor watch',
             'A brief streak crosses the stars from time to time above a dark mountain lake.',
             'original', 'Clear', 0, None, (('sheltered-bay', .49), ('wind/path-on-the-ridge', .37)),
             (Piece('meteor', 295, 62, 70),), strength=.46, atmosphere=.36),
    SceneMix('fireflies', 'Lanterns at dusk',
             'Warm paper lanterns float above fireflies and a chorus of crickets.',
             'original', 'Clear', 0, None, (('orchard-at-dusk', .6), ('frogs-by-the-mill', .29)),
             (Piece('sky-lantern', 349, 122, 15), Piece('sky-lantern', 426, 152, 22)),
             strength=.95, atmosphere=.51),
    SceneMix('redwoods', 'Rain in the canopy',
             'Fine rain crosses shafts of light while the forest floor fills with running water.',
             'original', 'Rain', .32, None, (('beneath-the-canopy', .76), ('river-stones', .31)),
             strength=.84, atmosphere=.13),
    SceneMix('highlands', 'Ridge walk at sunrise',
             'Birdsong reaches the ridgeline above slow ribbons of valley fog.',
             'original', 'Fog', .19, None, (('marsh-at-daybreak', .51), ('wind/path-on-the-ridge', .48)),
             strength=.42, atmosphere=.83),
    SceneMix('garden', 'Stillness by the pond',
             'The rain has stopped. Listen for temple bells and the last drops among the maples.',
             'original', 'Fog', .17, None, (('between-showers', .44), ('temple-courtyard', .51)),
             strength=.32),
    SceneMix('snowwood', 'Through the whiteout',
             'A single light in the pines holds steady as the wind drives snow across the trail.',
             'original', 'Blizzard', .73, None, (('wind/snowdrift', .68), ('wind/pines-under-snow', .48)),
             strength=.68),
)


NATURE = (
    SceneMix('snowbarn', 'Snowed in with the dog',
             'A golden retriever dreams on the rug. Snow falls on the spruce outside the lodge.',
             'original', 'Snow', .39, Fire('oak', .48, READ),
             (('wind/pines-under-snow', .36), ('wind/through-the-shutters', .15)),
             (Piece('botany-spruce', 163, 228, 99, .52, season='winter', outside=True),
              Piece('wildlife-dog', 337, 263, 110, .75)), slug='dog'),
    SceneMix('snowwood', 'Fox on the trail',
             'A red fox listens to the wind in the pines below a distant cabin.',
             'original', 'Snow', .28, None, (('wind/pines-under-snow', .63), ('wind/snowdrift', .23)),
             (Piece('wildlife-fox', 337, 325, 105, .59, outside=True),),
             strength=.39, slug='fox'),
    SceneMix('linen', 'A robin at breakfast',
             'A robin sings on the open sill. A pot of lavender catches the morning sun.',
             'original', 'Clear', 0, Fire('birch', .35, DAY),
             (('marsh-at-daybreak', .62), ('porch-in-june', .21)),
             (Piece('wildlife-robin', 102, 188, 44, 1.18, outside=True, flip=True),
              Piece('botany-lavender', 270, 205, 45, 1.12, season='summer')), slug='robin'),
    SceneMix('fireflies', 'Doe in the meadow',
             'A white-tailed doe grazes in tall grass as fireflies begin to glow.',
             'original', 'Clear', 0, None,
             (('orchard-at-dusk', .51), ('wind/willow-leaves', .32)),
             (Piece('wildlife-deer', 390, 251, 157, .43),),
             strength=.65, atmosphere=.34, slug='deer'),
    SceneMix('garden', 'Under the maples',
             'A mallard dips its bill in a pool of red reflections. Water trickles over stones.',
             'original', 'Clear', 0, None,
             (('river-stones', .38), ('marsh-at-daybreak', .52)),
             (Piece('wildlife-mallard', 418, 294, 123, .71),),
             strength=.34, slug='mallard'),
    SceneMix('conservatory', 'In the rose garden',
             'A rabbit forages beyond the glass. Drops fall from the leaves after a morning shower.',
             'original', 'Clear', 0, Fire('birch', .36, DAY),
             (('between-showers', .43), ('wind/willow-leaves', .31)),
             (Piece('wildlife-rabbit', 516, 223, 57, .89, outside=True),
              Piece('botany-lemon', 424, 282, 66, .72, season='spring')), slug='rabbit'),
    SceneMix('larches', 'A squirrel’s autumn snack',
             'A red squirrel pauses on a sunlit rock. The first cold breeze stirs the golden larches.',
             'original', 'Clear', 0, None,
             (('wind/path-on-the-ridge', .51), ('beneath-the-canopy', .27)),
             (Piece('wildlife-squirrel', 82, 282, 73, .96, flip=True),),
             strength=.56, atmosphere=.12, slug='squirrel'),
    SceneMix('inn', 'The inn’s night watch',
             'A tawny owl keeps watch at the window of an old stone inn.',
             'original', 'Fog', .12, Fire('oak', .54, BLAZE),
             (('soundscapes/night-watch', .45), ('wind/eaves-at-midnight', .2)),
             (Piece('wildlife-owl', 576, 198, 50, .65, outside=True),), slug='owl'),
)


IN_MOTION = (
    SceneMix('adobe', 'Signal over Santa Fe',
             'A blue UFO pauses to scan the mesa. Listen for a low hum moving past the window.',
             'original', 'Clear', 0, Fire('pine', .44, BANKED),
             (('wind/the-open-moor', .36), ('distant-beacon', .49)),
             (Piece('ufo', 483, 120, 86, outside=True),),
             slug='afterglow', staging=scene_motion.afterglow),
    SceneMix('solstice', 'Crossing the clearing',
             'A doe walks behind the Christmas tree and returns through the snow in front of it.',
             'original', 'Snow', .29, None,
             (('wind/pines-under-snow', .49), ('wind/snowdrift', .37)),
             (Piece('wildlife-deer', 168, 283, 147, .69, outside=True),),
             strength=.76, lights='Waves', slug='midwinter', staging=scene_motion.midwinter),
    SceneMix('musicroom', 'Paris by lantern light',
             'Paper lanterns rise beyond the grand piano as night falls over the Seine.',
             'original', 'Clear', 0, Fire('cherry', .42, WIDE),
             (('traffic-below', .32), ('wind/through-the-shutters', .17)),
             (Piece('sky-lantern', 244, 146, 13, outside=True),
              Piece('sky-lantern', 364, 115, 18, outside=True),
              Piece('sky-lantern', 282, 123, 24, outside=True)),
             slug='gala', staging=scene_motion.gala),
    SceneMix('garden', 'Two on the water',
             'Two mallards swim past the mossy stones below a Kyoto teahouse.',
             'original', 'Clear', 0, None,
             (('marsh-at-daybreak', .51), ('river-stones', .4)),
             (Piece('wildlife-mallard', 407, 232, 72, .75, outside=True),
              Piece('wildlife-mallard', 332, 289, 107, .82, outside=True)),
             strength=.41, slug='maplepond', staging=scene_motion.maplepond),
    SceneMix('arches', 'Stars through sandstone',
             'Meteors disappear behind a desert arch and flash through its opening.',
             'original', 'Clear', 0, None,
             (('wind/the-open-moor', .45), ('orchard-at-dusk', .36)),
             (Piece('meteor', 288, 188, 118, outside=True),
              Piece('meteor', 438, 66, 65, outside=True)),
             strength=.81, atmosphere=.19, slug='stonebridge', staging=scene_motion.stonebridge),
    SceneMix('village', 'The last train home',
             'A golden retriever trots behind the Christmas tree to the sound of a distant train.',
             'original', 'Snow', .36, None,
             (('wind/through-the-shutters', .39), ('late-train-home', .31)),
             (Piece('wildlife-dog', 261, 315, 129, .81, outside=True),),
             strength=.82, slug='sprucewalk', staging=scene_motion.sprucewalk),
    SceneMix('fjord', 'Lanterns under the aurora',
             'Warm lanterns cast gold reflections across the fjord beneath the northern lights.',
             'original', 'Clear', 0, None,
             (('sheltered-bay', .52), ('wind/eaves-at-midnight', .28)),
             (Piece('sky-lantern', 303, 152, 16, outside=True),
              Piece('sky-lantern', 204, 117, 25, outside=True),
              Piece('sky-lantern', 455, 135, 46, outside=True)),
             strength=.68, atmosphere=.83, slug='bluehour', staging=scene_motion.bluehour),
    SceneMix('boathouse', 'Fox at the picture window',
             'A red fox patrols the snow beyond the glass. Birch logs crackle by the tiled hearth.',
             'snowwood', 'Snow', .53, Fire('birch', .54, WIDE),
             (('wind/pines-under-snow', .42), ('wind/through-the-shutters', .18)),
             (Piece('wildlife-fox', 387, 207, 79, .77, outside=True),),
             slug='foxrun', staging=scene_motion.foxrun),
)


COLLECTIONS = {
    'Reading & study': READING,
    'Mornings & tea': MORNING,
    'Slow burns': SLOW_BURNS,
    'Changing light': CHANGING_LIGHT,
    'Estate escapes': scene_estates.catalog(SceneMix, Piece),
    'Music & company': COMPANY,
    'Quiet nights': EVENING,
    'Celebrations': CELEBRATIONS,
    'Open air': OUTDOORS,
    'Wildlife & gardens': NATURE,
    'In motion': IN_MOTION,
}


def _prop(base, piece):
    import atelier
    import nature
    import props
    key = piece.key
    # Atelier sprites have a narrow transparent border around the feet.
    # Place the object on the actual surface rather than aligning the PNG.
    if key in nature.ITEMS:
        item = nature.ITEMS[key]
        title = item['name']
        center = piece.floor - (item.get('ground', .965) - .5) * piece.width * item['aspect']
    elif 'atelier-' + key in atelier.ITEMS:
        key = 'atelier-' + key
        item = atelier.ITEMS[key]
        title = item['name']
        bottom = .86 if item['name'].endswith('tea & saucer') else .94
        center = piece.floor - (bottom - .5) * piece.width * item['aspect']
    else:
        title = next(row[1] for row in props.STYLES if row[0] == key)
        rise = {'cat': .22, 'beeswax': .66}
        center = piece.floor - rise.get(key, 0.) * piece.width
    program = nature.natural(key) if key in nature.ITEMS else props.default_actions(key)
    if piece.state:
        program[0]['state'] = piece.state
    layer = dict(track='T1', name=title, layer='prop', prop=key, scene_id=base['scene_id'],
                 start=0, duration=base['duration'], path=str(props.asset(key)), program=program,
                 opacity=1., rotation=0., x=piece.x / 640, y=center / 360, w=piece.width / 640)
    if piece.outside or key in nature.ITEMS:
        layer['outside'] = piece.outside
    if key in nature.ITEMS:
        layer.update(exposure=piece.exposure, flip_subject=piece.flip)
        if piece.season:
            layer['season'] = piece.season
        if piece.outside and 'shed' in nature.states(key):
            program[-1]['state'] = 'shed'
    elif key in atelier.ITEMS:
        layer.update(exposure=piece.exposure, contact=.92)
    elif key == 'beeswax':
        layer['firelight'] = dict(enabled=True, light=.65, density=.07, seed=162)
    elif key == 'meteor':
        layer['flight'] = dict(mode='random', motion='graze', direction='either', travel=.59,
                               seed=31, duration=1.45, fade=.22, gap_min=17., gap_max=28.)
    elif key == 'sky-lantern':
        layer['flight'] = dict(mode='whole', motion='hover', direction='left', travel=.09,
                               seed=piece.x, detail=.74)
    return layer


@lru_cache(maxsize=1)
def _beds():
    return {row['file']: row for row in util.stock()
            if row['file'].startswith(('ambience/', 'soundscapes/', 'wind/'))}


@dataclass(frozen=True, kw_only=True)
class Arrangement(Starter):
    layered = True
    mix: SceneMix

    def project(self):
        import props
        mix = self.mix
        base = self.spec.clip()
        seed = 1709 + self.spec.index * 67
        changes = dict(view=mix.view, weather=scenery.WEATHER.index(mix.weather), intensity=mix.intensity,
                       strength=mix.strength, atmosphere=mix.atmosphere, seed=seed,
                       aurora=scenery.AURORAS.index(mix.aurora), aurora_strength=mix.aurora_strength,
                       mode=scenery.PATTERNS.index(mix.lights))
        changes.update(mix.estate)
        base.update(name=self.name, starter=self.key, animation=scenery.settings(dict(base, animation=changes)))
        if mix.brightness:
            base['brightness'] = mix.brightness
        if mix.fire:
            fire = mix.fire
            project = scenery.fireplace_project(base, fire.wood, fire.garland)
            base, sound, insert, *_ = project['clips']
            sound.update(volume=fire.level, fade=.45, fire_id=base['scene_id'])
            insert.update(fire_id=base['scene_id'])
            insert['firelight'].update(fire.glow._asdict(), density=.08, seed=seed+1)
            if fire.surround != 'inset':
                scenery.fit_mantel(base, insert, fire.surround, project['clips'])
                title = next(row[1] for row in props.STYLES if row[0] == fire.surround)
                insert.update(name=title, prop=fire.surround, path=str(props.asset(fire.surround)))
            lanes = ('A2', 'A4')
        else:
            base.update(duration=192, scene_id=uuid4().hex)
            project = util.baseproject(self.name)
            project['clips'].append(base)
            lanes = ('A1', 'A2')
        clips = project['clips']
        pieces = [_prop(base, piece) for piece in mix.props]
        clips.extend(pieces)
        for lane, (stem, volume) in zip(lanes, mix.beds, strict=True):
            row = _beds()[(stem if '/' in stem else 'ambience/'+stem)+'.flac']
            clips.append(dict(track=lane, start=0, duration=base['duration'], volume=volume,
                              bed=True, name=row['name'], path=row['path'], fade=.65))
        if mix.staging:
            mix.staging(base, pieces, [c for c in clips if c['track'].startswith('A')])
        starter_details.apply(mix, clips)
        project.update(title=self.name, media=list(dict.fromkeys(c['path'] for c in clips)),
                       description=mix.detail+' Created with AI-assisted artwork and local sound layers.',
                       tags=', '.join((self.name, self.group, self.spec.name, mix.weather,
                                       'fireplace ambience' if self.fireplace else 'ambience')))
        return project


def catalog():
    import window_view
    entries = []
    for group, mixes in COLLECTIONS.items():
        for mix in mixes:
            spec = scenery.BY_KEY[mix.key]
            tags = [mix.name, group, mix.detail, spec.name, spec.group, mix.weather,
                    'ambience weather', spec.primary, spec.secondary]
            if spec.estate:
                tags.extend((spec.keywords, spec.tub, 'steam cooling'))
                if spec.tub:
                    options = dict(mix.estate)
                    tags.extend(('reflection', scenery.TUB_FINISHES[options.get('tub_finish', 0)],
                                 scenery.WATER_TINTS[options.get('water_tint', 0)],
                                 scenery.BUBBLE_STYLES[options.get('bubble_style', 0)]))
            if group == 'Reading & study':
                tags.append('focus work writing')
            elif group == 'Quiet nights':
                tags.append('sleep relax bedtime')
            if spec.windows:
                tags.extend(('window', window_view.VIEWS[mix.view]))
            if mix.aurora != 'Off':
                tags.extend(('aurora northern lights', mix.aurora))
            if mix.fire:
                tags.extend(('fireplace hearth mantel', mix.fire.wood, mix.fire.surround,
                             scenery.DECOR[mix.fire.garland] if mix.fire.garland else ''))
            tags.extend(stem.split('/')[-1].replace('-', ' ') for stem, _ in mix.beds)
            if mix.slug:
                tags.append(mix.slug)
                if any(piece.key.startswith('wildlife-') for piece in mix.props):
                    tags.append('wildlife nature animal')
                tags.extend(f'{piece.key.replace("-", " ")} {piece.season}' for piece in mix.props)
            if mix.staging:
                tags.extend(scene_motion.keywords(mix.staging))
            tags.extend(starter_details.keywords(mix))
            key = 'mix_' + (mix.slug or mix.key)
            poster = scenery.ART / 'posters' / (key + '.jpg')
            entries.append(Arrangement(key, mix.name, group, poster, spec.fireplace,
                                       ' '.join(tags).casefold(), spec, mix=mix))
    return tuple(entries)
