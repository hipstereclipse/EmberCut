"""Furnished starter sets with cameras for the room, the activity and a detail.

All offsets on desks, mantels and galleries use their support's local axes.
Distances are metres. Use the same components as the interactive builder.
"""


def _mantel(p, x, wall, artwork='art'):
    fire = p.add('fireplace', x, wall-.39)
    if artwork:
        p.add(artwork, x, wall-.04, z=1.68)
    p.room['fire_loop'] = True
    return fire


def _embers(p, x, wall):
    # Leave the entire flame projection inside frame, even in this close shot.
    p.camera('Glowing embers', (x, wall-2.66, .88), (x, wall-.5, .68), 29)


def bookbinder(p):
    p.footprint(7.8, 5.7, 3.56)
    p.add('door', 7.8, 1.2)
    p.add('window', 0, 3.1, w=3.2, h=2.56, z=.57)
    p.add('curtains', .22, 3.1, 90, h=3.32)
    for i, x in enumerate((1., 2.27, 5.53, 6.8)):
        p.books('fluted', x, 5.47, 'Rare books' if i % 2 else 'Classic library',
                seed=i, w=1.26, h=3.32, shelves=9)
    fire = _mantel(p, 3.9, 5.7)
    p.add('ladder', 6.52, 4.86)
    p.add('rug', 3.9, 2.48, w=5.66, d=4.01)
    p.add('chair', 2.08, 3.54, 43, z=.018)
    p.add('lamp', 1.69, 4.41, z=.018)
    stand = p.add('endtable', 2.82, 2.99, z=.018)
    p.add('loveseat', 5.45, 2.84, -69, z=.018, drape='Left arm', pillows='Coordinated')
    desk = p.add('bureau', 2.11, 1.18, 24, z=.018)
    p.add('diningchair', 1.8, 1.86, 18, z=.018)
    p.style()
    p.room.update(wall='#41544b', ambient=.57, sun=.33, daylight=.56, warmth=.9)
    p.on(fire, 'candle', -.72, h=.35)
    p.on(fire, 'candle', -.51, -.11, h=.18)
    p.on(fire, 'hourglass', .64)
    p.on(stand, 'books', angle=8)
    p.on(desk, 'atlas', -.09, -.13, angle=5)
    p.on(desk, 'inkwell', .42, .06)
    p.on(desk, 'books', -.51, .18, angle=-9)
    p.camera('After closing', (3.5, .97, 1.16), (3.98, 5.48, 1.21), 23)
    _embers(p, 3.9, 5.7)
    p.camera('The open book', (2.74, .41, 1.34), (2.18, 1.17, .92), 29, aperture=4)


def whiteout(p):
    p.footprint(7.6, 6.2, 3.44, .64)
    p.add('door', 0, 1.05)
    p.add('opening', 5.06, 6.2, name='Picture window', w=4.46, h=2.86, z=.22)
    p.add('window', 7.6, 3.86, w=3.85, h=2.86, z=.22)
    fire = _mantel(p, 1.55, 6.2, 'mirror')
    p.add('rug', 3.84, 3.05, w=5.9, d=3.35)
    p.add('loft', 6., 3.39, -87, z=.018, drape='Right arm', pillows='Linen')
    p.add('lamp', 6.82, 5.22)
    p.add('bench', 4.44, 5.58, w=2.15)
    p.add('stool', 2.83, 1.96, z=.018)
    tea = p.add('lowtable', 4.08, 3.42, 93, z=.018, w=1.69)
    p.style()
    p.room.update(daylight=.8, ambient=.75, sun=.24, warmth=.37,
                  wall='#c1ccce', weather_loop=True)
    p.on(fire, 'vase', -.65, color='#83909f')
    p.on(fire, 'candle', .65)
    p.on(tea, 'books', -.43, angle=-12)
    p.on(tea, 'candle', .33, h=.36)
    p.on(tea, 'candle', .53, .08, h=.19)
    p.camera('Snow squall', (2., .48, 1.3), (3.58, 5.73, 1.05), 24)
    p.camera('Across the fjord', (3.52, 2.6, 1.03), (5., 6.2, 1.38), 29)
    _embers(p, 1.55, 6.2)


def gambit(p):
    p.footprint(6.65, 5.92, 3.27)
    p.add('door', 6.65, 1.13)
    p.add('window', 1.37, 5.92, w=1.85, z=.61, h=2.18)
    p.add('window', 0, 3.33, w=3.52, z=.61, h=2.18)
    fire = _mantel(p, 4.24, 5.92)
    p.add('clockcase', 5.97, 5.5, -23)
    p.add('rug', 3.19, 3.08, w=5.19, d=3.37)
    p.add('chess', 2.48, 3.36, -14, z=.018)
    p.add('chair', 1.49, 3.6, 72, z=.018, pillows='None')
    p.add('chair', 3.46, 3.1, -97, z=.018, pillows='None')
    p.add('lamp', 1.13, 4.51, z=.018)
    p.add('plant', .66, 5.29, 19)
    p.add('stool', 5.05, 2.02, z=.018)
    p.books('barrister', 6.43, 3.41, 'Collectors’ gallery', -90, w=2., h=2.64)
    p.style()
    p.room.update(azimuth=161, altitude=19, sun=1.26, daylight=.84, weather_loop=True)
    p.on(fire, 'books', -.56, angle=9)
    p.on(fire, 'candle', .57, h=.38)
    p.room['garden'] = [
        dict(key='wildlife-deer', state='graze', bearing=311.2, elevation=-3.28,
             angle=5.3, light=.61, mirror=True)]
    p.camera('Opening move', (4.98, .41, 1.27), (3.42, 4.61, 1.), 25)
    p.camera('The board', (2.11, 2.28, 1.46), (2.48, 3.36, .78), 33, aperture=5.6)
    _embers(p, 4.24, 5.92)
    p.camera('Through the larches', (2.2, 1.1, 1.34), (0, 3.17, 1.25), 54)


