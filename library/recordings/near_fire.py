"""Make Close to the Fire from two uncompressed CC0 LaSonotheque recordings.

Run python3 near_fire.py /folder/with/wavs from this directory. Download the
24-bit WAV versions of the two source pages below as fireplace-3.wav and
fireplace-4.wav. Rebuild the catalog after regenerating the loop.
"""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parent
RATE = 48000
NAME = 'Close to the Fire'
SOURCES = {
    4: '9ac70d55d2a5d135aea3cb055fb2857f6664110b4df4044ca494192697e0a4ee',
    3: '7380e7dd9942acf261e5a28d66be8c95f4ad5641b6066a97772d8f9a3e65c51f',
}


def page(number):
    return f'https://lasonotheque.org/feu-de-cheminee-{number}-s{2852+number}.html'


def join(a, b, seconds):
    n = round(seconds*RATE)
    angle = np.linspace(0, np.pi/2, n, dtype='f')[:, None]
    blend = a[-n:]*np.cos(angle) + b[:n]*np.sin(angle)
    return np.concatenate((a[:-n], blend, b[n:]))


def recording(folder, number):
    path = folder/f'fireplace-{number}.wav'
    if hashlib.sha256(path.read_bytes()).hexdigest() != SOURCES[number]:
        raise ValueError(f'Unexpected source {path}')
    filters = 'highpass=f=40,treble=f=6800:t=q:w=0.707:g=-2.5'
    if number == 4:
        filters += ',equalizer=f=145:t=q:w=1.3:g=-2'
    data = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path, '-af', filters,
                                    '-f', 'f32le', '-'])
    x = np.frombuffer(data, '<f4').reshape(-1, 2)
    if number == 3:
        # Leave out the overloaded snaps without gating the fire between them.
        for t in (138.082, 112.894, 52.975, 47.123, 21.535):
            x = join(x[:round((t-.06)*RATE)], x[round((t+.16)*RATE):], .08)
        x = x[5*RATE:179*RATE]
    else:
        x = x[round(.7*RATE):round(78.7*RATE)]
    # Match the underlying flame rather than the loudest pop. First control
    # short stereo transients, retaining differences in how the wood snaps.
    x = x.copy()
    x /= np.median(np.sqrt(np.mean(x.reshape(-1, 960, 2)**2, axis=(1, 2))))
    peaks = np.max(abs(x.reshape(-1, 48, 2)), axis=(1, 2))
    excess = np.maximum(0, 20*np.log10(np.maximum(peaks, 1))-14)*.88
    envelope = excess.copy()
    for step in range(1, 5):
        envelope[:-step] = np.maximum(envelope[:-step], excess[step:]*(1-step/5))
    for step in range(1, 36):
        envelope[step:] = np.maximum(envelope[step:], excess[:-step]*((36-step)/36)**2)
    blocks = x.reshape(-1,48,2)
    ramp = np.linspace(0,1,48,dtype='f')
    edges = np.maximum(np.r_[envelope[0],envelope], np.r_[envelope,envelope[-1]])
    blocks *= (10**(-(edges[:-1,None]+np.diff(edges)[:,None]*ramp)/20))[:,:,None]
    return x


def measure(path, inputs=()):
    result = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', *inputs, '-i', path,
                             '-af', 'ebur128=peak=true:framelog=verbose', '-f', 'null', '-'],
                            capture_output=True, text=True, check=True)
    summary = result.stderr.split('Summary:')[-1]
    return (float(re.search(r'I:\s+([-\d.]+) LUFS', summary)[1]),
            float(re.search(r'Peak:\s+([-\d.]+) dBFS', summary)[1]))


def build(folder):
    x = join(recording(folder, 4), recording(folder, 3), 6)
    # Rotate the overlap to finish on the sample immediately before the start.
    x = join(x, x[:6*RATE], 6)[6*RATE:]
    assert len(x) == RATE*240 and np.isfinite(x).all()
    dest = ROOT/'close-to-the-fire.flac'
    pcm = ['-f', 'f32le', '-ar', str(RATE), '-ac', '2']
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        raw = Path(temp)/'loop.raw'
        x.tofile(raw)
        level, peak = measure(raw, pcm)
        gain = min(-22-level, -3-peak)
        out = Path(temp)/dest.name
        subprocess.run(['ffmpeg', '-v', 'error', *pcm, '-i', raw, '-af',
                        f'volume={gain:.2f}dB,aresample=osf=s32:output_sample_bits=24:dither_method=triangular',
                        '-c:a', 'flac', '-bits_per_raw_sample', '24', '-metadata', 'title='+NAME,
                        '-metadata', 'artist=Joseph Sardin', '-metadata', 'copyright=CC0 1.0',
                        '-metadata', 'source='+page(4), out], check=True)
        level, peak = measure(out)
        print(NAME,level,'LUFS',peak,'dBTP')
        assert -24 <= level <= -21 and peak <= -2.8
        out.replace(dest)
    row = dict(name=NAME,kind='Fire',genre='Stereo wood crackle',file='recordings/'+dest.name,
               duration=240,artist='Joseph Sardin',license='CC0 1.0',
               license_url='https://creativecommons.org/publicdomain/zero/1.0/',
               source=page(4),original_title='Feu de cheminée #4 and #3',
               notes='Two indoor fires from LaSonotheque, recorded with Neumann KM184 microphones. '
                     'From the original 24-bit WAVs. Overloaded snaps removed, brief peaks softened '
                     'in stereo and the takes joined with six-second crossfades. Second source '+page(3),
               sources=[dict(source=page(n),sha256=h) for n,h in SOURCES.items()],
               loudness_lufs=level,true_peak_dbtp=peak,sample_rate=RATE,channels=2)
    (ROOT/'close-up.json').write_text(json.dumps([row],indent=2,ensure_ascii=False)+'\n')


if __name__ == '__main__':
    build(Path(sys.argv[1]))
