"""Seven lounges built around different sofas, with editable fabrics and fittings."""
from room_models import HEARTH_COLORS
import room_rug_styles


def _rug(p, label, x, y, scale=1., angle=0):
    """Preserve the cut's proportions and return the surface height for furniture."""
    rug = room_rug_styles.make(label, x, y)
    rug.update(w=rug['w']*scale, d=rug['d']*scale, angle=angle)
    p.room['objects'].append(rug)
    return rug['h']


def _hearth(p, x, wall, style, wood):
    p.room['fire_loop'] = True
    return p.add('fireplace', x, wall-.39, hearth_style=style, color=HEARTH_COLORS[style],
                 fire=dict(wood=wood))


def _sunburst(p):
    p.footprint(7.6, 6.3, 3.55, .8)
    p.add('door', 7.6, 1.2)
    p.add('window', 0, 3.74, w=4.21, h=2.8, z=.34, window_style='Prairie')
    p.add('curtains', .22, 3.74, 90, w=4.91, h=3.28)
    for x in (1.17, 6.43):
        p.add('window', x, 6.3, w=1.66, h=2.8, z=.34, window_style='Fanlight')
    for x in (2.42, 5.18):
        p.pendant(x, 5.86, 1.42, .38)
    p.books('deco', 7.38, 4.27, 'Collectors’ gallery', -90, w=2.64, h=2.97, shelves=7)
    fire = _hearth(p, 3.8, 6.3, 'Deco sunburst', 'cherry')
    p.add('mirror', 3.8, 6.26, w=1.21, h=1.21, z=1.71)
    p.add('lamp', 1.04, 5.31)
    p.style()
    p.room.update(wall='#154546', floor='parquet', ambient=.73, daylight=.41, sun=.04,
                  warmth=.83, weather_loop=True)
    z = _rug(p, 'Midnight silk', 3.84, 3.17, .96)
    p.add('chesterfield', 1.62, 3.94, 68, color='#994729')
    stand = p.add('tulipside', 2.87, 2.71, z=z, finish='ebony')
    p.add('chair', 5.97, 3.84, -54, textile='velvet', color='#345564', pillows='Linen')
    p.add('stool', 4.72, 2.73, z=z, textile='velvet', color='#bf8234')
    p.on(fire, 'hourglass', -.66)
    p.on(fire, 'candle', .64, -.08, h=.28)
    p.on(fire, 'candle', .44, .05, h=.18)
    p.on(stand, 'roses')
    p.camera('Nightcap', (3.78, -.46, 1.52), (3.59, 5.57, 1.03), 24)
    p.camera('Brass rays', (3.84, 3.15, 1.04), (3.8, 5.97, .83), 28)
    p.camera('Buttoned leather', (4.22, 2.48, 1.1), (1.67, 3.78, .56), 29, aperture=5.6)
    p.camera('Last grains', (3.79, 4.96, 1.7), (3.14, 5.9, 1.5), 54, aperture=4)


def _riviera(p):
    p.footprint(8.45, 6.02, 3.6)
    p.add('door', 1.12, 0)
    p.add('opening', 5.35, 6.02, w=4.84, h=3.17, name='Lake terrace')
    p.add('balcony', 5.35, 7.2, 180, w=5.27, d=2.06)
    p.add('curtains', 5.35, 5.8, w=5.74, h=3.46)
    p.add('window', 8.45, 3.3, w=3.75, z=.38, h=2.79, window_style='Picture')
    p.books('cane', 1.36, 5.79, 'Modern ceramics', w=1.73, h=2.86, shelves=7)
    p.add('art', .04, 3.39, 90, w=1.84, h=1.14, z=1.45)
    p.pendant(6.49, 3.27, 1.51, .51)
    table = p.add('rounddining', 6.49, 3.27)
    for sign in (-1, 1):
        p.add('diningchair', 6.49, 3.27+.97*sign, 90-90*sign)
    p.style()
    p.room.update(wall='#e8d1a7', sun=1.38, altitude=29, azimuth=43, warmth=.67)
    p.add('sectional', 1.46, 2.99, 90, color='#497485')
    z = _rug(p, 'Braided oval', 3.59, 3.26, 1.24, 90)
    coffee = p.add('tambourcoffee', 3.4, 3.53, z=z, finish='oak')
    p.add('botany-lemon', 2.08, 5.03, 5, action='rustle', season='summer')
    p.add('botany-lemon', 7.52, 4.91, -51, phase=3., season='summer')
    p.on(table, 'harvest', .16, .08)
    p.on(table, 'vase', -.25, -.11, color='#2b5b71')
    p.on(coffee, 'books', -.17, angle=-17)
    p.on(coffee, 'wildflowers', .19, .07)
    p.camera('Lakeside', (5.13, .72, 1.41), (2.05, 4.35, 1.), 21)
    p.camera('Citrus grove', (3.1, 3.39, 1.19), (2.08, 5.05, .85), 32, aperture=4)
    p.camera('Sunday papers', (5.27, 2.25, 1.11), (1.99, 2.99, .65), 30, aperture=5.6)
    p.camera('At the table', (5.13, 1.76, 1.28), (6.52, 3.39, .95), 35, aperture=4)