def stocking(p):
    p.footprint(6.46, 5.17, 3.1)
    p.add('door', 0, .97)
    p.add('window', 4.83, 5.17, w=2.39, z=.5, h=2.21)
    p.add('window', 6.46, 3.3, w=2.9, z=.5, h=2.21)
    p.add('curtains', 6.24, 3.3, -90, w=3.54, h=2.96)
    fire = _mantel(p, 2.09, 5.17, None)
    p.add('wreath', 2.09, 5.06, z=1.69, w=.91, h=.91)
    p.add('tree', 4.56, 4.02, -18, h=2.73, w=1.73, d=1.73)
    p.add('rug', 3.04, 1.97, w=5.07, d=2.06)
    p.add('loveseat', 1., 2.49, 79, z=.018, drape='Right arm', pillows='Linen')
    p.add('lamp', .62, 3.82)
    p.style()
    p.room.update(wall='#acbba4', warmth=.71, sun=1.39, azimuth=47, altitude=23)
    p.add('garland', 2.09, 4.31, z=1.02)
    for x, color in ((1.43, '#84292a'), (2.75, '#366759')):
        p.add('stocking', x, 4.34, z=.78, color=color)
    p.on(fire, 'nutcracker', .63)
    p.on(fire, 'advent', -.51)
    p.add('gifts', 4.26, 2.68, -11, z=.018)
    p.add('gifts', 5.22, 2.66, 17, z=.018, w=.62, h=.37)
    p.add('snowman', 3.21, 3.42, 14)
    p.camera('First light', (2.97, .21, 1.01), (3.28, 4.34, 1.14), 23)
    p.camera('Kraft paper', (3.21, 1.23, .6), (4.01, 3.22, .57), 26, aperture=4)
    _embers(p, 2.09, 5.17)


def concierge(p):
    p.footprint(11.46, 10.4, 6.36, 1.27)
    _, deck = p.landing('floating', 'balcony_loft', 7.68, 10.4, treads='Black marble')
    p.add('door', 7.68, 10.4, z=2.88)
    p.add('door', 10.18, 10.4)
    p.on(deck, 'bench', 1.74, .09)
    p.on(deck, 'plant', -2.38, -.52, angle=36)
    for y in (3.26, 7.95):
        p.add('window', 0, y, w=3.92, h=5.56, z=.39)
    p.add('window', 2.54, 10.4, w=3.09, z=3.19, h=2.75)
    p.add('chandelier', 3.85, 6.14, z=3.32, h=3.04, w=1.94, d=1.94)
    fire = _mantel(p, 2.54, 10.4, 'mirror')
    p.add('pillar', 4.09, 9.47, h=6.36)
    p.add('plant', .86, 9.57, h=2.61)
    p.add('rug', 3.16, 5.86, w=5.55, d=4.2)
    p.add('loft', 1.14, 6.46, 90, z=.018, drape='Left arm', pillows='Coordinated')
    p.add('lamp', .97, 8.21)
    table = p.add('table', 2.69, 5.92, 90, z=.018, w=1.9)
    p.add('chair', 4.31, 6.92, -51, z=.018)
    p.add('chair', 4.31, 5., -129, z=.018)
    desk = p.add('island', 5.82, 8.54, w=2.27)
    p.books('barrister', 5.82, 10.18, 'Rare books', h=2.1, w=1.96)
    p.style()
    p.room.update(ambient=.68, daylight=.36, sun=.04, wall='#3d4446', floor='marble')
    p.on(fire, 'urn', -.56)
    p.on(fire, 'candle', .65)
    p.on(table, 'roses', -.41)
    p.on(table, 'books', .49)
    p.on(desk, 'tablelamp', -.82)
    p.on(desk, 'atlas', .09, angle=11)
    p.on(desk, 'inkwell', .58)
    p.camera('Night shift', (2.78, .24, 1.87), (4.61, 7.9, 2.32), 22)
    p.camera('Check in', (6.65, 6.99, 1.46), (5.71, 8.54, 1.14), 25, aperture=5.6)
    p.camera('Hotel lounge', (2.81, 3.04, 1.67), (2.63, 9.6, 1.53), 29)


def beacon(p):
    p.footprint(8.15, 6.1, 3.38)
    p.add('door', 8.15, 1.19)
    p.add('opening', 2.26, 6.1, name='Lighthouse window', w=3.43, z=.6, h=2.37)
    p.add('curtains', 2.26, 5.89, w=4.19, h=3.21)
    p.add('window', 0, 3.04, w=3., z=.6, h=2.37)
    fire = _mantel(p, 5.43, 6.1)
    p.add('rug', 2.43, 3., w=3.58, d=3.42)
    p.add('bed', 1.32, 3., 90, z=.018)
    p.add('bench', 2.86, 3., 90, z=.018)
    for y in (1.71, 4.29):
        night = p.add('side', .99, y, z=.018)
        p.on(night, 'tablelamp')
    p.add('chair', 7.26, 4.24, -57)
    p.add('lamp', 7.49, 5.23)
    stand = p.add('gueridon', 6.59, 3.59)
    p.style()
    p.room.update(wall='#80989f', floor='oak', daylight=.88, sun=.15, ambient=.72)
    p.on(stand, 'books')
    p.on(fire, 'globe', -.6, w=.32, d=.3, h=.42)
    p.on(fire, 'candle', .61)
    p.camera('Storm watch', (5.37, .3, 1.33), (3.78, 4.82, 1.14), 22)
    p.camera('Light on the rocks', (2.05, 3.77, 1.53), (2.18, 6.1, 1.59), 27)
    _embers(p, 5.43, 6.1)


