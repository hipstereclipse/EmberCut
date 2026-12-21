"""Time-scaled clip strips with direct manipulation, thumbnails and waveform envelopes."""
from __future__ import annotations
import atexit, math, subprocess
from bisect import bisect_left, bisect_right
from pathlib import Path
import numpy as np
from PySide6.QtGui import QImage, QPainter, QFont, QPen, QPolygonF, QLinearGradient
from PySide6.QtCore import Qt, Signal, QRect, QRectF, QPointF
from PySide6.QtWidgets import QWidget, QMenu, QScrollBar
from style import *
from util import TRACKS
import engine
import rug
import scenery
import media_runtime
import behavior
import flight
import prop_cues
import transitions
import sequence_edits as edits
from transition_fx import STYLES
from burn_ui import PHASES, phase_ends

# Track ink, clip fill and edge. Music queues keep their own hue.
LANES = {
    'T': (TRACK_COLORS['T'], '#3d344f', '#6e5d8d'),
    'V': (TRACK_COLORS['V'], '#243951', '#4f7094'),
    'A': (TRACK_COLORS['A'], '#193b36', '#376357'),
    'music': ('#b6b5ee', '#2f3152', '#5b6090'),
    'outside': ('#90e0f0', '#1e404c', '#467d92'),
    'subtitle': ('#f6dc91', '#493c28', '#957a41'),
}


def fire_sections(clip):
    """Return only the portions of a burn visible after edits and cuts."""
    origin,offset=clip['start'],clip.get('offset',0)
    pace=clip.get('speed',1)
    start=origin-offset/pace
    for (label,color,_), elapsed in zip(PHASES.values(), phase_ends(clip['burn'])):
        end=origin+(elapsed-offset)/pace
        a,b=max(start,origin),min(end,origin+clip['duration'])
        if b>a:yield a,b,label,color
        start=end

def flight_bars(visits, scale, left, right):
    """Merge visible passes into pixel spans without iterating hours of offscreen events."""
    lo = visits[:, 1].searchsorted((left-1)/scale)
    hi = visits[:, 0].searchsorted((right+1)/scale)
    if hi <= lo:
        return
    starts, ends = (visits[lo:hi] * scale).astype(np.int64).T
    ends = np.maximum(ends, starts+1)
    gaps = starts[1:] > ends[:-1]
    yield from zip(starts[np.r_[True, gaps]].tolist(), ends[np.r_[gaps, True]].tolist())

# Long music files should never use all the preview and UI worker slots.
_envelopes=QThreadPool()
_envelopes.setMaxThreadCount(2)
atexit.register(_envelopes.waitForDone)

def preview_key(c):
    """Different edits of the same floor must not share timeline thumbnails."""
    source, lane = c.get('path', ''), c['track'][0]
    if lane == 'V' and ('rug' in c or c.get('mirror')) and rug.available(c):
        state = tuple(sorted(rug.state(c).items())) if 'rug' in c else None
        source = (source, rug.key_for(c), bool(c.get('mirror')), state)
    if c.get('room_fires') or c.get('room_span'):
        # Different trims and fire settings can share one camera plate.
        room=c['room3d']
        fires=tuple(repr(room['objects'][pose['object']].get('fire')) for pose in c.get('room_fires',()))
        offset=c.get('offset',0)
        if offset and c.get('room_segments'):
            source=next(part['path'] for part in reversed(c['room_segments']) if part['start']<=offset)
        source=(source, offset, room.get('fire_offset',0), fires)
    return source, lane

