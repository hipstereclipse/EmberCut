"""Curated room layouts. Each selection creates an ordinary, editable room document."""
from typing import Callable, NamedTuple

import room_arrange
import room_data as data
import room_looks
import room_surfaces as surfaces
import room_vignettes
import room_habitats
import room_interiors
import room_starter_finishes


class _Plan:
    """Stage local props on their real supports so they follow subsequent edits."""

    def __init__(self, key, spec):
        self.key = key
        self.spec = spec
        self.room = data.default_room(False)
        self.room.update(name=spec.name, outside=spec.view, weather=spec.weather,
                         intensity=spec.intensity, cameras=[])

    def footprint(self, width, depth, height, curve=0):
        self.room.update(outline=[[0, 0], [width, 0], [width, depth], [0, depth]], height=height)
        if curve:
            self.room['curves'] = {'0': curve}

    def add(self, kind, x, y, angle=0, **options):
        obj = data.model(kind, x, y, angle, **options)
        data.place(self.room, obj, x, y)
        self.room['objects'].append(obj)
        return len(self.room['objects']) - 1

    def on(self, base, kind, u=0, v=0, angle=0, **options):
        objects = self.room['objects']
        x, y = surfaces.world(objects[base], u, v)
        item = self.add(kind, x, y, objects[base]['angle'] + angle, **options)
        surfaces.attach(self.room, objects[item], base, 0, x, y, fit=True)
        return item

    def books(self, kind, x, y, collection, angle=0, **options):
        index = self.add(kind, x, y, angle, **options)
        room_arrange.set_collection(self.room['objects'][index], collection)

    def landing(self, kind, gallery, x, wall, **options):
        """Set the gallery against the rear wall and match the stairs' rise and rails."""
        y = wall - data.MODELS[gallery][3] - data.MODELS[kind][3]/2
        stair = self.add(kind, x, y, **options)
        deck = self.add(gallery, x, wall, railing=data.DECOR[kind]['railing'][1][0])
        objects = self.room['objects']
        surfaces.join_landing(objects[stair], objects[deck], move_stair=False)
        return stair, deck

    def pendant(self, x, y, drop, diameter=.43):
        self.add('pendant', x, y, z=self.room['height'] - drop, h=drop, w=diameter, d=diameter)

    def camera(self, name, eye, target, lens, aperture=0):
        x, y, z = eye
        tx, ty, tz = target
        cameras = self.room['cameras']
        index = 0 if self.spec.opening_shot == name else len(cameras)
        cameras.insert(index, dict(name=name, x=x, y=y, z=z, tx=tx, ty=ty, tz=tz,
                                   lens=lens, aperture=aperture))

    def style(self):
        # Finish the architecture and furniture first. Seasonal pieces keep their own colors.
        room_looks.apply(self.room, self.spec.look)


def _hearth(p):
    p.footprint(7.4, 5.9, 3.2, .55)
    p.add('window', 0, 3.6, w=3.15, h=2.32, z=.48)
    p.add('curtains', .21, 3.6, 90, h=3.)
    p.add('window', 1.49, 5.9, w=1.94, h=2.32, z=.48)
    p.add('door', 7.4, 1.22)
    fire = p.add('fireplace', 3.83, 5.515)
    if p.key == 'yuletide':
        p.add('rug', 2.75, 2.74, w=3.84, d=2.6)
    elif p.key == 'halloween':
        p.add('rug', 3., 2.86, w=3.34, d=2.82)
    else:
        p.add('rug', 3., 3.08, w=3.34, d=3.21)
    seat = {'halloween': 'chesterfield', 'patrick': 'canape'}.get(p.key, 'sofa')
    p.add(seat, 5.68, 3.21, -74)
    p.add('chair', 1.51 if p.key == 'yuletide' else 1.98, 2.69, 56, z=.018)
    p.add('lamp', 6.53, 4.86)
    tea = p.add('sledcoffee' if p.key=='fireplace' else 'table', 3.94 if p.key=='halloween' else 3.65, 2.92, -8, z=.018)
    p.books('gothic' if p.key == 'halloween' else 'fluted', 5.8, 5.675,
            'Apothecary' if p.key == 'halloween' else 'Rare books', h=2.74, w=1.52, shelves=7)
    if p.key == 'yuletide':
        p.add('tree', 1.83, 4.84, 8)
    else:
        p.add('mirror' if p.key == 'halloween' else 'art', 3.83, 5.865, z=1.73)
        p.add('clockcase' if p.key == 'halloween' else 'plant', 1.23, 5.17, 23)
    p.style()
    if p.key == 'yuletide':
        p.add('wreath', 3.83, 5.81, z=1.71, w=.93, h=.93)
        p.add('garland', 3.83, 5.12, z=1.03)
        for offset, color in ((-.67, '#98242b'), (.67, '#196546')):
            p.add('stocking', 3.77+offset, 5.08, z=.81, color=color)
            p.on(fire, 'nutcracker', offset, -.13)
        p.on(tea, 'advent')
        p.camera('Christmas Eve', (3.41, .04, 1.42), (3.35, 5.39, 1.04), 28)
        p.camera('Under the tree', (3.76, 2., .64), (1.83, 4.7, 1.16), 24, aperture=4)
    elif p.key == 'halloween':
        p.on(tea, 'witchhat', .17, angle=-5, color='#514264')
        p.on(tea, 'candle', -.27, power=1.36)
        p.on(fire, 'ghost', .5, -.11, -12)
        p.on(fire, 'jackolantern', -.57, -.05, 13)
        p.add('pumpkin', 2.45, 5.23)
        p.add('jackolantern', 2.16, 4.67, 18, w=.52, d=.52, h=.46)
        p.room.update(ambient=.77, exposure=.36)
        p.camera('Halloween', (4.14, .21, 1.54), (3.27, 4.76, .94), 26)
    else:
        p.on(fire, 'candle', -.68)
        p.on(fire, 'vase', .63)
        p.on(tea, 'books', -.2)
        p.on(tea, 'shamrock' if p.key == 'patrick' else 'candle', .24)
        if p.key == 'patrick':
            p.on(fire, 'shamrock', -.41)
            p.add('stool', 2.9, 2.06, z=.018)
        p.camera('By the fire', (2.74, .22, 1.36), (3.95, 5.08, 1.1), 25)
        p.camera('At the sofa', (5.18, 1.52, 1.08), (3.63, 3.05, .58), 34, aperture=5.6)
    p.camera('Firebox', (3.83, 3.47, .94), (3.83, 5.5, .69), 23)
    if p.key == 'yuletide':
        p.camera('Mantel garland', (3.05, 2.35, 1.52), (3.83, 5.36, 1.65), 29, aperture=8)
        p.camera('Glass and fir', (2.37, 3.12, 1.52), (1.84, 4.36, 1.34), 51, aperture=5.6)
        p.camera('Knitted wool', (3.51, 3.96, 1.23), (3.15, 5.09, 1.055), 42, aperture=5.6)
        p.camera('The sentry', (4.03, 4.19, 1.57), (4.49, 5.36, 1.565), 44, aperture=8)
    elif p.key == 'halloween':
        p.camera('Candlelight', (3.78, 1.73, .92), (3.96, 2.92, .575), 39, aperture=5.6)
        p.camera('The carving', (2.95, 3.52, .43), (2.19, 4.71, .24), 43, aperture=5.6)