def vinyl(p):
    p.footprint(6.6, 5.3, 3.19)
    p.add('glassdoor', 0, 1.47)
    p.add('window', 0, 3.95, h=2.37, z=.3)
    p.add('window', 6.6, 2.74, w=3.83, h=2.2)
    for i in range(4):
        p.books('openrack', 1.2+i*1.4, 5.07, 'Listening room', seed=i, w=1.39, h=2.55)
        rack = p.room['objects'][-1]
        rack['rows'] = ['records' if row == 'instruments' else row for row in rack['rows']]
    p.add('rug', 3.23, 2.49, w=4.28, d=3.87)
    p.add('loft', 4.85, 2.87, -90, z=.018, drape='Across seat', pillows='Coordinated')
    tea = p.add('table', 3.45, 2.93, 90, z=.018)
    p.add('chair', 2.06, 2.17, 117, z=.018)
    p.add('lamp', 1.25, 3.56, z=.018)
    for x in (2.02, 4.58):
        p.pendant(x, 3.5, 1.02, .36)
    p.add('art', 3.81, .04, 180, w=1.8, h=1.2)
    p.add('plant', 6.04, 4.26, -14, w=.76, d=.76, h=1.93)
    p.style()
    p.room.update(wall='#323646', floor='aged', sun=.02, daylight=.37, ambient=.88, warmth=.53)
    p.on(tea, 'books', -.26, angle=13)
    p.on(tea, 'vase', .27, color='#c07038')
    p.camera('Listening booth', (3.26, .12, 1.11), (3.28, 4.78, 1.3), 23)
    p.camera('Vinyl sleeves', (4.09, 3.62, 1.32), (3.56, 5., 1.19), 34, aperture=4)
    p.camera('City lights', (2.11, 3.76, 1.29), (5.44, 2.78, 1.16), 23)


def charts(p):
    p.footprint(6.91, 5.43, 3.42)
    p.add('door', 6.91, .92)
    p.add('window', 3.46, 5.43, w=4.74, h=2.29, z=.74)
    p.add('window', 0, 3.34, w=2.84, h=1.97, z=1.06)
    p.books('gothic', 6.69, 3.26, 'Astronomer’s study', -90, w=2.14, h=3., shelves=8)
    p.add('clockcase', .78, 4.99, 22)
    p.add('rug', 3.57, 2.84, w=4.32, d=3.61)
    desk = p.add('partners', 3.55, 3.04, 7, z=.018, w=2.48, d=1.2)
    p.add('chair', 3.32, 4.2, 12, z=.018)
    p.add('lamp', 4.96, 4.38, z=.018)
    p.add('stool', 5.16, 2.27, z=.018)
    p.style()
    p.room.update(floor='parquet', wall='#5f6a67', sun=.04, ambient=.69, daylight=.84,
                  warmth=.61, weather_loop=True)
    p.on(desk, 'globe', -.81, .15, angle=-47, w=.62, d=.57, h=.82)
    p.on(desk, 'atlas', -.05, -.19, angle=-10, w=.76, d=.51, h=.09)
    p.on(desk, 'inkwell', .16, .31)
    p.on(desk, 'books', .78, -.17, angle=16)
    p.on(desk, 'candle', .87, .26)
    p.camera('Storm front', (4.31, .56, 1.42), (3.26, 3.45, 1.31), 23)
    p.camera('The crossing', (4.17, 2.02, 1.92), (3.54, 2.93, .87), 34, aperture=5.6)
    p.camera('Cape and compass', (2.27, 1.73, 1.34), (2.85, 3.22, 1.36), 39, aperture=4)


def lesson(p):
    p.footprint(7.28, 7.52, 3.67)
    p.add('door', 7.28, 6.18)
    p.add('art', 5.09, .04, 180, w=1.76, h=1.18)
    p.books('shelf', 7.06, 1.57, 'Classic library', -90, h=2.47)
    for y in (1.98, 5.54):
        p.add('window', 0, y, w=3.02, h=2.24, z=.84)
    p.add('blackboard', 3.64, 7.46, w=3.44, h=1.86, z=1.14)
    p.books('shelf', .99, 7.29, 'Natural history', w=1.35, h=2.51)
    p.add('clockcase', 6.25, 7.17)
    cabinet = p.add('chest', 1., 6.45)
    p.on(cabinet, 'globe')
    p.add('plant', 6.59, 5.01, w=.83, d=.82)
    for i, x in enumerate((2.18, 5.1)):
        p.pendant(x, 4.58, 1.09)
        for j, y in enumerate((2.57, 4.58)):
            desk = p.add('desk', x, y, 180, w=1.91)
            for dx in (-.51, .51):
                p.add('diningchair', x+dx, y-.65, 180)
            p.on(desk, 'atlas', -.45, angle=2+i*8)
            p.on(desk, 'books', .57, angle=8-j*13)
            p.on(desk, 'inkwell', .13, .13)
    p.style()
    p.room.update(azimuth=159, altitude=22, wall='#e9e0bc', floor='aged', sun=1.8)
    p.camera('Before the bell', (3.64, .19, 1.62), (3.64, 6.03, 1.36), 23)
    p.camera('Front row', (5.37, 3.58, 1.42), (5.13, 4.6, .85), 25, aperture=5.6)
    p.camera('From the lectern', (5.1, 7.3, 1.66), (2.05, 3.91, .86), 22)


def florist(p):
    p.footprint(6.98, 5.56, 3.26)
    p.add('glassdoor', 5.62, 5.56, w=1.93, h=2.6)
    p.add('window', 2.43, 5.56, w=3.68, z=.95, h=1.65)
    p.add('window', 6.98, 3.09, w=3.12, z=.31, h=2.29)
    for i in range(2):
        p.books('openrack', .23, 2.72+1.47*i, 'Modern ceramics', 90, w=1.45, h=2.36, seed=i)
    back = p.add('console', 2.82, 5.27, w=3.05)
    work = p.add('trestle', 2.97, 3.05, -8, w=2.76)
    p.add('stool', 1.25, 3.37)
    p.add('plant', .86, 4.69, w=.81, d=.81, h=2.12)
    p.add('plant', 6.18, 2.16, -31, h=1.71)
    stand = p.add('gueridon', 5.31, 2.68)
    p.pendant(2.9, 3.15, 1.19)
    p.style()
    p.room.update(wall='#cedcc6', sun=1.04, daylight=1.12, azimuth=56, altitude=27, weather_loop=True)
    for i, kind in enumerate(('vase','tulips','vase','shamrock','vase','wildflowers')):
        p.on(back, kind, (i-2.5)*.514, angle=i*22, h=(.35,.52,.28)[i%3])
    p.on(work, 'roses', -.98, .19, w=.51, d=.51, h=.69)
    p.on(work, 'tulips', -.53, -.19)
    p.on(work, 'books', -.05, .19, angle=15)
    p.on(work, 'wildflowers', .83, -.05, h=.58, w=.4, d=.4)
    p.on(stand, 'roses', w=.49, d=.49, h=.65)
    p.camera('Market day', (4.56, .17, 1.42), (3.26, 3.86, 1.29), 22)
    p.camera('The bouquet', (1.68, 1.81, 1.17), (2.48, 3.31, 1.14), 29, aperture=2.8)
    p.camera('Garden doors', (3.91, 2.42, 1.34), (5.6, 5.56, 1.31), 26)