def preview_data(c,job=None):
    if job and job.cancel:return
    path=c['path']
    if c.get('room_fires') or c.get('room_span'):
        import room_timeline
        return room_timeline.thumbnail(c,job)
    if c['track'].startswith('V'):
        scene=scenery.spec_for(c)
        if 'rug' in c and isinstance(rug.key_for(c),Path):
            image = QImage(str(path))
            if not image.isNull():
                if c.get('mirror'):
                    image = image.mirrored(True,False)
                rug.paint(image,c)
                image = image.scaled(160,90,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
                return image.copy((image.width()-160)//2,(image.height()-90)//2,160,90)
        if scene and path==str(scene.path):
            if 'rug' in c and rug.available(c):
                # The gallery poster has the default flooring baked into it.
                # Render the edited video clip without unrelated T1 overlays.
                from scene_ui import _plate
                from scene_overlay import paint_layers
                photo=_plate(scene.path,320)
                if c.get('mirror'):
                    photo=photo.mirrored(True,False)
                base=dict(c,hidden=False,zoom=1,motion='None')
                photo=paint_layers(photo,[base],base['start'],base=base)
                return photo.scaled(160,90,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
            # Reuse the gallery preview instead of spawning an FFmpeg
            # process and decoding the full-size still for every room.
            photo=QImage(str(scenery.ART/'posters'/(scene.key+'.jpg')))
            if not photo.isNull():
                if c.get('mirror') and rug.available(c):
                    photo=photo.mirrored(True,False)
                return photo.scaled(160,90,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        r=subprocess.run([media_runtime.tool('ffmpeg'),'-hide_banner','-nostdin','-loglevel','error','-protocol_whitelist','file,pipe','-i',path,
            '-frames:v','1','-vf','scale=160:90:force_original_aspect_ratio=increase,crop=160:90','-f','image2pipe','-vcodec','png','-'],capture_output=True,timeout=12,**media_runtime.CHILD)
        image=QImage.fromData(r.stdout)
        if not image.isNull() and rug.key_for(c) in ('room','cabin'):
            from scene_overlay import paint_layers
            if c.get('mirror'):
                image=image.mirrored(True,False)
            base=dict(c,hidden=False,zoom=1,motion='None')
            image=paint_layers(image,[base],base['start'],base=base)
        return image
    # A full envelope even for hour-long queues. Bound both the working buffer
    # and the cache instead of repeating the first part of a long recording.
    rate=2000
    period=max(.01,engine.probe(path)['duration'])
    step=max(1,round(rate*period/4000))
    args=[media_runtime.tool('ffmpeg'),'-loglevel','error','-nostdin','-protocol_whitelist','file,pipe','-i',path,
          '-vn','-ac','1','-ar',str(rate),'-f','s16le','-']
    peaks=[]
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,**media_runtime.CHILD) as process:
        while buf:=process.stdout.read(2*step*max(1,65536//step)):
            if job and job.cancel:
                process.kill()
                return
            block=np.abs(np.frombuffer(buf,'<i2').astype(np.int32))
            peaks.extend(np.maximum.reduceat(block,np.arange(0,len(block),step)).tolist())
    maximum=max(peaks,default=1) or 1
    return ((np.asarray(peaks, dtype=np.float32)/maximum)**.62,period)


def waveform_columns(wave, period, seconds, step, width):
    """Find the highest peak in each pixel, including trims and loop boundaries."""
    samples = np.asarray(wave, dtype=np.float32)
    per_second = len(samples) / period
    stride = step * per_second
    if stride >= len(samples):
        return np.full(width, samples.max())
    positions = seconds * per_second + stride * np.arange(width+1)
    if stride < 1:
        return np.interp(positions[:-1], np.arange(len(samples)), samples, period=len(samples))
    # Two overlapping power-of-two windows cover each sample interval.
    # No need to materialize hundreds of repetitions of a short source.
    window = 1
    while window*2 <= stride:
        samples = np.maximum(samples, np.roll(samples, -window))
        window *= 2
    edges = np.floor(positions).astype(np.int64)
    return np.maximum(samples[edges[:-1] % len(samples)], samples[(edges[1:] - window) % len(samples)])


def paint_waveform(p, clip, rect, area, scale, color, content):
    """Rasterize only the visible columns in a single image transfer."""
    left = max(rect.left(), area.left())
    width = min(rect.right(), area.right()) - left + 1
    if width <= 0:
        return
    step = clip.get('speed', 1)/scale
    offset = clip.get('offset', 0) + (left-rect.left()) * step
    peaks = waveform_columns(*content, offset, step, width)
    height = rect.height()
    radius = np.minimum(height*.45, peaks * height * .45 * clip.get('volume', 1))
    distance = np.abs(np.arange(height)[:, None] - (height-1)/2)
    pixels = (distance <= np.maximum(.5, radius)).astype(np.uint8)
    pixels += (distance <= radius-1.1)
    image = QImage(pixels.data, width, height, pixels.strides[0], QImage.Format_Indexed8)
    tint = QColor(color)
    image.setColorTable([0, tint.lighter(108).rgba(), tint.darker(127).rgba()])
    p.drawImage(left, rect.y(), image)


class _Spans:
    """Index time ranges by lane. Prefix maxima retain overlapping long clips."""
    def __init__(self, spans):
        self.lanes = {}
        for track, start, end, index in sorted(spans):
            starts, latest, items = self.lanes.setdefault(track, ([], [], []))
            starts.append(start)
            latest.append(max(latest[-1], end) if latest else end)
            items.append((end, index))

    def between(self, left, right):
        hits = []
        for starts, latest, items in self.lanes.values():
            lo, hi = bisect_left(latest, left), bisect_right(starts, right)
            hits.extend(i for end, i in items[lo:hi] if end >= left)
        # Project order is stacking order, independent of time or lane.
        return sorted(hits)


class Timeline(QWidget):
    seek=Signal(float)
    selected=Signal(int)
    pictureReady=Signal(object)
    changed=Signal(dict)
    drop=Signal(list,str,float)
    command=Signal(str)
    trackToggled=Signal(str,bool)
    zoomChanged=Signal(int)
    triggerCue=Signal(str,float)
    editCue=Signal(float)
    roomCue=Signal(int,object)
    roomTrigger=Signal(int,str,float)
    roomFire=Signal(int,bool)
    left=112
    top=27
    def __init__(self):
        super().__init__()
        self.t=0
        self.sel=-1
        self.selection=set()
        self.explicit_selection=False
        self.clipboard=None
        self.linked=False
        self.magnetic=False
        self.moving=set()
        self.edit_error=''
        self.snap=True
        self.drag=None
        self.snapped=None
        self.hover_track=None
        self.ruler_time=None
        self.surface=None
        self.zoom=1.
        self.zoom_level=0
        self.cache={}
        self.jobs={}
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAccessibleName('Timeline')
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumHeight(173)
        self.scroll=QScrollBar(Qt.Horizontal,self)
        self.scroll.valueChanged.connect(self.invalidate)
        self.setFocusPolicy(Qt.StrongFocus)
        self.p={'clips':[],'mix':{},'markers':[]}
        self.index_clips()
        self.update_joins()
    def index_clips(self):
        self.duration=engine.length(self.p)
        self.markers=sorted(self.p['markers'])
        self.fps=int(self.p.get('fps',24))
        self.has_transitions=any(c.get('transition') for c in self.p['clips'])
        self.clips=_Spans((c['track'], c['start'], c['start']+c['duration'], i)
                          for i,c in enumerate(self.p['clips']))
        self.flights={}
        self.index_tracks()
    def clip_window(self,left,right):
        # A strip can be wider than its real duration at overview scale.
        indices=self.clips.between(self.time_at(left-5),self.time_at(right+1))
        if self.drag and self.moving:
            # A ripple may move clips into the viewport from outside the index.
            indices=sorted(set(indices) | self.moving)
        return indices
    def update_joins(self):
        self.joins=transitions.joins(self.p)
        self.incoming={j.right:j for j in self.joins.values()}
        self.cuts=_Spans((self.p['clips'][i]['track'], j.cut-j.half, j.cut+j.half, i)
                         for i,j in self.joins.items())
    def join_window(self,left,right):
        for i in self.cuts.between(self.time_at(left-11),self.time_at(right+11)):
            yield self.joins[i]
    def load(self,p,index):
        self.drag=None
        self.snapped=None
        self.p=p
        self.sel=index
        self.selection=self.selection_for(index)
        self.explicit_selection=False
        self.moving.clear()
        self.index_clips()
        self.update_joins()
        sources={preview_key(c):c for c in p['clips'] if c['track']!='T1'}
        for key in self.jobs.keys()-sources.keys():
            self.jobs.pop(key).cancel=True
        for key,c in sources.items():
            if key in self.cache or key in self.jobs:continue
            job=Job(lambda j,c=c:preview_data(c,j))
            self.jobs[key]=job
            job.events.done.connect(lambda data,k=key,j=job:self.cached(k,j,data),Qt.QueuedConnection)
            job.events.failed.connect(lambda _,k=key,j=job:self.cached(k,j,None),Qt.QueuedConnection)
            _envelopes.start(job,1 if key[1]=='V' else 0)
        self.layout_tracks()
        self.update()
    def cancel_previews(self):
        for job in self.jobs.values():job.cancel=True
        self.jobs.clear()
    def cached(self,key,job,data):
        if job.cancel or self.jobs.get(key) is not job:return
        self.cache[key]=data
        if len(self.cache)>256:self.cache.pop(next(iter(self.cache)))
        self.jobs.pop(key,None)
        if key[1]=='V':self.pictureReady.emit(key)
        self.invalidate()
    def invalidate(self):
        self.surface=None
        self.ruler_time=None
        self.update()
    def index_tracks(self):
        """Lane assignment is independent of viewport width and zoom."""
        tracks={c['track'] for c in self.p['clips']}
        rows=[k for k in TRACKS if k in tracks or k!='T1']
        # Pack non-overlapping overlays onto the same strip. Keep concurrent
        # layers independently selectable without consuming the whole editor.
        self.strips={}
        ends,cc=[],[]
        overlays=((i,c) for i,c in enumerate(self.p['clips']) if c['track']=='T1')
        for i,c in sorted(overlays,key=lambda pair:pair[1]['start']):
            # Keep captions above the stack and show overlaps independently.
            # Last strips hold overflow so packing stays bounded on long edits.
            rows_used,limit=(cc,2) if c.get('subtitle') else (ends,4)
            strip=next((j for j,end in enumerate(rows_used) if end<=c['start']+1e-7),
                       min(limit-1,len(rows_used)))
            if strip==len(rows_used):rows_used.append(0)
            rows_used[strip]=max(rows_used[strip],c['start']+c['duration'])
            self.strips[i]=strip
        if cc:
            for i in self.strips:
                if self.p['clips'][i].get('subtitle'):self.strips[i]+=len(ends)
        self.depth=max(1,len(ends)+len(cc))
        weights=[1.70 if k=='V1' else 1.26 if k in tracks else .76 for k in rows]
        if 'T1' in rows:weights[rows.index('T1')]=1.26*self.depth
        total=sum(weights)
        self.weights={track:w/total for track,w in zip(rows,weights)}
        self.setMinimumHeight(40+24*len(rows))
    def layout_tracks(self):
        self.invalidate()
        self.span=max(10,self.duration)
        self.scale=max(.0001,(self.width()-self.left-25)*self.zoom/self.span)
        self.frame_grid=self.scale>=max(84,4*self.fps)
        self.scroll.setVisible(self.zoom>1)
        self.scroll.setGeometry(self.left,self.height()-9,self.width()-self.left,9)
        self.scroll.setPageStep(max(1,self.width()-self.left))
        self.scroll.setRange(0,max(0,int((self.width()-self.left-25)*(self.zoom-1))))
        self.rows={}
        y=self.top
        for track,weight in self.weights.items():
            n=y+(self.height()-self.top-(10 if self.zoom>1 else 1))*weight
            self.rows[track]=(round(y),round(n-y))
            y=n
    def resizeEvent(self,e):
        # Preserve the left edge when resizing a zoomed timeline.
        left=self.time_at(self.left) if hasattr(self,'scale') else 0.
        self.layout_tracks()
        self.scroll.setValue(round(self.scale*left))
    def set_zoom(self,z,anchor=None):
        z=max(0,min(260,z))
        if self.zoom_level==z:return
        self.zoom_level=z
        if anchor is None:
            at,offset=self.t,(self.width()-self.left)/2
        else:
            at,offset=self.time_at(anchor),anchor-self.left
        self.zoom=2**(z/20)
        self.layout_tracks()
        self.scroll.setValue(round(self.scale*at-offset))
        self.zoomChanged.emit(z)
        self.update()
    def zoom_to_selection(self):
        """Frame the selected clip without moving the playhead or changing the edit."""
        if self.drag or not 0 <= self.sel < len(self.p['clips']):
            return
        start,stop=edits.bounds(self.p['clips'],self.selection or {self.sel})
        self.set_zoom(math.floor(20*math.log2(.9*self.span / (stop-start))))
        middle=(start+stop)/2
        self.scroll.setValue(round(middle*self.scale - (self.width()-self.left)/2))
    def wheelEvent(self,event):
        if self.drag:
            event.ignore()
            return
        pixels=event.pixelDelta()
        angle=event.angleDelta()
        if event.modifiers() & Qt.ControlModifier:
            delta=angle.y() or angle.x() or pixels.y() or pixels.x()
            if delta:
                step=max(1,round(abs(delta)/12))
                x=max(self.left,min(self.width()-25,event.position().x()))
                self.set_zoom(self.zoom_level+(step if delta>0 else -step),x)
        elif self.scroll.maximum():
            delta=pixels.x() or pixels.y() or round((angle.x() or angle.y())*.8)
            self.scroll.setValue(self.scroll.value()-delta)
        else:
            event.ignore()
            return
        event.accept()
    def playhead(self,t):
        previous=self.xpos(self.t)
        self.t=t
        if self.xpos(t)>self.width()-3 or self.xpos(t)<self.left:
            self.scroll.setValue(int(t*self.scale-40))
        current=self.xpos(t)
        if current!=previous:
            # A long seek leaves the timeline between the two cursors untouched.
            for x in (previous,current):
                self.update(x-9,0,19,self.height())
    def xpos(self,t):return self.left+int(t*self.scale)-self.scroll.value()
    def time_at(self,x):return max(0,(x-self.left+self.scroll.value())/self.scale)
    def track_at(self,y):
        return next((tr for tr,(top,h) in self.rows.items() if top<=y<top+h),None)
    def rect_for(self,c,index=None):
        y,h=self.rows[c['track']]
        if c['track']=='T1':
            if index is None:index=self.p['clips'].index(c)
            strip=self.strips.get(index,0)
            y+=round((self.depth-strip-1)*h/self.depth)
            h=round(h/self.depth)
        return QRect(self.xpos(c['start']),y+2,max(5,round(c['duration']*self.scale)),max(10,h-4))
    def clips_at(self,pos):
        if pos.x()<self.left or pos.y()<self.top:return
        for i in reversed(self.clip_window(pos.x(),pos.x())):
            r=self.rect_for(self.p['clips'][i],i)
            if r.contains(pos):yield i,r
    def hit(self,pos):
        for i,r in self.clips_at(pos):
            # Keep a move target between both trim handles even at fit scale.
            grip=min(6,max(1,(r.width()-3)//2))
            return i,'left' if pos.x()<r.left()+grip else 'right' if pos.x()>r.right()-grip else 'move'
        return -1,'seek'
    def join_at(self,pt):
        track=self.track_at(pt.y())
        if track not in ('V1','V2') or pt.x()<self.left:return
        return min((j for j in self.join_window(pt.x(),pt.x()) if self.p['clips'][j.left]['track']==track
                    and abs(self.xpos(j.cut)-pt.x())<=(self.join_width(j) if j.settings else 5)),
                   key=lambda j:abs(self.xpos(j.cut)-pt.x()),default=None)
    def join_width(self,j):
        return max(min(10,round(j.maximum*self.scale/2)),round(j.half*self.scale),2)
    def cue_bars(self,c):
        if c.get('room3d'):
            import room_cues
            sections = room_cues.sections(c)
        else:
            sections = prop_cues.sections(c)
        for a,b,row in sections:
            x=self.xpos(a)
            if x>=self.width():break
            stop=max(x+3,self.xpos(b))
            if stop>=self.left:yield x,stop,row
    def cue_at(self,index,pt):
        if index<0:return
        clip=self.p['clips'][index]
        if not clip.get('room3d') and not (clip.get('cues') and prop_cues.enabled(clip)):return
        rect=self.rect_for(clip,index)
        if not rect.contains(pt) or pt.y()<rect.bottom()-min(12,rect.height()//2):return
        # The latest cue is drawn on top of any overlapping earlier cues.
        return next((row for x,stop,row in reversed(list(self.cue_bars(clip)))
                     if x-2<=pt.x()<=max(x+6,stop)),None)
    def paint_cues(self,p,c,r):
        y=r.bottom()-min(7,r.height()//3)
        p.setPen(Qt.NoPen)
        for x,stop,row in self.cue_bars(c):
            p.fillRect(x,y-2,stop-x,6,QColor('#392e20'))
            p.fillRect(x,y-1,stop-x,3,QColor(ACCENT))
            p.setBrush(QColor(INK))
            p.drawPolygon(QPolygonF([QPointF(x,y),QPointF(x+3,y-4),
                                     QPointF(x+6,y),QPointF(x+3,y+4)]))
    def paint_route(self,p,c,r):
        route=c['animal_path']
        start=c['start']+route['start']-c.get('phase',0)
        period=route['duration']
        looping=route['finish'] in ('Repeat','Return')
        stop=edits.end(c) if looping else start+period
        left=max(r.left()+3,self.left,self.xpos(start))
        right=min(r.right()-3,self.width(),self.xpos(stop))
        if right<=left:return
        y=r.bottom()-4
        ink=QColor('#a7edda')
        ink.setAlpha(165)
        p.fillRect(left,y-1,right-left,2,ink)
        if right-left<15 or r.height()<13:return
        first,last=route['points'][0],route['points'][-1]
        if last[0]==first[0]:last=route['points'][1]
        facing=1 if last[0]>=first[0] else -1
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#bdf6ea'))
        # Draw one arrow per visible leg only while they are far enough
        # apart. Never iterate over hours of sub-frame or offscreen cycles.
        count=max(0,int((self.time_at(left)-start)/period)) if looping else 0
        x=left
        while x<right:
            cut=(min(right,self.xpos(start+(count+1)*period))
                 if looping and period*self.scale>=24 else right)
            direction=-facing if route['finish']=='Return' and count%2 else facing
            if cut-x>=12:
                tip=cut if direction==1 else x
                tail=tip-6*direction
                p.drawPolygon(QPolygonF([QPointF(tail,y-3),QPointF(tip,y),QPointF(tail,y+3)]))
            x=max(x+1,cut)
            count+=1
    def paint_joins(self,p,area):
        if not self.has_transitions:return
        for j in self.join_window(area.left(),area.right()):
            if not j.settings:continue
            x=self.xpos(j.cut)
            width=self.join_width(j)
            if x+width<self.left or x-width>self.width():continue
            lane=self.p['clips'][j.left]['track']
            y,h=self.rows[lane]
            p.save()
            if self.p['mix'].get(lane,{}).get('off'):p.setOpacity(.4)
            r=QRect(x-width,y+3,width*2,max(6,h-6))
            p.setBrush(QColor(15,17,20,195))
            p.setPen(QPen(QColor(ACCENT),1))
            p.drawRoundedRect(r,3,3)
            p.drawLine(r.topLeft(),r.bottomRight())
            p.drawLine(r.bottomLeft(),r.topRight())
            title=STYLES[j.settings['kind']]
            if r.width()>p.fontMetrics().horizontalAdvance(title)+18 and r.height()>18:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(22,21,21,236))
                p.drawRoundedRect(r.adjusted(5,(h-22)//2,-5,-((h-22)//2)),3,3)
                p.setPen(QColor('#f3dab9'));p.drawText(r,Qt.AlignCenter,title)
            p.restore()
    def paint_tracks(self,p,area):
        for track,(y,h) in self.rows.items():
            p.fillRect(self.left,y,self.width()-self.left,h-1,'#16181d' if track!='V1' else '#1c2026')
        if area.left()>=self.left:return
        clips=self.p['clips']
        active=clips[self.sel]['track'] if 0<=self.sel<len(clips) else None
        font=QFont(self.font())
        font.setPixelSize(10)
        font.setWeight(QFont.DemiBold)
        font.setLetterSpacing(QFont.AbsoluteSpacing,1.3)
        p.setFont(font)
        p.setPen(QColor(MUTED))
        count=len(self.selection)
        title=f'{count} CLIPS' if count>1 else 'MAGNETIC' if self.magnetic else 'TRACKS'
        if count>1 or self.magnetic:p.setPen(QColor(ACCENT))
        p.drawText(QRect(12,0,self.left-26,self.top),Qt.AlignVCenter,title)
        p.drawText(QRect(self.left-21,0,14,self.top),Qt.AlignCenter,'▾')
        font.setLetterSpacing(QFont.AbsoluteSpacing,.3)
        for track,(y,h) in self.rows.items():
            p.fillRect(0,y,self.left-1,h-1,'#332921' if track==active else '#1d2026')
            if track==active:
                p.fillRect(0,y,3,h-1,ACCENT)
            k=track[0]
            off=self.p['mix'].get(track,{}).get('off')
            color='#9498a4' if off else LANES[k][0]
            size=min(16,h-1)
            symbol={'T':'layers','V':'video','A':'sound'}[k]
            icon(symbol,color).paint(p,21-size//2,y+(h-size)//2,size,size)
            font.setPixelSize(min(12,h-1))
            p.setFont(font)
            p.setPen(QColor(ACCENT if track==active else color))
            p.drawText(QRect(38,y,35,h),Qt.AlignVCenter,track)
            name=('mute' if off else 'audio') if k=='A' else ('hide' if off else 'eye')
            icon(name,'#ff9886' if off else '#aeb3c0').paint(p,self.left-22-size//2,y+(h-size)//2,size,size)
    def marker_at(self,pt):
        if not self.markers or not (13<=pt.y()<self.top and pt.x()>=self.left):return
        t=self.time_at(pt.x())
        pos=bisect_left(self.markers,t)
        near=min(self.markers[max(0,pos-1):pos+1],key=lambda m:abs(m-t))
        if abs(self.xpos(near)-pt.x())<=6:return near
    def seek_time(self,pt):
        marker=self.marker_at(pt)
        t=self.time_at(pt.x())
        if marker is not None:t=marker
        elif self.frame_grid:t=round(t*self.fps)/self.fps
        return min(self.duration,t)
    def paint_ruler(self,p,area):
        font=QFont(['Adwaita Mono','Consolas','DejaVu Sans Mono','monospace'])
        font.setPixelSize(11)
        p.setFont(font)
        if self.frame_grid:
            # At editing scale the ticks and seek targets share a frame grid.
            minor=1/self.fps
            divisions=next(n for n in range(1,self.fps+1)
                           if self.fps%n==0 and n*self.scale>=84*self.fps)
        else:
            steps=(.5,1,2,5,10,15,20,30,60,120,300,600,1200,1800,3600,7200,21600,43200)
            interval=next((x for x in steps if x*self.scale>84),43200)
            divisions=5
            minor=interval/divisions
        # Include adjacent labels that can extend into a playhead repaint.
        left=max(self.left,area.left()-128)
        right=min(self.width(),area.right()+128)
        label_end=self.left
        for i in range(int(self.time_at(left)/minor),int(self.time_at(right)/minor)+1):
            x=self.xpos(i*minor)
            if i%divisions==0:
                if not self.frame_grid or i%self.fps==0:
                    p.fillRect(x,self.top,1,self.height(),'#272a31')
                if self.frame_grid:
                    s=stamp(i/self.fps,self.fps)
                else:
                    s=stamp(i*minor)
                    if interval<1:s+=('.5' if (i//divisions)%2 else '.0')
                if self.span<3600:s=s[3:]
                width=p.fontMetrics().horizontalAdvance(s)
                pos=min(x+5,self.width()-width-6)
                if pos>=label_end:
                    p.setPen(QColor('#c0c5ce'))
                    p.drawText(pos,13,s)
                    label_end=pos+width+8
                p.fillRect(x,15,1,11,'#828793')
            else:
                p.fillRect(x,21,1,5,'#4c505c')
    def paintEvent(self,event):
        # Playback and scrubbing move only the playhead. Cache the visible
        # viewport at device resolution, never the full zoomed timeline.
        ratio=self.devicePixelRatioF()
        if self.surface is None or self.surface.devicePixelRatio()!=ratio:
            self.surface=QPixmap(math.ceil(self.width()*ratio),math.ceil(self.height()*ratio))
            self.surface.setDevicePixelRatio(ratio)
            with QPainter(self.surface) as p:
                self.paint_content(p)
        with QPainter(self) as p:
            p.drawPixmap(0,0,self.surface)
            p.setRenderHint(QPainter.Antialiasing)
            self.paint_cursor(p,event.rect())
    def paint_content(self,p):
        p.fillRect(self.rect(),CANVAS)
        p.fillRect(0,1,self.width(),self.top-2,'#16181e')
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        area=self.rect()
        self.paint_tracks(p,area)
        p.save()
        p.setClipRect(self.left,0,self.width()-self.left,self.height())
        self.paint_ruler(p,area)
        font=QFont(self.font())
        font.setWeight(QFont.DemiBold)
        selected=None
        secondary=[]
        visible=self.clip_window(area.left(),area.right())
        if self.drag and self.p is not self.drag[2] and self.sel in visible:
            # Keep a moving strip visible even when passing underneath another clip.
            visible.remove(self.sel)
            visible.append(self.sel)
        for i in visible:
            c=self.p['clips'][i]
            k=c['track']
            r=self.rect_for(c,i)
            if r.right()<=self.left or not area.intersects(r):continue
            lane='music' if c.get('playlist') or k=='A3' else k[0]
            if k=='T1' and c.get('outside'):lane='outside'
            if k=='T1' and c.get('subtitle'):lane='subtitle'
            fg,bg,border=LANES[lane]
            p.save()
            stripe=0
            timed=c.get('cues') and prop_cues.enabled(c)
            if c.get('room3d'):
                import room_life
                timed=c['room3d'].get('model_motion',True) and room_life.has_cues(c['room3d'])
            if timed:stripe=min(10,r.height()//3)
            if c.get('animal_path'):stripe=max(stripe,min(7,r.height()//3))
            flying=k=='T1' and flight.enabled(c)
            if flying or c.get('burn'):
                stripe=3 if r.height()>=18 else 2
            font.setPixelSize(max(9,min(12,r.height()-4-stripe//2)))
            p.setFont(font)
            muted=c.get('hidden') or c.get('muted') and k[0]=='A' or self.p['mix'].get(k,{}).get('off')
            if muted:p.setOpacity(.48)
            p.setPen(Qt.NoPen)
            surface=QLinearGradient(0,r.y(),0,r.bottom())
            surface.setColorAt(0,QColor(bg).lighter(117))
            surface.setColorAt(1,QColor(bg))
            p.setBrush(surface)
            p.drawRoundedRect(r,3,3)
            p.setClipRect(r.adjusted(1,1,-1,-1),Qt.IntersectClip)
            content=self.cache.get(preview_key(c))
            x0=max(self.left,r.left())
            edge=min(r.right(),self.width())
            if k.startswith('V'):
                before,after=self.incoming.get(i),self.joins.get(i)
                if before and before.settings:
                    x0=max(x0,r.left()+self.join_width(before))
                if after and after.settings:
                    edge=min(edge,r.right()-self.join_width(after))
                if edge>x0 and isinstance(content,QImage) and not content.isNull():
                    # A single poster follows the visible start of the clip.
                    thumbw=round(r.height()*16/9)
                    if edge-x0<thumbw+58:thumbw=edge-x0+1
                    ratio=min(content.width()/thumbw,content.height()/r.height())
                    cropw,croph=thumbw*ratio,r.height()*ratio
                    source=QRectF((content.width()-cropw)/2,(content.height()-croph)/2,cropw,croph)
                    p.drawImage(QRectF(x0,r.y(),thumbw,r.height()),content,source)
                    x0+=thumbw
            elif k.startswith('A') and content and len(content[0]):
                paint_waveform(p,c,r,QRect(self.left,0,self.width()-self.left,self.height()),
                               self.scale,fg,content)
            name=c.get('text',c.get('name','Untitled clip')).split('\n')[0]
            if lane=='outside':name='Outside  ·  '+name
            if lane=='subtitle':name='CC  ·  '+name
            if c.get('edit_group'):name='⛓  '+name
            if flying:
                # Mark visible passes on the strip, with the gaps left dark.
                p.fillRect(r,QColor('#262430'))
                offset=self.left-self.scroll.value()
                if i not in self.flights:
                    self.flights[i]=np.asarray(flight.visits(c),dtype=float).reshape(-1,2)
                for a,b in flight_bars(self.flights[i],self.scale,x0-offset,area.right()-offset):
                    x=a+offset
                    stop=b+offset
                    p.fillRect(x,r.top(),stop-x,r.height(),QColor(bg))
                    p.fillRect(x,r.bottom()-stripe,stop-x,stripe,QColor(fg))
            if c.get('room_fires'):
                import room_fire
                # Leave the camera thumbnails and amber action bars visible.
                for fire in room_fire.layers(c):
                    if fire.get('burn'):
                        for a,b,stage,color in fire_sections(fire):
                            x=max(x0,self.xpos(a))
                            stop=min(self.width(),self.xpos(b))
                            if stop>x:p.fillRect(x,r.bottom()-3,stop-x,3,QColor(color))
                        stripe=max(stripe,3)
                        break
            if c.get('burn'):
                name+='   ·   '+behavior.WOOD[c['burn']['wood']]
                for a,b,stage,color in fire_sections(c):
                    x=max(x0,self.xpos(a))
                    stop=min(self.width(),self.xpos(b))
                    if stop<=x:continue
                    paint=QColor(color)
                    p.fillRect(x,r.top()+1,stop-x,r.height()-2,paint.darker(235))
                    p.fillRect(x,r.bottom()-stripe,stop-x,stripe,paint)
                    text_width=p.fontMetrics().horizontalAdvance(stage)
                    if stop-x>text_width+16 and x>x0+180 and r.height()>=18:
                        p.setPen(QColor('#f8f5f0'))
                        p.drawText(QRect(x,r.top(),stop-x,r.height()-4),Qt.AlignCenter,stage)
            width=min(320,max(0,edge-x0-18))
            detail=''
            if k.startswith('A') and width>100:
                detail='Muted' if muted else f"{c.get('volume',1):.0%}"
            elif k.startswith('V') and width>140:
                detail=stamp(c['duration'],self.fps).removeprefix('00:')
            if detail:detail='   ·   '+detail
            fm=p.fontMetrics()
            name=fm.elidedText(name,Qt.ElideRight,width-fm.horizontalAdvance(detail))
            if c.get('playlist'):
                p.setPen(QColor('#e1dbed'))
                for t in c.get('cuts',[]):
                    x=self.xpos((t-c.get('offset',0))/c.get('speed',1)+c['start'])
                    if x<r.left() or x>r.right():continue
                    p.drawLine(x,r.top(),x,r.bottom())
            if timed:self.paint_cues(p,c,r)
            if width and name:
                title_width=fm.horizontalAdvance(name)
                end=x0+title_width+fm.horizontalAdvance(detail)+15
                height=r.height()-stripe
                if k[0]=='A' or stripe and k[0]=='T':
                    shade=QLinearGradient(end,0,end+28,0)
                    tint=QColor(bg).darker(128)
                    shade.setColorAt(0,tint)
                    tint.setAlpha(0)
                    shade.setColorAt(1,tint)
                    # Don't cover the timing stripe under the title.
                    p.fillRect(QRect(x0,r.y(),end+28-x0,height),shade)
                if muted:p.setOpacity(.72)
                p.setPen(QColor(INK))
                p.drawText(QRect(x0+9,r.y(),width,height),Qt.AlignVCenter | Qt.TextSingleLine,name)
                if detail:
                    p.setPen(QColor(fg))
                    p.drawText(QRect(x0+9+title_width,r.y(),width-title_width,height),
                               Qt.AlignVCenter | Qt.TextSingleLine,detail)
            if c.get('animal_path'):self.paint_route(p,c,r)
            if c.get('keyframes') and r.height()>=14:
                # Retain markers where the original key times land after a cut.
                phase=c.get('phase',0.)
                origin=c['start']-phase
                times={k['time'] for keys in c['keyframes'].values() for k in keys}
                p.setPen(QPen(QColor('#1d2026'),1))
                p.setBrush(QColor(ACCENT))
                y=r.bottom()-5-stripe
                last=-10
                for t in sorted(times):
                    if t<phase or t>phase+c['duration']:continue
                    x=max(r.left()+4,min(r.right()-4,self.xpos(origin+t)))
                    if x<self.left or x-last<6:continue
                    p.drawPolygon(QPolygonF([QPointF(x-4,y),QPointF(x,y-4),
                                             QPointF(x+4,y),QPointF(x,y+4)]))
                    last=x
            p.restore()
            if self.sel==i:
                selected=r
                continue
            if i in self.selection:
                secondary.append(r)
                continue
            p.setPen(QPen(QColor('#45464b' if muted else border),1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r).adjusted(.5,.5,-.5,-.5),3,3)
        font.setPixelSize(12)
        p.setFont(font)
        self.paint_joins(p,area)
        if secondary:
            wash=QColor(ACCENT)
            wash.setAlpha(30)
            p.setBrush(wash)
            p.setPen(QPen(QColor(ACCENT),1.5))
            for r in secondary:
                p.drawRoundedRect(QRectF(r).adjusted(1,1,-1,-1),3,3)
        if selected is not None:
            # The selection can be a covered clip chosen via the Scene list.
            p.setPen(QPen(QColor(ACCENT),2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(selected).adjusted(1,1,-1,-1),3,3)
            if selected.width()>20:
                grip=min(12,selected.height()-7)
                for x in (selected.left()+3,selected.right()-4):
                    p.fillRect(x,selected.y()+(selected.height()-grip)//2,2,grip,ACCENT)
        p.restore()
    def paint_cursor(self,p,area):
        if self.hover_track in self.rows:
            y,h=self.rows[self.hover_track]
            p.fillRect(0,y,self.left-1,h-1,QColor(255,255,255,19))
        if self.ruler_time is not None:
            at=self.xpos(self.ruler_time)
            p.fillRect(at,self.top,1,self.height(),QColor(225,231,246,100))
            p.fillRect(0,1,self.left-1,self.top-2,'#252931')
            font=QFont(['Adwaita Mono','Consolas','DejaVu Sans Mono','monospace'])
            font.setPixelSize(12)
            p.setFont(font)
            p.setPen(QColor(INK))
            p.drawText(QRect(0,0,self.left,self.top),Qt.AlignCenter,stamp(self.ruler_time,self.fps))
        x=self.xpos(self.t)
        if self.left<=x<self.width():
            p.fillRect(x-1,23,3,self.height(),QColor(0,0,0,95))
            p.fillRect(x,23,1,self.height(),ACCENT)
            p.setBrush(QColor(ACCENT));p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(x-5,15),QPointF(x+6,15),QPointF(x+6,21),
                                     QPointF(x+.5,27),QPointF(x-5,21)]))
        lo=bisect_left(self.markers,self.time_at(area.left()-7))
        hi=bisect_right(self.markers,self.time_at(area.right()+7))
        for m in self.markers[lo:hi]:
            at=self.xpos(m)
            if self.left<=at<self.width():
                if abs(x-at)<=2:
                    icon('marker','#392e20',10).paint(p,x-5,14,10,10)
                else:
                    icon('marker',ACCENT,12).paint(p,at-6,14,12,12)
        if self.drag and (self.p is not self.drag[2] or self.edit_error):
            self.paint_edit(p)
    def paint_edit(self,p):
        """Show the edge being trimmed or aligned and its exact destination."""
        mode=self.drag[1]
        clip=self.p['clips'][self.sel]
        at=clip['start']+(clip['duration'] if mode=='right' else 0)
        if self.snapped is not None:at=self.snapped
        x=max(self.left,min(self.width()-1,self.xpos(at)))
        active=self.snapped is not None
        p.fillRect(x,self.top,1,self.height(),ACCENT if active else QColor(240,244,255,170))
        title='Start' if abs(at-clip['start'])<1e-7 else 'End'
        text=f"{title}  {stamp(at,self.fps)}    ·    Length  {stamp(clip['duration'],self.fps)}"
        if self.edit_error:text=self.edit_error
        elif self.magnetic and mode!='move':text='Ripple   ·   '+text
        font=QFont(['Adwaita Mono','Consolas','DejaVu Sans Mono','monospace'])
        font.setPixelSize(11)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        width=p.fontMetrics().horizontalAdvance(text)+24
        badge=QRect(max(self.left,min(self.width()-width,x-width//2)),2,width,self.top-4)
        p.setBrush(QColor(ACCENT if active else INK))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(badge,4,4)
        p.setPen(QColor(CANVAS))
        p.drawText(badge,Qt.AlignCenter,text)
    def select_many(self,indices,index,notify=True,explicit=True):
        self.explicit_selection=explicit
        self.selection={i for i in indices if 0<=i<len(self.p['clips'])}
        self.sel=index if index in self.selection else min(self.selection,default=-1)
        if notify:self.selected.emit(self.sel)
        self.invalidate()
    def selection_for(self,index):
        clips=self.p['clips']
        primary=self.magnetic and 0<=index<len(clips) and clips[index]['track']=='V1'
        return edits.related(clips,index,self.linked or primary)
    def select_clip(self,index):
        self.select_many(self.selection_for(index),index,explicit=False)
    def edit_menu(self,pt):
        menu=QMenu(self)
        edits.populate(self,menu)
        menu.exec(pt)
        menu.deleteLater()
    def video_menu(self,menu,index):
        clip=self.p['clips'][index]
        if clip.get('room3d'):
            import room_cues, room_fire, room_timeline
            menu.addAction('Edit 3D room…',lambda:self.command.emit('room3d'))
            hearths=list(room_timeline.hearths(clip))
            fires={f['object']:f for f in room_fire.layers(clip)}
            for i,obj in hearths:
                group=menu if len(hearths)==1 else menu.addMenu(f"{i+1} · {obj['name']}".replace('&','&&'))
                group.addAction('Wood && flame color…',lambda checked=False,n=i:self.roomFire.emit(n,False))
                group.addAction('Burn schedule…',lambda checked=False,n=i:self.roomFire.emit(n,True))
                if fires.get(i,{}).get('burn'):
                    self.fire_menu(group,fires[i])
            room_cues.menu(menu,clip,self.t,self.roomTrigger.emit,
                           lambda i:self.roomCue.emit(i,None),self.seek.emit)
            menu.addSeparator()
        menu.addAction('Extend to X hours…',lambda:self.command.emit('extend_scene'))
        menu.addAction('Edit outside scene…',lambda:self.command.emit('outside_scene'))
        before=self.incoming.get(index)
        after=self.joins.get(index)
        for edit,side,cmd in ((after,'to next','transition'),(before,'from previous','previous_transition')):
            if edit:
                name='Transition '+side
                if edit.settings:
                    name+='   ·   '+STYLES[edit.settings['kind']]
                menu.addAction(name+'…',lambda checked=False,k=cmd:self.command.emit(k))
        if not before and not after:
            menu.addAction('Transition requires adjacent videos').setEnabled(False)
        if self.p['clips'][index].get('transition'):
            menu.addAction('Remove outgoing transition',lambda:self.command.emit('remove_transition'))
        menu.addSeparator()
    def fire_menu(self,menu,c):
        jump=menu.addMenu('Jump to fire stage')
        for a,b,title,_ in fire_sections(c):
            jump.addAction(f'{title}    {stamp(a,self.fps)}',lambda checked=False,t=a:self.seek.emit(t))
        jump.setEnabled(bool(jump.actions()))
    def cue_menu(self,menu,c):
        when=self.t
        trigger=menu.addMenu('Trigger at playhead')
        trigger.setEnabled(c['start']<=when<c['start']+c['duration'])
        for state,title in behavior.states(c).items():
            trigger.addAction(title.replace('&','&&'),lambda checked=False,s=state:self.triggerCue.emit(s,when))
        menu.addAction('Schedule cues…',lambda:self.command.emit('prop_cues'))
        starts=[a for a,_,_ in prop_cues.sections(c)]
        if starts:
            when_next=next((t for t in starts if t>when+1e-7),starts[0])
            menu.addAction('Jump to next cue',lambda:self.seek.emit(when_next))
    def layer_menu(self,menu,index,hits=()):
        if len(hits)>1:
            layers=menu.addMenu('Select layer')
            for i in hits:
                title=self.p['clips'][i].get('name','Layer').replace('&','&&')
                layers.addAction(f'{i+1}   ·   {title}',lambda checked=False,n=i:self.select_clip(n))
        c=self.p['clips'][index]
        if c.get('outside'):
            menu.addAction('Edit outside scene…',lambda:self.command.emit('outside_scene'))
        if c.get('subtitle'):
            menu.addAction('Edit subtitles…',lambda:self.command.emit('subtitles'))
        else:
            menu.addAction('Edit layers…',lambda:self.command.emit('layers'))
        import animal_routes
        if animal_routes.available(c):
            menu.addAction('Animal path…',lambda:self.command.emit('animal_path'))
        import motion_path
        if motion_path.available(c):
            menu.addAction('Edit motion path…' if c.get('motion_path') else 'Motion path…',
                           lambda:self.command.emit('motion_path'))
        if prop_cues.enabled(c):
            self.cue_menu(menu,c)
        if flight.enabled(c):
            menu.addAction('Flight && timing…',lambda:self.command.emit('flight'))
            visits=flight.visits(c)
            if visits:
                t=next(((a+b)/2 for a,b in visits if a>self.t),sum(visits[0])/2)
                menu.addAction('Jump to next visit',lambda:self.seek.emit(t))
        if c.get('burn'):
            menu.addAction('Edit burn schedule…',lambda:self.command.emit('burn'))
            self.fire_menu(menu,c)
        menu.addSeparator()
    def mousePressEvent(self,event):
        pt=event.position().toPoint()
        track=self.track_at(pt.y())
        if event.button() not in (Qt.LeftButton,Qt.RightButton):return
        if pt.x()<self.left:
            if pt.y()<self.top:
                self.edit_menu(event.globalPosition().toPoint())
            elif track and event.button()==Qt.LeftButton:
                self.trackToggled.emit(track,not self.p['mix'].get(track,{}).get('off'))
            return
        index,mode=self.hit(pt)
        self.isolate_on_click=False
        if index>=0:
            mods=event.modifiers()
            if event.button()==Qt.LeftButton and mods & (Qt.ControlModifier | Qt.ShiftModifier):
                part=self.selection_for(index)
                if mods & Qt.ControlModifier and index in self.selection:
                    self.select_many(self.selection-part,self.sel)
                    return
                self.select_many(self.selection | part,index)
            elif index in self.selection and self.explicit_selection:
                self.isolate_on_click=len(self.selection)>1 and event.button()==Qt.LeftButton
                self.select_many(self.selection,index)
            else:self.select_clip(index)
        if event.button()==Qt.RightButton and index<0:
            self.edit_menu(event.globalPosition().toPoint())
            return
        if event.button()==Qt.RightButton and index>=0:
            menu=QMenu(self)
            hits=[i for i,_ in self.clips_at(pt)]
            if len(hits)>1 and track and track.startswith(('A','V')):
                menu.addSection('Select clip')
                for i in hits:
                    c=self.p['clips'][i]
                    level='Muted' if c.get('muted') else f"{c.get('volume',1):.0%}"
                    title=c.get('name','Clip').replace('&','&&')
                    menu.addAction(f"Clip {i+1}   ·   {title}   ·   {level}",lambda checked=False,n=i:self.select_clip(n))
                menu.addSeparator()
            if track in ('V1','V2'):
                self.video_menu(menu,index)
            if track=='T1':self.layer_menu(menu,index,hits)
            c=self.p['clips'][index]
            if c.get('layer'):
                menu.addAction('Move inside' if c.get('outside') else 'Move outside window',
                               lambda:self.command.emit('transfer'))
            if not flight.enabled(c):
                menu.addAction('Keyframes…',lambda:self.command.emit('keys'))
                if track.startswith('V') or c.get('layer'):
                    menu.addAction('Clip color grade…',lambda:self.command.emit('grade'))
            if track.startswith(('A','V')):
                menu.addAction('Spatial audio…',lambda:self.command.emit('spatial'))
            menu.addSeparator()
            count=len(self.selection)
            menu.addAction('Zoom to selection\tZ',self.zoom_to_selection)
            edits.populate(self,menu.addMenu('Timeline editing'))
            if count>1:menu.addSection(f'{count} selected clips')
            bindings=getattr(self.window(),'bindings',{})
            for title,cmd,key in [('Split at playhead','split',bindings.get('Split selected clip','Ctrl+K')),
                                  ('Duplicate','copy',bindings.get('Duplicate selected clip','Ctrl+D')),
                                  ('Fill to end','fill',''),('Remove','delete','Delete')]:
                if cmd=='fill' and count>1:continue
                menu.addAction(title+('\t'+key if key else ''),lambda checked=False,k=cmd:self.command.emit(k))
            menu.exec(event.globalPosition().toPoint())
            menu.deleteLater()
            return
        if event.button()!=Qt.LeftButton:return
        self.drag=(pt,mode,self.p)
        self.moving.clear()
        self.edit_error=''
        self.snap_points=None
        self.snapped=None
        if mode=='seek':self.seek.emit(self.seek_time(pt))
    def mouseDoubleClickEvent(self,event):
        pt=event.position().toPoint()
        join=self.join_at(pt)
        if join and event.button()==Qt.LeftButton:
            self.drag=None
            self.select_clip(join.left)
            self.command.emit('transition')
            return
        index,_=self.hit(pt)
        if index>=0 and event.button()==Qt.LeftButton and self.p['clips'][index].get('room3d'):
            self.drag=None
            self.select_clip(index)
            cue=self.cue_at(index,pt)
            if cue:self.roomCue.emit(cue['object'],cue['start'])
            else:self.command.emit('room3d')
            return
        if index>=0 and self.p['clips'][index]['track']=='T1':
            self.drag=None
            self.select_clip(index)
            clip=self.p['clips'][index]
            cue=self.cue_at(index,pt)
            if cue:self.editCue.emit(cue['start'])
            elif clip.get('subtitle'):self.command.emit('subtitles')
            elif clip.get('outside'):self.command.emit('outside_scene')
            else:self.command.emit('layers')
        else:super().mouseDoubleClickEvent(event)
    def hover(self,track=None,seconds=None):
        if self.hover_track!=track:
            self.hover_track=track
            self.update(0,0,self.left,self.height())
        if self.ruler_time!=seconds:
            for pos in (self.ruler_time,seconds):
                if pos is not None:self.update(self.xpos(pos)-1,0,3,self.height())
            self.ruler_time=seconds
            self.update(0,0,self.left,self.top)
    def leaveEvent(self,event):
        self.hover()
        super().leaveEvent(event)
    def mouseMoveEvent(self,e):
        pt=e.position().toPoint()
        if not self.drag:
            index,mode=self.hit(pt)
            join=self.join_at(pt)
            tip=''
            track=self.track_at(pt.y()) if pt.x()<self.left else None
            ruler=pt.y()<self.top and pt.x()>=self.left
            self.hover(track,self.seek_time(pt) if ruler else None)
            if pt.x()<self.left and pt.y()<self.top:
                tip='Timeline editing   ·   Groups, magnetic cuts and subtitles'
            elif track:
                off=self.p['mix'].get(track,{}).get('off')
                action=('Unmute' if off else 'Mute') if track.startswith('A') else ('Show' if off else 'Hide')
                tip=f'{action} track {track}'
            elif ruler:
                marker=self.marker_at(pt)
                tip=('Marker   ' if marker is not None else '')+stamp(self.seek_time(pt),self.fps)
                tip+='\nCtrl+wheel   Zoom here   ·   Wheel   Pan\nShift+← / →   Markers   ·   Ctrl+J   Go to timecode'
            elif join:
                if join.settings:
                    tip=STYLES[join.settings['kind']]+f"   ·   {join.settings['duration']:.2f} s\n"
                tip+='Double-click to edit the video transition'
            elif index>=0 and self.p['clips'][index].get('room3d'):
                clip=self.p['clips'][index]
                cue=self.cue_at(index,pt)
                if cue:
                    length=cue['duration']/clip.get('speed',1)
                    tip=f"{cue['title']}   ·   {length:g} s\nDouble-click to edit this cue"
                else:
                    tip='Double-click to edit the room. Right-click for shot controls.'
            elif index>=0 and prop_cues.enabled(self.p['clips'][index]):
                clip=self.p['clips'][index]
                cue=self.cue_at(index,pt)
                if cue:
                    title=behavior.states(clip)[cue['state']]
                    length=cue['duration']/clip.get('speed',1)
                    tip=f'{title}   ·   {length:g} s\nDouble-click to edit this cue'
                else:tip='Right-click to trigger an animation or schedule cues'
            elif index>=0:
                clip=self.p['clips'][index]
                tip=f"{clip.get('name','Untitled clip')}   ·   {stamp(clip['duration'],self.fps)}\n"
                tip+='Drag to trim' if mode!='move' else 'Drag to move'
                tip+='   ·   Alt   Ignore snapping   ·   Z   Zoom to clip'
            if index>=0:
                c=self.p['clips'][index]
                if c.get('subtitle'):tip+='\nDouble-click to edit subtitles'
                if c.get('animal_path'):tip+='\nRight-click to edit the animal path'
                if c.get('outside'):tip+='\nDouble-click to edit outside the window'
                if c['track'].startswith('V'):tip+='\nRight-click to edit the outside scene'
                tip+='\nCtrl-click   Toggle selection   ·   Esc   Isolate clip'
            self.setToolTip(tip)
            self.setCursor(Qt.SizeHorCursor if mode in ('left','right') else Qt.OpenHandCursor if mode=='move'
                           else Qt.PointingHandCursor if track or self.marker_at(pt) is not None else Qt.ArrowCursor)
            return
        origin,mode,before=self.drag
        if mode=='seek':
            seconds=self.seek_time(pt)
            self.hover(seconds=seconds)
            self.seek.emit(seconds)
            return
        self.snapped=None
        if (pt-origin).manhattanLength()<3:
            if self.p is not before or self.edit_error:self.restore_drag()
            return
        self.edit_error=''
        self.isolate_on_click=False
        c=before['clips'][self.sel]
        start=c['start'];end=start+c['duration']
        delta=(pt.x()-origin.x())/self.scale
        fps=before['fps']
        def snap(t,low,high,span=0):
            if self.snap and not (e.modifiers() & Qt.AltModifier):
                if self.snap_points is None:
                    self.snap_points=sorted([0]+self.markers+[
                        v for i,k in enumerate(before['clips']) if i not in self.selection
                        for v in (k['start'],k['start']+k['duration'])])
                # A move can land either edge on a cut. A trim has one target.
                choices=[]
                for offset in ((0,span) if span else (0,)):
                    edge=t+offset
                    pos=bisect_left(self.snap_points,edge)
                    adjacent=self.snap_points[max(0,pos-1):pos+1]
                    for near in [self.t]+adjacent:
                        if low<=near-offset<=high and abs(edge-near)*self.scale<7:
                            choices.append((abs(edge-near),offset,near))
                if choices:
                    _,offset,self.snapped=min(choices)
                    return self.snapped-offset
            return max(low,min(high,round(t*fps)/fps))
        magnetic=self.magnetic and not (e.modifiers() & Qt.AltModifier)
        try:
            if mode in ('left','right'):
                at=(snap(start+delta,0,end-1/fps) if mode=='left'
                    else snap(end+delta,start+1/fps,edits.LIMIT))
                self.p=edits.trim(before,self.selection,self.sel,mode,at,ripple=magnetic)
            else:
                first,last=edits.bounds(before['clips'],self.selection)
                to=snap(first+delta,0,edits.LIMIT-(last-first),last-first) if delta else first
                reordered=edits.magnetic_move(before,self.selection,self.sel,to) if magnetic else None
                if reordered is not None:
                    self.p=reordered
                    self.snapped=None
                else:
                    clips=before['clips'].copy()
                    for i in self.selection:
                        clips[i]=dict(clips[i],start=max(0.,clips[i]['start']+(to-first)))
                    tr=self.track_at(pt.y())
                    if len(self.selection)==1 and tr and tr[0]==c['track'][0]:
                        clips[self.sel]['track']=tr
                    self.p=edits.bind_outside(dict(before,clips=clips),self.selection,moving=True)
        except ValueError as exc:
            self.edit_error=str(exc)
            self.p=before
            self.snapped=None
        # The drag uses the pre-edit interval index. Only moved strips need
        # to be added to viewport queries until mouse release.
        moved=({i for i,c in enumerate(self.p['clips']) if c is not before['clips'][i]}
               if self.magnetic else self.selection.copy())
        for i in self.moving | moved:self.flights.pop(i,None)
        self.moving=moved
        self.markers=sorted(self.p['markers'])
        if self.has_transitions:self.update_joins()
        self.invalidate()
    def restore_drag(self):
        self.p=self.drag[2]
        self.edit_error=''
        self.moving.clear()
        self.flights.clear()
        self.markers=sorted(self.p['markers'])
        self.update_joins()
        self.layout_tracks()
        self.update()
    def keyPressEvent(self,e):
        if self.drag and self.drag[1]!='seek' and e.key()==Qt.Key_Escape:
            self.restore_drag()
            self.drag=None
            return
        if not self.drag:
            if e.key()==Qt.Key_Escape and len(self.selection)>1:
                self.select_many([self.sel],self.sel)
                return
            shortcuts={(Qt.ControlModifier,Qt.Key_A):'select_all',
                       (Qt.ControlModifier,Qt.Key_C):'copy_clips',
                       (Qt.ControlModifier,Qt.Key_X):'cut_clips',
                       (Qt.ControlModifier,Qt.Key_V):'paste_clips'}
            if not getattr(self,'uses_shortcuts',False):
                shortcuts.update({(Qt.ControlModifier|Qt.AltModifier,Qt.Key_G):'group',
                                  (Qt.ControlModifier|Qt.AltModifier,Qt.Key_U):'ungroup',
                                  (Qt.ShiftModifier,Qt.Key_Delete):'ripple_delete'})
            cmd=shortcuts.get((e.modifiers(),e.key()))
            if cmd:
                self.command.emit(cmd)
                return
        super().keyPressEvent(e)
    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        drag,self.drag=self.drag,None
        self.snapped=None
        self.moving.clear()
        self.edit_error=''
        self.hover()
        if drag and self.isolate_on_click and drag[2] is self.p:
            self.select_clip(self.sel)
        if drag and drag[2] is not self.p:
            self.invalidate()
            if drag[2]==self.p:return
            self.index_clips()
            self.update_joins()
            selected,anchor,explicit=self.selection,self.sel,self.explicit_selection
            draft=self.p
            self.changed.emit(draft)
            if self.p==draft:
                self.select_many(selected,anchor,notify=False,explicit=explicit)
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()
    def dragMoveEvent(self,e):e.acceptProposedAction()
    def dropEvent(self,e):
        pos=e.position()
        paths=[url.toLocalFile() for url in e.mimeData().urls() if url.isLocalFile()]
        if paths:self.drop.emit(paths,self.track_at(pos.y()) or '',round(self.time_at(pos.x()),3))
        e.acceptProposedAction()