def _cottage(p):
    p.footprint(5.8, 4.85, 2.8)
    p.room.update(azimuth=142, altitude=19)
    p.add('window', 2.05, 4.85, w=2.96, h=1.68, z=.82)
    p.add('window', 0, 2.26, w=2.04, h=1.68, z=.82)
    p.add('door', 5.8, 1.12)
    p.add('stove', 4.95, 4., -32)
    p.add('rug', 2.55, 2.32, w=3.8, d=1.83)
    p.add('midcentury' if p.key=='harvest' else 'sofa', 2.59, 3.92)
    tea = p.add('lowtable', 2.66, 2.46, z=.018)
    p.add('stool', 3.92, 2.24, z=.018)
    p.add('lamp', 4.16, 4.42)
    if p.key == 'woodland':
        p.add('tree', .73, 3.89, 4, w=1.21, d=1.21, h=2.12)
    else:
        p.add('plant', .72, 4.03, 31)
        p.add('art', 5.76, 2.65, -90, w=.84, z=1.32)
    p.style()
    if p.key == 'woodland':
        p.on(tea, 'advent', -.19)
        p.on(tea, 'nutcracker', .41)
        p.add('snowman', .67, 2.75, 33)
        p.camera('At the cabin', (2.12, .18, 1.18), (2.66, 4.15, 1.06), 21)
    elif p.key == 'harvest':
        p.on(tea, 'wheat', .33)
        p.on(tea, 'harvest', -.25)
        p.add('pumpkin', 4.64, 3.03)
        p.add('pumpkin', 4.99, 2.83, color='#a0a471', w=.26, d=.26, h=.22)
        p.camera('Autumn', (1.34, .29, 1.49), (3.16, 3.98, 1.), 24)
    else:
        p.on(tea, 'atlas', -.18, angle=12)
        p.on(tea, 'candle', .31)
        p.camera('Snow and birch', (1.72, .19, 1.32), (3.12, 3.99, 1.03), 22)
        p.camera('Window seat', (4.33, .26, 1.32), (2.19, 3.83, .94), 26)
    p.camera('Coffee table', (2.43, .99, 1.), (2.66, 2.52, .52), 35, aperture=4)
    p.camera('Wood stove', (3.09, 1.36, .86), (4.49, 4., .74), 39, aperture=4)


def _conservatory(p):
    data.change_outline(p.room, [xy[:] for xy in data.SHAPES['Chamfered']])
    for x in (1.97, 3.5, 5.03):
        p.add('window', x, 5.6, w=1.33, z=.24, h=2.54)
    for x in (0, 7):
        p.add('window', x, 2.8, w=2.84, z=.24, h=2.54)
    for x in (.5, 6.5):
        p.add('window', x, 5.1, w=1.06, z=.24, h=2.54)
    p.add('door', 4.87, 0)
    p.add('rug', 3.56, 2.44, 19, w=4.36, d=2.16)
    p.add('sofa', 2.44, 3.99, 19, drape='Across seat' if p.key == 'glasshouse' else 'Over back')
    p.add('chair', 5.13, 2.96, -55, z=.018)
    p.add('plant', .72, 3.27, 11, h=1.92)
    p.add('lamp', .71, 2.24)
    p.add('plant', 6.27, 2.15, -53)
    tea = p.add('table', 3.38, 2.76, 12, w=1.58, d=.84, z=.018)
    if p.key == 'sugarplum':
        p.add('tree', 4.89, 4.68, -20, w=1.3, d=1.3, h=2.35)
    else:
        p.add('plant', 5.67, 4.56, -12, h=2.23, w=1.16)
        stand = p.add('gueridon', 4.35, 4.25)
        p.on(stand, 'wheat' if p.key == 'midsummer' else 'vase')
    p.style()
    if p.key == 'easter':
        p.on(tea, 'eggbasket', -.36)
        p.on(tea, 'bunny', .02, -.12)
        p.on(tea, 'tulips', .34, .08)
    elif p.key == 'sugarplum':
        p.on(tea, 'roses', -.28)
        p.on(tea, 'heart', .24)
    else:
        p.on(tea, 'wildflowers' if p.key == 'midsummer' else 'tulips', -.23)
        p.on(tea, 'books', .26, angle=-16)
    p.camera('Sunroom', (4.34 if p.key == 'midsummer' else 2.97, .16, 1.28), (3.45, 4.1, 1.04), 21)
    p.camera('At the table', (4.31, 1.66, .87), (3.38, 2.77, .6), 38, aperture=4)
    p.camera('Garden light', (5.91, 1.79, 1.34), (2.45, 4.15, 1.08), 30)


def _penthouse(p):
    data.change_outline(p.room, [xy[:] for xy in data.SHAPES['L-shaped']])
    p.room.update(height=3.52, azimuth=34, altitude=9)
    p.add('window', 4.4, 5.6, w=4.42, h=2.88, z=.27)
    p.add('window', 7, 3.42, w=3.56, h=2.88, z=.27)
    p.add('door', 0, 1.12)
    p.add('rug', 3.68 if p.key=='skyline' else 3.75, 3.42, w=3.09, d=2.58)
    p.add('marea' if p.key=='skyline' else 'sofa', 5.96, 3.41, -90, drape='Right arm' if p.key == 'newyear' else 'Over back')
    p.add('bench', 4.42, 4.98)
    p.add('lamp', 6.44, 4.99)
    p.add('stool', 2.8, 3.05, z=.018)
    p.pendant(4.45, 3.81, 1.06, .56)
    tea = p.add('lowtable', 4.19, 3.42, -12, z=.018, w=1.68, d=.95)
    if p.key == 'silver':
        p.add('tree', 2.67, 4.66, -5)
    else:
        p.add('plant', 2.55, 4.8, 14)
    cabinet = p.add('brassconsole' if p.key=='newyear' else 'console', .96, 5.32, w=1.51)
    p.style()
    if p.key == 'newyear':
        p.add('balloons', 1.64, 4.59)
        p.add('starburst', .96, 5.52, z=1.73, w=1.15, h=1.15)
        p.on(tea, 'partyhat', -.41)
        p.on(tea, 'partyhat', -.16, .12, color='#af4671')
        p.on(tea, 'candle', .46)
        p.on(cabinet, 'armillary', -.26)
    else:
        p.add('art', 1.08, 5.565, w=1.39, h=1.3)
        p.on(cabinet, 'vase', -.36)
        p.on(cabinet, 'books', .42)
        if p.key == 'hanukkah':
            p.on(tea, 'menorah', -.11, .09)
            p.on(tea, 'dreidel', .39, -.12)
            p.on(tea, 'dreidel', .54, .05, color='#f4d698')
        else:
            p.on(tea, 'books', .31)
            p.on(tea, 'advent' if p.key == 'silver' else 'vase', -.29)
    p.camera('Corner loft', (3.31 if p.key == 'silver' else 1.15, .18, 1.48), (3.75, 4.42, 1.04), 23)
    p.camera('City lights', (3.69, 1.34, .99), (4.21, 3.42, .57), 45, aperture=2.8)
    p.camera('Above the avenue', (4.64, 2.11, 1.32), (4.68, 5.62, 1.66), 36)


