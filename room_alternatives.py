"""Local replacements for the room builder, independent of selection and history."""
import room_balconies
import room_life
import room_looks
import room_models as models
import room_pillows
import room_stairs
import room_sofas
import room_throws


# The Furnish sections are broad. A window shouldn't suggest a fireplace just
# because both are in Structure. Some pieces have more than one use.
FAMILIES = (
    ('door', 'glassdoor', 'opening'),
    ('gallery', 'balcony'),
    ('curtains', 'blinds'),
    ('fireplace', 'stove'),
    ('chair', 'diningchair', 'stool', 'bench'),
    (*room_throws.SOFAS, 'chair'),
    ('table', 'lowtable', 'tambourcoffee', 'sledcoffee'),
    ('side', 'endtable', 'gueridon', 'chess', 'tulipside', 'caneside'),
    ('dining', 'trestle', 'refectory', 'gateleg', 'librarytable', 'island', 'rounddining', 'crossdining'),
    ('desk', 'bureau', 'partners', 'parquetdesk', 'librarytable', 'scandidesk', 'campaign'),
    ('console', 'baroque', 'chest', 'brassconsole'),
    models.SHELVES,
    tuple(room_stairs.MODELS),
    tuple(room_balconies.MODELS),
    ('art', 'mirror', 'blackboard'),
    ('globe', 'armillary', 'hourglass'),
    ('books', 'atlas', 'inkwell'),
    ('lamp', 'tablelamp'),
    ('pendant', 'chandelier', 'redlantern'),
    ('candle', 'diya', 'fanous', 'advent', 'kinara', 'menorah'),
    ('vase', 'urn', 'tulips', 'roses', 'wildflowers', 'shamrock', 'wheat'),
    ('wreath', 'starburst', 'stocking'),
    ('garland', 'marigold'),
    ('snowman', 'nutcracker', 'ghost', 'bunny'),
    ('jackolantern', 'pumpkin', 'ghost', 'witchhat'),
    ('harvest', 'eggbasket', 'mandarins'),
    ('pie', 'dates', 'heart'),
    ('partyhat', 'witchhat'),
    ('plant', *(k for k,m in room_life.MODELS.items() if m[1]=='Plants')),
    tuple(k for k,m in room_life.MODELS.items() if m[1]=='Trees'),
    *(tuple('wildlife-'+slug for slug in family) for family in room_life.FAMILIES.values()),
)


def related(kind):
    """Distinct siblings in catalogue order, with no transitive matches."""
    return tuple(dict.fromkeys(k for group in FAMILIES if kind in group for k in group if k!=kind))


_FABRIC = {'Oatmeal':'#e4d5bd', 'Pine green':'#254842', 'Wine red':'#762637', 'Indigo':'#2f4269'}
_FESTIVE = {'Cranberry':'#9b1e40', 'Marigold':'#efa330', 'Peacock':'#13767c', 'Cobalt':'#364bb1'}
_FINISHES = {
    'pillar': {'Ivory marble':'#eee6d6', 'Green marble':'#315548', 'Dark slate':'#40404b'},
    'armor': {'Antique brass':'#bd8d4b', 'Burnished copper':'#b76e4c', 'Gunmetal':'#45464b'},
    'tablelamp': {'Celadon':'#91b398', 'Terracotta':'#bd6240', 'Midnight glaze':'#283456'},
    'curtains': _FABRIC, 'bed': _FABRIC, 'rug': _FABRIC, 'books': _FABRIC, 'lamp': _FABRIC,
    'stove': {'Ivory enamel':'#e3dbc7', 'Forest enamel':'#25544a', 'Oxblood enamel':'#811e2e'},
    'wildlife-monarch': {'Amber':'#e4a332', 'Pearl':'#fff4d8', 'Scarlet':'#c92722'},
    'wildlife-morpho': {'Turquoise':'#22abbd', 'Violet':'#764dd5', 'Sapphire':'#234baf'},
}
_WOODS = ('ladder','screen','clockcase','blinds','gallery','balcony','table','lowtable')
_UPHOLSTERY = (('Saddle leather','leather','#895032'), ('Forest velvet','velvet','#234e46'),
               ('Cream bouclé','boucle','#eee1ca'), ('Indigo linen','fabric','#33466b'))


