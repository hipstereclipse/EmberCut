"""Blocking for the In motion arrangements.

Paths and silhouettes use the same 640 × 360 proof as the prop placements.
Build fresh clip-local cues so scenes can be appended, moved or extended.
"""
from uuid import uuid4


def keywords(staging):
    """Index the editing tools without constructing a project in the gallery."""
    yield 'studio outside keyframes'
    if staging in (midwinter, maplepond, sprucewalk, foxrun):
        yield 'animal path route'
    else:
        yield 'sky flight'
    if staging in (midwinter, maplepond, sprucewalk, stonebridge):
        yield 'foreground depth occlusion mask'
    if staging in (maplepond, sprucewalk, stonebridge):
        yield 'camera zoom'
    if staging in (midwinter, sprucewalk, foxrun):
        yield 'color grade'


def _keys(*points):
    return [dict(time=t, value=v, ease='Smooth') for t, v in points]


def _path(animal, seconds, *points, finish='Repeat'):
    animal['animal_path'] = dict(
        start=0., duration=seconds, smooth=True, finish=finish, pace=1., aspect=16/9,
        points=[[x/640, y/360, scale] for x, y, scale in points])


def _mask(base, name, points, ground=None, opening=None):
    def polygon(vertices):
        return [[x/640, y/360] for x, y in vertices]

    base['foreground_masks'] = [dict(
        id=uuid4().hex, name=name, enabled=True, feather=2.4,
        ground=ground/360 if ground is not None else None, polygons=[polygon(points)],
        holes=[polygon(opening)] if opening else [])]


def afterglow(base, pieces, audio):
    ship, = pieces
    fire, wind, signal = audio
    ship['flight'] = dict(mode='random', motion='dart', direction='right', seed=139,
                          duration=7.6, fade=.28, travel=.64, detail=.92, gap_min=18., gap_max=34.)
    fire['spatial'] = dict(room='Study', pan=-.36, distance=.55)
    wind['spatial'] = dict(room='Dry', pan=.28, distance=1.75)
    signal['spatial'] = dict(room='Courtyard', distance=1.7)
    # Let the first approach carry the sound across the stereo field.
    signal['keyframes'] = dict(
        pan=_keys((0, -.5), (2.3, .48), (5.8, .48), (7.6, .95), (10, .36)),
        gain=_keys((0, .2), (2.5, 1.), (5.8, .93), (8, .15), (18, .34)))


def midwinter(base, pieces, audio):
    doe, = pieces
    # Turn off camera, crossing the tree's ground line while out of view.
    doe['color_grade'] = dict(warmth=-27, contrast=15, saturation=-11)
    _path(doe, 32., (79, 299, .91), (188, 276, .81), (338, 266, .71),
          (536, 282, .84), (844, 304, .96), (846, 347, 1.12),
          (427, 337, 1.09), (120, 321, 1.03), (-156, 312, 1.), (79, 299, .91))
    _mask(base, 'Illuminated fir', [
        (392, 2), (401, 39), (424, 41), (399, 56), (432, 72), (408, 82),
        (450, 97), (429, 114), (472, 149), (436, 161), (495, 195), (453, 183),
        (479, 218), (451, 212), (488, 236), (470, 231), (501, 263), (463, 252),
        (507, 287), (479, 278), (504, 310), (306, 310), (322, 293), (296, 291),
        (315, 275), (296, 275), (337, 250), (299, 255), (320, 231), (288, 241),
        (312, 225), (310, 207), (352, 193), (335, 179), (355, 176), (319, 168),
        (347, 158), (328, 134), (369, 125), (345, 114), (382, 101), (352, 68),
        (381, 73), (366, 27), (388, 42)], ground=314)
    audio[0]['spatial'] = dict(pan=-.29, distance=1.25)
    audio[1]['keyframes'] = dict(pan=_keys((0, -.47), (8, .51), (22, -.37), (37, .15)))


def gala(base, pieces, audio):
    far, middle, near = pieces
    far['flight'] = dict(mode='whole', motion='hover', direction='right', seed=410, travel=.22)
    middle['flight'] = dict(mode='random', motion='rise', direction='right', seed=165,
                            travel=.51, duration=12., fade=1.4, gap_min=3., gap_max=9.)
    near['flight'] = dict(mode='random', motion='rise', direction='left', seed=31,
                          travel=.46, duration=8., fade=.8, gap_min=7., gap_max=16.)
    far['keyframes'] = dict(y=_keys((0, .45), (11, .39), (24, .43), (46, .37)))
    fire, street, wind = audio
    fire['spatial'] = dict(room='Great hall', pan=.47, distance=1.35)
    street['spatial'] = dict(room='Courtyard', pan=-.15, distance=3.)
    wind['spatial'] = dict(room='Great hall', pan=-.31, distance=.95)