def _marais(p):
    p.footprint(7.16, 6.04, 3.91)
    p.add('door', 0, 1.12)
    p.add('window', 0, 4.11, w=2.88, z=.53, h=2.95, window_style='Georgian')
    p.add('curtains', .21, 4.11, 90, w=3.49, h=3.69)
    p.add('window', 2.03, 6.04, w=2.96, z=.53, h=2.95, window_style='Georgian')
    p.add('chandelier', 2.45, 4.02, z=2.27, h=1.64, w=1.06, d=1.06)
    fire = _hearth(p, 4.91, 6.04, 'Provence arch', 'birch')
    p.add('art', 4.91, 6., z=1.77, w=1.54, h=1.08)
    p.books('provencal', 6.94, 4.39, 'Rare books', -90, w=2.45, h=3.39, shelves=8)
    p.add('mirror', 7.12, 1.71, -90, z=1.41, w=1.19, h=1.19)
    writing = p.add('brassconsole', 6.92, 1.71, -90)
    p.style()
    p.room.update(floor='parquet', azimuth=128, altitude=22, warmth=.56, weather_loop=True)
    z = _rug(p, 'Juniper scallop', 3.36, 3.05, 1.48)
    p.add('canape', 1.66, 4.48, 37, color='#ad5760')
    tea = p.add('gueridon', 2.74, 3.21, z=z)
    p.add('bench', 3.98, 2.27, 23, z=z, w=1.17, textile='velvet', color='#c88676')
    p.add('botany-lavender', 3.25, 5.44, season='spring')
    for x in (-.62, .62):
        p.on(fire, 'roses', x, w=.32, d=.32, h=.47)
    p.on(tea, 'heart', .08, -.1, angle=12)
    p.on(tea, 'candle', -.14, .12, h=.32)
    p.on(writing, 'inkwell', .41)
    p.on(writing, 'atlas', -.08, -.03)
    p.on(writing, 'tablelamp', -.51)
    p.camera('Visiting hours', (5.16, .21, 1.53), (3.43, 5.28, 1.12), 22)
    p.camera('Velvet and petals', (3.74, 2.38, 1.1), (1.79, 4.36, .69), 35, aperture=5.6)
    p.camera('Porcelain roses', (4.5, 4.67, 1.92), (4.29, 5.62, 1.6), 42, aperture=4)
    p.camera('The letter', (5.42, 1.05, 1.46), (6.9, 1.79, .99), 31, aperture=4)


def _prairie(p):
    p.room.update(height=3.07, curves={'0': .71},
                  outline=[[0,0], [8.84,0], [8.84,6.37], [5.59,6.37], [5.59,5.72], [0,5.72]])
    p.add('door', 8.84, 1.)
    p.add('window', 0, 3.4, w=3.54, z=.74, h=1.83, window_style='Prairie')
    p.add('window', 1.72, 5.72, w=2.77, z=.74, h=1.83, window_style='Prairie')
    p.add('window', 7.21, 6.37, w=2.61, z=.74, h=1.83, window_style='Prairie')
    p.add('window', 8.84, 4.68, w=2.56, z=.74, h=1.83, window_style='Prairie')
    fire = _hearth(p, 4.35, 5.72, 'Prairie walnut', 'hickory')
    p.add('art', 4.35, 5.68, w=1.65, h=.79, z=1.65)
    p.books('artsandcrafts', 1.73, 5.5, 'Collectors’ gallery', w=2.74, h=.71, shelves=2)
    desk = p.add('scandidesk', 7.2, 5.68, 180)
    p.add('diningchair', 7.23, 4.94, 168)
    p.pendant(7.22, 5.58, 1.07)
    p.add('lamp', 1.09, 4.67)
    p.style()
    p.room.update(wall='#bba480', floor='oak', sun=1.42, daylight=.89, warmth=.75,
                  azimuth=135, altitude=17, weather_loop=True)
    p.add('midcentury', 1.87, 3.49, 58, color='#9b502b')
    z = _rug(p, 'Saffron kilim', 4.13, 2.68, 1.04)
    coffee = p.add('sledcoffee', 3.3, 2.76, 58, z=z, finish='ebony')
    p.add('chair', 5.77, 3.75, -42, color='#526249', textile='leather', pillows='None')
    p.on(coffee, 'books', -.31, angle=9)
    p.on(coffee, 'vase', .23, .02, color='#638377')
    p.on(fire, 'candle', -.62, h=.35)
    p.on(fire, 'candle', -.41, -.05, h=.2)
    p.on(fire, 'urn', .61, w=.36, d=.32, h=.38)
    p.on(desk, 'atlas', .12, -.11, angle=7)
    p.on(desk, 'inkwell', -.37, .11)
    p.on(desk, 'books', .5, .14, angle=-9)
    p.add('botany-maple', 6.76, 8.71, -16, season='autumn', action='rustle')
    p.camera('Autumn afternoon', (4.36, -.42, 1.54), (3.87, 5.32, 1.09), 22)
    p.camera('Under the maple', (6.61, 4.13, 1.51), (7.25, 5.74, 1.04), 26, aperture=5.6)
    p.camera('Prairie lines', (4.34, 2.19, 1.27), (4.36, 5.3, 1.14), 24)
    p.camera('Walnut and wool', (4.69, 2.56, 1.16), (1.91, 3.43, .58), 28, aperture=5.6)


