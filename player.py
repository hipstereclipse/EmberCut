"""Local FFmpeg transport with independent bounded RGB and PCM pipes."""
import os, subprocess, selectors, tempfile, time, threading, queue, copy
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QTimer, QObject, QUrl
from PySide6.QtGui import QImage, QPixmap, QPainter, QGuiApplication
from PySide6.QtWidgets import QWidget, QSizePolicy
from PySide6.QtMultimedia import QAudioSink, QAudioFormat, QMediaDevices, QMediaPlayer, QAudioOutput
import engine
import transitions
import equalizer
import live_mixer
from style import Job,EXAMPLE

def preview(project):
    """Use local preview media only in a temporary viewer copy."""
    project=copy.deepcopy(project)
    project.pop('_prop_proxies',None)
    library=Path(__file__).resolve().parent/'library'
    def current(source,small):
        try:
            return small.is_file() and small.stat().st_mtime_ns>=source.stat().st_mtime_ns
        except OSError:
            return False
    rooms={str(EXAMPLE/'studio/Hall.mp4'):EXAMPLE/'studio/Preview.mp4'}
    for name in ('room.mp4','cabin.mp4'):
        rooms[str(library/'props'/name)]=library/'proxies'/'props'/name
    rooms.update({str(Path(original).resolve()):proxy for original,proxy in rooms.items()})
    for c in project['clips']:
        source=c.get('path')
        if source in rooms and current(Path(source),rooms[source]):
            c['path']=str(rooms[source])
    if any(c.get('layer')=='prop' for c in project['clips']):
        # The behavior graph selects individual action files after this
        # copy is made. Leave clip paths intact and match resolved assets.
        matches={}
        for folder in ('props','smoke','animals','breeze'):
            for small in (library/'proxies'/folder).glob('*.mov'):
                source=library/folder/small.name
                if small.stem.endswith('-burn'):continue
                if current(source,small):
                    matches[str(source)]=matches[str(source.resolve())]=str(small)
        if matches:project['_prop_proxies']=matches
    return project

class Monitor(QWidget):
    frameChanged=Signal(QImage)
    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.frame=QImage()
    def draw(self,im):
        self.frame=im
        self.frameChanged.emit(im)
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),'#0f1014')
        if not self.frame.isNull():
            s=self.frame.size().scaled(self.size(),Qt.KeepAspectRatio)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage((self.width()-s.width())//2,(self.height()-s.height())//2,
                        self.frame.scaled(s,Qt.IgnoreAspectRatio,Qt.SmoothTransformation))
        p.end()

class Transport(QObject):
    position=Signal(float)
    stopped=Signal()
    error=Signal(str)
    def __init__(self,screen,*,silent=False,realtime=False):
        super().__init__(screen)
        self.screen=screen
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
        self.update_frame=QTimer(self,interval=90,singleShot=True)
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
    def stop(self):
        self.audition_entry=None
        self.generation+=1
        self.timer.stop()
        self.update_frame.stop()
        if self.one:self.one.cancel=True
        if self.stream:self.stream.cancel.set()
        self.stream=None
        if self.sink:self.sink.reset()
        self.audition.stop()
    def seek(self,project,t):
        self.stop()
        if not project['clips']:
            self.screen.draw(QImage())
            return
        self.request=(preview(project),t,self.generation)
        self.update_frame.start()
    def read_still(self):
        project,t,n=self.request
        def get(job):
            with tempfile.TemporaryDirectory() as d:
                name=str(Path(d)/'frame.jpg')
                engine.still(project,t,name,cancelled=lambda:job.cancel)
                return QImage(name)
        self.one=Job(get).start(lambda im:self.screen.draw(im) if n==self.generation else None,
            lambda msg:self.error.emit(msg) if n==self.generation else None)
    def play(self,project,start,*,solo=None):
        self.stop()
        self.start=start
        self.end=engine.length(project)
        self.rate=project['fps']
        self.stream=Stream(project,start,realtime=self.realtime)
        self.stream.solo=solo
        self.stream.start()
        self.cursor=0
        self.clock=None
        self.device=None
        self.played=0
        self.timer.start()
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
                    if wrote<len(data):s.pending[:0]=data[wrote:]
            elif s.mixer:
                self.played+=len(s.read_audio(int(elapsed*48000)*4-self.played))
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
            self.screen.draw(last)
            self.position.emit(min(self.end,self.start+(self.cursor-1)/self.rate))
            if self.stream is not s:return
        if s.finished and s.frames.empty() and (elapsed>=self.end-self.start or self.cursor==0):
            self.stop()
            self.stopped.emit()

class Stream(threading.Thread):
    def __init__(self,project,start,live=None,*,realtime=False,duration=None,silent=False):
        super().__init__(daemon=True)
        self.project,self.pos=preview(project),start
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
    def run(self):
        try:
            with tempfile.TemporaryDirectory() as d, tempfile.TemporaryFile() as log:
                w,h=engine.dimensions(self.project)
                size=w*h*3
                cmd=engine.command(self.project,d,start=self.pos,live=self.live,
                                   duration=self.duration,audio=not self.silent,playback=True,
                                   stems=self.stems if self.realtime else None)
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
                        cmd=engine.command(playback,d,start=self.pos,live=self.live,duration=self.duration,playback=True)
                fmt='f32le' if self.mixer else 's16le'
                a,b=os.pipe()
                try:
                    # Keep the two outputs mapped separately. The timeline graph
                    # guarantees a silent stereo stream even in picture-only edits.
                    args=(cmd if self.silent else cmd[:-2])+[
                        '-pix_fmt','rgb24','-threads','2','-f','rawvideo','pipe:1']
                    if not self.silent:
                        args+=[*cmd[-2:],'-c:a','pcm_'+fmt,'-ar','48000','-ac','2','-f',fmt,f'pipe:{b}']
                    child=subprocess.Popen(args,cwd=d,stdout=subprocess.PIPE,stderr=log,pass_fds=(b,))
                finally:
                    os.close(b)
                try:
                    buf=bytearray()
                    with selectors.DefaultSelector() as sel:
                        sel.register(a,selectors.EVENT_READ)
                        sel.register(child.stdout,selectors.EVENT_READ)
                        while sel.get_map() and not self.cancel.is_set():
                            for key,_ in sel.select(.10):
                                data=os.read(key.fd,131072)
                                if not data:sel.unregister(key.fd)
                                elif key.fd==a:self.pcm.extend(data)
                                else:
                                    buf.extend(data)
                                    if len(buf)>=size:
                                        frame=QImage(bytes(buf[:size]),w,h,3*w,QImage.Format_RGB888).copy()
                                        del buf[:size]
                                        while not self.cancel.is_set():
                                            try:self.frames.put(frame,timeout=.10);break
                                            except queue.Full:pass
                    if not self.cancel.is_set() and child.wait(timeout=3):
                        log.seek(0)
                        self.error=log.read().decode(errors='replace')[-1500:] or 'Playback failed'
                finally:
                    if child.poll() is None:child.kill()
                    child.wait()
                    child.stdout.close()
                    os.close(a)
        except Exception as e:self.error=str(e)
        finally:self.finished=True
