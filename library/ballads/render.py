"""Run python3 render.py to build missing Fireside Ballads masters and index.json."""
import json
from pathlib import Path
import re
import subprocess as sp
import tempfile

from scores import pieces, perform

ROOT = Path(__file__).resolve().parent
ALBUM = "Fireside Ballads"


def measure(inputs):
    # Run EBU R128 on the source and on the encoded file. Keep true-peak headroom.
    result = sp.run(['ffmpeg', '-hide_banner', '-nostats', *inputs, '-af',
                     'ebur128=peak=true:framelog=verbose', '-f', 'null', '-'],
                    stderr=sp.PIPE, text=True, check=True)
    summary = result.stderr.split('Summary:')[-1]
    return (float(re.search(r'I:\s+(-?[.\d]+) LUFS', summary)[1]),
            float(re.search(r'Peak:\s+(-?[.\d]+) dBFS', summary)[1]))


def build():
    entries = []
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        compiler = Path(folder) / 'ensemble'
        raw = Path(folder) / 'song.f32'
        inputs = ['-f', 'f32le', '-ar', '48000', '-ac', '2', '-i', raw]
        for name, genre, seconds, trim, notes, song in pieces:
            duration = seconds - trim
            dest = ROOT / (name.lower().replace(' ', '-') + '.flac')
            if not dest.exists():
                if not compiler.exists():
                    sp.run(['c++', '-O3', '-std=c++17', ROOT.parent / 'source/ensemble.cpp',
                            '-o', compiler], check=True)
                print('Performing', name, flush=True)
                score = perform(song(seconds))
                with raw.open('wb') as out:
                    sp.run([compiler], input=score.encode(), stdout=out, check=True)
                if raw.stat().st_size != seconds * 48000 * 8:
                    raise ValueError('Incorrect PCM length')
                loudness, peak = measure(inputs)
                gain = min(-20 - loudness, -2 - peak)
                tmp = Path(folder) / dest.name
                sp.run(['ffmpeg', '-v', 'error', *inputs, '-t', str(duration), '-af',
                        f'volume={gain:.2f}dB,aresample=osf=s32:output_sample_bits=24:dither_method=triangular',
                        '-c:a', 'flac', '-bits_per_raw_sample', '24', '-metadata', 'title='+name,
                        '-metadata', 'artist=Embercut', '-metadata', 'album='+ALBUM,
                        '-metadata', 'genre='+genre, tmp], check=True)
                raw.unlink()
                tmp.replace(dest)
            loudness, peak = measure(['-i', dest])
            print(name, duration, 's', loudness, 'LUFS', peak, 'dBTP', flush=True)
            if peak > -1.5 or not -24 <= loudness <= -19:
                raise ValueError(f'Check levels for {name}')
            entries.append(dict(name=name, kind='Music', genre=genre, duration=duration,
                                file='ballads/'+dest.name, artist='Embercut', album=ALBUM,
                                license='Embercut Originals', source='ballads/scores.py',
                                notes=notes, lufs=loudness, true_peak_dbtp=peak))
    (ROOT / 'index.json').write_text(json.dumps(entries, indent=2, ensure_ascii=False)+'\n')


if __name__ == '__main__':
    build()
