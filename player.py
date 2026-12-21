"""Local FFmpeg transport with independent bounded RGB and PCM pipes."""
import os, subprocess, tempfile, time, threading, queue, copy
from collections import OrderedDict
import json
from pathlib import Path
from PySide6.QtCore import Qt, Signal, Slot, QTimer, QObject, QUrl
from PySide6.QtGui import QImage, QPainter, QGuiApplication, QRegion
from PySide6.QtWidgets import QWidget, QSizePolicy
from PySide6.QtMultimedia import QAudioSink, QAudioFormat, QMediaDevices, QMediaPlayer, QAudioOutput
import engine
import media_runtime
import transitions
import equalizer
import live_mixer
from style import Job,EXAMPLE

_LIBRARY = Path(__file__).resolve().parent/'library'
_ROOMS = {str(EXAMPLE/'studio/Hall.mp4'): EXAMPLE/'studio/Preview.mp4'}
for _name in ('room.mp4', 'cabin.mp4'):
    _ROOMS[str(_LIBRARY/'props'/_name)] = _LIBRARY/'proxies'/'props'/_name
_ROOMS.update({str(Path(original).resolve()): proxy for original, proxy in _ROOMS.items()})
_PROXY_DIRS = {}
for _folder in ('props', 'smoke', 'animals', 'breeze'):
    _src = _LIBRARY/_folder
    _PROXY_DIRS[_src] = _PROXY_DIRS[_src.resolve()] = _LIBRARY/'proxies'/_folder


def _current(source, small):
    try:
        return small.is_file() and small.stat().st_mtime_ns >= source.stat().st_mtime_ns
    except OSError:
        return False


def _prepare(project):
    """Resolve only the proxies used by this private playback snapshot."""
    project.pop('_prop_proxies', None)
    from media_tools import preview_for
    from PySide6.QtCore import QSettings
    proxies=QSettings().value('automaticProxies',True,type=bool)
    props = []
    for c in project['clips']:
        source = c.get('path')
        if source in _ROOMS and _current(Path(source), _ROOMS[source]):
            c['path'] = str(_ROOMS[source])
        elif proxies and source and c.get('track','').startswith('V') and not any(c.get(k) for k in ('scene','room','room3d','window')):
            small=preview_for(source)
            if small:c['path']=small
        if c.get('layer') == 'prop' and not c.get('hidden'):
            props.append(c)
    # Include action files selected by the behavior graph. A burn sequence
    # must use its full set of structural keyframes at every resolution.
    matches = {}
    for source in engine.source_paths({'clips': props}):
        path = Path(source)
        folder = _PROXY_DIRS.get(path.parent)
        if folder and path.suffix == '.mov' and not path.stem.endswith('-burn'):
            small = folder/path.name
            if _current(path, small):
                matches[str(path)] = str(small)
    if matches:
        project['_prop_proxies'] = matches
    return project


def preview(project):
    """Use local preview media only in a temporary viewer copy."""
    return _prepare(copy.deepcopy(project))


def _stamp(path):
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    except OSError:
        return None


def _snapshot(project):
    # Keep clip indices and total length, including any audio-only tail.
    # Do not copy a whole music queue or probe unrelated imported media.
    clips = []
    for c in project['clips']:
        if c.get('track', '').startswith('A'):
            c = {k: c[k] for k in ('track', 'start', 'duration') if k in c}
        elif 'volume' in c or 'muted' in c or 'eq' in c:
            # Gain edits on a video track do not affect the picture either.
            c = {k: v for k, v in c.items() if k not in ('volume', 'muted', 'eq')}
        clips.append(c)
    picture = {k: project[k] for k in ('width', 'height', 'fps', 'wind', 'color_grade', 'adjustments', 'atmosphere') if k in project}
    return copy.deepcopy(dict(picture, clips=clips))