def maplepond(base, pieces, audio):
    far, near = pieces
    far['name'], near['name'] = 'Mallard by the shore', 'Mallard in the reflections'
    # Both reversals happen under the near bank or beyond the right edge.
    _path(far, 32., (448, 221, .81), (314, 228, .92), (126, 237, .93),
          (326, 206, .65), (750, 212, .67), (448, 221, .81))
    _path(near, 24., (353, 296, .99), (738, 286, 1.), (786, 263, .81),
          (390, 268, .82), (144, 265, .79), (136, 285, .94), (353, 296, .99))
    _mask(base, 'Mossy bank', [
        (0, 0), (234, 0), (228, 181), (240, 198), (229, 201), (243, 209),
        (250, 226), (259, 253), (249, 283), (225, 303), (202, 321),
        (164, 360), (0, 360)])
    base['keyframes'] = dict(zoom=_keys((0, 1.), (20, 1.105), (48, 1.)),
                             focus_y=_keys((0, .5), (20, .74), (48, .5)))
    audio[0]['spatial'] = dict(pan=.28, distance=1.5)
    audio[1]['spatial'] = dict(pan=-.46, distance=.38)


def stonebridge(base, pieces, audio):
    through, overhead = pieces
    through['name'], overhead['name'] = 'Meteor behind the arch', 'Meteor over the arch'
    through['flight'] = dict(mode='random', motion='streak', direction='left', seed=43,
                             travel=1.08, duration=2.65, fade=.42, gap_min=12., gap_max=20.)
    overhead['flight'] = dict(mode='random', motion='graze', direction='right', seed=304,
                              travel=.75, duration=1.42, fade=.28, gap_min=17., gap_max=28.)
    _mask(base, 'Sandstone arch', [
        (0, 0), (79, 0), (95, 21), (126, 31), (155, 75), (210, 93), (253, 104),
        (266, 119), (305, 134), (308, 143), (366, 168), (380, 181), (431, 212),
        (448, 238), (458, 259), (469, 263), (498, 251), (640, 254), (640, 360),
        (0, 360)], opening=[
        (84, 214), (126, 231), (181, 245), (190, 264),
        (324, 258), (363, 262), (348, 232), (313, 205), (291, 194), (264, 173),
        (212, 159), (165, 156), (137, 158), (108, 173), (94, 187), (80, 212)])
    audio[0]['spatial'] = dict(pan=.12, distance=1.7)
    audio[1]['spatial'] = dict(pan=-.25, distance=1.)
    base['keyframes'] = dict(zoom=_keys((0, 1.11), (21, 1.), (54, 1.05), (80, 1.)))


def sprucewalk(base, pieces, audio):
    dog, = pieces
    dog['name'] = 'Golden retriever'
    dog['color_grade'] = dict(warmth=-24, tint=9, contrast=23)
    _path(dog, 8., (134, 458, 1.55), (212, 319, 1.), (337, 299, .68),
          (416, 286, .54), (470, 275, .41), finish='Return')
    _mask(base, 'Market fir and planter', [
        (476, 0), (536, 114), (515, 123), (545, 158), (512, 158), (562, 188),
        (517, 197), (551, 232), (529, 236), (553, 266), (518, 260), (521, 277),
        (499, 275), (498, 294), (456, 296), (443, 293), (443, 272),
        (438, 278), (431, 288), (435, 276), (421, 281), (426, 274), (416, 270),
        (407, 271), (412, 267), (401, 269), (410, 264), (404, 262), (425, 261),
        (434, 256), (423, 257), (435, 250), (421, 245), (404, 240), (416, 236),
        (394, 232), (408, 227), (397, 219), (425, 224), (399, 207), (429, 209),
        (408, 193), (427, 184), (403, 167),
        (433, 146), (413, 127), (444, 112), (419, 105)], ground=296)
    base['keyframes'] = dict(zoom=_keys((0, 1.), (8, 1.11), (19, 1.)),
                             focus_x=_keys((0, .37), (8, .75), (19, .5)))
    audio[0]['spatial'] = dict(room='Courtyard', pan=.35, distance=1.)
    audio[1]['spatial'] = dict(room='Courtyard', pan=-.47, distance=2.)


def bluehour(base, pieces, audio):
    far, left, near = pieces
    far['flight'] = dict(mode='whole', motion='hover', seed=783, travel=.2,
                         reflect=True, waterline=.64)
    left['flight'] = dict(mode='random', motion='rise', direction='right', seed=139,
                          travel=.53, duration=15., fade=1.8, gap_min=5., gap_max=14.,
                          reflect=True, waterline=.64)
    near['flight'] = dict(mode='whole', motion='hover', direction='left', seed=402,
                          travel=.28, reflect=True, waterline=.64)
    near['keyframes'] = dict(
        x=_keys((0, .72), (22, .59), (46, .68), (98, .78), (156, .62), (192, .72)),
        y=_keys((0, .39), (32, .28), (84, .38), (142, .24), (192, .39)),
        scale=_keys((0, 1.), (32, .67), (88, 1.08), (145, .76), (192, 1.)))
    audio[0]['spatial'] = dict(pan=.25, distance=.45)
    audio[1]['spatial'] = dict(pan=-.56, distance=2.2)


def foxrun(base, pieces, audio):
    fox, = pieces
    fox['color_grade'] = dict(warmth=-32, contrast=21, saturation=-11)
    _path(fox, 6., (213, 197, .71), (309, 207, .94), (426, 203, .86),
          (560, 193, .6), finish='Return')
    fire, pines, shutters = audio
    fire['spatial'] = dict(room='Cabin', pan=-.39, distance=1.)
    pines['spatial'] = dict(pan=.29, distance=2.3)
    shutters['spatial'] = dict(room='Cabin', distance=1.2)
    shutters['keyframes'] = dict(pan=_keys((0, -.12), (6, .51), (14, -.21), (27, .25)))
