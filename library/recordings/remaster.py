"""Rebuild three alternate fireplace mixes from the installed CC0 loops.

Run python3 recordings/remaster.py from the library directory.
The six source files and their manifest remain unchanged.
"""
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
FF = ['ffmpeg', '-hide_banner', '-nostdin', '-nostats', '-xerror']
METER = 'ebur128=peak=true:framelog=verbose'
MIXES = [
    ('aachen-fireside', 'Quiet Hearth', 'Soft living room fire',
     'equalizer=f=200:t=q:w=40:g=-19,treble=f=4500:g=-3',
     'A narrow 200 Hz cut reduces room hum. A gentle 3 dB shelf above 4.5 kHz softens sharp sparks.'),
    ('log-cabin-fire', 'Cabin Embers', 'Binaural ember crackle',
     'highpass=f=45,bass=f=100:g=-3',
     'A 45 Hz high-pass filter and a 3 dB low shelf at 100 Hz reduce rumble beneath the crackles.'),
    ('brick-hearth', 'Rolling Flame', 'Deep brick fireplace',
     'bandreject=f=10999:t=h:w=22,bandreject=f=11059:t=h:w=22,equalizer=f=70:t=q:w=2:g=-3',
     'Notches at 10,999 and 11,059 Hz remove two whistles. A 3 dB cut at 70 Hz softens the low resonance.'),
]


def measure(inputs, graph):
    result = sp.run(FF + inputs + ['-filter_complex', graph + ',' + METER, '-f', 'null', '-'],
                    stderr=sp.PIPE, text=True, check=True)
    summary = result.stderr.split('Summary:')[-1]
    return tuple(float(re.search(key + r':\s+(-?[\d.]+)', summary)[1]) for key in ('I', 'Peak'))


def check(path, length):
    info = json.loads(sp.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', path]))
    stream, = info['streams']
    assert stream['codec_name'] == 'flac' and stream['channels'] == 2
    assert int(stream['sample_rate']) == 48000 and int(stream['bits_per_raw_sample']) == 24
    assert int(stream['duration_ts']) == length * 48000
    loudness, peak = measure(['-i', path], '[0:a]anull')
    assert -24 <= loudness <= -21.5 and peak < -2, (loudness, peak)
    edges = []
    for start in [length - .1, 0]:
        raw = sp.check_output(FF + ['-v', 'error', '-ss', str(start), '-i', path,
                                    '-t', '0.1', '-f', 'f32le', '-'])
        edges.append(np.frombuffer(raw, '<f4').reshape(4800, 2))
    delta = np.diff(np.concatenate(edges), axis=0)
    seam = np.max(np.abs(delta[4799]) / np.sqrt(np.mean(delta**2, axis=0)))
    assert seam < 6, seam
    print(f'{path.name}  {length}s  {loudness:.1f} LUFS  {peak:.1f} dBTP  seam {seam:.2f} × RMS')
    return loudness, peak


def remaster(source, record, title, genre, filters, note):
    length = record['duration']
    # Process the last three seconds first so filter state is continuous at the wrap.
    inputs = ['-ss', str(length - 3), '-i', source, '-i', source]
    graph = ('[0:a][1:a]concat=n=2:v=0:a=1,aformat=sample_fmts=dbl,' + filters +
             ',atrim=start_sample=144000,asetpts=N/SR/TB')
    loudness, peak = measure(inputs, graph)
    # A single gain for the entire loop preserves the original movement and stereo image.
    gain = min(-22 - loudness, -2.4 - peak)
    filename = title.lower().replace(' ', '-') + '.flac'
    final = graph + f',volume={gain:.2f}dB:precision=double,aresample=osf=s32:output_sample_bits=24:dither_method=triangular_hp'
    with TemporaryDirectory(dir=HERE) as work:
        path = Path(work) / filename
        sp.run(FF + ['-v', 'error'] + inputs + ['-filter_complex', final,
               '-c:a', 'flac', '-sample_fmt', 's32', '-bits_per_raw_sample', '24',
               '-metadata', 'title=' + title, '-metadata', 'artist=' + record['artist'],
               '-metadata', 'copyright=CC0 1.0 Universal', '-metadata', 'source=' + record['source'],
               path], check=True)
        measured, true_peak = check(path, length)
        path.replace(HERE / filename)
    notes = (f"Remastered from {record['name']} by {record['artist']}. {note} "
             f"Fixed gain of {gain:+.1f} dB. The original loop timing is preserved.")
    return dict(record, name=title, genre=genre, file='recordings/' + filename,
                notes=notes, loudness_lufs=measured, true_peak_dbtp=true_peak)


if __name__ == '__main__':
    sources = {Path(r['file']).stem: r for r in json.loads((HERE / 'index.json').read_text())}
    rows = [remaster(HERE / (stem + '.flac'), sources[stem], *args) for stem, *args in MIXES]
    (HERE / 'remasters.json').write_text(json.dumps(rows, indent=2, ensure_ascii=False) + '\n')