def _designs(obj, siblings):
    """Return named settings for pieces which have interchangeable designs."""
    kind = obj['kind']
    if kind=='window':
        for style in models.WINDOW_STYLES:
            yield style, dict(window_style=style)
    elif kind=='rug' and 'rug' in models.DECOR:
        import room_rugs
        import room_rug_styles
        for name,style in room_rug_styles.DESIGNS.items():
            settings = {}
            room_rug_styles.dress(settings,name)
            if 'rug_outline' in obj and not style.outline:
                settings['rug_outline'] = None
            # Start from the authored dimensions on every swap. A runner
            # followed by a round rug must not leave a runner-sized circle.
            if any(obj.get(k)!=v for k,v in settings.items()):
                settings.update(w=style.w,d=style.d)
                yield name, settings
        for name in room_rugs.DESIGNS:
            settings = {}
            room_rugs.dress(settings,name)
            yield name, settings
        for design,name in getattr(room_rugs,'PHOTOS',{}).items():
            settings = dict(color=obj['color'],rug_pattern=obj.get('rug_pattern'))
            room_rugs.dress(settings,design)
            yield name, settings
    elif kind=='pillow':
        for cut in room_pillows.CUTS:
            if cut!=obj.get('pillow_style','Square'):
                item = obj.copy()
                room_pillows.reshape(item,cut)
                yield cut+' pillow', {key:v for key,v in item.items() if v!=obj.get(key)}
    elif kind=='tree':
        for key,style in room_looks.STYLES.items():
            settings = dict(kind=kind)
            room_looks.dress(settings,key)
            del settings['kind']
            yield style.name, settings
    elif kind in models.UPHOLSTERED:
        yield 'Original upholstery', dict(textile=room_sofas.TEXTILES.get(kind,'fabric'),color=models.MODELS[kind][-1])
        for name,fabric,color in _UPHOLSTERY:
            yield name, dict(textile=fabric,color=color)
    elif kind in _WOODS:
        for finish in ('original','ash','walnut','ebony','cherry'):
            if kind!='gallery' or finish!='walnut':
                yield finish.title(), dict(finish=finish)
    elif kind in _FINISHES or len(siblings)<2:
        yield 'Original finish', dict(color=models.MODELS[kind][-1])
        for name,color in _FINISHES.get(kind,_FESTIVE).items():
            yield name, dict(color=color)


def alternatives(obj):
    """Yield (label, model key, editable overrides), excluding the current look."""
    kind = obj['kind']
    if kind not in models.MODELS:
        return
    siblings = related(kind)
    if kind in room_life.FAMILY:
        # Show breeds which can keep the entire animation first.
        cues = room_life.cues(obj)
        def lost_motion(target):
            actions = room_life.ACTIONS[target]
            return sum(row['state'] not in actions for row in cues), room_life.action(obj) not in actions
        siblings = sorted(siblings,key=lost_motion)
    if kind in ('fireplace','stove'):
        for style in models.HEARTH_STYLES:
            if kind=='stove' or style!=obj.get('hearth_style',models.HEARTH_STYLES[0]):
                yield style, 'fireplace', dict(hearth_style=style,color=models.HEARTH_COLORS[style])
        if kind=='fireplace':
            yield models.MODELS['stove'][0], 'stove', {}
            return
        siblings = ()
    for target in siblings:
        yield models.MODELS[target][0], target, {}

    # Older rooms leave factory values implicit. Compare effective settings
    # so the current design is excluded even when its keys are missing.
    current = dict(textile='fabric',finish='original')
    current.update(models.decor_options(obj))
    current.update(obj)
    current['color'] = current['color'].lower()
    for name,settings in _designs(obj,siblings):
        if any(current.get(key)!=value for key,value in settings.items()):
            yield name, kind, settings
