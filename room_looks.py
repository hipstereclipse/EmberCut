"""Coordinated 3D finishes and local recommendations from an editable room."""
from collections import Counter
from dataclasses import dataclass
from math import dist

import room_holidays
import room_throws
from room_models import MODELS, SHELVES

HOLIDAYS = {'tree': ('Christmas',), **room_holidays.HOLIDAYS}


@dataclass(frozen=True)
class Style:
    name: str
    description: str
    floor: str
    wood: str
    wall: str
    upholstery: str
    accent: str
    trim: str
    pattern: str
    # Ornaments, bulbs, garland, topper, skirt and gift wrap.
    tree: tuple
    # Ambient, sun, daylight, warmth, exposure and film stock.
    light: tuple
    views: tuple
    occasions: tuple
    extras: tuple


STYLES = {
    'alpine': Style('Alpine lodge', 'Evergreen wool, red tartan and honeyed oak',
        'oak','oak','#e6d4b5','#275347','#a32a37','#efce87','Tartan',
        ('Ruby & gold','Warm white','Gold beads','Gold star','Tartan','Wrapped'),
        (.78,1.22,.83,.83,0.,'Amber print'),('snowwood','highlands'),('Christmas',),
        ('tree','wreath','stocking','garland','nutcracker','gifts','candle','fireplace')),
    'frost': Style('Winter glass', 'Ice blue, silver and marble in soft light',
        'marble','ash','#d2dfe8','#486786','#79b3df','#f2f5ef','Windowpane',
        ('Frost & silver','Ice blue','Silver beads','Silver star','Ivory','Wrapped'),
        (1.12,.73,1.12,.24,.08,'Blue hour'),('fjord','snowwood'),('Hanukkah','Christmas'),
        ('snowman','tree','starburst','mirror','vase','pendant','candle')),
    'nordic': Style('Nordic linen', 'Oatmeal knits, soft sage and pale wood',
        'oak','maple','#ede8d9','#c5bba4','#647f68','#f6efdc','Plain knit',
        ('Woodland','Warm white','Popcorn','Bow','Ivory','Kraft paper'),
        (1.1,1.27,1.15,.44,0.,'Natural film'),('redwoods','snowwood','fjord'),('Christmas','Midsummer'),
        ('plant','candle','vase','wildflowers','books','pillow','rug')),
    'rose': Style('Rose garden', 'Blush velvet, copper and dusky rose',
        'walnut','cherry','#efdbce','#ba837f','#922e50','#f3b79b','Chevron',
        ('Rose & copper','Candlelight','Velvet ribbon','Bow','Ivory','Wrapped'),
        (.92,1.05,.76,.75,.06,'Amber print'),('garden','bellagio'),("Valentine's Day",'Birthday'),
        ('roses','heart','candle','pillow','mirror','tulips')),
    'jewel': Style('Peacock salon', 'Rich teal, berry silk and brass by lamplight',
        'parquet','walnut','#41615d','#233e54','#a33169','#e7b961','Chevron',
        ('Jewel tones','Multicolor','Gold beads','Finial','Crimson','Wrapped'),
        (.74,.72,.66,.69,.14,'Natural film'),('midtown','tarn'),('Diwali','Eid','Ramadan','Birthday'),
        ('vase','candle','mirror','armillary','tablelamp','rug','roses')),
    'harvest': Style('Harvest gold', 'Russet checks, wheat and toasted chestnut',
        'walnut','walnut','#e8c996','#9a4f30','#d5812e','#f2dcac','Tartan',
        ('Woodland','Candlelight','Gold beads','Gold star','Tartan','Kraft paper'),
        (.86,1.56,.91,.83,.02,'Amber print'),('larches','redwoods'),('Thanksgiving','Halloween','Kwanzaa'),
        ('pumpkin','wheat','harvest','pie','candle','books','vase')),
    'midnight': Style('Midnight velvet', 'Indigo, plum and old gold in low light',
        'aged','ebony','#51465e','#372d49','#744074','#e7a745','Windowpane',
        ('Jewel tones','Multicolor','Silver beads','Silver star','Crimson','Wrapped'),
        (.61,.14,.44,.38,.2,'Blue hour'),('tarn','midtown','fjord'),('Halloween',"New Year's Eve"),
        ('candle','mirror','books','hourglass','tablelamp','starburst')),
    'lantern': Style('Lantern glow', 'Claret, jade and gilded trim on walnut',
        'walnut','rosewood','#e2b987','#305652','#b52c2f','#ffd280','Stripes',
        ('Ruby & gold','Candlelight','Velvet ribbon','Finial','Crimson','Wrapped'),
        (.75,.48,.56,.88,.07,'Amber print'),('garden','midtown'),('Lunar New Year','Kwanzaa','Diwali'),
        ('redlantern','mandarins','envelopes','vase','candle','screen')),
    'coastal': Style('Salt & sand', 'Sea blue stripes, limestone and driftwood',
        'marble','driftwood','#ede6d6','#577e90','#2a6387','#fff4ce','Stripes',
        ('Frost & silver','Warm white','Silver beads','Finial','Ivory','Kraft paper'),
        (1.06,1.65,1.35,.48,0.,'Natural film'),('lagoon','bellagio'),('Midsummer',),
        ('curtains','plant','wildflowers','vase','rug','pillow','mirror')),
    'library': Style('Old library', 'Bottle green, oxblood and dark bookcases',
        'aged','mahogany','#93866c','#563225','#174c40','#be944d','Tartan',
        ('Woodland','Candlelight','Velvet ribbon','Gold star','Tartan','Kraft paper'),
        (.81,1.13,.72,.74,.06,'Amber print'),('highlands','larches'),("St Patrick's Day",),
        ('books','globe','atlas','inkwell','tablelamp','armillary','candle')),
    'dawn': Style('Spring morning', 'Sage cotton, lilac and primrose in sunshine',
        'oak','ash','#e8ebd1','#91a686','#9979ad','#fbe490','Windowpane',
        ('Rose & copper','Warm white','Popcorn','Bow','Ivory','Kraft paper'),
        (1.04,1.5,1.3,.53,.05,'Natural film'),('garden','bellagio'),('Easter',"St Patrick's Day",'Midsummer'),
        ('tulips','wildflowers','plant','shamrock','bunny','vase')),
    'modern': Style('City monochrome', 'Ivory and charcoal against cool concrete',
        'concrete','ebony','#bdbeba','#3b4148','#ded8c6','#5e626a','Plain knit',
        ('None','Warm white','None','Silver star','None','None'),
        (1.,.91,1.06,.31,0.,'Neutral'),('midtown',),("New Year's Eve",),
        ('mirror','pendant','vase','plant','rug','art','tablelamp')),
}