def _hall(p):
    p.footprint(9.6, 7.4, 4.64, 1.17)
    for side in (-1, 1):
        p.add('window', 4.8+side*3.3, 7.4, w=2.15, z=.68, h=3.42)
        p.add('window', 4.8+side*4.8, 4.6, w=4.25, z=.68, h=3.42)
        p.add('pillar', 4.8+side*2.61, 4.4, h=4.64)
        p.pendant(4.8+side*.98, 3.67, 2.11, .56)
    p.add('door', 0, 1.08)
    p.add('rug', 4.8, 3.67, w=4.21, d=3.39)
    dining = p.add('refectory', 4.8, 3.67, z=.018)
    for x in (3.81, 4.8, 5.79):
        p.add('diningchair', x, 4.5, z=.018)
    for x in (3.06, 6.54):
        p.add('diningchair', x, 3.67, 90 if x < 4 else -90, z=.018)
    p.add('bench', 4.8, 2.74, 180, z=.018, w=2.25)
    fire = p.add('fireplace', 4.8, 7.015)
    if p.key == 'banquet':
        p.add('tree', 2.78, 6.28, w=1.9, d=1.9, h=3.33)
        p.add('clockcase', 6.83, 7.12)
    elif p.key == 'abbey':
        for x in (3.03, 6.57):
            p.add('armor', x, 6.73)
    else:
        for x in (2.86, 6.74):
            p.add('plant', x, 6.59, h=1.92 if p.key == 'lunar' else 2.27)
    p.style()
    if p.key == 'banquet':
        p.add('wreath', 4.8, 7.31, w=1.34, h=1.34, z=1.8)
        p.on(fire, 'nutcracker', .64)
        p.on(fire, 'nutcracker', -.64)
        p.on(dining, 'advent')
    else:
        p.add('art', 4.8, 7.365, w=2.22, h=1.68, z=1.78)
    if p.key == 'kwanzaa':
        p.on(dining, 'kinara')
        p.on(dining, 'harvest', -.89)
        p.on(dining, 'wheat', .91)
    elif p.key == 'thanksgiving':
        p.on(dining, 'harvest')
        p.on(dining, 'pie', .74, -.2)
        p.on(dining, 'wheat', -.72, .17)
        p.on(dining, 'pumpkin', 1.06, .22)
    elif p.key == 'lunar':
        for x in (3.33, 6.27):
            p.add('redlantern', x, 7.125, z=2.04, w=.54, d=.54, h=1.1)
        p.on(dining, 'mandarins')
        p.on(dining, 'envelopes', -.54, angle=22)
        p.on(dining, 'envelopes', .54, angle=-7)
    else:
        if p.key == 'abbey':
            p.on(dining, 'urn')
            p.on(dining, 'atlas', -.58, -.09)
        for sign in (-1, 1):
            p.on(dining, 'candle', 1.07*sign, h=.38)
    if p.key == 'thanksgiving':
        p.camera('Harvest table', (6.81, 1.59, 1.78), (4.63, 3.72, 1.06), 35)
    elif p.key == 'lunar':
        p.camera('Lanterns', (4.8, .84, 1.53), (4.8, 6.2, 1.57), 31)
    p.camera('Great hall', (3.65 if p.key == 'abbey' else 4.8, -.64, 1.62), (4.8, 5.15, 1.39), 24)
    p.camera('Place setting', (4.28, 1.17, 1.4), (4.8, 3.76, .99), 32, aperture=5.6)
    p.camera('Hearth', (4.8, 5.02, .91), (4.8, 7., .73), 24)


def _foyer(p):
    p.footprint(12.4, 14.6, 6.55)
    p.add('glassdoor', 6.2, 0, w=2.46, h=2.97)
    p.add('window', 6.2, 14.6, w=3.25, h=2.27, z=3.78, color='#7f5134')
    p.add('curtains', 6.2, 14.4, w=4.18, h=3.03, z=3.25)
    stairs = p.add('imperial', 6.2, 10.17, name='Grand stairs')
    deck = p.add('balcony_twin', 6.2, 13.675, z=2.64)
    p.add('chandelier', 6.2, 10.28, z=4.35)
    # Keep a passage to each ground-floor door on the outside of the wings.
    for sign in (-1, 1):
        wall = 6.2 + sign*6.2
        for y in (5.22, 10.54):
            p.add('window', wall, y, w=3.97, h=5.44, z=.63)
            p.add('curtains', wall-sign*.21, y, -90*sign, w=5.12, h=6.31)
        for y in (7.54, 12.95):
            p.add('pillar', 6.2+sign*5.34, y, h=6.55, w=.87, d=.87)
        p.add('door', 6.2+sign*2.9, 14.6, w=1.21, h=2.54, z=3.24)
        p.add('door', 6.2+sign*4.1, 14.6, w=1.12, h=2.38)
        p.on(deck, 'plant', sign*3.92, -.33, -12*sign, h=1.42, w=.5, d=.5)
        p.add('plant', 6.2+sign*4.73, 11.69, -21*sign, h=2.05)
        p.add('chair', 6.2+sign*3.37, 7.49, -27*sign, w=1.1, d=1.1, h=1.)
        pedestal = p.add('gueridon', 6.2+sign*2.24, 7.32, h=.89, w=.69, d=.69)
        p.on(pedestal, 'roses', w=.55, d=.55, h=.72)
        p.add('lamp', 6.2+sign*3.92, 8.13, h=1.9)
        entry = p.add('baroque', 6.2+sign*3.28, .29, 180, w=2.3)
        p.add('mirror', 6.2+sign*3.28, .04, 180, w=1.35, h=1.35)
        p.on(entry, 'tablelamp', sign*.83)
        p.on(entry, 'books' if sign < 0 else 'urn', -sign*.73)
        p.on(entry, 'candle')
        p.add('plant', 6.2+sign*5.39, .84, -119*sign, h=2.04)
        p.add('door', wall, 1.83, h=2.45, w=1.16)
        p.add('window', wall, 1.83, w=1.16, h=1.85, z=3.4)
    p.add('rug', 6.2, 4.49, 90, w=5.95, d=3.52)
    console = p.add('baroque', 6.2, 14.29, w=2.45)
    p.on(console, 'urn')
    for u in (-.91, .91):
        p.on(console, 'tablelamp', u)
    p.style()
    p.room.update(azimuth=212, altitude=20, warmth=.92, sun=2.42, daylight=.89,
                  ambient=.79, wall='#ac9378', floor='parquet')
    for i in (stairs, deck):
        p.room['objects'][i]['finish'] = 'walnut'
    p.camera('Grand entrance', (6.2, .31, 1.83), (6.2, 10.7, 2.36), 28)
    p.camera('West wing', (2.02, 2.86, 2.95), (6.06, 10.33, 2.22), 22)
    p.camera('The landing', (5.83, 10.1, 3.73), (8.23, 11.43, 2.45), 28, aperture=8)
    p.camera('From the gallery', (3.15, 12.45, 4.82), (6.51, 8.24, .99), 21)
    p.camera('Crystal and brass', (3.23, 7.79, 5.73), (6.35, 10.54, 4.93), 37, aperture=2.8)


