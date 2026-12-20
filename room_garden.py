"""Outside plants and wildlife anchored to the same angles as the landscape."""
from math import asin, atan, atan2, cos, degrees, radians, sin, tan

import numpy as np
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QImage, QPainter

import nature
import room_sky


LIMIT = 16
RANGES = dict(angle=(.1,85), bearing=(0,360), elevation=(-90,90), delay=(0,6), light=(.1,1.5))


def validate(garden, number):
    if not isinstance(garden, list) or len(garden) > LIMIT:
        raise ValueError(f'Use at most {LIMIT} plants and animals outside.')
    for obj in garden:
        if not isinstance(obj, dict) or obj.get('key') not in nature.ITEMS:
            raise ValueError('Choose a plant or animal from the outside library.')
        if obj.get('state') not in nature.states(obj['key']):
            raise ValueError('Unknown outside animation.')
        if obj.get('season','summer') not in nature.SEASONS:
            raise ValueError('Unknown season.')
        if type(obj.get('mirror',False)) is not bool:
            raise ValueError('Invalid outside mirror option.')
        for key, bounds in RANGES.items():
            if key in obj or key in ('bearing','elevation','angle'):
                number(obj.get(key), *bounds)


def place(obj, view, x, y):
    """Pin feet, roots or waterline to a click in the camera preview."""
    ray = view.front + (x*view.w*view.right - y*view.h*view.up) / view.scale
    depth = 1/np.linalg.norm(ray)
    obj.update(bearing=round(degrees(atan2(ray[0],ray[1]))%360, 3),
               elevation=round(degrees(asin(np.clip(ray[2]*depth,-1,1))), 3))
    return depth


def create(key, view, ids=None, existing=()):
    """Find an unobstructed patch of glass, favoring the lower panes."""
    item = nature.ITEMS[key]
    tree = item['group']=='Tree'
    width = min(view.w*item['w'], view.h*(.76 if tree else .28)/item['aspect'])
    x, y = 0., .19
    if ids is not None:
        glass = ids==-1
        row,col = np.nonzero(glass)
        if len(row):
            width = min(width, (np.ptp(col)+1)*(.88 if tree else .36),
                        (np.ptp(row)+1)*(.96 if tree else .42)/item['aspect'])
            w = max(1, int(width))
            h = max(1, int(width*item['aspect']*(.79 if tree else .96)))
            # Sum each possible rectangular placement using an integral image.
            weights = glass.astype(np.float32)
            for other in existing:
                for rect in rectangles(other,view,view.w,view.h):
                    # Leave a little room for moving branches and ears.
                    weights[_region(rect.adjusted(-4,-4,4,4))] *= .35
            sat = np.pad(weights,((1,0),(1,0))).cumsum(0).cumsum(1)
            occupied = sat[h:,w:] - sat[:-h,w:] - sat[h:,:-w] + sat[:-h,:-w]
            score = occupied * (1 + .42*np.arange(occupied.shape[0])[:,None]/view.h)
            score *= 1 - .1*np.abs((np.arange(occupied.shape[1])+w/2)/view.w-.5)
            j,i = np.unravel_index(score.argmax(),score.shape)
            x, y = (i+w/2)/view.w-.5, (j+h*(1.13 if tree else .96))/view.h-.5
    obj = dict(key=key, state=next(iter(nature.states(key))))
    depth = place(obj,view,x,y)
    obj['angle'] = min(85., max(.1, round(degrees(2*atan(width*depth/(2*view.scale))), 3)))
    return obj


def rectangles(obj, view, w, h):
    """Project into a camera or the seamless Cycles reflection panorama."""
    a, e = radians(obj['bearing']), radians(obj['elevation'])
    if view is None:
        x = ((.75-obj['bearing']/360)%1)*w
        y = (.5-obj['elevation']/180)*h
        size = w*obj['angle']/360
        positions = (x, x+w, x-w)
    else:
        ray = (sin(a)*cos(e), cos(a)*cos(e), sin(e))
        depth = view.front @ ray
        if depth <= .05:
            return
        scale = view.scale/depth
        positions = (w*.5 + scale*(view.right @ ray),)
        y = h*.5 - scale*(view.up @ ray)
        size = 2*scale*tan(radians(obj['angle'])*.5)
    item = nature.ITEMS[obj['key']]
    height = size*item['aspect']
    top = y-height*item.get('ground',.965)
    bounds = QRectF(0,0,w,h)
    for center in positions:
        rect = QRectF(center-size*.5,top,size,height)
        if rect.intersects(bounds):
            yield rect


def _region(rect):
    box = rect.toAlignedRect()
    return np.s_[max(0,box.top()):box.bottom()+1, max(0,box.left()):box.right()+1]


def _visible(rect, ids):
    return ids is None or np.any(ids[_region(rect)] == -1)


def visible(garden, view, ids):
    return any(_visible(rect,ids) for obj in garden if obj['state']!='still'
               for rect in rectangles(obj,view,view.w,view.h))


def _art(obj, elapsed, width, tint):
    seconds = (elapsed+obj.get('delay',0))%6
    frame = nature.frame(obj['key'], obj['state'], seconds,
                         min(1536,max(64,round(width*1.4))),obj.get('season','summer'))
    # Copy on write. Never tint a shared catalog frame.
    frame = frame.convertToFormat(QImage.Format_RGBA8888)
    rgb = np.frombuffer(frame.bits(),np.uint8).reshape(frame.height(),frame.width(),4)[:,:,:3]
    rgb[:] = np.minimum(255,rgb*(tint*obj.get('light',.84)))
    return frame


def plate(room, view, w, h, elapsed, ids):
    """Draw back to front. Native shading adds weather before camera exposure."""
    spec = room_sky.preset(room)
    tint = np.asarray(room_sky.light_color(room,(.94,.98,1.)),np.float32)
    if spec and not spec.day:
        tint *= .48
    elif not spec and room['outside'] in ('tarn','arches','fjord','midtown','snowwood'):
        tint *= (.48,.59,.73)
    overlay = None
    for obj in room['garden']:
        targets = [r for r in rectangles(obj,view,w,h) if _visible(r,ids)]
        if not targets:
            continue
        if overlay is None:
            overlay = QImage(w,h,QImage.Format_ARGB32_Premultiplied)
            overlay.fill(Qt.transparent)
        frame = _art(obj,elapsed,targets[0].width(),tint)
        with QPainter(overlay) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            for rect in targets:
                if obj.get('mirror'):
                    painter.resetTransform()
                    painter.translate(2*rect.center().x(),0)
                    painter.scale(-1,1)
                painter.drawImage(rect,frame)
    return overlay
