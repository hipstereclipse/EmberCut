"""Build continuous themed sets from local CC0 Free Music Archive downloads.

Run with a directory of the original album snapshots and MP3s as documented
in index.json. Each piece is used once. Never stretch or repeat a source.
"""
import concurrent.futures as cf
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess as sp
import sys

DEST = Path(__file__).resolve().parent
SETS = [
    ('winter-carols', 'Hearthside Carols', 'Christmas · Lo-fi', 'a-lo-fi-christmas-special', [1,2,4,3],
     'Carols over mellow piano and soft beats. Holidays, jazz, snowfall.'),
    ('glen', 'Across the Glen', 'Medieval · Folk', 'public-domain-1', [1,5],
     'Celtic woodwinds and plucked strings into a brisk medieval dance. Fantasy, tavern, castle.'),
    ('coffee', 'Coffee & Vinyl', 'Jazz · Lo-fi', 'lo-fi-and-chill', [8,20,7],
     'Syncopated keys, bass, guitar and brushed textures. Cafe, study, morning.'),
    ('autumn', 'October Windows', 'Chillhop', 'lo-fi-and-chill', [19,21,26],
     'A hazy downtempo set for reading, rain and late autumn. Lo-fi beats.'),
    ('night', 'Night Study', 'Lo-fi beats', 'lo-fi-and-chill', [32,1,30],
     'Warm synths with a relaxed hip-hop pulse. Study, focus, jazz.'),
    ('neon-carols', 'Neon December', 'Christmas · Synthwave', 'a-synth-wave-christmas-special', [2,5,4,3],
     'Christmas standards with electronic drums and 80s synths. Holiday night drive.'),
]
def build(record):
    slug,name,genre,album,selection,notes=record
    page=(src/(album+'.html')).read_text()
    assert 'https://creativecommons.org/publicdomain/zero/1.0/' in page and 'CC0 1.0 Universal' in page
    songs=[json.loads(html.unescape(s)) for s in re.findall("data-track-info='(.*?)'",page)]
    tracks=[]
    args=['ffmpeg','-nostdin','-v','error','-y','-filter_complex_threads','2']
    chains=[]
    for i,n in enumerate(selection):
        data=songs[n-1]
        file=src/f'{album}-{n}.mp3'
        args+=['-i',str(file)]
        measure=sp.run(['ffmpeg','-nostdin','-nostats','-i',str(file),'-af',
            'ebur128=peak=true:framelog=verbose','-f','null','-'],capture_output=True,text=True,check=True).stderr
        lu=float(re.search(r'I:\s+(-?[.\d]+) LUFS',measure)[1])
        tp=float(re.search(r'Peak:\s+(-?[.\d]+) dBFS',measure)[1])
        gain=round(min(-19.5-lu,-1.8-tp),1)
        tracks.append(dict(title=data['title'],source=data['url'],original=data['fileUrl'],
                        sha256=hashlib.sha256(file.read_bytes()).hexdigest(),gain_db=gain))
        chains.append(f'[{i}:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={gain}dB[s{i}]')
        if i:
            prev='s0' if i==1 else f'm{i-1}'
            chains.append(f'[{prev}][s{i}]acrossfade=d=2:c1=qsin:c2=qsin[m{i}]')
    artist=data['artistName']
    out=DEST/(slug+'.flac')
    sp.run(args+['-filter_complex',';'.join(chains),'-map',f'[m{i}]','-map_metadata','-1',
        '-metadata','title='+name,'-metadata','artist='+artist,'-metadata','license=CC0 1.0',
        '-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(out)],check=True)
    seconds=float(sp.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(out)]))
    print(name,seconds,flush=True)
    return dict(name=name,kind='Music',genre=genre,duration=seconds,file='sets/'+out.name,
        artist=artist,license='CC0 1.0',source=data['url'].rsplit('/',2)[0]+'/',notes=notes,
        album=data['albumTitle'],tracks=tracks)

if __name__=='__main__':
    src=Path(sys.argv[1])
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        catalog=list(pool.map(build,SETS))
    (DEST/'index.json').write_text(json.dumps(catalog,indent=2,ensure_ascii=False)+'\n')