def porcelain(p):
    p.footprint(8.48, 6.3, 4.05, 1.37)
    p.add('door', 0, 1.15)
    for side in (-1, 1):
        p.add('window', 4.24+side*4.24, 4.02, w=3.52, h=3.12, z=.42)
        p.add('pillar', 4.24+side*3.39, 4.09, h=4.05)
        p.books('shoji', 4.24+side*2.24, 6.07, 'Modern ceramics', w=1.84,
                h=3.26, shelves=7, seed=2+side)
    p.add('art', 4.24, 6.26, z=1.72, w=1.74, h=1.17)
    p.add('bench', 4.24, 1.73, 180, w=2.15)
    p.style()
    p.room.update(wall='#cdd0c3', floor='flagstone', azimuth=19, altitude=24, sun=1.89,
                  warmth=.43, daylight=.98)
    for x, y, h, kind, color in ((2.7, 3.4, .95, 'vase', '#335f64'),
                                  (4.24, 4.43, 1.08, 'urn', '#9da699'),
                                  (5.78, 3.4, .84, 'vase', '#a55734')):
        plinth = p.add('gueridon', x, y, h=h, finish='ebony')
        p.on(plinth, kind, h=.74, w=.46, d=.46, color=color)
        p.pendant(x, y, 1.29, .31)
    p.camera('Exhibition', (4.24, -.47, 1.34), (4.24, 4.49, 1.53), 21)
    p.camera('Blue glaze', (3.59, 1.83, 1.35), (2.7, 3.4, 1.29), 34, aperture=2.8)
    p.camera('Along the aisle', (7.23, 1.34, 1.61), (3.58, 4.13, 1.38), 32)


def haiku(p):
    p.footprint(4.87, 4.33, 2.84)
    p.add('door', 4.87, 1.03)
    p.add('opening', 2.12, 4.33, w=3.52, z=.53, h=2., name='Garden window')
    p.add('window', 0, 2.89, w=2.03, z=.69, h=1.84)
    p.add('blinds', .11, 2.89, 90, w=2.02, z=2.08, h=.44)
    p.add('screen', 4.28, 3.11, -64)
    p.add('rug', 2.03, 2.63, w=3.34, d=2.34)
    desk = p.add('lowtable', 2.03, 3.07, 180, w=1.82, z=.018)
    p.add('stool', 2.07, 2.18, z=.018, h=.19, w=.66, d=.66)
    p.add('plant', .61, 1.94, z=.018, w=.67, d=.67, h=1.21)
    p.style()
    p.room.update(wall='#b2a590', floor='oak', ambient=.72, daylight=.87, sun=.38)
    p.on(desk, 'inkwell', -.37, -.04)
    p.on(desk, 'books', .61, angle=4)
    p.on(desk, 'candle', -.72)
    p.room['garden'] = [
        dict(key='wildlife-mallard', state='drink', bearing=352.556, elevation=-4.221, angle=7.18)]
    p.camera('Rain at the sill', (2.23, 1.51, .82), (2.11, 3.95, .98), 23)
    p.camera('Quiet corner', (3.68, .3, 1.26), (2.13, 3.42, .93), 22)
    p.camera('A few words', (2.87, 2.25, .81), (2.51, 3.08, .53), 34, aperture=4)


def bakery(p):
    p.footprint(8.72, 5.9, 3.46)
    p.add('glassdoor', 0, 1.57)
    p.add('window', 0, 4.12, w=2.59, h=2.37, z=.6)
    p.add('window', 2.23, 5.9, w=3.07, h=2.37, z=.6)
    p.add('door', 8.72, 4.91)
    p.add('art', 6.23, 5.86, w=1.81, h=1.21, z=1.39)
    p.add('window', 8.72, 2.39, w=2.49, h=2.37, z=.6)
    for i,x in enumerate((4.54, 7.92)):
        p.books('openrack', x, 5.68, 'Modern ceramics', w=1.22, h=2.7, seed=i)
    bar = p.add('island', 6.23, 3.67, w=3.44)
    for x in (5.1, 6.23, 7.36):
        p.pendant(x, 3.67, 1.34, .34)
        p.add('stool', x, 2.76, h=.66, w=.48, d=.48)
    p.add('plant', .78, 5.01, 16, h=2.08)
    table = p.add('gateleg', 2.44, 4.25)
    for x, angle in ((1.32,90), (3.56,-90)):
        p.add('diningchair', x, 4.25, angle)
    p.style()
    p.room.update(sun=1.76, azimuth=144, altitude=26, wall='#e2caa6', floor='oak')
    p.on(table, 'wildflowers', -.24)
    p.on(table, 'pie', .26)
    p.on(bar, 'wheat', -1.37, .1)
    p.on(bar, 'harvest', -.71, -.12)
    for i in range(3):
        p.on(bar, 'pie', .02+i*.57, -.14+.23*(i%2), angle=i*27)
    p.camera('First customers', (3.13, .26, 1.54), (4.57, 4.52, 1.22), 20)
    p.camera('Fresh from the oven', (5.5, 2.44, 1.78), (6.61, 3.62, .97), 27, aperture=5.6)
    p.camera('Window table', (3.38, 2.35, 1.28), (2.14, 4.47, 1.09), 28)