class _StillCache:
    """Per-viewer LRU. Only the single active worker changes it."""
    def __init__(self):
        self.frames = OrderedDict()

    def read(self, job, project, t, draft=None):
        if job.cancel:
            return
        _prepare(project)
        paths = engine.source_paths(project)
        paths.update(project.get('_prop_proxies', {}).values())
        versions = frozenset((str(p), _stamp(Path(p).expanduser())) for p in paths)
        key = (t, json.dumps(project, default=os.fspath), versions)
        if job.cancel:
            return
        if key in self.frames:
            self.frames.move_to_end(key)
            return QImage(self.frames[key])
        # Offer an inexpensive layered frame before launching the full
        # graph. Only the main viewer opts in, and a cache hit skips it.
        if draft:
            try:
                draft(project, t)
            except (OSError, RuntimeError, KeyError, TypeError, ValueError):
                # The final render reports missing media and decoder errors.
                pass
            if job.cancel:
                return
        with tempfile.TemporaryDirectory() as d:
            name = str(Path(d)/'frame.jpg')
            engine.still(project, t, name, cancelled=lambda: job.cancel)
            if job.cancel:
                return
            image = QImage(name)
        if image.isNull():
            raise RuntimeError('Could not read the preview frame.')
        self.frames[key] = QImage(image)
        if len(self.frames) > 8:  # Up to eight 720p frames (~28 MiB)
            self.frames.popitem(last=False)
        return image


class Monitor(QWidget):
    frameChanged=Signal(QImage)
    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.frame=QImage()
    def draw(self,im):
        self.frame=im
        self.frameChanged.emit(im)
        self.update()
    def picture_rect(self):
        target=self.rect()
        target.setSize(self.frame.size().scaled(self.size(),Qt.KeepAspectRatio))
        target.moveCenter(self.rect().center())
        return target
    def paintEvent(self,event):
        p=QPainter(self)
        target=self.picture_rect()
        # Opaque playback already covers the picture. Clear only the bars
        # and retain the full matte for transparent layers and empty views.
        if self.frame.isNull() or self.frame.hasAlphaChannel():
            p.fillRect(self.rect(),'#0f1014')
        elif target!=self.rect():
            p.setClipRegion(QRegion(self.rect())-QRegion(target))
            p.fillRect(self.rect(),'#0f1014')
            p.setClipping(False)
        if not self.frame.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(target,self.frame)
        p.end()