def _estate(p):
    p.footprint(14.4, 14.7, 6.85)
    # The arch between the two curved flights frames the garden doors.
    stair, deck = p.landing('horseshoe', 'balcony_loft', 7.2, 14.7,
                            runner_color='#9b304f', runner_trim='#f8d394')
    p.add('glassdoor', 7.2, 14.7, w=1.93, h=2.47, color='#f3e2ca')
    p.add('door', 7.2, 14.7, w=1.45, h=2.69, z=3.24)
    p.add('glassdoor', 7.2, 0, w=2.78, h=3.32)
    p.add('window', 7.2, 0, w=2.83, h=2.37, z=3.82)
    p.add('chandelier', 7.2, 8.26, z=4.23, h=2.62, w=1.93, d=1.93)
    p.add('rug', 7.2, 5.14, 90, w=7.64, d=3.24)
    for side in (-1, 1):
        wall = 7.2 + side*7.2
        p.add('window', 7.2+side*2.04, 14.7, w=1.47, h=2.32, z=3.76)
        p.on(deck, 'plant', side*2.47, -.64, angle=-21*side, h=1.91)
        console = p.add('baroque', 7.2+side*2.22, 14.38, w=1.84)
        p.on(console, 'urn')
        for u in (-.66, .66):
            p.on(console, 'tablelamp', u)
        p.add('window', 7.2+side*5.15, 14.7, w=2.74, h=5.64, z=.58)
        p.add('curtains', 7.2+side*5.15, 14.48, w=3.47, h=6.55)
        for y in (4.13, 10.98):
            p.add('window', wall, y, w=4.98, h=5.64, z=.58)
            p.add('curtains', wall-side*.22, y, -90*side, w=6.03, h=6.55)
        for y in (7.52, 13.37):
            p.add('pillar', 7.2+side*5.77, y, w=.84, d=.84, h=6.85, color='#e9decd')
        p.add('plant', 7.2+side*5.81, 8.92, -36*side, w=1.37, d=1.22, h=2.33)
        p.add('bench', 7.2+side*5.33, 4.13, 90, w=2.44, d=.75, h=.56)
        side_table = p.add('endtable', 7.2+side*5.36, 2.4, w=.69, d=.69, h=.63)
        if side < 0:
            p.on(side_table, 'tulips', w=.41, d=.41, h=.61)
        else:
            p.on(side_table, 'books', angle=-13)
        table = p.add('console', 7.2+side*3.71, .27, 180, w=2.52)
        p.add('mirror', 7.2+side*3.71, .04, 180, w=1.45, h=1.45, z=1.21)
        p.on(table, 'tablelamp', -.93*side)
        p.on(table, 'vase', .73*side)
        p.add('door', 7.2+side*5.98, 0, w=1.17, h=2.48)
        bouquet = p.add('gueridon', 7.2+side*2.15, 7.63, w=.96, d=.96, h=1.01)
        p.on(bouquet, 'roses', w=.62, d=.62, h=.87, color='#e58b98')
    p.style()
    for index in (stair, deck):
        p.room['objects'][index]['finish'] = 'walnut'
    p.room.update(azimuth=205, altitude=22, sun=1.93, ambient=.95, warmth=.65,
                  wall='#d4c3ad', floor='marble', look='Natural film')
    p.camera('Garden entrance', (7.2, .31, 1.91), (7.2, 9.61, 2.45), 22)
    p.camera('Roses and ironwork', (5.94, 5.38, 1.32), (3.46, 9.44, 1.79), 30, aperture=5.6)
    p.camera('Above the arch', (7.44, 12.72, 5.19), (4.03, 8.84, 2.66), 21)
    p.camera('Spring at the window', (4.26, 5.21, 1.12), (0, 3.19, 1.45), 28)


def _palace(p):
    p.footprint(14.8, 16.3, 7.35)
    _, deck = p.landing('palace', 'balcony_twin', 7.4, 16.3,
                        runner_color='#235a49', runner_trim='#f0c56d', runner_width='Wide')
    p.add('window', 7.4, 16.3, w=3.15, h=2.61, z=4.14)
    p.add('curtains', 7.4, 16.08, z=3.61, w=4.12, h=3.44)
    p.add('chandelier', 7.4, 9.81, h=2.63, z=4.72, w=2.2, d=2.2, power=1.35)
    p.add('rug', 7.4, 4.2, 90, w=5.82, d=3.58)
    p.add('glassdoor', 7.4, 0, w=2.85, h=3.25)
    p.add('art', 7.4, .04, 180, z=4.16, w=3.91, h=2.28)
    p.add('clockcase', 4.97, .27, 180, h=2.63)
    p.add('plant', 9.83, .66, 131, w=1.25, d=1.03, h=2.3)
    # Each landing leads directly to an upper door. The lower passage
    # wraps around the outside of the gallery, clear of the marble flights.
    for side in (-1, 1):
        wall = 7.4 + side*7.4
        p.add('door', 7.4+side*2.9, 16.3, z=3.6, w=1.45, h=2.88)
        p.on(deck, 'urn', side*1.24, -.28, w=.95, d=.74, h=1.19)
        p.add('window', 7.4+side*5.67, 16.3, w=2.12, h=6.07, z=.63, color='#633d27')
        p.add('curtains', 7.4+side*5.76, 16.07, w=2.59, h=7.08)
        for y in (4.95, 11.71):
            p.add('window', wall, y, w=4.6, h=6.07, z=.63, color='#633d27')
            p.add('curtains', wall-side*.22, y, -90*side, w=5.91, h=7.08)
        p.add('door', wall, 1.27, h=2.72, w=1.31)
        for y in (8.23, 14.67):
            p.add('pillar', 7.4+side*5.29, y, h=7.35, w=1.04, d=1.04)
        p.add('armor', 7.4+side*3.29, 7.63, -19*side, h=2.24)
        p.add('plant', 7.4+side*5.78, 9.85, -42*side, h=2.52)
        p.books('gothic', 7.4+side*4.93, .279, 'Rare books', 180, w=2.92, d=.5, h=3.38)
        p.add('chair', 7.4+side*5.25, 6.07, -67*side, w=1.07, d=1.07, h=.97)
        lamp = p.add('endtable', 7.4+side*5.66, 5.15)
        p.on(lamp, 'tablelamp', h=.75)
        p.add('chair', 7.4+side*5.11, 4., -116*side, w=1.07, d=1.07, h=.97)
    p.style()
    p.room.update(azimuth=147, altitude=19, sun=2.25, ambient=.96, daylight=.83,
                  wall='#bb8e56', floor='parquet', warmth=.89)
    p.camera('Hall of marble', (7.4, .38, 2.48), (7.4, 10.45, 2.48), 24)
    p.camera('The sentinels', (4.47, 2.44, 1.36), (7.41, 10.36, 2.51), 21)
    p.camera('Royal gallery', (10.15, 14.43, 5.36), (7.32, 8.37, 3.12), 20)
    p.camera('Golden larches', (10.69, 3.93, 1.21), (14.8, 5.57, 1.48), 29)


