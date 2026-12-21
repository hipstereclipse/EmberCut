"""Estimate one editable skyline from a local picture, without changing its pixels."""
import math

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


def _mean(a, radius):
    """Separable box filter, keeping values at the top and sides of a crop."""
    for axis in (1, 0):
        pad = [(0, 0)] * a.ndim
        pad[axis] = (radius+1, radius)
        acc = np.pad(a, pad, mode='edge').cumsum(axis=axis)
        n = 2*radius + 1
        a = ((acc[:, n:]-acc[:, :-n]) if axis else (acc[n:]-acc[:-n])) / n
    return a


def _scores(rgb):
    """Reward continuous edges above textured land, penalize crossing land twice."""
    h, w = rgb.shape[:2]
    # Horizontal median removes isolated stars and snowflakes without blurring
    # the actual mountain edge. Use all channels for dark, low-contrast skies.
    a = np.pad(rgb, ((0,0),(1,1),(0,0)), mode='edge')
    mid = np.maximum(np.minimum(a[:,:-2],a[:,2:]),
                     np.minimum(rgb,np.maximum(a[:,:-2],a[:,2:])))
    rows = np.arange(h)
    def delta(pixels, steps):
        diff = pixels[np.minimum(h-1,rows+steps-1)] - pixels[np.maximum(0,rows-steps)]
        return np.sqrt((diff*diff).mean(axis=2))
    edge = delta(mid, 1)*.65 + delta(mid, 2)*.35
    # A genuine silhouette often separates quiet, hazy sky from snow, forest
    # or buildings. Local contrast is more useful here than a fixed sky color.
    rough = np.abs(mid-np.roll(mid, 1, axis=1)).mean(axis=2)
    rough[:,0] = rough[:,1]
    texture = _mean(rough, 3)
    scale = max(1., float(np.percentile(texture[:max(3,h//16)], 55)))
    smooth = (scale-texture)/(scale+texture)
    upper = smooth[np.maximum(0, rows-5)]
    lower = smooth[np.minimum(h-1, rows+6)]
    # A texture halo above a sharp edge must not replace the edge itself.
    contrast = np.log1p(edge / (2.5+texture*.35))
    score = contrast + np.minimum(1.,edge/5)*(upper-lower)*1.1 + upper*.65
    score += (.065*np.minimum(0,smooth+.14)).cumsum(axis=0)
    score[:2] = score[-2:] = -20
    return score


def _trace(score):
    """Find the best connected left-to-right boundary with bounded slope."""
    h, w = score.shape
    offsets = np.arange(-4,5, dtype=np.int16)
    row = np.arange(h, dtype=np.int16)
    idx = np.clip(row[None,:]+offsets[:,None],0,h-1)
    cost = (.36*np.abs(offsets) + .13*offsets**2)[:,None]
    history = np.empty((w,h), dtype=np.int16)
    best = score[:,0]
    for i in range(1,w):
        options = best[idx] - cost
        previous = idx[np.argmax(options,axis=0),row]
        history[i] = previous
        best = best[previous] + score[:,i] - cost[previous-row+4,0]
    out = np.empty(w, dtype=np.int16)
    out[-1] = best.argmax()
    for i in range(w-1,0,-1):
        out[i-1] = history[i,out[i]]
    return out


def _simplify(y, limit=238):
    """Vertical-error polyline simplification preserves peaks and narrow valleys."""
    tolerance = .85
    x = np.arange(len(y))
    while True:
        keep = [0]
        pending = [(0, len(y)-1)]
        while pending:
            a,b = pending.pop()
            if b-a>1:
                estimate = y[a]+(x[a+1:b]-a)*(y[b]-y[a])/(b-a)
                error = np.abs(y[a+1:b]-estimate)
                peak = int(error.argmax())
                if error[peak]>tolerance:
                    mid = a+1+peak
                    pending.extend(((mid,b),(a,mid)))
                    continue
            keep.append(b)
        if len(keep)<=limit:
            return keep
        tolerance *= 1.35


def trace(image: QImage, rect=None) -> list[list[float]]:
    """Return a land polygon in full-image [0,1] coordinates.

    rect is an optional normalized (x, y, width, height) window. Points follow
    the ridge left to right, then the two bottom corners. The caller closes
    the polygon. Blank views return no points. A single silhouette cannot
    capture holes, for example a stone arch.
    """
    if image.isNull():
        raise ValueError('Load a background to trace the horizon.')
    x, y, w, h = (0.,0.,1.,1.) if rect is None else map(float,rect)
    if not all(math.isfinite(v) for v in (x,y,w,h)):
        raise ValueError('Choose a finite landscape area.')
    x0,y0,x1,y1 = max(0.,x),max(0.,y),min(1.,x+w),min(1.,y+h)
    left,top = round(x0*image.width()), round(y0*image.height())
    width,height = round(x1*image.width())-left,round(y1*image.height())-top
    if min(width,height)<8:
        raise ValueError('Select a larger landscape area to trace the horizon.')
    crop = image if rect is None else image.copy(left,top,width,height)
    if width>576 or height>384:
        crop = crop.scaled(576,384,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    elif width<300 and height<210:
        # Small panes otherwise put branches, highlights and the edge itself
        # inside the same texture window. Keep the analysis scale consistent.
        crop = crop.scaled(480,320,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    if min(crop.width(),crop.height())<8:
        raise ValueError('Select a less narrow landscape area.')
    rgba = crop.convertToFormat(QImage.Format_RGBA8888)
    a,b = rgba.width(),rgba.height()
    rgb = np.frombuffer(rgba.constBits(), np.uint8).reshape(b,a,4)[:,:,:3].astype(np.float32)
    if np.ptp(rgb, axis=(0,1)).max()<3:
        return []
    ridge = _trace(_scores(rgb))
    points = [[float(x0+(x1-x0)*i/(a-1)),float(y0+(y1-y0)*ridge[i]/b)] for i in _simplify(ridge)]
    return [*points, [x1,y1], [x0,y1]]