def _tidal(p):
    p.room.update(height=4.42, outline=[[0,0], [8.6,0], [8.6,5.61], [6.92,7.29],
                                       [1.68,7.29], [0,5.61]])
    p.add('door', 1.11, 0)
    p.add('window', 4.3, 7.29, w=4.91, z=.25, h=3.87, window_style='Picture')
    for sign in (-1, 1):
        p.add('window', 4.3+sign*3.46, 6.45, w=2.05, z=.25, h=3.87, window_style='Picture')
        p.add('window', 4.3+sign*4.3, 3.49, w=3.04, z=.25, h=3.87, window_style='Picture')
        p.pendant(4.3+sign*2.66, 5.48, 2.16, .41)
        p.pendant(4.3+sign*2.26, 5.66, 1.68, .3)
    p.style()
    p.room.update(sky='Ringed planet', sky_azimuth=1, sky_elevation=12, sky_speed=36,
                  star_light=1.78, moon_phase=.38, wall='#667888', floor='marble',
                  sun=.06, daylight=.53, ambient=.78, warmth=.29)
    z = _rug(p, 'Lagoon lattice', 4.3, 4.11, 1.02)
    for sign in (-1, 1):
        p.add('marea', 4.3+sign*2.41, 4.28, -69*sign, color='#e9e3d7')
        stand = p.add('tulipside', 4.3+sign*1.97, 2.72, finish='ebony')
        p.on(stand, 'candle', h=.26, color='#dac5a4')
    chart = p.add('lowtable', 4.3, 4.23, w=1.56, z=z, finish='ebony')
    p.on(chart, 'armillary', -.41)
    p.on(chart, 'atlas', .27, -.09, angle=7)
    p.on(chart, 'candle', .57, .21, h=.19)
    p.camera('High tide', (4.3, .22, 1.26), (4.3, 6.71, 1.43), 22)
    p.camera('Orbit', (4.3, 4.72, 1.02), (4.3, 7.29, 1.54), 44)
    p.camera('Celestial brass', (4.27, 3.32, .89), (3.89, 4.23, .67), 27, aperture=4)
    p.camera('The curve', (4.97, 2.31, 1.06), (1.96, 4.34, .59), 36, aperture=5.6)