def reunion(p):
    p.footprint(6.36, 8.82, 3.45)
    p.add('door', 6.36, 1.24)
    p.add('window', 3.18, 8.82, w=3.98, h=2.04, z=1.03)
    for y in (2.67, 6.25):
        p.add('window', 0, y, w=2.78, h=2.04, z=1.03)
    for x in (.61, 5.75):
        p.add('plant', x, 8.11, h=2.18)
    sideboard = p.add('console', 3.18, 8.51, w=3.31)
    p.add('art', 6.32, 4.54, -90, w=2.31, h=1.51)
    p.add('rug', 3.18, 4.54, 90, w=5.83, d=3.94)
    table = p.add('refectory', 3.18, 4.54, 90, w=3.89, d=1.27, z=.018)
    for y in (3.16, 4.08, 5., 5.92):
        p.add('diningchair', 2.19, y, 90, z=.018)
        p.add('diningchair', 4.17, y, -90, z=.018)
    for y in (3.35, 5.73):
        p.pendant(3.18, y, 1.32)
    p.style()
    p.room.update(sun=1.34, daylight=.86, azimuth=146, altitude=12, warmth=.92, weather_loop=True)
    p.on(sideboard, 'wheat', -1.22)
    p.on(sideboard, 'pumpkin', .92)
    p.on(sideboard, 'pumpkin', 1.32, .03, w=.25, d=.25, h=.21, color='#8e915d')
    p.on(table, 'harvest', -.16)
    p.on(table, 'pie', -1.36, .14)
    p.on(table, 'mandarins', 1.39, -.16)
    for u in (-.85, .85):
        p.on(table, 'candle', u, .05, h=.33)
    p.camera('Family table', (1.68, .16, 1.55), (3.26, 5.42, 1.32), 23)
    p.camera('Fruit and candlelight', (1.83, 3.71, 1.53), (3.19, 4.39, .97), 29, aperture=4)
    p.camera('Golden hour', (5.83, 1.97, 1.84), (2.36, 5.21, 1.34), 23)


def vigil(p):
    p.footprint(7.72, 7.29, 5.04)
    p.add('door', 3.86, 0, w=1.36, h=2.66)
    p.add('opening', 3.86, 7.29, w=5.3, h=4.17, z=.38, name='Moon window', color='#544651')
    p.add('curtains', 3.86, 7.08, w=6.39, h=4.81)
    for side in (-1, 1):
        x = 3.86+side*3.08
        for y in (2.82, 5.99):
            p.add('pillar', x, y, h=5.04, color='#716d72')
        p.add('window', 3.86+side*3.86, 4.4, w=2.36, h=3.47, z=.59)
        for y in (1.96, 3.24, 4.52):
            p.add('bench', 3.86+side*1.68, y, 180, w=1.77)
    p.add('rug', 3.86, 2.97, 90, w=5.46, d=1.17)
    altar = p.add('trestle', 3.86, 6.39, w=3.57, d=.66)
    p.style()
    p.room.update(sky='Earth night', sky_speed=42, sky_azimuth=350, sky_elevation=14,
                  moon_phase=.5, sky_distance0=.21, star_light=1.57, ambient=.84, daylight=.58,
                  sun=.05, warmth=.18, wall='#758299', floor='flagstone')
    for i, h in enumerate((.48, .29, .36, .17, .23, .17, .36, .29, .48)):
        p.on(altar, 'candle', (i-4)*.37, .1 if i%2 else -.08, h=h, color='#fff1d2', power=1.33)
    p.camera('Vigil', (3.86, .49, 1.46), (3.86, 6.3, 1.69), 25)
    p.camera('Nine flames', (3.86, 4.03, .98), (3.86, 6.51, 1.38), 22)
    p.camera('Moon over the water', (3.86, 5.51, 1.25), (3.86, 7.29, 1.69), 31)


def wedding(p):
    p.footprint(8.97, 9.55, 4.38, 1.52)
    p.add('door', 8.97, 1.08)
    p.add('glassdoor', 4.49, 9.55, w=2.82, h=3.52)
    p.add('chandelier', 4.49, 6.91, h=1.8, z=2.58, w=1.53, d=1.53)
    p.add('rug', 4.49, 4.14, 90, w=7.9, d=1.47)
    for side in (-1, 1):
        wall = 0 if side < 0 else 8.97
        p.add('window', 4.49+side*2.79, 9.55, w=2.28, h=3.49, z=.44)
        for y in (3.87, 7.67):
            p.add('window', wall, y, w=3.12, h=3.49, z=.44)
        for y in (2.12, 3.34, 4.56, 5.78):
            p.add('bench', 4.49+side*2.19, y, 180, w=2.34)
        p.add('pillar', 4.49+side*3.53, 7.91, h=4.38)
        for y in (1.14, 7.42):
            stand = p.add('gueridon', 4.49+side*(2.05 if y < 2 else 1.35), y, h=1.01)
            p.on(stand, 'roses', w=.62, d=.62, h=.88)
        p.add('plant', 4.49+side*2.42, 8.47, h=2.28, angle=-28*side)
    p.style()
    p.room.update(wall='#f4ebe0', floor='marble', azimuth=63, altitude=24, daylight=1.11,
                  warmth=.57, weather_loop=True)
    p.camera('Down the aisle', (4.49, -.59, 1.46), (4.49, 8.21, 1.68), 25)
    p.camera('The ceremony', (1.15, 5.23, 1.54), (4.24, 8.31, 1.47), 29)
    p.camera('Rose petals', (6.18, 5.94, 1.42), (5.8, 7.46, 1.36), 32, aperture=4)