def _stairhall(p):
    p.footprint(9.6, 9.5, 5.85)
    p.add('door', 5.5, 0, w=1.13, h=2.36)
    p.add('window', 0, 5.12, w=4.15, h=4.76, z=.57)
    for y in (4.12, 7.24):
        p.add('window', 9.6, y, w=2.37, h=4.76, z=.57)
        p.add('curtains', 9.39, y, -90, w=3.04, h=5.61)
    p.add('door', 6.4, 9.5, z=2.88, h=2.36, w=1.05)
    table = p.add('console', 5.71, 9.2)
    p.on(table, 'tablelamp', -.52)
    p.on(table, 'books', .41, angle=7)
    p.add('pillar', 8.94, 5.68, h=5.85)
    p.add('art', 2.43, 9.46, w=2.24, h=1.68, z=2.28)
    fire = p.add('fireplace', 2.43, 9.115, w=2.36, h=1.65)
    p.add('clockcase', 3.98, 9.22)
    p.add('plant', .68, 8.96, 37, h=2.25, w=.93, d=.85)
    p.add('rug', 2.23, 6.89, w=3.38, d=2.69)
    p.add('chair', 1.36, 7.28, 44, z=.018)
    p.add('lamp', 1.24, 8.21)
    stand = p.add('gueridon', 2.88, 6.91, z=.018)
    # The stair exits through the centre of the bow at deck height, facing the upper door.
    stair = p.add('spiral', 5.75, 6.28, name='Spiral stairs', runner='Medallion')
    deck = p.add('balcony_bow', 6.4, 8.54, z=2.28)
    p.on(deck, 'chair', -1.23, .29, 12, w=.79, d=.79, h=.74)
    p.on(deck, 'plant', 1.23, .32, -9, h=1.34, w=.76, d=.76)
    p.style()
    for index in (stair, deck):
        p.room['objects'][index]['finish'] = 'walnut'
    p.room.update(azimuth=194, altitude=22, wall='#dfd1b6', floor='parquet',
                  ambient=.9, daylight=.97, sun=1.82)
    p.on(fire, 'candle', -.83)
    p.on(fire, 'urn', .8)
    p.on(stand, 'roses')
    p.camera('The spiral hall', (1.46, .21, 2.24), (4.8, 6.76, 2.04), 27)
    p.camera('Walnut and brass', (5.19, 5.8, 3.26), (6.41, 5.68, 2.51), 31, aperture=5.6)
    p.camera('Bow balcony', (3.6, 5.5, 4.7), (5.83, 7.92, 3.2), 29, aperture=8)
    p.camera('Above the stair', (6.17, 7.03, 5.52), (5.88, 5.84, 1.5), 21)


def _terrace(p):
    p.footprint(7.2, 5.7, 3.5)
    p.add('glassdoor', 3.6, 5.7, w=2.43, h=2.84)
    p.add('balcony', 3.6, 6.49, 180, w=5.52, d=1.26)
    for x in (0, 7.2):
        p.add('window', x, 3.38, w=3.44, h=2.55, z=.29)
    p.add('rug', 4.21, 3.1, w=3., d=3.1)
    p.add('canape' if p.key=='eid' else 'sofa', 2.05, 3.12, 90)
    p.add('stool', 5.14, 2.54, z=.018)
    p.add('stool', 5.14, 3.62, z=.018)
    tea = p.add('lowtable', 3.8, 3.06, w=1.51, d=1.01, z=.018)
    for x in (1.28, 5.92):
        p.pendant(x, 4.8, 1.32)
    p.add('plant', .77, 4.84, 45)
    stand = p.add('baroque', 5.92, 5.42)
    p.style()
    if p.key == 'diwali':
        p.add('marigold', 3.6, 5.56, z=2.63, w=2.61)
        p.add('rangoli', 3.8, 1.92, z=.018, w=.91, d=.91)
        for i in range(-2, 3):
            p.on(tea, 'diya', .27*i, -.28+.058*i*i, angle=25*i)
            p.on(stand, 'diya', .3*i)
        p.on(tea, 'wildflowers', 0, .19, color='#fc9519')
    elif p.key in ('eid', 'ramadan'):
        p.on(tea, 'fanous', -.49)
        p.on(tea, 'dates', .05, -.17)
        p.on(tea, 'crescent', .42, .13)
        p.on(stand, 'fanous', .58)
        p.on(stand, 'fanous', -.58)
        if p.key == 'eid':
            p.on(stand, 'roses')
            p.add('gifts', 5.83, 4.55)
        else:
            p.on(stand, 'books')
    else:
        p.on(stand, 'urn')
        p.on(tea, 'vase' if p.key == 'tea' else 'wildflowers', .33, .13)
        p.on(tea, 'candle', -.35, -.02)
    p.add('mirror', 5.92, 5.665, z=1.52)
    if p.key == 'diwali':
        p.camera('Rangoli', (3.51, .26, 2.83), (3.8, 2.82, .41), 22)
    p.camera('Terrace', (4.57 if p.key in ('ramadan', 'tea') else 3.37, .28, 1.34), (3.63, 4.25, .96), 21)
    p.camera('Low table', (4.41, 1.56, 1.03), (3.8, 3.05, .56), 31, aperture=4)
    p.camera('French doors', (2.94, 2.02, 1.22), (3.62, 5.67, 1.47), 33)


def _cafe(p):
    p.room.update(azimuth=33, altitude=24)
    data.change_outline(p.room, [xy[:] for xy in data.SHAPES['Bay']])
    for x, y, w in ((7.4, 2.8, .81), (7.8, 3.65, .67), (7.4, 4.5, .81)):
        p.add('window', x, y, w=w, z=.42, h=2.34)
    p.add('window', 4.83, 5.6, w=3.36, z=.42, h=2.34)
    p.add('door', 1.17, 0)
    p.pendant(5.34, 3.45, 1.27)
    p.add('rug', 5.28, 3.45, w=3.28, d=2.69)
    dining = p.add('rounddining' if p.key=='morning' else 'gateleg', 5.34, 3.45, z=.018)
    for x, angle in ((4.19, 90), (6.49, -90)):
        p.add('diningchair', x, 3.45, angle, z=.018)
    p.add('plant', 2.98, 4.84)
    p.add('console', 1.46, 5.31)
    p.add('art', 1.46, 5.565)
    p.add('sofa', .82, 2.98, 90)
    p.style()
    if p.key == 'valentine':
        p.on(dining, 'heart', .17, -.24, angle=-23)
        p.on(dining, 'roses', -.12, .1)
        for x in (-.57, .57):
            p.on(dining, 'candle', x)
    elif p.key == 'birthday':
        p.add('balloons', 6.37, 4.98)
        p.add('gifts', 4.21, 4.91)
        p.on(dining, 'pie')
        p.on(dining, 'partyhat', .37)
        p.on(dining, 'partyhat', -.36, color='#c64f5f')
    else:
        p.on(dining, 'wildflowers', .22, .08)
        p.on(dining, 'pie', -.28, -.04)
    p.camera('Bay window', (3.32, 1.31, 1.46), (5.59, 3.75, 1.15), 27)
    p.camera('For two', (5.31, 1.67, 1.3), (5.34, 3.44, .91), 41, aperture=4)
    p.camera('Across the bay', (3.94, 3.81, 1.29), (7.68, 3.54, 1.14), 30)