def _matinee(p):
    p.footprint(7.26, 5.67, 3.29, .6)
    p.add('door', 0, 1.02)
    p.add('window', 7.26, 3.19, w=3.64, z=.68, h=2.27, window_style='Double-hung')
    p.add('curtains', 7.05, 3.19, -90, w=3.89, h=3.12)
    for i, x in enumerate((1.01, 6.25)):
        p.books('scaffold', x, 5.45, 'Listening room', w=1.55, h=3.02, seed=5+i, shelves=8)
    p.add('art', 3.63, 5.63, w=2.73, h=1.48, z=1.36)
    p.style()
    p.room.update(wall='#93424b', floor='walnut', ambient=1.31, sun=.89, daylight=1.19, exposure=.68,
                  warmth=.69, azimuth=33, altitude=23, weather_loop=True)
    p.add('recliner', 3.63, 4.39, color='#345469')
    for x in (2.02, 5.24):
        end = p.add('caneside', x, 4.33, finish='walnut')
        p.on(end, 'tablelamp', color='#d4a469')
    p.add('botany-fern', 5.99, 3.49, action='calm')
    z = _rug(p, 'Garnet round', 3.63, 2.23, 1.11)
    stand = p.add('tambourcoffee', 2.98, 2.48, z=z, finish='walnut', w=.84, d=.84)
    p.on(stand, 'pie', -.12, -.12, angle=-12)
    p.on(stand, 'books', .09, .18, angle=9)
    p.add('wildlife-corgi', 4.16, 2.65, -32, z=z, action='watch',
          cues=[dict(state='listen', start=0, duration=6), dict(state='look', start=6, duration=6)])
    p.camera('Front row', (3.63, -.27, 1.39), (3.63, 4.61, .83), 24)
    p.camera('A rapt audience', (3.72, 1.24, .41), (4.21, 2.63, .2), 49, aperture=5.6)
    p.camera('Intermission', (2.73, 1.71, .92), (2.91, 2.45, .48), 34, aperture=4)
    p.camera('The collection', (2.08, 3.13, 1.82), (1.16, 5.47, 1.93), 32)


def _duvet(p):
    p.footprint(6.84, 5.79, 3.46, .74)
    p.add('door', 6.84, 1.13)
    p.add('window', 2.34, 5.79, w=3.75, h=2.7, z=.41, window_style='Diamond lattice')
    p.add('window', 0, 3.34, w=3.8, h=2.7, z=.41, window_style='Picture')
    p.add('curtains', .21, 3.34, 90, w=4.43, h=3.29)
    fire = _hearth(p, 5.49, 5.79, 'Reeded travertine', 'cedar')
    p.add('mirror', 5.49, 5.74, z=1.75, w=1.04, h=1.04)
    p.books('bauhaus', 6.62, 3.39, 'Modern ceramics', -90, w=2.24, h=2.76, shelves=7)
    p.add('lamp', .74, 4.98)
    p.style()
    p.room.update(ambient=.84, daylight=.93, sun=.32, warmth=.51, wall='#879da7',
                  floor='walnut', weather_loop=True)
    p.add('cloud', 2.47, 4.31, 12, drape='Right arm')
    z = _rug(p, 'Cloud bouclé', 3.43, 2.38, 1.42, 9)
    tea = p.add('tulipside', 2.51, 2.64, z=z, finish='ash')
    p.on(tea, 'books', angle=7)
    p.on(fire, 'vase', -.54, color='#546f7c')
    p.on(fire, 'candle', .64, h=.41)
    p.on(fire, 'candle', .42, -.08, h=.27)
    p.add('wildlife-mainecoon', 4.04, 2.74, 52, z=z, action='breathing',
          cues=[dict(state='nestle', start=3, duration=6)])
    p.add('botany-fern', .85, 2.93, season='winter')
    p.camera('Snowed in', (4.49, -.06, 1.17), (3.55, 4.96, .88), 23)
    p.camera('Sleeping in', (4.86, 1.73, .34), (4.04, 2.74, .17), 49, aperture=5.6)
    p.camera('Cedar fire', (5.54, 2.64, 1.13), (5.49, 5.39, .89), 28)
    p.camera('A soft landing', (3.49, 1.06, 1.36), (2.32, 4.42, .66), 34, aperture=4)


def catalog(scene):
    group = 'Designer lounges'
    return {
        'sunburst': scene('Deco after dark', group, 'A leather Chesterfield and brass sunburst by the city lights',
                          'jewel', _sunburst, 'midtown', 'Rain', .41),
        'riviera': scene('Lemon terrace', group, 'A striped Harbor chaise between lemon trees and Lake Como',
                         'coastal', _riviera, 'bellagio'),
        'marais': scene('The rose salon', group, 'Spring petals, a Regency settee and roses on a Provence arch',
                        'rose', _marais, 'garden', 'Cherry blossoms', .71),
        'prairie': scene('Prairie house', group, 'Autumn maple, a Walnut studio sofa and a hickory fire',
                         'harvest', _prairie, 'larches', 'Falling leaves', .63),
        'tidal': scene('Tide pools', group, 'Twin Marea curves beneath a ringed planet over the fjord',
                       'midnight', _tidal, 'fjord'),
        'matinee': scene('Sunday matinee', group, 'A corgi, lattice pie and a cinema recliner on a rainy day',
                         'modern', _matinee, 'redwoods', 'Rain', .63),
        'duvet': scene('Snow day', group, 'A silver Maine Coon dozing on bouclé beside a Cloud sofa',
                       'nordic', _duvet, 'snowwood', 'Blizzard', .49),
    }