class Transport(QObject):
    position=Signal(float)
    stopped=Signal()
    error=Signal(str)
    busyChanged=Signal(bool)
    draftReady=Signal(int,QImage)
    peaks=Signal(float,float)
    def __init__(self,screen,*,silent=False,realtime=False):
        super().__init__(screen)
        self.screen=screen
        self.silent=silent
        self.realtime=realtime
        self.generation=0
        self.timer=QTimer(self,interval=10)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        fmt=QAudioFormat()
        fmt.setSampleRate(48000)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.Int16)
        headless=silent or (QGuiApplication.platformName() in ("offscreen","minimal") and not os.environ.get("EMBERCUT_AUDIO_TEST"))
        device=None if headless else QMediaDevices.defaultAudioOutput()
        self.sink=None if not device or device.isNull() else QAudioSink(device,fmt,self)
        self.stream=None
        self.audition=QMediaPlayer(self)
        self.out=None if headless else QAudioOutput(self)
        self.audition.setAudioOutput(self.out)
        self.audition.errorOccurred.connect(lambda *_:self.error.emit(self.audition.errorString()))
        self.levels={}
        self.audition_entry=None
        self.trim=1.
        self.one=None
        self.request=None
        self.busy=False
        self.stills=_StillCache()
        self.draftReady.connect(self.show_draft, Qt.QueuedConnection)
        self.update_frame=QTimer(self,interval=42,singleShot=True)
        self.update_frame.timeout.connect(self.read_still)
        self.volume(.78)
    def volume(self,x):
        self.master=x
        if self.sink:self.sink.setVolume(x)
        self.set_trim(self.trim)
    def set_trim(self,trim):
        self.trim=trim
        if self.out:self.out.setVolume(min(1.,self.master*trim))
    def listen(self,path,*,entry=None,trim=None):
        current=self.audition.source().toLocalFile()
        # A queue can contain several independently mixed copies of one file.
        already=self.audition.isPlaying() and current==str(path) and entry is self.audition_entry
        self.stop()
        if path and not already:
            self.audition_entry=entry
            self.set_trim(self.levels.get(str(path),1.) if trim is None else trim)
            self.audition.setSource(QUrl.fromLocalFile(str(path)))
            self.audition.setPosition(0)
            self.audition.play()
    def _busy(self,value):
        if value!=self.busy:
            self.busy=value
            self.busyChanged.emit(value)
    def stop(self):
        self._reset()
        self._busy(False)
    def measure(self,data):
        if len(data)<4 or self.silent:return
        import numpy as np
        sample=np.frombuffer(data,dtype='<i2',count=len(data)//4*2).reshape(-1,2)
        left,right=np.max(np.abs(sample.astype(np.int32)),axis=0)/32768.
        self.peaks.emit(float(left),float(right))

    def _reset(self):
        self.audition_entry=None
        self.request=None
        self.generation+=1
        self.timer.stop()
        self.update_frame.stop()
        if self.one:self.one.cancel=True
        if self.stream:
            self.stream.cancel.set()
            self.destroyed.disconnect(self.stream.cancel.set)
            self.stream=None
            if self.sink:self.sink.reset()
        self.audition.stop()
    def seek(self,project,t):
        self._reset()
        if not project['clips']:
            self._busy(False)
            self.screen.draw(QImage())
            return
        # When revisiting a recent position, check for a hit immediately.
        # Only inspect the LRU while idle. The worker still validates both
        # the project and all file versions before it returns an image.
        recent = (not self.busy and self.one is None and
                  any(key[0] == t for key in self.stills.frames))
        self.request=(_snapshot(project),t,self.generation)
        if recent:
            self.read_still()
        else:
            self.update_frame.start()
        self._busy(True)
    @Slot(int,QImage)
    def show_draft(self,generation,image):
        if self.generation==generation and self.busy and self.stream is None:
            self.screen.draw(image)

    def read_still(self):
        # One active FFmpeg job and one replaceable request, even if an
        # older job is still unwinding during rapid scrubbing.
        if self.one is not None or self.request is None:return
        project,t,self.active_generation=self.request
        self.request=None
        cache=self.stills
        renderer=getattr(self.screen,'room_draft',None)
        if renderer:
            version=self.active_generation
            def draft(project,seconds):
                image=renderer(project,seconds)
                if image is not None and not image.isNull():
                    self.draftReady.emit(version,image)
        else:
            draft=None
        self.one=Job(lambda job:cache.read(job,project,t,draft))
        self.one.start(self._ready,self._failed)
    @Slot(object)
    def _ready(self,im):
        self._finish(im,None)
    @Slot(str)
    def _failed(self,message):
        self._finish(None,message)
    def _finish(self,im,message):
        self.one=None
        if self.active_generation==self.generation:
            self._busy(False)
            if self.active_generation!=self.generation:return
            if message:self.error.emit(message)
            elif im is not None:self.screen.draw(im)
        elif not self.update_frame.isActive():
            self.read_still()
    def play(self,project,start,*,solo=None):
        self._reset()
        self.start=start
        self.end=engine.length(project)
        self.rate=project['fps']
        self.stream=Stream(project,start,realtime=self.realtime,silent=self.silent)
        self.stream.solo=solo
        # A closing parent can destroy this viewer without calling stop().
        # Release the producer even when it is waiting on a full frame queue.
        self.destroyed.connect(self.stream.cancel.set)
        self.stream.start()
        self.cursor=0
        self.clock=None
        self.device=None
        self.played=0
        self.timer.start()
        self._busy(True)
    def set_eq(self,index,settings):
        if self.stream:
            equalizer.apply(self.stream.project['clips'][index],settings)
    def set_solo(self,index):
        if self.stream:self.stream.solo=index
    def tick(self):
        s=self.stream
        if not s:return
        if s.error:
            self.stop()
            self.error.emit(s.error)
            self.stopped.emit()
            return
        if self.clock is None:
            if not s.finished and (s.frames.qsize()<2 or (self.sink and s.ready_bytes()<6000 and s.frames.qsize()<7)):return
            self.clock=time.monotonic()
            self.audio_clock=False
            if self.sink:
                self.sink.setBufferSize(11520 if s.mixer else 24000)
                self.device=self.sink.start()
        elapsed=time.monotonic()-self.clock
        # Mix only what the device can accept now. FFmpeg can pre-decode a
        # scene without committing EQ decisions for buffered audio.
        try:
            if self.device:
                data=s.read_audio(self.sink.bytesFree())
                if data:
                    wrote=max(0,self.device.write(data))
                    self.measure(data[:wrote])
                    if wrote<len(data):s.pending[:0]=data[wrote:]
            elif s.mixer:
                data=s.read_audio(int(elapsed*48000)*4-self.played)
                self.measure(data)
                self.played+=len(data)
            else:s.pcm.clear()
        except Exception as exc:
            self.stop()
            self.error.emit(str(exc))
            self.stopped.emit()
            return
        if self.device:
            audio_time=self.sink.processedUSecs()/1e6
            if audio_time>0:self.audio_clock=True
            # Drive preview by played samples unless a device has stopped.
            if self.audio_clock and (not s.finished or s.ready_bytes() or elapsed<self.end-self.start+.25):
                elapsed=audio_time
        index=int(elapsed*self.rate)
        last=None
        while self.cursor<=index and not s.frames.empty():
            last=s.frames.get_nowait()
            self.cursor+=1
        if last is not None:
            self._busy(False)
            if self.stream is not s:return
            self.screen.draw(last)
            if self.stream is not s:return
            self.position.emit(min(self.end,self.start+(self.cursor-1)/self.rate))
            if self.stream is not s:return
        if s.finished and s.frames.empty() and (elapsed>=self.end-self.start or self.cursor==0):
            self.stop()
            self.stopped.emit()

class _RGBFrame:
    """Receive packed RGB straight into Qt-owned memory when rows align."""
    def __init__(self, w, h):
        self.w, self.h = w, h
        # Qt pads RGB888 rows to 32 bits. FFmpeg always packs them tightly.
        if (3*w) % 4:
            self.image = None
            self.data = memoryview(bytearray(w*h*3))
        else:
            self.image = QImage(w, h, QImage.Format_RGB888)
            self.data = self.image.bits()

    def finish(self):
        if self.image is not None:
            return self.image
        return QImage(self.data, self.w, self.h, 3*self.w, QImage.Format_RGB888).copy()


class Stream(threading.Thread):
    def __init__(self,project,start,live=None,*,realtime=False,duration=None,silent=False):
        super().__init__(daemon=True)
        self.project,self.pos=copy.deepcopy(project),start
        self.duration,self.silent=duration,silent
        self.live=live
        self.realtime=realtime
        self.stems=[]
        self.mixer=None
        self.solo=None
        self.static_reason=''
        self.pending=bytearray()
        self.flushed=False
        self.frames=queue.Queue(1 if live else 9)
        self.pcm=bytearray()
        self.cancel=threading.Event()
        self.error=''
        self.finished=False
    def curves(self):
        return [self.project['clips'][i].get('eq') for i in self.stems]
    def bounds(self):
        # Stop filter tails at the same sample as the export graph's trim.
        result=[]
        plan=transitions.Plan(self.project)
        for i in self.stems:
            c=self.project['clips'][i]
            if i in plan.audio:
                c,_=plan.sound(c,i,engine.probe(c['path'])['duration'])
            offset=c.get('start',0)-self.pos
            delay=round(max(0,offset)*engine.RATE)
            span=max(1,round((c['duration']+min(0,offset))*engine.RATE))
            result.append((delay,delay+span))
        return result
    def ready_bytes(self):
        if not self.mixer:return len(self.pending)+len(self.pcm)
        return len(self.pending)+len(self.pcm)//(2*len(self.stems))
    def read_audio(self,n):
        """Consume interleaved 10 ms source blocks at the output device's pace."""
        if n<=0:return b''
        if not self.mixer:
            take=max(0,n-len(self.pending))
            self.pending.extend(self.pcm[:take])
            del self.pcm[:take]
        else:
            block=len(self.stems)*live_mixer.BLOCK_BYTES
            solo=None if self.solo is None else (
                self.stems.index(self.solo) if self.solo in self.stems else -1)
            curves=self.curves()
            while len(self.pending)<n and len(self.pcm)>=block:
                data=bytes(self.pcm[:block])
                del self.pcm[:block]
                self.pending.extend(self.mixer.mix(data,curves,solo))
            if self.finished and not self.pcm and not self.flushed:
                self.pending.extend(self.mixer.flush())
                self.flushed=True
        out=bytes(self.pending[:n])
        del self.pending[:n]
        return out
    def _drain(self,child,audio,w,h):
        """Read both outputs concurrently. Windows selectors only support sockets."""
        def read(pipe):
            try:
                while not self.cancel.is_set():
                    if pipe is audio:
                        data=pipe.read1(131072)
                        if not data:return
                        self.pcm.extend(data)
                    else:
                        buf=_RGBFrame(w,h)
                        if pipe.readinto(buf.data)!=len(buf.data):return
                        frame=buf.finish()
                        while not self.cancel.is_set():
                            try:self.frames.put(frame,timeout=.10);break
                            except queue.Full:pass
            except Exception as exc:
                if not self.cancel.is_set():
                    self.error=str(exc)
                    self.cancel.set()

        readers=[]
        try:
            for pipe in (child.stdout,audio):
                if pipe is None:continue
                reader=threading.Thread(target=read,args=(pipe,),daemon=True)
                reader.start()
                readers.append(reader)
            for reader in readers:
                while reader.is_alive() and not self.cancel.is_set():
                    reader.join(.05)
            if not self.cancel.is_set():child.wait(timeout=3)
        finally:
            # Killing the writer releases any blocking reads, including a
            # partial video frame when scrubbing or closing the window.
            if child.poll() is None:
                self.cancel.set()
                child.kill()
            child.wait()
            for reader in readers:reader.join()
            child.stdout.close()

    def run(self):
        try:
            if self.cancel.is_set():return
            _prepare(self.project)
            if self.cancel.is_set():return
            with tempfile.TemporaryDirectory() as d, tempfile.TemporaryFile() as log:
                w,h=engine.dimensions(self.project)
                cmd=engine.command(self.project,d,start=self.pos,live=self.live,
                                   cancelled=self.cancel.is_set,
                                   duration=self.duration,audio=not self.silent,playback=True,
                                   stems=self.stems if self.realtime else None)
                if self.cancel.is_set():return
                if self.stems:
                    try:
                        self.mixer=live_mixer.LiveMixer(self.curves(),bounds=self.bounds())
                    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
                        # Keep ordinary timeline playback available on systems
                        # without a compiler or the FFmpeg development headers.
                        self.static_reason=str(exc)
                        playback=copy.deepcopy(self.project)
                        if self.solo is not None:
                            for i,c in enumerate(playback['clips']):
                                if i!=self.solo:c['muted']=True
                        cmd=engine.command(playback,d,start=self.pos,live=self.live,
                                           cancelled=self.cancel.is_set,duration=self.duration,playback=True)
                if self.cancel.is_set():return
                fmt='f32le' if self.mixer else 's16le'
                args=(cmd if self.silent else cmd[:-2])+[
                    '-pix_fmt','rgb24','-threads','2','-f','rawvideo','pipe:1']
                # FFmpeg runs with -nostdin, leaving descriptor 0 available
                # for a write-only PCM pipe. Standard handles survive Windows
                # process creation and stderr stays separate for diagnostics.
                if not self.silent:
                    args+=[*cmd[-2:],'-c:a','pcm_'+fmt,'-ar','48000','-ac','2','-f',fmt,'pipe:0']
                a,b=os.pipe()
                with os.fdopen(a,'rb') as audio:
                    with os.fdopen(b,'wb') as writer:
                        child=subprocess.Popen(args,cwd=d,stdin=writer,stdout=subprocess.PIPE,stderr=log,**media_runtime.CHILD)
                    self._drain(child,None if self.silent else audio,w,h)
                if not self.cancel.is_set() and child.returncode:
                    log.seek(0)
                    self.error=log.read().decode(errors='replace')[-1500:] or 'Playback failed'
        except engine.Cancelled:pass
        except Exception as e:self.error=str(e)
        finally:self.finished=True
