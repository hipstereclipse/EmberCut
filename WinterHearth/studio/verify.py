from pathlib import Path
import subprocess as sp
import numpy as np
movie=str(Path(__file__).resolve().parents[1]/'Winter-Hearth-12h.mp4')
def get(t):
    out=sp.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',movie,'-frames:v','12','-filter:v','scale=960:540','-pix_fmt','rgb24','-f','rawvideo','-'])
    return np.frombuffer(out,np.uint8).reshape(-1,540,960,3)
samples=get(0)
for k in (48,192,21600,43008,43152):
    assert np.array_equal(get(k),samples)
for t in (47.75,191.75,21599.75,43199.5):
    a=get(t).astype(np.float32)
    assert a.shape[0]==12
    print(t, 'adjacent differences',np.abs(np.diff(a,axis=0)).mean(axis=(1,2,3)))
    if t!=43199.5: assert np.array_equal(a[6:],samples[:6])
sp.run(['ffmpeg','-v','error','-xerror','-sseof','-1','-i',movie,'-f','null','-'],check=True)
print('Decoded end and verified repeated frames.')
