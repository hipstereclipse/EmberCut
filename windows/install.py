"""Per-user setup helper run by NSIS in its own isolated Python runtime."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback
from urllib.request import urlopen
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEPS = json.loads((HERE / 'dependencies.json').read_text(encoding='utf-8'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def acquire(spec, cache, temp):
    """Use an offline copy or a temporary download. Verify both before opening."""
    url = spec['url']
    name = url.rsplit('/', 1)[-1]
    path = cache / name
    if not path.is_file():
        print(f'Downloading {name} ({spec["bytes"]/1e6:.1f} MB)')
        path = temp / name
        with urlopen(url, timeout=90) as response, path.open('wb') as out:
            while chunk := response.read(1024 * 1024):
                if out.tell() + len(chunk) > spec['bytes']:
                    raise ValueError(f'{name} is larger than expected.')
                out.write(chunk)
    if path.stat().st_size != spec['bytes'] or digest(path) != spec['sha256']:
        raise ValueError(f'Verification failed for {name}. Check the download and try again.')
    return path


def dependencies(cache):
    for name, spec in DEPS.items():
        if name == 'python':  # Included in the installer itself.
            continue
        with tempfile.TemporaryDirectory(dir=HERE) as temp:
            path = acquire(spec, cache, Path(temp))
            print(f'Installing {name}')
            with zipfile.ZipFile(path) as archive:
                for member in archive.namelist():
                    if member.endswith('/'):
                        continue
                    if name == 'ffmpeg':
                        parts = member.split('/')[1:]
                        if parts in (['LICENSE'], ['README.txt']):
                            archive.extract(member, HERE / 'licenses')
                        elif len(parts) == 2 and parts[0] == 'bin' and parts[1] != 'ffplay.exe':
                            with archive.open(member) as src, (HERE / 'bin' / parts[1]).open('wb') as out:
                                shutil.copyfileobj(src, out)
                        continue
                    # Only Qt Multimedia and its codecs are needed from Addons.
                    if name == 'PySide6_Addons' and member.startswith('PySide6/'):
                        if not member.startswith(('PySide6/QtMultimedia.', 'PySide6/Qt6Multimedia.',
                                                  'PySide6/plugins/multimedia/', 'PySide6/av',
                                                  'PySide6/swresample-', 'PySide6/swscale-')):
                            continue
                    archive.extract(member, ROOT / 'runtime')


def sources():
    return (HERE / 'files.txt').read_text(encoding='utf-8').splitlines()


def install(source, cache, mode):
    # The list is generated at build time. Never copy a .git directory,
    # local credentials, user projects or arbitrary files from a checkout.
    for name in sources():
        src, dst = source / name, ROOT / name
        if not src.is_file():
            raise FileNotFoundError(f'Missing {name}. Extract the entire Embercut ZIP first.')
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and name.endswith('.ember') and digest(dst) != digest(src):
            print(f'Keeping existing example {name}')
            continue
        shutil.copyfile(src, dst)
    dependencies(cache)
    print('Checking the editor, FFmpeg and native libraries...')
    subprocess.run([ROOT / 'Embercut.exe', '--smoke-test'], cwd=ROOT, check=True, timeout=120,
                   env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
    if mode == 'editor':
        return
    import fetch_media
    args = ['--all'] if mode == 'all' else []
    if fetch_media.main(args, cache=cache):
        raise RuntimeError('Media installation is incomplete. Run setup again to resume.')


def uninstall():
    """Remove packaged content only. Retain additional files and edited examples."""
    import fetch_media
    dirs = set()
    media = json.loads((ROOT / 'media.json').read_text(encoding='utf-8'))
    files = {name: spec['sha256'] for p in media['packs'].values() for name, spec in p['files'].items()}
    examples = json.loads((HERE / 'examples.json').read_text(encoding='utf-8'))
    files.update({name: examples.get(name) for name in sources()})
    for name, expected in files.items():
        path = fetch_media.destination(name)
        if not path.is_file() or (expected and digest(path) != expected):
            continue
        path.unlink()
        dirs.update(parent for parent in path.parents if parent.is_relative_to(ROOT) and parent != ROOT)
    for folder in sorted(dirs, key=lambda p: -len(p.parts)):
        try:
            folder.rmdir()
        except OSError:
            pass  # Unrecognized or modified files remain.


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['--uninstall']:
            uninstall()
        else:
            install(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
    except Exception:
        traceback.print_exc()
        (ROOT / 'setup-error.log').write_text(traceback.format_exc(), encoding='utf-8')
        sys.exit(1)
    (ROOT / 'setup-error.log').unlink(missing_ok=True)