def _observatory(p):
    p.footprint(11.8, 11.3, 6.48)
    # A single unbroken southern aperture keeps the skyline and constellations clear.
    p.add('opening', 5.9, 0, name='Observing window', z=.44, w=8.74, h=5.64, color='#483325')
    p.add('curtains', 5.9, .24, 180, w=10.48, h=6.34)
    p.add('rug', 5.9, 2.59, w=5.79, d=3.97)
    desk = p.add('partners', 5.9, 1.65, 180, w=3.47, d=1.19, z=.018)
    p.add('diningchair', 4.54, 2.81, 42, z=.018)
    for side in (-1, 1):
        p.add('pillar', 5.9+side*4.83, 1.06, h=6.48, color='#796c64')
        p.add('plant', 5.9+side*3.67, 1.31, 136*side, h=2.09)
        p.add('window', 5.9+side*5.9, 4.23, w=4.93, h=4.87, z=.82, color='#634427')
        for i in range(3):
            p.books('barrister', 5.9+side*5.66, 7.78+i*1.39, 'Astronomer’s study', -90*side,
                    h=2.93, w=1.37, seed=i+1)
    deck = p.add('balcony_bay', 5.9, 10.2)
    stair = p.add('well_spiral', 0, 0)
    surfaces.join_landing(p.room['objects'][stair], p.room['objects'][deck], move_stair=True)
    p.add('door', 5.9, 11.3, z=2.88, w=1.15, h=2.43)
    p.add('door', 9.51, 11.3, w=1.15, h=2.43)
    stand = p.on(deck, 'gueridon', 1.49, .37)
    p.on(deck, 'chair', -1.33, .18, angle=17)
    p.on(stand, 'globe')
    p.pendant(7.39, 10.54, 1.72)
    p.add('clockcase', 8.38, 10.99)
    p.add('fireplace', 2.13, 10.9)
    p.add('art', 2.13, 11.26, z=1.74, w=1.93, h=1.32)
    console = p.add('baroque', 5.9, 10.92, w=2.4)
    p.on(console, 'tablelamp', .86)
    p.on(console, 'books', -.75)
    p.on(console, 'hourglass')
    p.add('rug', 8.89, 6.68, w=3.74, d=3.26)
    p.add('chair', 9.83, 7.21, -50, z=.018)
    p.add('lamp', 10.34, 7.88, z=.018)
    p.add('chair', 9.56, 5.86, -113, z=.018)
    p.add('chess', 8.44, 6.68, z=.018)
    p.style()
    p.on(desk, 'armillary', -1.16, .07, angle=17, w=.69, d=.69, h=.96)
    p.on(desk, 'candle', -.63, -.24, h=.29)
    p.on(desk, 'atlas', -.09, -.13, angle=12, w=.86, d=.58, h=.094)
    p.on(desk, 'inkwell', .57, -.09)
    p.on(desk, 'books', 1.1, -.27, angle=-8)
    p.on(desk, 'tablelamp', 1.37, .21, w=.45, d=.45, h=.71, color='#285655')
    p.room.update(sky='Earth night', sky_speed=120, sky_distance0=.27, daylight=.78, ambient=.66,
                  sun=.07, warmth=.19, floor='parquet', wall='#374059')
    p.camera('Southern sky', (5.9, 4.52, 1.35), (5.9, 0, 2.74), 16)
    p.camera('Orion over the peaks', (5.9, 1.49, 1.6), (5.9, 0, 2.74), 19)
    p.camera('Through the rings', (6.03, 3.5, 1.42), (7.1, 1.53, 1.38), 31)
    p.camera('From the stair', (6.64, 7.94, 4.43), (6.23, 3.79, 1.98), 18)
    p.camera('Back to the stacks', (9.56, 1.83, 1.75), (5.26, 8.03, 2.14), 22)


def _rotunda(p):
    p.footprint(7.2, 5.8, 3.65, 1.68)
    p.add('window', 0, 3.1, w=3.56, z=.57, h=2.61)
    p.add('window', 7.2, 3.1, w=3.56, z=.57, h=2.61)
    p.add('door', 3.6, 5.8)
    p.add('rug', 3.6, 2.59, w=3.88, d=3.15)
    desk = p.add('partners', 3.61, 2.18, 171, z=.018)
    p.add('chair', 3.53, .96, 172)
    p.add('lamp', 2.43, .91)
    p.add('sofa', 6.25, 2.33, -90, drape='Left arm')
    p.add('ladder', 5.37, -.02, -153)
    design, collection, centerpiece = {
        'astronomer': ('barrister', 'Astronomer’s study', 'armillary'),
        'apothecary': ('gothic', 'Apothecary', 'hourglass'),
        'storybook': ('fluted', 'Rare books', 'nutcracker'),
        'scriptorium': ('gothic', 'Medieval scriptorium', 'inkwell'),
    }[p.key]
    data.book_wall(p.room, 0)
    for obj in p.room['objects']:
        if 'bay' in obj:
            obj.update(kind=design, name=data.MODELS[design][0])
            room_arrange.set_collection(obj, collection)
    if p.key == 'storybook':
        p.add('tree', 1.14, 1.28, 161)
    else:
        p.add('clockcase', 1.16, .44, 124)
    p.style()
    p.on(desk, 'atlas', -.09, -.08, angle=12)
    p.on(desk, centerpiece, -.65)
    p.on(desk, 'tablelamp', .65, .14)
    if p.key == 'storybook':
        p.add('gifts', 1.35, 2.34, 150)
    p.camera('Curved stacks', (3.92 if p.key == 'storybook' else 2.63, 5.37, 1.55), (3.44, .98, 1.29), 21)
    p.camera('At the desk', (2.95, 3.66, 1.4), (3.63, 2.19, 1.05), 30, aperture=4)


def _studio(p):
    p.footprint(5.23, 4.68, 2.95)
    p.add('window', 0, 2.86, w=2.61, z=.6, h=1.93)
    p.add('door', 5.23, 1.1)
    p.add('rug', 2.54, 2.26, w=3.32, d=2.69)
    design, collection, subject = {
        'writer': ('shoji', 'Rare books', 'inkwell'),
        'collector': ('barrister', 'Collectors’ gallery', 'globe'),
        'botanist': ('openrack', 'Natural history', 'wildflowers'),
        'haunted': ('gothic', 'Apothecary', 'jackolantern'),
        'listening': ('openrack', 'Listening room', 'tablelamp'),
        'match': ('barrister', 'Classic library', 'hourglass'),
    }[p.key]
    for i, x in enumerate((1., 4.23)):
        p.books(design, x, 4.45, collection, w=1.43, h=2.56, shelves=7, seed=i)
    p.add('art' if p.key in ('writer', 'botanist', 'match') else 'mirror', 2.61, 4.64, z=1.66)
    if p.key in ('listening', 'match'):
        p.add('chair', 1.53, 2.33, 58, z=.018)
        p.add('chair', 3.59, 2.33, -58, z=.018)
        p.add('chess' if p.key == 'match' else 'side', 2.56, 2.21, z=.018)
        desk = p.add('console', 2.61, 4.4, w=1.64)
    else:
        kind = {'writer':'parquetdesk', 'collector':'campaign', 'botanist':'scandidesk'}.get(p.key,'bureau')
        desk = p.add(kind, 2.51, 2.38, -12, z=.018)
        p.add('chair', 2.65, 3.41, 5, z=.018)
    p.add('lamp', 3.59, 3.7)
    if p.key == 'botanist':
        p.add('plant', .67, 3.33)
        p.add('plant', 4.51, 3.34, -18, h=2.)
    p.style()
    if p.key in ('match', 'listening'):
        for obj in p.room['objects']:
            if obj['kind'] == 'chair':
                obj['textile'] = 'leather' if p.key == 'match' else 'boucle'
    p.on(desk, subject, .43, .05)
    if p.key == 'haunted':
        p.on(desk, 'witchhat', -.4, .07)
        p.on(desk, 'ghost', .01, -.2)
        p.add('pumpkin', 1.49, 1.71, z=.018)
    else:
        p.on(desk, 'books' if p.key in ('match', 'listening') else 'atlas', -.23, angle=7)
    p.camera('Studio', (1.33 if p.key in ('writer', 'listening') else 2.72, .19, 1.37), (2.55, 3.34, 1.13), 22)
    if p.key == 'listening':
        p.camera('Record sleeves', (2.31, 2.41, 1.32), (1.08, 4.46, 1.34), 39, aperture=4)
    else:
        p.camera('In detail', (3.32, .94, 1.45), (2.59, 2.4, .88), 31, aperture=4)