def dress(obj, key):
    """Apply only the trimmings, preserving upholstery, foliage and placement."""
    style = STYLES[key]
    if room_throws.sofa(obj):
        obj.update(throw=style.pattern, throw_color=style.accent, throw_trim=style.trim)
        if obj['kind']=='sofa' and obj.get('pillows')!='None':
            obj['pillows']='Coordinated'
    elif obj['kind'] == 'tree':
        obj.update(zip(('ornaments','lights','garland','topper','skirt','gifts'),style.tree))


def apply(room, key, *, finishes=True, lighting=True):
    """Re-style without changing architecture, layout, cameras or object links."""
    style = STYLES[key]
    if lighting:
        room.update(zip(('ambient','sun','daylight','warmth','exposure','look'),style.light))
        room['grade'] = .75
    if finishes:
        room.update(wall=style.wall, floor=style.floor)
    cushions = Counter()
    for obj in room['objects']:
        kind = obj['kind']
        dress(obj, key)
        if kind == 'pillow':
            # Coordinate independent cushions without changing cuts or their placement.
            parent = obj.get('support',[-1])[0]
            trio = style.accent, style.trim, style.upholstery
            i = cushions[parent]
            obj.update(color=trio[i%3], trim=trio[(i+1)%3])
            cushions[parent] += 1
        elif kind in ('vase','rug','tablelamp'):
            obj['color'] = style.accent
        elif kind in ('curtains','candle','lamp'):
            obj['color'] = style.trim
        elif finishes and kind in (*room_throws.SOFAS,'chair','bed','bench','stool'):
            obj['color'] = style.upholstery if kind != 'chair' else style.accent
            if kind != 'bed':
                obj['textile'] = {'rose':'velvet','jewel':'velvet','midnight':'velvet',
                                  'library':'leather','harvest':'leather','nordic':'boucle',
                                  'frost':'boucle'}.get(key,'fabric')
        elif finishes and (kind in SHELVES or kind in ('chest','console','door','diningchair')
                           or MODELS.get(kind, (None,None))[1] in ('Tables','Staircases','Interior balconies')):
            obj['finish'] = style.wood