def sundown(p):
    p.footprint(7.92, 6.28, 4.13)
    p.add('door', 0, 1.22)
    p.add('opening', 3.96, 6.28, w=5.17, h=3.21, z=.52, name='Dune panorama', color='#ae6c4b')
    p.add('curtains', 3.96, 6.07, w=6.18, h=3.93)
    p.add('rug', 3.96, 3.71, w=5.12, d=3.57)
    for side in (-1, 1):
        p.add('loveseat', 3.96+side*1.79, 3.76, -90*side, w=2.24, z=.018,
              drape='Left arm' if side < 0 else 'Right arm', pillows='Coordinated')
        p.add('plant', 3.96+side*3.26, 5.2, h=2.25)
        p.add('stool', 3.96+side*.87, 2.52, z=.018)
    tea = p.add('lowtable', 3.96, 3.91, w=1.63, d=.91, z=.018)
    p.style()
    p.room.update(floor='flagstone', wall='#c17d53', ambient=.78, azimuth=105,
                  altitude=11, sun=1.28, warmth=.96, daylight=.72)
    p.on(tea, 'dates', -.16, -.13)
    p.on(tea, 'mandarins', .31, .16)
    for u in (-.63, .63):
        p.on(tea, 'fanous', u, h=.48)
    p.camera('Sand and sky', (3.96, .58, 1.04), (3.96, 5.12, 1.22), 22)
    p.camera('Dates and oranges', (4.47, 2.62, .86), (3.96, 3.9, .61), 24, aperture=4)
    p.camera('Dune light', (5.74, 1.36, 1.26), (3.07, 4.68, 1.07), 28)


def snowball(p):
    p.footprint(12.64, 11.3, 6.84, 2.)
    _, deck = p.landing('grand', 'balcony_bay', 6.32, 11.3, treads='Carrara marble',
                        runner_color='#32425f', runner_trim='#e7ddba')
    p.add('door', 6.32, 11.3, z=2.88, w=1.47, h=2.72)
    p.add('chandelier', 6.32, 6.76, z=4.12, h=2.72, w=1.85, d=1.85)
    for side in (-1, 1):
        p.on(deck, 'plant', side*1.68, .45, h=1.62)
        p.add('door', 6.32+side*2.92, 11.3, w=1.21, h=2.51)
        p.add('window', 6.32+side*4.67, 11.3, w=1.94, h=5.8, z=.42)
        p.add('tree', 6.32+side*4.43, 9.03, -side*16, h=3.56, w=2.21, d=2.21)
        for y in (3.23, 8.23):
            p.add('window', 6.32+side*6.32, y, w=4.23, h=5.8, z=.42)
        p.add('pillar', 6.32+side*5.34, 5.71, h=6.84)
        p.add('bench', 6.32+side*4.56, 3.26, -90*side, w=2.3)
        table = p.add('baroque', 6.32+side*3.12, 6.77, -90*side, w=2.18)
        p.on(table, 'urn')
        for u in (-.84,.84):
            p.on(table, 'candle', u, h=.47)
    p.style()
    p.room.update(floor='parquet', wall='#a4b4ca', daylight=.78, sun=.41, warmth=.56)
    p.camera('Ballroom', (6.32, -1.28, 1.89), (6.32, 7.84, 2.86), 21)
    p.camera('Up the stairs', (4.89, 2.54, 1.67), (6.14, 8.5, 2.15), 25)
    p.camera('Winter glass', (4.65, 4.91, 1.52), (1.9, 8.74, 1.83), 23)


def moons(p):
    p.footprint(9.52, 7.9, 5.36)
    p.add('door', 0, 1.21)
    p.add('opening', 4.76, 7.9, w=6.38, z=.44, h=4.36, name='Mesa overlook', color='#564659')
    for side in (-1, 1):
        p.add('pillar', 4.76+side*3.74, 6.9, h=5.36, color='#907568')
        p.add('window', 4.76+side*4.76, 4.75, w=3.82, h=3.44, z=.84)
    p.add('rug', 4.76, 5.28, w=5.98, d=3.89)
    p.add('loft', 2.72, 5.28, 90, drape='Left arm', z=.018)
    p.add('chair', 6.48, 4.93, -115, z=.018)
    stand = p.add('gueridon', 6.66, 6.18, z=.018)
    table = p.add('lowtable', 4.76, 5.36, w=1.85, d=.89, z=.018)
    p.books('barrister', 9.3, 1.74, 'Astronomer’s study', -90, w=1.89, h=2.81)
    p.style()
    p.room.update(sky='Binary moons', sky_azimuth=1, sky_elevation=11, sky_speed=54,
                  sky_distance0=.14, sky_distance1=.23, star_light=1.43, moon_phase=.37,
                  wall='#7c728f', floor='flagstone', sun=0., daylight=.78, ambient=.96)
    p.add('lamp', 2.44, 6.91, z=.018, power=.78)
    p.on(stand, 'armillary', w=.59, d=.59, h=.8)
    p.on(table, 'books', -.52, angle=11)
    p.on(table, 'hourglass', .51)
    p.on(table, 'candle', .17, -.17, h=.31)
    p.camera('Twin moonrise', (5.07, 1.49, 1.15), (4.78, 7.9, 1.79), 24)
    p.camera('Above the arch', (5.63, 4.53, 1.84), (5.12, 7.9, 2.19), 30)
    p.camera('Brass rings', (5.72, 4.71, 1.42), (6.66, 6.18, 1.14), 28, aperture=4)


def glimmers(p):
    p.footprint(6.76, 5.74, 3.09)
    p.add('door', 1.08, 0)
    p.add('window', 2.35, 5.74, w=3.77, z=.35, h=2.36)
    p.add('window', 0, 3.62, w=3.22, z=.35, h=2.36)
    p.add('curtains', .21, 3.62, 90, w=3.87, h=2.87)
    p.add('rug', 4.52, 3.22, w=3.53, d=3.57)
    p.add('bed', 5.21, 3.22, -90, z=.018)
    p.add('art', 6.72, 3.22, -90, z=1.44, w=1.61, h=1.09)
    for y in (1.89, 4.55):
        stand = p.add('endtable', 5.87, y, z=.018)
        p.on(stand, 'tablelamp', power=1.06)
    p.add('chair', 1.54, 3.79, 33)
    p.add('plant', 4.74, 5.37, w=.71, d=.66, h=1.74)
    stand = p.add('side', 2.46, 3.57)
    p.style()
    p.room.update(wall='#768884', floor='walnut', daylight=.7, ambient=.79, sun=0.,
                  weather_loop=True, warmth=.82, look='Blue hour', grade=.58)
    p.on(stand, 'books', angle=9)
    p.camera('Forest lodge', (3.48, .37, 1.17), (3.33, 4.71, 1.02), 22)
    p.camera('A thousand lights', (3.75, 2.98, 1.01), (2.17, 5.74, 1.4), 34)
    p.camera('Bedtime', (1.15, 1.76, 1.28), (5.81, 3.31, 1.04), 26)