def _suite(p):
    p.footprint(7.48, 5.67, 3.24)
    p.add('window', 0, 3.57, w=3.21, z=.37, h=2.37)
    p.add('curtains', .22, 3.57, 90, h=2.95)
    p.add('door', 7.48, 1.27)
    p.add('rug', 4.29, 3.35, w=3.39, d=3.18)
    p.add('bed', 4.29, 4.47, z=.018)
    p.add('bench', 4.29, 2.69, z=.018)
    p.add('art', 4.29, 5.635, w=1.55, h=1.02, z=1.48)
    for x in (2.96, 5.62):
        table = p.add('endtable', x, 5.3)
        p.on(table, 'tablelamp')
    p.add('chair', 1.41, 3.33, 38)
    p.add('lamp', .77, 2.51)
    nightstand = p.add('side', 1.95, 2.52)
    if p.key == 'advent':
        p.add('tree', 1.57, 4.83, w=1.19, d=1.19, h=2.06)
    else:
        p.add('plant', 1.28, 4.74)
    p.add('screen', 6.72, 4.36, -69)
    p.style()
    if p.key == 'advent':
        p.on(nightstand, 'advent')
        p.add('gifts', 2.48, 3.88, 7, w=.59, d=.4, h=.36)
    else:
        p.on(nightstand, 'books')
    p.camera('Chamber', (2.61 if p.key == 'advent' else 5.97, .25, 1.4), (3.72, 4.39, 1.12), 24)
    p.camera('Reading corner', (3.82, 1.49, 1.21), (1.35, 3.44, .94), 34, aperture=5.6)


def _pavilion(p):
    p.footprint(8.46, 5.38, 3.73)
    p.room.update(azimuth=107, altitude=22)
    p.add('window', 4.23, 5.38, w=4.45, z=.21, h=3.07)
    p.add('door', 7.58, 0)
    p.add('rug', 4.23, 3., 90, w=3.08, d=1.76)
    for side in (-1, 1):
        p.add('pillar', 4.23 + 2.7*side, 4.33, h=3.73)
        p.add('plant', 4.23 + 3.48*side, 3.31, -63*side, h=2.18)
        p.add('sofa', 4.23 + 1.52*side, 3., -90*side,
              drape='Left arm' if side < 0 else 'Right arm')
        p.pendant(4.23 + 1.47*side, 3., 1.36)
    tea = p.add('table', 4.23, 3., 0 if p.key == 'solstice' else 90, z=.018)
    p.style()
    if p.key == 'solstice':
        for i in range(-2, 3):
            p.on(tea, 'candle', i*.21, h=.44-.09*abs(i))
    else:
        p.on(tea, 'wildflowers', .21)
        p.on(tea, 'books', -.23, angle=16)
    p.camera('Pavilion', (4.23, .13, 1.28), (4.23, 4.45, 1.06), 19)
    p.camera('Across the sofas', (2.82, .46, 1.), (5.31, 3.21, .68), 33, aperture=4)


def _breakfast(p):
    p.footprint(6.3, 5.15, 3.2)
    p.room.update(azimuth=46, altitude=16)
    p.add('window', 3.15, 5.15, w=2.8, z=1.06, h=1.72)
    p.add('glassdoor', 6.3, 3.53, w=2.2)
    p.add('door', 0, 1.18)
    for i, x in enumerate((.86, 5.44)):
        p.books('shoji', x, 4.92, 'Modern ceramics', w=1.36, h=2.67, seed=i)
        p.pendant(3.15+(i-.5)*1.61, 2.57, 1.24)
    counter = p.add('console', 3.15, 4.88, w=3., h=.91)
    p.on(counter, 'vase', -.82)
    bar = p.add('island', 3.15, 2.74, w=2.79)
    for x in (2.36, 3.94):
        p.add('stool', x, 1.88, h=.67)
    p.add('plant', .81, 3.72)
    p.style()
    p.on(bar, 'pie', .52, -.13)
    p.on(bar, 'wildflowers', -.95)
    p.on(bar, 'books', -.29, angle=9)
    p.camera('Kitchen', (4.83 if p.key == 'monsoon' else 1.03, .25, 1.54), (3.7, 3.58, 1.19), 23)
    p.camera('At the island', (3.97, 1.05, 1.46), (3.04, 2.69, 1.09), 30, aperture=4)


def _empty(p):
    if p.key == 'curve':
        p.footprint(8.4, 6.2, 4.1, 2.7)
    else:
        shape = {'empty': 'Rectangle', 'bay': 'Bay', 'alcove': 'L-shaped'}[p.key]
        data.change_outline(p.room, [xy[:] for xy in data.SHAPES[shape]])
    p.camera('Wide', (1.16, .72, 1.53), (4.06, 4.7, 1.23), 22)


class _Scene(NamedTuple):
    name: str
    category: str
    caption: str
    look: str | None
    layout: Callable
    view: str = 'larches'
    weather: str = 'Clear'
    intensity: float = .45
    opening_shot: str = ''