def _occasions(kinds):
    # A shared item like a gift box is ambiguous. A tree beside it narrows the match.
    counts = Counter()
    for k in kinds:
        tags = HOLIDAYS.get(k,())
        for tag in tags:
            counts[tag] += 1/len(tags)
    best = max(counts.values(),default=0)
    return {tag for tag,n in counts.items() if n==best}


def _signals(room):
    """Collect each signal once so a wall of bookcases counts as one cue."""
    objects = room['objects']
    kinds = {o['kind'] for o in objects}
    occasions = _occasions(kinds)
    colors = {o['color'] for o in objects if o['kind'] in
              (*room_throws.SOFAS,'chair','rug','pillow','curtains','bed','vase','bench','stool')}
    colors.update(o['throw_color'] for o in objects if room_throws.sofa(o) and
                  o.get('throw_color') and o.get('throw','None')!='None')
    cues = {}
    if kinds & {'globe','atlas','armor','gothic','librarytable','inkwell','armillary'}:
        cues['library'] = 'study furnishings'
    if kinds & {'fireplace','stove'}:
        cues['alpine'] = 'hearth'
    for obj in objects:
        if obj['kind']=='tree':
            ornaments=obj.get('ornaments','Ruby & gold')
            for key,style in STYLES.items():
                if ornaments==style.tree[0]:
                    cues[key]='tree palette'
    weather = room.get('weather')
    if weather in ('Snow','Blizzard'):
        cues['frost'] = 'snowfall'
    if weather == 'Falling leaves':
        cues['harvest'] = 'autumn leaves'
    if weather == 'Cherry blossoms':
        cues['rose'] = 'cherry blossoms'
    if weather in ('Storm','Hurricane','Fireflies') or room['daylight'] < .4:
        cues['midnight'] = 'low light'
    return occasions, colors, cues


def ranked(room):
    """Rank looks from placed decorations, palette, surroundings and materials."""
    occasions, colors, cues = _signals(room)
    scores = {}
    for key, style in STYLES.items():
        matches = []
        holidays = [tag for tag in style.occasions if tag in occasions]
        if holidays:
            matches.append((7, holidays[0]+' décor'))
        if key in cues:
            matches.append((4, cues[key]))
        if room['outside'] in style.views:
            matches.append((3, 'window view'))
        if room['floor'] == style.floor:
            matches.append((1.5, style.floor+' floor'))
        if any(o.get('finish') == style.wood for o in room['objects']):
            matches.append((2, style.wood+' furniture'))
        def close(a,b):
            return max(0., 1-dist(bytes.fromhex(a[1:]),bytes.fromhex(b[1:]))/95)
        affinity = sum(max((close(c,p) for c in colors),default=0.)
                       for p in (style.upholstery,style.accent,style.trim))
        if affinity > .45:
            matches.append((2*affinity, 'fabric colors'))
        if close(room['wall'],style.wall) > .6:
            matches.append((1.,'wall color'))
        scores[key] = sum(weight for weight,_ in matches), [s for _,s in sorted(matches,reverse=True)]
    return [(key,' · '.join(scores[key][1][:2])) for key in
            sorted(scores, key=lambda k:scores[k][0], reverse=True)]


def suggestions(room):
    """Prioritize missing companions for a holiday already being staged."""
    kinds = {o['kind'] for o in room['objects']}
    occasions = _occasions(kinds)
    related = [k for k,tags in HOLIDAYS.items() if occasions.intersection(tags)]
    extras = STYLES[ranked(room)[0][0]].extras
    choices = [k for k in dict.fromkeys(related+list(extras)) if k not in kinds and
               (not occasions or k not in HOLIDAYS or k in related)]
    if len(choices)<4:
        for k in ('vase','candle','plant','mirror','tablelamp','books','art','rug','pendant'):
            if k not in kinds and k not in choices:
                choices.append(k)
                if len(choices)==4:
                    break
    return choices
