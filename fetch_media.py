"""Install the Embercut release media using only the Python standard library."""
import argparse
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path, PureWindowsPath
import sys
import tempfile
from urllib.request import urlopen
import zipfile


ROOT = Path(__file__).resolve().parent
RELEASES = 'https://github.com/hipstereclipse/EmberCut/releases/download'
DEFAULT = ('rooms', 'motion', 'acoustic', 'interiors')


def verify(source, expected, name, output=None, progress=False):
    """Hash and optionally copy a stream, bounding writes to its declared size."""
    digest = hashlib.sha256()
    size = expected['bytes']
    count = 0
    threshold = 10
    while chunk := source.read(1024 * 1024):
        count += len(chunk)
        if count > size:
            raise ValueError(f'{name} exceeds its expected size.')
        digest.update(chunk)
        if output is not None:
            output.write(chunk)
        if progress and count * 100 >= size * threshold:
            print(f'  {name}   {count / size:.0%}', flush=True)
            threshold += 10
    if count != size or digest.hexdigest() != expected['sha256']:
        raise ValueError(f'{name} failed verification. Expected {size} bytes and SHA-256 {expected["sha256"]}.')


@contextmanager
def archive(tag, filename, pack, directory):
    if directory is not None:
        with (directory / filename).open('rb') as src:
            verify(src, pack, filename)
            src.seek(0)
            yield src
    else:
        url = f'{RELEASES}/{tag}/{filename}'
        print(f'Downloading {url} ({pack["bytes"] / 1e6:.1f} MB)', flush=True)
        # A RAM-backed /tmp may be smaller than a single release asset.
        with tempfile.TemporaryFile(dir=ROOT) as tmp:
            with urlopen(url, timeout=90) as src:
                verify(src, pack, filename, tmp, progress=True)
            tmp.seek(0)
            yield tmp


def destination(name):
    path = ROOT / name
    if (PureWindowsPath(name).anchor or ':' in name or '..' in PureWindowsPath(name).parts
            or not path.is_relative_to(ROOT) or path.resolve() != path):
        raise ValueError(f'Unsafe media path or symlink: {name}')
    return path


def missing_files(files):
    missing = []
    for name, spec in files.items():
        path = destination(name)
        if not path.exists():
            missing.append(name)
            continue
        with path.open('rb') as src:
            try:
                verify(src, spec, name)
            except ValueError as exc:
                raise ValueError(f'{exc} Move this file aside and run again to restore it.') from exc
    return missing


def install(src, files, missing):
    with zipfile.ZipFile(src) as pack:
        # Only manifest paths are used as destinations. Never extract ZIP paths directly.
        for name in missing:
            path = destination(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            # Windows cannot rename a delete-on-close temporary file. Publish
            # only a verified, closed file and never overwrite another install.
            with tempfile.TemporaryDirectory(dir=path.parent) as folder:
                staged = Path(folder) / 'verified'
                with pack.open(name) as media, staged.open('wb') as tmp:
                    verify(media, files[name], name, tmp)
                if os.name == 'nt':
                    os.rename(staged, path)
                else:
                    os.link(staged, path)


def refresh_proxies(names):
    # A restored original can be newer than its already-verified preview.
    for name in names:
        if name.startswith('library/proxies/'):
            original = name.replace('library/proxies/', 'library/', 1)
        elif name == 'WinterHearth/studio/Preview.mp4':
            original = 'WinterHearth/studio/Hall.mp4'
        else:
            continue
        if original in names:
            proxy = destination(name)
            stamp = destination(original).stat().st_mtime_ns
            if proxy.stat().st_mtime_ns < stamp:
                os.utime(proxy, ns=(proxy.stat().st_atime_ns, stamp))


def main(argv=None, *, cache=None):
    parser = argparse.ArgumentParser(description='Install the room, motion, acoustic and interiors packs for Embercut.')
    parser.add_argument('--all', action='store_true', help='include every optional media pack')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='verify installed files without changes or downloads')
    mode.add_argument('--from-dir', type=Path, metavar='DIR', help='install offline from release ZIPs in DIR')
    args = parser.parse_args(argv)
    try:
        manifest = json.loads((ROOT / 'media.json').read_text(encoding='utf-8'))
        packs = manifest['packs']
        names = set()
        complete = True
        selected = packs if args.all else DEFAULT
        for key in selected:
            pack = packs[key]
            files = pack['files']
            names.update(files)
            print(f'Checking {key} ({len(files)} files)', flush=True)
            missing = missing_files(files)
            if not missing:
                continue
            if args.check:
                print(f'{key} needs {len(missing)} files including {missing[0]}.', file=sys.stderr)
                complete = False
                continue
            directory = args.from_dir
            if cache is not None and (cache / (key + '.zip')).is_file():
                directory = cache
            with archive(manifest['tag'], key + '.zip', pack, directory) as src:
                print(f'Installing {len(missing)} files from {key}.zip', flush=True)
                install(src, files, missing)
        if not complete:
            print('Rerun without --check to install missing files.', file=sys.stderr)
            return 1
        if not args.check:
            refresh_proxies(names)
        print(f'Verified {len(names)} media files.')
        return 0
    except (OSError, HTTPException, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f'Media setup failed. {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
