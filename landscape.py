"""Seeded alpine landscapes. Render the same scene to a QImage or a seamless movie."""
import math
import os
from pathlib import Path
import subprocess
import media_runtime
import tempfile

import numpy as np
from PySide6.QtCore import QPointF, Qt, QRectF
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF,
                           QRadialGradient)

W, H, SHORE, FPS, SECONDS = 1920, 1080, 698, 24, 16
THEMES = ["Aurora lake", "Misty sunrise", "Midnight peaks", "Rose dusk"]
# Zenith, sky, horizon, sun, mountain shadow, rock, snow, mist, firs, lake.
PALETTES = [
    "060f2a 183463 6dafc6 e4ffff 152749 4b6997 9fe3ed 6183a7 081725 072335",
    "56628d f9ac80 ffe9ab fff9cf 554866 a96a74 ffd4a7 e9a67f 221c38 463141",
    "050820 22386e 8997c9 f7faff 15162f 46507d bdcaf3 6c7cae 090e20 111733",
    "24234d a84f82 ff9962 fff1b6 4d2952 984767 ffae8e c16672 160f2d 2d1435",
]
SMOOTH = Qt.TransformationMode.SmoothTransformation
NO_PEN = Qt.PenStyle.NoPen
TAU = math.tau


def rgb(hexcode):
    return np.array(list(bytes.fromhex(hexcode)), dtype=np.float32)


def color(values, alpha=255):
    return QColor(*(int(max(0, min(255, c))) for c in values), int(alpha))


def blend(a, b, amount):
    return a + (b - a) * amount


def sat(x):
    return np.clip(x, 0, 1)


def fractal(rng, h, w, sy, sx, octaves=5, falloff=.5):
    """Smooth multi-scale noise with independently chosen horizontal and vertical scales."""
    out = np.zeros((h, w), np.float32)
    for k in range(octaves):
        ny, nx = max(2, round(h / sy)), max(2, round(w / sx))
        base = rng.standard_normal((ny + 1, nx + 1), dtype=np.float32)
        x = np.arange(w, dtype=np.float32) * (nx / w)
        y = np.arange(h, dtype=np.float32) * (ny / h)
        xi, yi = x.astype(np.int32), y.astype(np.int32)
        u, v = x - xi, (y - yi)[:, None]
        u, v = (t * t * (3 - 2 * t) for t in (u.astype('f'), v.astype('f')))
        line = blend(base[:, xi], base[:, xi + 1], u)
        out += (falloff ** k) * blend(line[yi], line[yi + 1], v)
        sx, sy = max(1, sx / 2), max(1, sy / 2)
    return out


def qimage(array):
    data = np.ascontiguousarray(np.clip(array, 0, 255), np.uint8)
    return QImage(data.data, data.shape[1], data.shape[0], data.strides[0],
                  QImage.Format.Format_RGB888).convertToFormat(QImage.Format.Format_RGB32)


def pixels(image):
    return np.frombuffer(image.bits(), np.uint32).reshape(image.height(), image.width())


def polygon(p, fill, vertices):
    p.setPen(NO_PEN)
    p.setBrush(fill)
    p.drawPolygon(QPolygonF([QPointF(float(x), float(y)) for x, y in vertices]))


def glow(p, x, y, radius, hue, alpha=180):
    gradient = QRadialGradient(float(x), float(y), float(radius))
    for d, strength in ((0, 1), (.18, .68), (.54, .19), (1, 0)):
        gradient.setColorAt(d, color(hue, alpha * strength))
    p.setPen(NO_PEN)
    p.setBrush(gradient)
    p.drawEllipse(QPointF(x, y), radius, radius)


