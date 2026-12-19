"""Rebuild all Scene Builder thumbnails, or pass individual scene keys."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import scenery


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('keys', nargs='*')
    keys = parser.parse_args().keys
    unknown = set(keys).difference(scenery.BY_KEY)
    if unknown:
        parser.error('Unknown scene keys: ' + ', '.join(sorted(unknown)))
    folder = scenery.ART / 'posters'
    folder.mkdir(exist_ok=True)
    for scene in scenery.SCENES:
        if keys and scene.key not in keys:
            continue
        clip = scene.clip()
        project = scenery.fireplace_project(clip) if scene.fireplace else dict(clips=[clip])
        project.update(width=576, height=324, fps=24)
        print(scene.name, flush=True)
        engine.still(project, 2.25, folder / (scene.key + '.jpg'), full=True)


if __name__ == '__main__':
    main()
