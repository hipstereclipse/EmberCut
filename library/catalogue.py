"""Assemble the searchable shipping catalog from the local collection manifests."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parent

def load(source):
    return json.loads((ROOT/source).read_text())

def assemble():
    originals=load('originals.json')
    retained=[dict(r,artist='Embercut',license='Embercut Originals') for r in originals if r['kind'] not in ('Music','Fire')]
    remasters=load('recordings/remasters.json')
    close=load('recordings/close-up.json')
    fires=[remasters[0],*close,*remasters[1:],*load('recordings/index.json')]
    sets=load('sets/index.json')
    concert=load('concert/index.json')
    ambient=load('atmospheres/index.json')
    journeys=load('journeys/index.json')
    ballads=load('ballads/index.json')
    soundscapes=load('soundscapes/index.json')
    for r in ambient+journeys:
        # Preserve the original MP3s. Apply the same trim when previewing, mixing or rendering.
        db=min(-20-r['lufs'],-2-r['peak_dbfs'])
        r.update(level=round(10**(db/20),6),duration=r.get('decoded_duration',r['duration']))
    # Expose a selection of styles at the top without duplicating any tracks.
    featured=[concert[0],ballads[0],journeys[0],sets[0],ambient[0],ballads[1],journeys[1],sets[1],concert[1],sets[2]]
    music=featured+[r for r in ballads+journeys+sets+concert+ambient if r not in featured]
    tags=load('score_tags.json')
    if {r['file'] for r in music}!=tags.keys():
        raise ValueError('Music tags must match the release packs')
    for r in music:
        info=tags[r['file']]
        r.update(category=info['category'],moods=info['moods'])
        for part,start in zip(r.get('tracks',[]),info.get('cues',[]),strict=True):
            part['start']=start
    wind=[r for r in retained if r['kind']=='Wind']
    rest=[r for r in retained if r['kind']!='Wind']
    rows=fires+music+wind+soundscapes+rest
    assert len({r['file'] for r in rows})==len(rows)
    for r in rows:
        assert (ROOT/r['file']).is_file()
        if r['kind'] in ('Music','Fire'):
            assert r['duration']>=240 and r['artist'] and r['license']
            if r in ballads:
                assert r['license']=='Embercut Originals' and (ROOT/r['source']).is_file()
            else:
                assert r['source'].startswith('https://')
    for name,part in [('Music',music),('Fire',fires),('Total',rows)]:
        print(name,len(part),round(sum(r['duration'] for r in part),2))
    (ROOT/'index.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':assemble()