def pine(p, rng, x, y, h, hue, frost=None):
    """Needle clusters stepping down the trunk in overlapping irregular whorls."""
    width = h * rng.uniform(.11, .21)
    tip = y - h
    polygon(p, hue, [(x, tip), (x + h * .012, y), (x - h * .012, y)])
    layers = min(22, int(5 + h / 8))
    for k in range(layers):
        a = k / layers
        cy = tip + a * h * .83
        half = width * (.1 + .9 * a ** .84) * rng.uniform(.64, 1.22)
        drop = h * (.07 + .42 / layers) + half * .14
        for side in (-1, 1):
            b = side * half * rng.uniform(.65, 1.17)
            lift = rng.uniform(.38, .92)
            polygon(p, hue, [(x, cy), (x + b * .52, cy + drop * .43),
                             (x + b, cy + drop * lift), (x + b * .69, cy + drop * .82),
                             (x + b * .84, cy + drop), (x, cy + drop * .84)])
            if frost and k % 2 and rng.random() > .25:
                polygon(p, frost, [(x, cy), (x + b * .58, cy + drop * .43),
                                   (x + b, cy + drop * lift), (x + b * .42, cy + drop * .52)])


class Landscape:
    def __init__(self, theme, seed):
        self.theme = THEMES.index(theme)
        self.night = self.theme in (0, 2)
        self.rng = np.random.default_rng(int(seed) % (2**64))
        (self.top, self.middle, self.horizon, self.sun, self.shadow, self.rock,
         self.snow, self.haze, self.ink, self.lake) = map(rgb, PALETTES[self.theme].split())
        self.sun_x = [690, 805, 734, 906][self.theme] + int(self.rng.integers(-65, 65))
        self.sun_y = [221, 424, 254, 399][self.theme]
        self.sky = self._sky()
        self.silhouette = np.full(W, SHORE, dtype=np.int32)
        self.land = self._mountains()
        self._shoreline()
        self._movement()

    def _sky(self):
        rng = self.rng
        y, x = np.ogrid[:SHORE, :W]
        yy = y.astype('f') / SHORE
        f = sat(yy / .57)
        base = blend(self.top, self.middle, f[:, :, None] ** 1.3)
        base = blend(base, self.horizon, sat((yy - .43) / .46)[:, :, None])
        sky = np.repeat(base, W, axis=1)
        clouds = fractal(rng, SHORE, W, 95, 262, 8, .56)
        if self.night:
            nebula = np.exp(-((x + y * 1.24 - 1250) / 280) ** 2).astype("f")
            sky += (nebula * sat(.54 + clouds * .32))[:, :, None] * rgb("25345f")
        else:
            cloudiness = sat((clouds + .04) * .7) * sat((.90 - yy) * 1.8)
            sky += cloudiness[:, :, None] * rgb("332122")
        distance = np.hypot(x - self.sun_x, y - self.sun_y).astype("f")
        halo = .19 * np.exp(-distance / 360) + .38 * np.exp(-distance / 67)
        if not self.night:
            halo *= 1.1
        sky += halo[:, :, None] * self.sun
        radius = [28, 54, 67, 71][self.theme]
        disc = sat(radius - distance + .5)
        if self.theme == 0:
            disc *= sat(np.hypot(x - self.sun_x - 11, y - self.sun_y + 7) - (radius - 1))
        body = self.sun - (8 * clouds[:, :, None] if self.theme == 2 else 0)
        if self.theme == 1:
            body = rgb("fffff2")
        sky = blend(sky, body, disc[:, :, None])
        sky += rng.normal(0, .76, sky.shape[:2]).astype("f")[:, :, None]
        image = qimage(sky)
        self.twinkle = []
        if self.night:
            p = QPainter(image)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(NO_PEN)
            for i in range(3300):
                x, y = rng.uniform([0, 0], [W, 520])
                if math.hypot(x - self.sun_x, y - self.sun_y) < radius + 5:
                    continue
                size = .25 + rng.random() ** 7 * .95
                p.setBrush(QColor(226, 246, 255, int(rng.uniform(48, 230) * (1 - y / 650))))
                p.drawEllipse(QPointF(x, y), size, size)
                if i < 112:
                    self.twinkle.append((x, y, rng.uniform(0, TAU), int(rng.integers(2, 6))))
                    glow(p, x, y, 7, self.sun, 66)
            p.end()
        return image

    def _mountains(self):
        """Displace a terrain grid, shade its faces and project the visible slopes."""
        rng = self.rng
        rows = 308
        x = np.arange(W)
        depth = np.linspace(0, 1, rows, dtype='f')[:, None]
        image = np.zeros((SHORE, W, 3), 'f')
        # A low pass between the ranges leaves room for the sun and the reflected sky.
        profiles = [
            [421, 395, 361, 396, 425, 485, 485, 442, 420, 376, 394, 346, 417, 362, 419, 344, 396],
            [431, 403, 345, 299, 393, 444, 528, 511, 487, 414, 349, 274, 373, 408, 354, 312, 346],
            [374, 417, 471, 482, 532, 547, 576, 590, 576, 556, 501, 515, 471, 445, 411, 355, 390],
        ]
        for level, heights in enumerate(profiles):
            anchors = np.linspace(0, W, len(heights)) + rng.uniform(-43, 43, len(heights))
            ridge = np.interp(x, anchors, heights + rng.uniform(-26, 26, len(heights)))
            ridge += fractal(rng, 1, W, 1, 60, 7, .55)[0] * [8, 7, 6][level]
            ridge = ridge.astype('f')
            noise = fractal(rng, rows, W, 96, 68, 7, .56)
            skew = np.sin(x / 142 + rng.uniform(0, TAU)).astype("f")
            offset = (depth * (195 * skew + 15 * noise)).astype(np.int32)
            terrain = ridge[np.clip(x - offset, 0, W - 1)]
            z = terrain + depth * (SHORE + 33 - terrain) + noise * 11 * (1 - depth)
            z += fractal(rng, rows, W, 68, 26, 6, .54) * 3.5
            dz, dx = np.gradient(z)
            face = (dx * .73 + .51 + .25 * dz) / np.sqrt(dx * dx + dz * dz + 1)
            snowline = [469, 436, 360][level]
            snow = sat((snowline - z) * .021 + noise * .43 + dz * .24 - abs(dx) * .27)
            intensity = sat(.14 + face * .74) * (.33 + .35 * snow) + .27 * snow
            fog = sat((z - 392) / 275)
            fog = sat([.72, .13, .04][level] + fog ** 1.6 * .69)
            rock = blend(self.shadow, self.snow, intensity[:, :, None])
            rock = blend(rock, self.haze, fog[:, :, None])
            rock += sat(face)[:, :, None] * (self.rock - self.shadow) * .18
            if not self.night:
                beam = np.exp(-np.abs(x - self.sun_x) / 292).astype("f")
                rock += self.sun * beam[None, :, None] * .39
            visible = np.minimum.accumulate(z[::-1], axis=0)[::-1].astype("d")
            for col in range(W):
                top = int(visible[0, col])
                self.silhouette[col] = min(self.silhouette[col], top)
                ys = np.arange(top, SHORE)
                values = visible[:, col]
                for channel in range(3):
                    image[top:, col, channel] = np.interp(ys, values, rock[:, col, channel])
        land = qimage(image)
        return land

    def _shoreline(self):
        rng = self.rng
        p = QPainter(self.land)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Overlapping receding islands fade into the atmospheric haze.
        for layer in range(4):
            x = np.arange(W)
            center = [624, 646, 671, 716][layer]
            line = center - (np.abs((x - 810) / 1100) ** 1.8) * [135, 119, 125, 89][layer]
            line += 12 * np.sin(x / 133 + layer) + fractal(rng, 1, W, 1, 140, 5, .55)[0] * 10
            hue = blend(self.haze, self.ink, [.52, .70, .87, .97][layer])
            mist = QLinearGradient(0, min(line), 0, 684)
            mist.setColorAt(0, color(hue))
            mist.setColorAt(1, color(blend(hue, self.haze, [.49, .34, .21, .11][layer])))
            polygon(p, mist, [(0, SHORE)] + list(zip(x[::3], line[::3])) + [(W, line[-1]), (W, SHORE)])
            for xx in range(0, W, [3, 4, 5, 7][layer]):
                yy = line[xx]
                if yy > SHORE - 10:
                    continue
                tall = [10, 17, 27, 46][layer] * rng.uniform(.30, 1.27)
                if layer < 3:
                    polygon(p, mist, [(xx - tall * .21, yy + 2), (xx, yy - tall),
                                            (xx + tall * .23, yy + 2)])
                else:
                    pine(p, rng, xx, yy + 4, tall, color(hue))
        # A small headland, pines and a warmly lit wooden cabin across the lake.
        base = 664
        cabin = int(rng.integers(1370, 1480))
        land = [(cabin - 340, SHORE), (cabin - 147, base + 8), (cabin + 42, base - 7),
                (W, 579), (W, SHORE)]
        polygon(p, color(self.ink), land)
        for j in range(110):
            x = rng.uniform(cabin - 201, W + 12)
            y = np.interp(x, *zip(*land[:-1]))
            h = rng.uniform(19, 78) * (1 + sat((x - 1480) / 310))
            if cabin - 95 < x < cabin + 118:
                h *= .43
            pine(p, rng, x, y + 5, h, color(self.ink), color(self.haze, 50))
        self.cabin = cabin
        self._lodge(p, cabin, base)
        for i in range(36):
            x = rng.uniform(0, 302)
            h = (316 - x * .76) * rng.uniform(.29, 1.18)
            pine(p, rng, x, SHORE - 16, h, color(self.ink), color(self.haze, 64))
        polygon(p, color(self.ink), [(0, 634), (232, 661), (412, SHORE), (0, SHORE)])
        for x in (0, W):
            for j in range(240):
                xx = x + rng.uniform(-1, 1) * (420 if not x else 655)
                p.setPen(QPen(color(self.haze, rng.integers(15, 100)), rng.uniform(.45, 1.6)))
                y = SHORE - rng.uniform(1, 14)
                p.drawLine(QPointF(xx, y), QPointF(xx + rng.uniform(3, 45), y))
        p.end()
        # Keep the painted silhouettes intact over the animated sky.
        self.silhouette = np.argmax(pixels(self.land) != 0xff000000, axis=0)

    def _lodge(self, p, x, y):
        p.save()
        p.translate(x, y)
        p.setPen(NO_PEN)
        p.setBrush(color(self.ink))
        p.drawRect(-27, -69, 12, 40)
        polygon(p, QColor("#281e26"), [(-74, 0), (-74, -34), (23, -37), (23, 4)])
        polygon(p, QColor("#3f2526"), [(23, 4), (23, -37), (54, -70), (88, -34), (88, 0)])
        for z in range(-30, 2, 4):
            p.setPen(QPen(QColor(14, 15, 22, 160), 1))
            p.drawLine(-73, z, 87, z)
        polygon(p, color(self.ink), [(-85, -30), (-50, -69), (56, -72), (98, -30),
                                    (87, -30), (53, -60), (27, -29)])
        polygon(p, color(blend(self.snow, self.shadow, .49)), [(-87, -36), (-50, -72), (55, -75),
                                                               (97, -33), (86, -37), (53, -65), (22, -35)])
        polygon(p, color(self.snow), [(-87, -36), (-50, -72), (55, -75), (-45, -68)])
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for xx, yy, h in [(-59, -24, 15), (-26, -24, 15), (6, -24, 15), (44, -27, 24), (49, -46, 8), (71, -23, 12)]:
            glow(p, xx + 4, yy + 6, h * 3.2, rgb("ff7019"), 107)
            p.setBrush(QColor("#ffc467"))
            p.setPen(NO_PEN)
            p.drawRect(xx, yy, 4, h)
            p.drawRect(xx + 5, yy, 4, h)
        glow(p, 46, 0, 106, rgb("ff741e"), 87)
        p.restore()

    def _movement(self):
        rng = self.rng
        # Moving sky elements are screened over the distant background, behind all land.
        pixels(self.land)[np.arange(SHORE)[:, None] < self.silhouette] = 0
        self.land.reinterpretAsFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self.drape = []
        for i in range(3):
            texture = fractal(rng, 1, 1300, 1, 25, 6, .69)[0]
            shape = fractal(rng, 1, 1300, 1, 98, 5, .46)[0]
            self.drape.append((texture, shape))
        self.veils = []
        for h, w, hue, opacity in [
                (186, 1650, self.horizon, 72 if self.night else 128),
                (112, 1440, self.snow, 46 if self.night else 114)]:
            noise = fractal(rng, h, w, 27, 171, 7, .57)
            falloff = np.sin(np.linspace(0, math.pi, h))[:, None] ** 1.6
            alpha = (sat(.53 * noise + .19) * falloff * opacity).astype(np.uint32)
            cloud = QImage(w, h, QImage.Format.Format_ARGB32)
            pixels(cloud)[:] = (alpha << 24) | np.uint32(color(hue).rgb() & 0xffffff)
            self.veils.append(cloud.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))
        water = H - SHORE
        self.waves = []
        for sy, sx, amplitude, n in ((6, 112, 10, 2), (2.9, 56, 6, 4), (1.3, 27, 3, 7)):
            self.waves.append((n, *[fractal(rng, water, W, sy, sx, 3, .47) * amplitude for _ in range(2)]))
        self.depth = np.linspace(0, 1, water, dtype='f')[:, None]
        self.reflected = SHORE - 1 - np.arange(water, dtype='f')[:, None] * 1.36
        self.glints = (np.exp(-(((np.arange(W) - self.sun_x) / (39 + self.depth * 209)) ** 2))
                       * (.42 + .45 * self.depth)).astype("f")
        self.gold = (np.exp(-(((np.arange(W) - self.cabin) / (56 + self.depth * 116)) ** 2))
                     * np.exp(-self.depth * 6)).astype("f")
        self.water_tint = QLinearGradient(0, SHORE, 0, H)
        self.water_tint.setColorAt(0, color(self.haze, 38))
        self.water_tint.setColorAt(.26, color(self.lake, 57))
        self.water_tint.setColorAt(1, color(self.lake, 118))
        self.foreground = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
        self.foreground.fill(0)
        p = QPainter(self.foreground)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, direction in ((0, 1), (W, -1)):
            top = 926 if x else 998
            points = [(x, H+10), (x, top)]
            for i in range(18):
                points.append((x + direction * (i + .63) * 21, top + i * (H - top) / 16 + rng.uniform(-14, 14)))
            points.append((x + direction * 400, H+10))
            polygon(p, color(self.ink * .61), points)
            for i in range(270):
                xx, height = rng.uniform(0, 300), rng.uniform(10, 52)
                yy = top + xx * (H - top) / 378
                polygon(p, color(self.ink * .61), [(x + xx * direction, yy + 20),
                        (x + (xx + rng.uniform(-9, 7)) * direction, yy - height),
                        (x + (xx + 3) * direction, yy + 23)])
            for i in range(8):
                edge = rng.uniform(0, 162)
                h = (180 - edge) * rng.uniform(1.26, 3.41)
                pine(p, rng, x + edge * direction, top + 59, h, color(self.ink * .54))
        p.end()

    def _aurora(self, t):
        # Slanted, overlapping curtains. Short wavelengths fall away faster near the horizon.
        y = np.arange(248, dtype="f")[:, None]
        x = np.arange(1170, dtype="f")
        light = np.zeros((248, 1170, 3), 'f')
        for i, (tex, shape) in enumerate(self.drape):
            u = (x - 105) / 960
            wave = 48 * np.sin(u * 5.8 + t + i * 1.4) + 12 * np.cos(15 * u - 2 * t)
            j = x + wave + 60
            a = np.arange(len(shape))
            ridge = np.interp(j, a, shape).astype("f")
            strands = np.interp(j + 6.1 * np.sin(t), a, tex).astype("f")
            if i == 0:
                edge = 99 - 102 * u + 24 * np.cos(u * 11 + .46 * np.sin(t)) + ridge * 15
                hue = rgb("29f0b7")
            elif i == 1:
                edge = -18 + 226 * u + 29 * np.sin(u * 17 + .61 * np.cos(t)) + ridge * 14
                hue = rgb("10d79e")
            else:
                edge = 112 + 90 * u - 23 * np.sin(u * 13 - .65 * np.sin(t)) + ridge * 14
                hue = rgb("4836cc")
            intensity = (.18 + .62 * sat(.48 + .22 * strands)) * (.64 + .32 * np.sin(13 * u + t + 3 * i))
            z = edge - y
            density = np.exp(-np.maximum(z, 0) / 31 - np.maximum(-z, 0) / 5) * intensity
            density *= .84 + .16 * np.sin(y * .061 + t + u * 21)
            light += density[:, :, None] * hue
            light += (np.exp(-abs(z - 38) / 38) * intensity * .45)[:, :, None] * rgb("673bbe")
        warp = (104 + (y - 114) * (x[None, :960] - 338) * .00116).astype(np.int32)
        light *= sat((247 - y) / 15)[:, :, None]
        return qimage(light[np.arange(248)[:, None], warp + np.arange(960)[None, :]])

    def frame(self, cycle):
        t = TAU * (cycle % 1)
        output = QImage(W, H, QImage.Format.Format_RGB32)
        p = QPainter(output)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(0, 0, self.sky)
        if self.night:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            for x, y, phase, n in self.twinkle:
                alpha = int(255 * (.5 + .5 * math.sin(phase + t * n)) ** 3)
                if alpha > 8:
                    p.setPen(QPen(color(self.sun, alpha), 1))
                    p.drawLine(QPointF(x - 2, y), QPointF(x + 2, y))
                    p.drawLine(QPointF(x, y - 2), QPointF(x, y + 2))
            if self.theme == 0:
                p.drawImage(QRectF(0, 0, W, 496), self._aurora(t))
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.drawImage(QRectF(-238 + 101 * math.cos(t), 327 + 10 * math.sin(t), 2480, 206), self.veils[0])
        p.drawImage(0, 0, self.land)
        p.drawImage(QRectF(-176 + 124 * math.sin(t), 506 + 7 * math.cos(t), 2380, 154), self.veils[1])
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        glow(p, self.cabin, 647, 83, rgb("fe832d"), 18 + 10 * math.sin(3 * t) + 4 * math.sin(8 * t))
        p.end()
        wave = sum(a * math.sin(n * t) + b * math.cos(n * t) for n, a, b in self.waves)
        rows = (self.reflected + wave * (.085 + self.depth * 1.58)).clip(0, SHORE - 1).astype(np.int32)
        # Smooth the reflected ridge before displacement to avoid shimmering single pixels.
        reflection = output.copy(0, 0, W, SHORE).scaled(
            W // 2, SHORE // 2, Qt.AspectRatioMode.IgnoreAspectRatio, SMOOTH).scaled(
            W, SHORE, Qt.AspectRatioMode.IgnoreAspectRatio, SMOOTH)
        pixels(output)[SHORE:] = pixels(reflection)[rows, np.arange(W)]
        p = QPainter(output)
        p.fillRect(0, SHORE, W, H - SHORE, self.water_tint)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        highlights = sat((wave - 11) * .075)
        gold = np.maximum(wave * .032 + .14, 0) * self.gold
        glints = highlights * self.glints * (.47 if self.night else 1.1)
        sparkles = glints[:, ::4, None] * self.sun + gold[:, ::4, None] * rgb("ff7124")
        p.drawImage(QRectF(0, SHORE, W, H - SHORE), qimage(sparkles))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.drawImage(0, 0, self.foreground)
        p.end()
        return output


