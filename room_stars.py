"""Linear sky emission from the Yale Bright Star Catalog, epoch J2000.

The bundled table is derived from github.com/aduboisforge/Bright-Star-Catalog-JSON.
Columns are Harvard Revised number, RA and declination in degrees, visual
magnitude and spectral type. The latter encodes OBAFGKM in steps of ten plus
the subtype (e.g. G2 = 42). Use 5 for an omitted subtype, 70 for C/S/N,
0 for W and a neutral F for the unclassified entry.
"""
from functools import lru_cache
from pathlib import Path

import numpy as np


CATALOG = Path(__file__).with_name('room_stars.csv.gz')
_HEIGHT = 2048
# Scene-linear tints interpolated by type. Keep the brightest channel at
# unity so that a red giant and a blue giant have comparable highlight detail.
_COLORS = np.array(((.46,.61,1),(.55,.71,1),(.77,.86,1),(.97,.975,1),
                    (1,.90,.75),(1,.73,.49),(1,.51,.29),(1,.32,.15)))


def _ranges(start,stop):
    """Flatten variable-length ranges, keeping the owner of each coordinate."""
    length = stop-start
    owner = np.repeat(np.arange(len(length)),length)
    return owner,np.arange(len(owner))+(stop-np.cumsum(length))[owner]


def _expose(image,ra,dec,light,sigma):
    """Accumulate Gaussian point spread functions in angular distance.

    Rasterize each star as a stack of short scanlines. The chord formula
    produces a round profile even near the poles, where one scanline can
    cross hundreds of columns. Wrap only when addressing the destination.
    """
    height,width = image.shape[:2]
    scale = np.pi/height
    x = ra*(width/360)-.5
    y = (.5-dec/180)*height-.5
    radius = 4*sigma
    start = np.maximum(0,np.ceil(y-radius).astype(int))
    stop = np.minimum(height,np.floor(y+radius).astype(int)+1)
    star,row = _ranges(start,stop)
    # Squared chord length in texels is dy² + cos(lat1) cos(lat2) dx².
    dy2 = (2/scale*np.sin(.5*scale*(row-y[star])))**2
    factor = np.sin((row+.5)*scale)*np.cos(np.radians(dec[star]))
    chord = np.sqrt(np.maximum(0,radius[star]**2-dy2)/factor)
    span = 2/scale*np.arcsin(np.minimum(1,chord*scale/2))
    left = np.ceil(x[star]-span).astype(int)
    right = np.minimum(left+width,np.floor(x[star]+span).astype(int)+1)
    line,col = _ranges(left,right)
    index = star[line]
    dx = 2/scale*np.sin(.5*scale*(col-x[index]))
    weight = np.exp(-.5*(dy2[line]+factor[line]*dx**2)/sigma[index]**2)
    # Repeated pixels include close binaries. Scatter each channel into
    # its flat view to sum their light without allocating a second atlas.
    pixels = row[line]*width+col%width
    for tint,plane in zip(light.T,image.reshape(-1,3).T):
        np.add.at(plane,pixels,(tint[index]*weight).astype(np.float32))


@lru_cache(maxsize=1)
def atlas():
    """Read-only RGB emission map. Texel centers use u = RA/360, v = .5 − Dec/180."""
    _,ra,dec,mag,code = np.loadtxt(CATALOG,delimiter=',',unpack=True)
    colors = np.column_stack([np.interp(code,np.arange(8)*10,c) for c in _COLORS.T])
    # Compress the brightest magnitudes so the prominent stars retain color.
    peak = np.exp(np.interp(mag,[-1.46,.5,2,4,6,8],np.log([5.2,2.8,1.25,.31,.055,.011])))
    light = colors*peak[:,None]
    image = np.empty((_HEIGHT,2*_HEIGHT,3),np.float32)
    image.fill(0)
    # Small batches bound temporary scanline storage to a few megabytes.
    for first in range(0,len(ra),512):
        batch = slice(first,first+512)
        _expose(image,ra[batch],dec[batch],light[batch],.60+.20*np.sqrt(peak[batch]))
    bright = mag<1.75
    _expose(image,ra[bright],dec[bright],light[bright]*.026,1.9+.95*np.sqrt(peak[bright]))
    image.flags.writeable = False
    return image