def belvedere(p):
    p.footprint(8.41, 5.68, 3.84)
    p.add('door', 7.29, 0)
    p.add('opening', 4.21, 5.68, w=5.22, h=3.24, name='Veranda doors')
    p.add('balcony', 4.21, 6.84, 180, w=6.09, d=2.01)
    p.add('curtains', 4.21, 5.47, w=6.36, h=3.54)
    for side in (-1, 1):
        p.add('window', 4.21+side*4.2, 3.16, w=3.52, h=2.71, z=.53)
        p.add('plant', 4.21+side*3.51, 4.51, -31*side, h=2.28)
        p.add('chair', 4.21+side*1.54, 4., -126*side)
    table = p.add('gateleg', 4.21, 4.25)
    p.style()
    p.room.update(sky='Golden hour', sky_azimuth=5, sky_elevation=9, sky_speed=24,
                  sky_distance0=.23, wall='#f1e2ca', ambient=.72, azimuth=85, altitude=9,
                  warmth=.91, daylight=.74, sun=1.68)
    p.on(table, 'wildflowers', -.27, .08)
    p.on(table, 'books', .28, -.05, angle=14)
    p.camera('Sea breeze', (4.49, .53, 1.52), (4.17, 5.42, 1.43), 25)
    p.camera('The horizon', (4.56, 4.96, 1.61), (3.92, 7.46, 1.68), 36)
    p.camera('Evening on the terrace', (5.7, 2.16, 1.17), (3.85, 4.46, 1.12), 32, aperture=5.6)


def stillness(p):
    p.room.update(height=3.95, outline=[[0,0], [7.8,0], [7.8,5.03], [6.35,6.48], [1.45,6.48], [0,5.03]])
    p.add('door', 6.52, 0)
    p.add('window', 3.9, 6.48, w=4.26, z=.85, h=2.65)
    for side in (-1, 1):
        p.add('window', 3.9+side*3.175, 5.755, w=1.63, h=2.65, z=.85)
        p.add('pillar', 3.9+side*2.61, 4.28, h=3.95, color='#a79c8b')
        p.add('plant', 3.9+side*3.12, 3.07, 39*side, h=1.96)
    p.add('rug', 3.9, 3.72, w=3.51, d=2.76)
    for x in (3.21, 4.59):
        p.add('stool', x, 3.14, z=.018, h=.16, w=.74, d=.74)
    table = p.add('lowtable', 3.9, 5.77, w=3.09, d=.78)
    p.style()
    p.room.update(floor='flagstone', wall='#9d9686', sun=.46, ambient=.59, daylight=.61, warmth=.75)
    p.on(table, 'vase', h=.51, w=.31, d=.31, color='#50675b')
    for side in (-1,1):
        for i,h in enumerate((.18,.25,.35,.46)):
            p.on(table, 'candle', side*(.53+.26*i), -.16 if i%2 else .09, h=h, power=1.16)
    p.room['garden'] = [
        dict(key='botany-spruce', state='calm', bearing=14.18, elevation=-6.835,
             angle=13.29, light=.9),
        dict(key='botany-spruce', state='gust', bearing=344.681, elevation=-7.571,
             angle=17.4, light=.53, mirror=True, delay=1.)]
    p.camera('Meditation', (3.9, .46, .96), (3.9, 5.48, 1.09), 21)
    p.camera('Candlelight', (2.25, 3.79, .81), (3.53, 5.73, .71), 30, aperture=4)
    p.camera('Morning mist', (3.91, 2.74, .81), (3.89, 6.48, 1.08), 31)


def loft(p):
    p.footprint(9.47, 9.17, 5.99)
    _, deck = p.landing('switchback', 'balcony_loft', 3.26, 9.17, runner='None',
                        risers='Open', railing='Wrought iron')
    p.add('door', 4., 9.17, z=2.88)
    p.add('window', 1.77, 9.17, w=2.16, z=3.54, h=1.95)
    p.on(deck, 'loveseat', -2.05, .32, angle=8, drape='Across seat')
    p.on(deck, 'lamp', -1.01, .87)
    stand = p.on(deck, 'side', -1.83, -.57)
    p.on(stand, 'books', angle=9)
    p.add('door', 8.3, 0)
    p.add('window', 8.3, 9.17, w=1.91, h=4.98, z=.49)
    p.add('window', 9.47, 6.07, w=4.38, h=4.98, z=.49)
    p.pendant(7.91, 5.74, 2.66, .59)
    p.add('art', .04, 7.76, 90, z=4.1)
    p.add('rug', 7.12, 5.18, w=4.04, d=4.26)
    p.add('sofa', 8.52, 5.19, -90, z=.018, drape='Left arm')
    table = p.add('table', 7.04, 5.31, 89, z=.018)
    p.add('plant', 8.57, 8., h=2.48)
    p.add('stool', 6.14, 4.48, z=.018)
    for i in range(3):
        p.books('openrack', 1.24+i*1.43, 8.94, 'Classic library', seed=i, w=1.41, h=2.12)
    p.style()
    p.room.update(wall='#a59d97', floor='parquet', sun=.13, daylight=.53, ambient=.93, warmth=.65)
    p.on(table, 'vase', -.32)
    p.on(table, 'books', .24, angle=17)
    p.camera('Two floors', (6.38, .39, 1.71), (4.96, 6.86, 2.36), 20)
    p.camera('City below', (5.44, 3.63, 1.24), (8.62, 5.58, 1.25), 24)
    p.camera('Reading loft', (4.29, 6.98, 4.18), (1.98, 8.04, 3.99), 22)


