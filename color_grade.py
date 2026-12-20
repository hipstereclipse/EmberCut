"""Timeline finishing. The viewer, LUT writer and FFmpeg share one transfer function."""
from __future__ import annotations

from functools import lru_cache
import numpy as np

# Exposure is in hundredths of a stop. All other controls use integer points.
DEFAULT = dict(strength=100, exposure=0, contrast=0, shadows=0, highlights=0,
               warmth=0, tint=0, saturation=0, fade=0)
LOOKS = {
    'Neutral': {},
    'Ember': dict(exposure=14, contrast=22, highlights=-22, warmth=40, tint=4, saturation=7, fade=6),
    'Frost': dict(exposure=6, contrast=19, shadows=23, highlights=-15, warmth=-53, tint=-6, saturation=-23, fade=9),
    'Matinée': dict(exposure=28, contrast=-12, shadows=19, highlights=-39, warmth=19, tint=11, saturation=-18, fade=29),
    'Grove': dict(exposure=-4, contrast=25, shadows=19, highlights=-32, warmth=-14, tint=-29, saturation=-21, fade=14),
    'Velvet': dict(exposure=-16, contrast=38, shadows=-9, highlights=12, warmth=5, tint=27, saturation=10, fade=12),
    'Silver': dict(exposure=17, contrast=32, highlights=-16, saturation=-100, fade=9),
}
LUMA = (.2126, .7152, .0722)


def limits(key):
    if key == 'exposure':
        return -200, 200
    return (0 if key in ('strength', 'fade') else -100), 100


def settings(data):
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError('Invalid timeline color grade.')
    values = DEFAULT.copy()
    for key in values:
        value = data.get(key, values[key])
        lo, hi = limits(key)
        if type(value) is not int or not lo <= value <= hi:
            raise ValueError(f'Invalid color grade setting for {key}.')
        values[key] = value
    return values


def active(values):
    return bool(values['strength']) and any(values[key] for key in values if key != 'strength')


def _transform(values, x):
    """Smooth toe and shoulder with an adjustable black floor. Preserve neutral whites."""
    strength = values['strength'] / 100
    v = {k: strength * val / 100 for k, val in values.items()}
    # Use a soft gain curve rather than clipping the brightest parts of a fire.
    gain = 2.0 ** v['exposure']
    y = gain * x / (1 + (gain - 1) * x)
    # Keep dy/dx positive at the extremes, even at maximum contrast.
    contrast = v['contrast']
    y += (1.65*contrast/(1+.65*abs(contrast))) * y * (1-y) * (2*y-1)
    y += v['shadows'] * .98 * y * (1-y)**3
    y += v['highlights'] * .98 * y**3 * (1-y)
    warm, tint = v['warmth'], v['tint']
    balance = np.array([.53*warm + .22*tint, -.06*warm - .32*tint, -.64*warm + .27*tint])
    y = y[:, None]
    rgb = y + y * (1-y) * balance
    rgb += v['fade'] * (.23 * (1-rgb)**2 - .09*rgb**2)
    sat = 1 + v['saturation']
    matrix = np.eye(3) * sat + (1-sat) * np.array(LUMA)
    return rgb.clip(0, 1), matrix


@lru_cache(maxsize=32)
def _tables(key):
    return _transform(dict(key), np.arange(256) / 255.)


def filters(data):
    """Generate numeric-only FFmpeg curves and matrix, once per output graph."""
    if not data:
        return ''
    v = settings(data)
    if not active(v):
        return ''
    lut, matrix = _tables(tuple(v.items()))
    steps = range(256)
    chain = ['format=gbrp']
    if any(v[key] for key in v if key not in ('saturation', 'strength')):
        # FFmpeg samples at integer 8-bit codes. Bias interior X coordinates
        # slightly to avoid truncating a rounded decimal to the preceding code.
        # FFmpeg truncates coordinates. Round to the same 8-bit codes as
        # the interactive proof before serializing the sampled curve.
        lut = np.minimum(1, (np.rint(lut*255) + .1)/255)
        curves = []
        for k, name in enumerate('rgb'):
            points = ' '.join(f'{(i + (.1 if 0 < i < 255 else 0))/255:.8f}/{lut[i,k]:.8f}' for i in steps)
            curves.append(f"{name}='{points}'")
        chain.append('curves=' + ':'.join(curves))
    if v['saturation']:
        chain.append('colorchannelmixer=' + ':'.join(
            f'{a}{b}={matrix[i,j]:.8f}' for i, a in enumerate('rgb') for j, b in enumerate('rgb')))
    return ','.join(chain)


def apply(image, data):
    """Fast, display-only RGB proof. QImage implicit sharing leaves the source intact."""
    if not data or image.isNull():
        return image
    v = settings(data)
    if not active(v):
        return image
    from PySide6.QtGui import QImage
    lut, matrix = _tables(tuple(v.items()))
    output = image.convertToFormat(QImage.Format_RGBA8888)
    rgb = np.frombuffer(output.bits(), np.uint8).reshape(output.height(), output.width(), 4)[:, :, :3]
    table = (lut*255 + .5).astype(np.uint8)
    # Three small channel tables avoid a full floating-point image allocation.
    if not v['saturation']:
        for i in range(3):
            rgb[:, :, i] = table[:, i][rgb[:, :, i]]
    else:
        # Saturation shares one luminance term across R, G and B. Precompute
        # both parts at 1/32-code precision and use scalar lookups on each plane.
        sat = 1 - matrix[0, 1]/LUMA[1]
        luma = np.rint(lut.T * np.array(LUMA)[:, None] * (1-sat)*8160).astype(np.int16)
        color = np.rint(lut.T * sat * 8160).astype(np.int16)
        for row in range(0, output.height(), 128):
            strip = rgb[row:row+128]
            shared = luma[0, strip[:, :, 0]]
            shared += luma[1, strip[:, :, 1]]
            shared += luma[2, strip[:, :, 2]]
            shared += 16
            for i in range(3):
                codes = color[i, strip[:, :, i]]
                codes += shared
                codes >>= 5
                strip[:, :, i] = codes.clip(0, 255)
    return output


def cube(data, size=33):
    """Export a portable RGB .cube, red changes fastest (normalized display RGB)."""
    v = settings(data)
    lut, matrix = _transform(v, np.linspace(0, 1, size))
    b, g, r = np.indices((size, size, size)).reshape(3, -1)
    colors = np.column_stack((lut[r, 0], lut[g, 1], lut[b, 2])) @ matrix.T
    lines = ['TITLE "Embercut"', f'LUT_3D_SIZE {size}']
    lines.extend('%.7f %.7f %.7f' % tuple(pixel) for pixel in colors.clip(0, 1))
    return ('\n'.join(lines) + '\n').encode('ascii')