_SCENES = {
    'larch': _Scene('Larch House', 'Essentials', 'Furnished lounge with a marble hearth', None, data.default_room),
    'library': _Scene('The Meridian Library', 'Essentials', 'Two levels of books and a terrace', None, data.library_room),
    'archive': _Scene('Grand Archive', 'Essentials', 'Gothic stacks and a curved reading hall', None, data.archive_room),
    'foyer': _Scene('Grand foyer', 'Essentials', 'A split staircase with sweeping wings and a crystal chandelier',
                    'library', _foyer, 'bellagio'),
    'estate': _Scene('Magnolia Estate', 'Essentials', 'A mansion foyer with twin curved walnut stairs and a rose runner',
                     'rose', _estate, 'bellagio', 'Cherry blossoms', .74),
    'palace': _Scene('Amber Palace', 'Essentials', 'Marble staircase, emerald carpet and two knights in the palace foyer',
                     'library', _palace, 'larches', 'Falling leaves', .78),
    'stairhall': _Scene('The spiral hall', 'Essentials', 'Walnut staircase, crimson carpet runner and bow balcony',
                        'library', _stairhall, 'bellagio'),

    'yuletide': _Scene('Christmas Eve', 'Christmas', 'Tartan throw, stockings and a ruby tree',
                       'alpine', _hearth, 'snowwood', 'Snow', .53),
    'silver': _Scene('Silver skyline', 'Christmas', 'Ice blue tree in a glass corner loft',
                     'frost', _penthouse, 'midtown', 'Snow', .28),
    'woodland': _Scene('Little pine cabin', 'Christmas', 'Woodland tree, snowman and wood stove',
                       'nordic', _cottage, 'snowwood', 'Snow', .8),
    'sugarplum': _Scene('Sugarplum garden', 'Christmas', 'Copper baubles among roses and glass',
                        'rose', _conservatory, 'highlands', 'Snow', .26),
    'banquet': _Scene('Twelfth Night', 'Christmas', 'A jeweled fir in the great hall',
                      'jewel', _hall, 'tarn', 'Snow', .33),
    'storybook': _Scene('The Nutcracker', 'Christmas', 'A reading desk and tree in the rotunda',
                        'library', _rotunda, 'snowwood', 'Snow', .62),
    'advent': _Scene('Advent at dawn', 'Christmas', 'Candle wreath and tree in the guest suite',
                     'lantern', _suite, 'highlands', 'Fog', .19),

    'halloween': _Scene('All Hallows’ Eve', 'Holidays', 'Halloween pumpkins in a violet parlor',
                        'midnight', _hearth, 'tarn', 'Storm', .47),
    'haunted': _Scene('The witch’s desk', 'Holidays', 'Halloween ghost in an apothecary',
                      'harvest', _studio, 'redwoods', 'Fog', .74, opening_shot='In detail'),
    'thanksgiving': _Scene('The long table', 'Holidays', 'Thanksgiving pie, wheat and pumpkins',
                           'harvest', _hall, 'larches'),
    'hanukkah': _Scene('Eight nights', 'Holidays', 'Hanukkah menorah and wooden dreidels',
                       'frost', _penthouse, 'midtown', opening_shot='City lights'),
    'kwanzaa': _Scene('Kwanzaa gathering', 'Holidays', 'A kinara and harvest basket on walnut',
                      'lantern', _hall, 'highlands', opening_shot='Place setting'),
    'newyear': _Scene('Midnight countdown', 'Holidays', "New Year's Eve balloons above the city",
                      'midnight', _penthouse, 'midtown'),
    'lunar': _Scene('Red lantern hall', 'Holidays', 'Lunar New Year oranges and envelopes',
                    'lantern', _hall, 'garden', 'Rain', .28),
    'valentine': _Scene('Table for two', 'Holidays', "Valentine's Day roses and chocolates",
                        'rose', _cafe, 'midtown', opening_shot='For two'),
    'ramadan': _Scene('Evening iftar', 'Holidays', 'Ramadan lanterns, crescent and dates',
                      'midnight', _terrace, 'tarn', opening_shot='Low table'),
    'eid': _Scene('Eid on the terrace', 'Holidays', 'Wrapped gifts, roses and lanterns',
                  'jewel', _terrace, 'bellagio'),
    'patrick': _Scene('A sprig of green', 'Holidays', "St Patrick's Day shamrocks by the fire",
                      'library', _hearth, 'highlands', 'Rain', .68),
    'easter': _Scene('Easter morning', 'Holidays', 'Painted eggs, tulips and a porcelain bunny',
                     'dawn', _conservatory, 'garden', opening_shot='At the table'),
    'midsummer': _Scene('Midsummer light', 'Holidays', 'Wildflowers in a glass conservatory',
                        'coastal', _conservatory, 'bellagio'),
    'diwali': _Scene('Diwali by the lake', 'Holidays', 'Marigolds, clay diyas and a lotus rangoli',
                     'lantern', _terrace, 'tarn'),
    'birthday': _Scene('Birthday surprise', 'Holidays', 'Gifts and gold balloons in a sunny bay',
                       'jewel', _cafe, 'lagoon'),
    'harvest': _Scene('Apple harvest', 'Holidays', 'Autumn cottage with wheat and pumpkins',
                      'harvest', _cottage, 'larches', 'Fog', .14),
    'solstice': _Scene('Winter solstice', 'Holidays', 'Five candles against a snowy fjord',
                       'frost', _pavilion, 'fjord', 'Snow', .81),

    'fireplace': _Scene('Rain on the pines', 'Living rooms', 'A red throw and fire in the forest',
                        'alpine', _hearth, 'redwoods', 'Rain', .59),
    'skyline': _Scene('City after dark', 'Living rooms', 'Monochrome loft with corner windows',
                      'modern', _penthouse, 'midtown', 'Rain', .31),
    'glasshouse': _Scene('The glasshouse', 'Living rooms', 'Pale linen and green leaves in the mist',
                         'nordic', _conservatory, 'redwoods', 'Fog', .47),
    'listening': _Scene('Listening room', 'Living rooms', 'Armchairs and a collection of vinyl',
                        'modern', _studio, 'midtown'),
    'match': _Scene('The chess club', 'Living rooms', 'A chess table between leather chairs',
                    'library', _studio, 'highlands'),
    'tea': _Scene('Kyoto rain', 'Living rooms', 'A low lacquer table by French doors',
                  'nordic', _terrace, 'garden', 'Rain', .74),
    'breakfast': _Scene('Breakfast in the hills', 'Living rooms', 'Kitchen island with meadow flowers',
                        'dawn', _breakfast, 'highlands'),

    'retreat': _Scene('Snowbound', 'Retreats', 'A wood stove warms a small forest cabin',
                      'alpine', _cottage, 'snowwood', 'Snow', .56),
    'suite': _Scene('A room in Como', 'Retreats', 'A rose and linen bedroom by the lake',
                    'rose', _suite, 'bellagio'),
    'sleep': _Scene('Polar night', 'Retreats', 'A quiet bedroom with a reading nook',
                    'midnight', _suite, 'fjord'),
    'morning': _Scene('Garden breakfast', 'Retreats', 'Meadow flowers by a sunny bay window',
                      'dawn', _cafe, 'garden'),
    'lagoon': _Scene('Lagoon terrace', 'Retreats', 'Striped wool, French doors and sea air',
                     'coastal', _terrace, 'lagoon'),
    'coast': _Scene('The sea pavilion', 'Retreats', 'A pair of blue sofas by the water',
                    'coastal', _pavilion, 'lagoon'),
    'abbey': _Scene('The old abbey', 'Retreats', 'Suit of armor and books in a great hall',
                    'library', _hall, 'highlands', 'Fog', .43),
    'monsoon': _Scene('Rain over the bay', 'Retreats', 'A storm beyond the kitchen windows',
                      'modern', _breakfast, 'lagoon', 'Storm', .76),

    'observatory': _Scene('The observatory', 'Studies', 'Earth night sky, moon and stars above a brass armillary sphere',
                          'midnight', _observatory, 'tarn'),
    'astronomer': _Scene('Star charts', 'Studies', 'Brass instruments in a curved library',
                         'midnight', _rotunda, 'tarn', opening_shot='At the desk'),
    'apothecary': _Scene('The apothecary', 'Studies', 'An hourglass among bottles and herbs',
                         'jewel', _rotunda, 'garden', 'Rain', .52),
    'botanist': _Scene('The field guide', 'Studies', 'Flowers, specimens and botanical shelves',
                       'dawn', _studio, 'redwoods'),
    'scriptorium': _Scene('Monastic library', 'Studies', 'Manuscripts, scrolls and a quill pen',
                          'library', _rotunda, 'highlands', 'Fog', .21),
    'writer': _Scene('Letters from Kyoto', 'Studies', 'Lattice shelves and a parquet desk',
                     'nordic', _studio, 'garden', 'Rain', .41),
    'collector': _Scene('The globe collector', 'Studies', 'Curiosities and an antique globe',
                        'harvest', _studio, 'larches', opening_shot='In detail'),

    **room_habitats.catalog(_Scene),
    **room_vignettes.catalog(_Scene),
    **room_interiors.catalog(_Scene),

    'empty': _Scene('Empty room', 'Empty rooms', 'Simple rectangle with a wide camera', None, _empty),
    'curve': _Scene('Empty rotunda', 'Empty rooms', 'A high ceiling and a deep curved wall', None, _empty),
    'bay': _Scene('Empty bay', 'Empty rooms', 'A room with an angled bay', None, _empty),
    'alcove': _Scene('Empty L-shaped room', 'Empty rooms', 'A recessed corner for a reading nook', None, _empty),
}

# Cheap metadata for the gallery. No meshes or room documents are held here.
STARTERS = {key: scene[:4] for key, scene in _SCENES.items()}


def make(key):
    """Build a fresh room including all attachments, cameras and local styling."""
    spec = _SCENES[key]
    if spec.layout in (data.default_room, data.library_room, data.archive_room):
        return data.validate(spec.layout())
    plan = _Plan(key, spec)
    spec.layout(plan)
    room_starter_finishes.apply(plan.room, key)
    if data.weather_field(plan.room):
        plan.room['weather_loop'] = True
    return data.editable(plan.room)
