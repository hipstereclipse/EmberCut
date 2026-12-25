"""Build both x64 installers on Linux using MinGW-w64 and NSIS 3.11+."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from install import HERE, ROOT, DEPS, acquire, digest

BUILD = HERE / 'build'
NATIVE = HERE / 'native'  # Committed, so update.py can fetch renderers without the installer.
MANIFEST = HERE / 'release.json'
CXX = 'x86_64-w64-mingw32-g++'


def download(spec, cache):
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as d:
        path = acquire(spec, cache, Path(d))
        if path.parent != cache:
            path.replace(cache / path.name)
        return cache / path.name


def native(ffmpeg):
    subprocess.run(['x86_64-w64-mingw32-windres', 'launcher.rc', '-O', 'coff',
                    '-o', 'build/launcher.o'], cwd=HERE, check=True)
    common = [CXX, '-std=c++17', '-O3', '-static', '-s', '-Wl,--no-insert-timestamp']
    dll = ['-shared', '-Wl,--export-all-symbols']
    targets = {
        'Embercut.exe': ['windows/launcher.cpp', BUILD / 'launcher.o', '-municode', '-mwindows',
                         '-lshell32', '-luser32'],
        'compose.exe': ['library/window/compose.cpp', '-I.', '-municode', '-ffast-math', '-fopenmp'],
        'embercut_light.dll': ['firelight.cpp', *dll, '-fopenmp'],
        'embercut_glimmer.dll': ['glimmer.cpp', *dll],
        'embercut_room.dll': ['room_view.cpp', *dll],
        'embercut_scenery.dll': ['scenery.cpp', *dll],
        'embercut_transition.dll': ['transition_fx.cpp', *dll, '-fopenmp'],
        'live_mixer.dll': ['live_mixer.cpp', *dll, '-I', ffmpeg / 'include', '-L', ffmpeg / 'lib',
                           '-lavfilter', '-lavutil'],
    }
    def compile_one(name):
        print('Building', name, flush=True)
        subprocess.run([*common, *targets[name], '-o', BUILD / name], cwd=ROOT, check=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(compile_one, targets))


def source_files():
    """Files shared by the Linux checkout and both Windows installers."""
    patterns = ('*.py', 'plugin_examples/*.py', 'PLUGINS.md', 'STUDIO.md',
                '*.svg', 'room_catalog_data.csv.gz', 'room_stars.csv.gz', 'room_catalog.md', 'ROOMS.md',
                'atelier/catalog.json', 'atelier/**/*.png', 'mantel_materials/*.jpg', 'room_previews/*.png',
                'botany/*.png', 'wildlife/*.png', 'window/mattes/*.png',
                'media.json', 'hearth/*.png', 'sky/*.png',
                'scenes/**/*.png', 'scenes/posters/*.jpg', 'WinterHearth/*.ember',
                'WinterHearth/*.jpg', 'WinterHearth/README.md', 'library/index.json', 'library/score_tracks.json',
                'library/LICENSE.txt', 'library/README.md', 'library/props/credits.md',
                'library/originals.json', 'docs/guide.md', 'GEMINI.md', 'YOUTUBE.md')
    # Mantel renders, rugs and floors arrive with the interiors media pack.
    # The small mantel textures stay here: setup checks a 3D room before any download.
    packed = ('scenes/mantels/', 'scenes/rugs/', 'scenes/floors/')
    return sorted({p.relative_to(ROOT).as_posix() for pattern in patterns for p in ROOT.glob(pattern)
                   if not p.name.startswith('test_') and not p.is_symlink()
                   and not p.relative_to(ROOT).as_posix().startswith(packed)})


def release_files():
    """Everything update.py keeps current in a Windows installation, with its hash."""
    setup = ['windows/install.py', 'windows/start.py', 'windows/dependencies.json']
    native = sorted(p.relative_to(ROOT).as_posix() for p in NATIVE.iterdir())
    return {name: dict(sha256=digest(ROOT / name), bytes=(ROOT / name).stat().st_size)
            for name in [*source_files(), *setup, *native]}


def write_manifest():
    MANIFEST.write_text(json.dumps(dict(files=release_files()), indent=1) + '\n', encoding='utf-8')


def check_manifest():
    listed = json.loads(MANIFEST.read_text(encoding='utf-8'))['files']
    current = release_files()
    stale = sorted(n for n in listed.keys() | current.keys() if listed.get(n) != current.get(n))
    if stale:
        raise RuntimeError(f'Run python3 windows/build.py --manifest and commit the result. Out of date: {stale[:20]}')


def check_install(folder):
    """Check a fresh installation against the current checkout, including newly added files."""
    check_manifest()
    files = source_files()
    manifest = (folder / 'windows/files.txt').read_text(encoding='utf-8').splitlines()
    if manifest != files:
        raise RuntimeError(f'Rebuild the Windows installer. File list differs: {sorted(set(files) ^ set(manifest))}')
    for name in files:
        if digest(folder / name) != digest(ROOT / name):
            raise RuntimeError(f'Installed file differs from the checkout: {name}')
    print(f'All {len(files)} installed files match the checkout.')


def package(standalone):
    NATIVE.mkdir(exist_ok=True)
    for path in [*BUILD.glob('*.exe'), *BUILD.glob('*.dll')]:
        if not path.name.startswith('Embercut-Setup'):
            shutil.copyfile(path, NATIVE / path.name)
    write_manifest()
    files = source_files()
    (BUILD / 'files.txt').write_text(''.join(f + '\n' for f in files), encoding='utf-8')
    examples = {f: digest(ROOT / f) for f in files if f.endswith('.ember')}
    (BUILD / 'examples.json').write_text(json.dumps(examples), encoding='utf-8')
    subprocess.run(['makensis', '-V2', 'setup.nsi'], cwd=HERE, check=True)
    if standalone:
        with tempfile.TemporaryDirectory(dir=BUILD) as temp:
            for name in files:
                dest = Path(temp) / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, dest)
            subprocess.run(['makensis', '-V2', f'-DSOURCE={temp}', 'setup.nsi'], cwd=HERE, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / 'downloads')
    parser.add_argument('--offline-files', action='store_true', help='only fetch the runtime cache for offline setup')
    parser.add_argument('--standalone', action='store_true', help='also embed the application and artwork')
    parser.add_argument('--check-install', type=Path, metavar='FOLDER',
                        help='compare a fresh Windows installation with this checkout')
    parser.add_argument('--manifest', action='store_true',
                        help='refresh windows/release.json before pushing changes to shared files')
    args = parser.parse_args()
    if args.manifest:
        write_manifest()
        return
    if args.check_install:
        check_install(args.check_install)
        return
    if args.offline_files:
        for name, spec in DEPS.items():
            if name != 'python':
                download(spec, args.cache)
        return
    BUILD.mkdir(exist_ok=True)
    runtime = BUILD / 'runtime'
    if runtime.exists():
        shutil.rmtree(runtime)
    with zipfile.ZipFile(download(DEPS['python'], args.cache)) as z:
        z.extractall(runtime)
    (runtime / 'python313._pth').write_text('python313.zip\n.\n..\n', encoding='ascii')
    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        with zipfile.ZipFile(download(DEPS['ffmpeg'], args.cache)) as z:
            z.extractall(temp)
        native(next(Path(temp).glob('ffmpeg-*')))
    package(args.standalone)


if __name__ == '__main__':
    main()