def trail(p):
    p.room.update(height=2.84, outline=[[0,0], [4.1,0], [4.1,.96], [6.1,.96], [6.1,5.43], [0,5.43]])
    p.add('door', 6.1, 2.24)
    p.add('window', 3.93, 5.43, w=3.27, h=1.58, z=.84)
    p.add('window', 0, 2.08, w=2.04, h=1.58, z=.84)
    p.add('stove', .98, 4.44, 37, h=2.84)
    p.add('rug', 3.87, 3.65, w=3.41, d=2.78)
    p.add('bench', 3.83, 4.68, w=2.14, z=.018)
    table = p.add('trestle', 3.83, 3.72, w=1.92, z=.018)
    p.add('diningchair', 5.12, 3.72, -90, z=.018)
    p.add('stool', 3.31, 2.78, z=.018)
    p.pendant(3.83, 3.72, 1.04, .37)
    p.add('art', 6.06, 4.19, -90, w=.91, z=1.4)
    p.books('shelf', 1.78, 5.21, 'Natural history', w=.58, h=1.55, shelves=4)
    p.style()
    p.room.update(wall='#d1b99d', sun=.86, daylight=.74, azimuth=121, altitude=17, warmth=.84)
    p.on(table, 'atlas', -.24, -.09, angle=-11, w=.61, d=.41, h=.066)
    p.on(table, 'harvest', .51, .15)
    p.camera('Trailhead', (1.99, .39, 1.33), (2.94, 4.57, 1.14), 22)
    p.camera('Wood stove', (2.08, 2.54, .89), (1., 4.44, .72), 31)
    p.camera('Route planning', (2.96, 2.61, 1.66), (3.81, 3.69, .87), 32, aperture=4)


def catalog(scene):
    return {
        'inkfire': scene('The bookbinder', 'Fireside', 'A reading chair and a writing desk beside the bindery fire',
                          'library', bookbinder, 'redwoods', 'Rain', .69),
        'whiteout': scene('Blizzard lookout', 'Fireside', 'Snow sweeps past a blue sofa and a warm hearth',
                           'frost', whiteout, 'fjord', 'Blizzard', .54),
        'gambit': scene('Chess lodge', 'Fireside', 'Firelight, falling leaves and a doe in the larches',
                         'harvest', gambit, 'larches', 'Falling leaves', .71),
        'stocking': scene('Christmas morning', 'Fireside', 'Knit stockings and a woodland tree in a snowy cottage',
                           'nordic', stocking, 'snowwood', 'Snow', .43),
        'concierge': scene('The night concierge', 'Fireside', 'A hotel lobby under crystal lights and a floating stair',
                            'jewel', concierge, 'midtown', 'Rain', .48),
        'beacon': scene('Lighthouse suite', 'Fireside', 'A sea captain’s bedroom above the rocks in a storm',
                         'coastal', beacon, 'skerries', 'Storm', .81),

        'vinyl': scene('Wax & walnut', 'Studios & shops', 'An indie record shop with a listening booth after dark',
                       'modern', vinyl, 'midtown', 'Rain', .27),
        'charts': scene('The chart room', 'Studios & shops', 'A navigator’s atlas and globe in the path of a hurricane',
                        'library', charts, 'skerries', 'Hurricane', .58),
        'lesson': scene('Morning lesson', 'Studios & shops', 'Inkwells and maps in a mountain schoolhouse',
                        'dawn', lesson, 'highlands'),
        'florist': scene('The flower shop', 'Studios & shops', 'Tulips, roses and daisies under falling petals',
                         'dawn', florist, 'garden', 'Cherry blossoms', .55),
        'porcelain': scene('Porcelain gallery', 'Studios & shops', 'A ceramics exhibition in a stone gallery',
                           'nordic', porcelain, 'bellagio'),
        'haiku': scene('The poet’s window', 'Studios & shops', 'A low writing table overlooking a mallard in the rain',
                       'nordic', haiku, 'garden', 'Rain', .82),

        'bakery': scene('Open for pie', 'Gatherings', 'A pastry counter and a corner table by the lake',
                        'harvest', bakery, 'bellagio'),
        'reunion': scene('Harvest supper', 'Gatherings', 'Eight places, a lattice pie and a basket of fruit',
                         'harvest', reunion, 'larches', 'Falling leaves', .6),
        'vigil': scene('Winter vigil', 'Gatherings', 'Nine candles in a chapel under a full moon',
                       'midnight', vigil, 'fjord'),
        'wedding': scene('Blossom wedding', 'Gatherings', 'A rose aisle and crystal lights in a garden pavilion',
                         'rose', wedding, 'garden', 'Cherry blossoms', .69),
        'sundown': scene('Sweets at sundown', 'Gatherings', 'Dates and oranges by lantern light above the dunes',
                         'lantern', sundown, 'dunes'),
        'snowball': scene('The winter ball', 'Gatherings', 'Two silver Christmas trees frame a marble staircase',
                          'frost', snowball, 'snowwood', 'Snow', .48),

        'moons': scene('Moons of the mesa', 'Hideaways', 'Two moons rise above a sandstone arch and a desert retreat',
                       'midnight', moons, 'arches'),
        'glimmers': scene('Firefly lodge', 'Hideaways', 'Fireflies outside a forest bedroom at dusk',
                          'alpine', glimmers, 'redwoods', 'Fireflies', .87),
        'belvedere': scene('South Sea balcony', 'Hideaways', 'A private veranda in the golden hour above a lagoon',
                           'coastal', belvedere, 'lagoon'),
        'stillness': scene('Candle sanctuary', 'Hideaways', 'A meditation room above mist and swaying spruce',
                           'nordic', stillness, 'highlands', 'Fog', .34),
        'loft': scene('The loft upstairs', 'Hideaways', 'A hidden reading corner above the city',
                      'modern', loft, 'midtown'),
        'trail': scene('Trailhead cabin', 'Hideaways', 'An open map and a hot wood stove before the hike',
                       'alpine', trail, 'highlands', 'Fog', .23),
    }
