"""Interchangeable firebacks and side returns, independent of the grate."""
from random import Random

from room_mantel_home import TILES
from room_mantel_relief import part, shade


LININGS = ('As designed', 'Running bond', 'Herringbone', 'Fluted iron',
           'Pale firebrick', 'Blackened steel')
FLUTED = ('Slate hearth','Deco sunburst','Reeded travertine','Plaster & oak','Prairie walnut')
_HERRINGBONE = ('Marble hearth','Regency limestone','Barley twist','Provence arch')


def treatment(style, lining='As designed'):
    if lining!='As designed':
        return lining
    if style in FLUTED:
        return 'Fluted iron'
    return 'Herringbone' if style in _HERRINGBONE else 'Running bond'


def _fluted(m):
    m.box(0,.305,.493,1.05,.032,.786,'#272525','slate')
    for j in range(-24,25):
        m.box(j*.021,.285,.493,.013,.016,.786,'#363330','slate',.003)
    for side in (-1,1):
        m.box(.532*side,.069,.49,.022,.455,.778,'#2c2927','slate')


def _firebrick(m, herringbone):
    """Stagger the courses around both returns, with soot at the throat."""
    if herringbone:
        for shape,dye in zip(TILES,('#453931','#59463a','#493e37','#554337','#514138')):
            part(m,shape,(0,.3,.491),(1.044,.036,.783),dye,'fireclay')
    rng = Random(223)
    colors = ('#443932','#453a33','#503e33','#524136','#55443b','#503e35',
              '#483b34','#40342e','#352c29','#2e2826','#292422')
    for row,dye in enumerate(colors):
        z = .136 + row*.071
        if not herringbone:
            edges = [-.525, *(j*.21-.105*(row%2) for j in range(-2+row%2,3)), .525]
            for a,b in zip(edges,edges[1:]):
                m.box((a+b)*.5, .302+rng.uniform(-.001,.001), z, b-a-.003, .041, .068,
                      shade(dye,rng.uniform(.86,1.05)), 'fireclay', .002)
        returns = (-.161,.059,.282) if row%2 else (-.161,-.056,.154,.282)
        for side in (-1,1):
            for a,b in zip(returns,returns[1:]):
                m.box(.532*side, (a+b)/2, z, .023, b-a-.003, .068,
                      shade(dye,rng.uniform(.74,.91)), 'fireclay', .002)


def _pale(m):
    """Thin buff refractory splits. Smoke collects over the hottest logs."""
    rng = Random(507)
    buff = '#8e7d66'
    # A shallow bed leaves only the mortar joints visible between bricks.
    m.box(0,.303,.491,1.045,.032,.781,'#433b35','fireclay',.001)
    for row in range(17):
        z = .123+row*.046
        ends = (-.39375,-.13125,.13125,.39375) if row%2 else (-.2625,0,.2625)
        edges = (-.525,*ends,.525)
        smoke = (row/16)**3
        for a,b in zip(edges,edges[1:]):
            x = (a+b)/2
            plume = max(0,1-abs(x)/(.34+.16*smoke))
            tone = 1-.42*smoke-.23*plume-.14*max(0,1-row/4)
            m.box(x,.299+rng.uniform(-.001,.001),z,b-a-.0025,.036,.043,
                  shade(buff,tone*rng.uniform(.91,1.045)),'fireclay',.0017)
        ends = (-.161,.06,.282) if row%2 else (-.161,-.06,.164,.282)
        for side in (-1,1):
            for a,b in zip(ends,ends[1:]):
                tone = (.91-.36*smoke)*rng.uniform(.86,.99)
                m.box(side*.532,(a+b)/2,z,.023,b-a-.0025,.043,
                      shade(buff,tone),'fireclay',.0017)


def _steel(m):
    """Oxidised panel with two folded expansion seams and riveted edge bars."""
    plate,edge,stud = '#242525','#302f2e','#514e49'
    m.box(0,.305,.491,1.047,.029,.783,'#151515','metal',.003)
    m.box(0,.292,.491,.782,.019,.781,plate,'metal',.003)
    for side in (-1,1):
        m.box(.457*side,.294,.491,.123,.021,.781,'#282727','metal',.002)
        m.box(.394*side,.282,.491,.011,.009,.782,edge,'metal',.002)
        m.box(.501*side,.281,.491,.03,.014,.781,edge,'metal',.002)
        m.box(.532*side,.064,.491,.022,.45,.781,plate,'metal',.003)
        for z in (.143,.374,.608,.839):
            m.drum(.501*side,.274,z,.015,.015,.007,stud,'metal',
                   bevel=.0025,rot=(90,0,0))
    for z in (.116,.865):
        m.box(0,.28,z,.972,.012,.029,edge,'metal',.002)


def build(m, style, lining='As designed'):
    """Replace only the surfaces behind and beside the projected flame."""
    name = treatment(style,lining)
    if name=='Fluted iron':
        _fluted(m)
    elif name=='Blackened steel':
        _steel(m)
    elif name=='Pale firebrick':
        _pale(m)
    else:
        _firebrick(m,name=='Herringbone')