def still(theme: str, seed: int) -> QImage:
    return Landscape(theme, seed).frame(0)


def generate(theme: str, seed: int, output: str, progress=lambda f: None,
             cancelled=lambda: False) -> None:
    """Create an H.264 loop. Cancellation interrupts rendering and leaves output untouched."""
    destination = Path(output).expanduser().absolute()
    if cancelled():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    progress(0.)
    scene = Landscape(theme, seed)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        movie = Path(temp) / "render.mp4"
        with tempfile.TemporaryFile() as log:
            cmd = [media_runtime.tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin",
                   "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                   "-vf", "scale=out_color_matrix=bt709", "-pix_fmt", "yuv420p",
                   "-c:v", "libx264", "-preset", "fast", "-threads", "6", "-crf", "16",
                   "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                   "-movflags", "+faststart", str(movie)]
            process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log, **media_runtime.CHILD)
            try:
                count = SECONDS * FPS
                for i in range(count):
                    if cancelled():
                        return
                    frame = scene.frame(i / count)
                    process.stdin.write(frame.constBits())
                    progress((i + 1) / (count + 1))
                process.stdin.close()
                if process.wait():
                    raise BrokenPipeError()
            except BrokenPipeError as exc:
                log.seek(0)
                raise RuntimeError(log.read().decode(errors="replace")[-900:] or "FFmpeg failed") from exc
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                if not process.stdin.closed:
                    try:
                        process.stdin.close()
                    except BrokenPipeError:
                        pass
        if not cancelled():
            os.replace(movie, destination)
            progress(1.)
