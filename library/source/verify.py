"""Decode and validate every track against its catalog entry."""
import argparse
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from catalog import ROOT, catalog

def check(job):
    i,t=job
    f=ROOT/t['file']
    stream=json.loads(subprocess.check_output([
        'ffprobe','-v','error','-show_streams','-of','json',str(f)
    ]))['streams'][0]
    assert stream['codec_name']=='flac' and stream['channels']==2
    assert int(stream['sample_rate'])==48000 and int(stream['bits_per_raw_sample'])==24
    assert stream['duration_ts']==48000*t['duration']
    # A decoded cycle must have no clipped samples or banks of silent padding.
    data=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-threads','1',
        '-i',str(f),'-f','f32le','-'])
    x=np.frombuffer(data,'<f4').reshape(-1,2)
    assert x.shape==(48000*t['duration'],2)
    digest=hashlib.sha256(data).hexdigest()
    peak=np.max(np.abs(x))
    rms=np.sqrt(np.mean(x**2,axis=0))
    assert .017<peak<.69 and .001<min(rms)
    if t['kind']=='Effects':
        assert 1<=t['duration']<=6 and 0.08<peak<0.60, t['name']
        assert np.all(x[[0,-1]]==0), t['name']
        assert np.max(np.abs(x[-96:]))<.003, t['name']
        blocks=np.sqrt(np.mean(x.reshape(-1,2400,2)**2,axis=(1,2)))
        assert .025<max(blocks)<.17, t['name']
        return digest,0.,float(20*np.log10(peak)),float(20*np.log10(rms[0]/rms[1])),t['name']
    assert np.any(x[0]!=0) and np.any(x[-1]!=0)
    y=np.concatenate((x[-4800:],x[:4800]))
    steps=np.abs(np.diff(y,axis=0))
    step=steps[4799]
    local=np.sqrt(np.mean(steps**2,axis=0))
    seam=np.max(step/np.maximum(.0001,local))
    assert seam<7.,(t['name'],seam)
    return digest,float(seam),float(20*np.log10(peak)),float(20*np.log10(rms[0]/rms[1])),t['name']

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-j',type=int,default=3)
    args=parser.parse_args()
    index=json.loads((ROOT/'originals.json').read_text())
    assert index==catalog()
    assert len({i['file'] for i in index})==len(index)
    assert len({i['name'] for i in index})==len(index)
    assert all(t['kind'] in {'Fire','Wind','Music','Ambience','Effects'} for t in index)
    n_effects=sum(t['kind']=='Effects' for t in index)
    print(f"{len(index)-n_effects} loops and {n_effects} one-shot effects")
    with ThreadPoolExecutor(max_workers=args.j) as executor:
        results=list(executor.map(check,enumerate(index)))
    assert len({r[0] for r in results})==len(index)
    print(f"{len(index)} distinct stereo files • {sum(i['duration'] for i in index)} seconds")
    print(f"Maximum sample peak {max(r[2] for r in results):.2f} dBFS")
    print('Largest boundary step relative to local RMS sample steps')
    for _,step,pk,lr,name in sorted(results,key=lambda r:-r[1])[:5]:
        print(f'{step:.2f} × RMS • {name}')
    print('Largest difference in average channel levels')
    for _,step,pk,lr,name in sorted(results,key=lambda r:-abs(r[3]))[:4]:
        print(f'{lr:+.2f} dB • {name}')
