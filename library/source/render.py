"""Rebuild selected 48 kHz stereo FLAC assets, or the entire collection."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import numpy as np
from catalog import ROOT, catalog, music, ambience

HERE=Path(__file__).resolve().parent
RATE=48000

def k_loudness(x):
    # K-weighted stereo loudness. Tracks have no silence to gate.
    z=np.exp(-2j*np.pi*np.fft.rfftfreq(4800))
    shelf=(1.53512485958697-2.69169618940638*z+1.19839281085285*z**2)/(1-1.69065929318241*z+.73248077421585*z**2)
    roll=(1-2*z+z**2)/(1-1.99004745483398*z+.99007225036621*z**2)
    w=2*np.abs(shelf*roll)**2/4800**2
    w[-1]*=.5
    fft=np.fft.rfft(x.T.reshape(-1,4800))
    return 10*np.log10(2*np.mean(np.sum(np.abs(fft)**2*w,axis=1)))-.691

def master(x,target,i):
    x=x.astype(np.float64)
    x-=x.mean(axis=0)
    # Bring strongly asymmetric arrangements within 1.2 dB over a full loop.
    rms=np.sqrt(np.mean(x*x,axis=0))
    difference=20*np.log10(rms[0]/rms[1])
    trim=(difference-np.clip(difference,-1.2,1.2))/40
    x*=np.array([10**-trim,10**trim])
    x*=10**((target-k_loudness(x))/20)
    # Circular stereo-linked lookahead limiting. Limiter envelope starts
    # lowering 5 ms before a peak and releases gently over 110 ms.
    peaks=np.max(np.abs(x).reshape(-1,240,2),axis=(1,2))
    limit=np.maximum(0,1-.686/np.maximum(peaks,.0001))
    envelope=np.maximum(limit,np.roll(limit,1))
    for k in range(1,23):
        envelope=np.maximum(envelope,np.roll(limit,k+1)*(1-k/22)**2)
    gain=np.interp(np.arange(len(x),dtype=float)/240,np.arange(len(envelope)+1),np.r_[envelope,envelope[0]])
    x*=1-gain[:,None]
    assert np.max(np.abs(x))<.687
    print(f"{i:02d} • {k_loudness(x):.2f} LUFS • {20*np.log10(np.max(np.abs(x))):.2f} dBFS",flush=True)
    # TPDF dither to 24-bit PCM, left justified for FFmpeg.
    rng=np.random.default_rng(i)
    x=x*8388607+rng.random(x.shape)-rng.random(x.shape)
    return np.rint(x).astype('<i4') << 8

def master_effect(x,i):
    # Match active material rather than using padded length as the divisor.
    # One-shots preserve intentional panning and start and end at zero.
    x=x.astype(np.float64)
    peak=np.max(np.abs(x))
    focus=np.sqrt(np.max(np.mean(x.reshape(-1,2400,2)**2,axis=(1,2))))
    ceiling,target=(.42,.128) if 24<=i<34 else (.589,.159)
    x*=min(ceiling/peak,target/focus)
    rng=np.random.default_rng(41413+i)
    x=x*8388607+rng.random(x.shape)-rng.random(x.shape)
    x[0]=x[-1]=0
    return np.rint(x).astype('<i4') << 8

def render(job):
    i,track=job
    dst=ROOT/track['file']
    if dst.exists() and not args.replace:
        return
    dst.parent.mkdir(exist_ok=True)
    if i < 18:
        data=sp.check_output([work/'weather', str(i)])
    elif track['kind']=='Effects':
        from effects import render_effect
        effect_index=i-18-len(music)-len(ambience)
        data=render_effect(effect_index,track['duration']).tobytes()
    elif track['kind']=='Ambience':
        from ambience import environment
        data=environment(i-18-len(music)).tobytes()
    else:
        from score import score
        data=sp.check_output([work/'ensemble'],input=score(i-18,track['duration']).encode())
    wave=np.frombuffer(data,'<f4').reshape(-1,2)
    assert len(wave)==RATE*track["duration"] and np.isfinite(wave).all()
    if track['kind']=='Effects':
        x=master_effect(wave,effect_index)
    else:
        x=master(wave,{'Wind':-25,'Ambience':-24,'Fire':-22,'Music':-18}[track['kind']],i)
    tmp=work/dst.name
    sp.run(['ffmpeg','-v','error','-threads','1','-f','s32le','-ar',str(RATE),'-ac','2','-i','-',
            '-c:a','flac','-compression_level','5','-metadata','title='+track['name'],
            '-metadata','genre='+track['genre'],'-metadata','album=Embercut Originals',
            '-metadata','artist=Embercut',str(tmp)],input=x.tobytes(),check=True)
    os.replace(tmp,dst)
    print(f"{i:02d} • {track['name']}",flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tracks',nargs='*',type=int,help='Zero-based track indices')
    parser.add_argument('-j',type=int,default=3,help='Parallel builds')
    parser.add_argument('--replace',action='store_true',help='Regenerate existing clips')
    args=parser.parse_args()
    listing=catalog()
    tasks=[(i,track) for i,track in enumerate(listing) if not args.tracks or i in args.tracks]
    with TemporaryDirectory(dir=HERE) as folder:
        work=Path(folder)
        for program in sorted({'weather' if i<18 else 'ensemble' for i,t in tasks if t['kind'] in ('Fire','Wind','Music')}):
            sp.run(['c++','-std=c++17','-O3',str(HERE/f'{program}.cpp'),'-o',str(work/program)],check=True)
        with ThreadPoolExecutor(max_workers=args.j) as pool:
            list(pool.map(render,tasks))
    (ROOT/'originals.json').write_text(json.dumps(listing,indent=2)+'\n')
