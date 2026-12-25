#!/usr/bin/env python3
"""Update an installed copy of Embercut from GitHub.

A Git checkout is fast-forwarded. A Windows installation has no Git, so only
the files that differ are downloaded, checked against windows/release.json and
swapped in together. Uses the standard library alone so it can repair an editor
that no longer starts.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import quote
from urllib.request import Request, urlopen

from fetch_media import DEFAULT, destination, verify

ROOT = Path(__file__).resolve().parent
REPO = 'hipstereclipse/EmberCut'
STAGE = ROOT / '.update'
MANIFEST = 'windows/release.json'
WINDOWS = os.name == 'nt'
QUIET = {'creationflags': subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


class UpdateError(RuntimeError):
    pass


def say(text):
    print(text, flush=True)


def python():
    # In the Windows editor sys.executable is Embercut.exe. On Linux this is the launcher's choice.
    private = ROOT / ('runtime/python.exe' if WINDOWS else '.venv/bin/python')
    return str(private) if private.is_file() else sys.executable


def kind():
    if (ROOT / '.git').exists():
        return 'git'
    if (ROOT / 'windows/files.txt').is_file():
        return 'installed'
    raise UpdateError('This copy has no update information. On Windows, run Install-Embercut.exe. '
                      'On Linux, use a Git clone as described in the README.')


# Git checkouts

def git(*args):
    try:
        done = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                              errors='replace', env=dict(os.environ, GIT_TERMINAL_PROMPT='0'), **QUIET)
    except FileNotFoundError:
        raise UpdateError('Git is not installed. Install it and try again.') from None
    if done.returncode:
        raise UpdateError(done.stderr.strip() or f'git {args[0]} failed.')
    return done.stdout.strip()


def check_git():
    try:
        git('rev-parse', '--abbrev-ref', '@{u}')
    except UpdateError:
        raise UpdateError('This checkout is not following a branch. Run "git switch main" and try again.') from None
    git('fetch', '--quiet')
    notes = git('log', '--format=%s', 'HEAD..@{u}').splitlines()
    return dict(kind='git', available=bool(notes), notes=notes,
                summary=f'{len(notes)} new change{"s" * (len(notes) != 1)}')


def rebuild_window():
    """The one renderer that does not compile itself on demand."""
    folder = ROOT / 'library/window'
    built = folder / 'compose'
    sources = [*folder.glob('*.[ch]pp'), *ROOT.glob('*.hpp'), folder / 'build.sh']
    if built.is_file() and built.stat().st_mtime >= max(p.stat().st_mtime for p in sources):
        return
    say('Building the window renderer')
    if subprocess.run(['bash', str(folder / 'build.sh')]).returncode:
        raise UpdateError('The window renderer could not be built. Check that g++ is installed, then update again.')


def apply_git():
    old = git('rev-parse', 'HEAD')
    say('Updating the checkout')
    # Refuses, without touching anything, if local work would be overwritten.
    git('merge', '--ff-only', '--quiet', '@{u}')
    if 'requirements.txt' in git('diff', '--name-only', old, 'HEAD').splitlines():
        command = [python(), '-m', 'pip', 'install', '-r', str(ROOT / 'requirements.txt')]
        if python() == sys.executable and sys.prefix == sys.base_prefix:
            say('Python packages changed. Install them with: python3 -m pip install -r requirements.txt')
        elif subprocess.run(command).returncode:
            raise UpdateError('The new Python packages could not be installed. Run: ' + ' '.join(command))


# Installed copies

def fetch(url, accept='*/*'):
    return urlopen(Request(url, headers={'User-Agent': 'Embercut-updater', 'Accept': accept}), timeout=60)


def placed(name):
    """Where a repository file belongs in a Windows installation."""
    folder, _, leaf = name.rpartition('/')
    if folder != 'windows/native':
        return destination(name)
    if leaf == 'Embercut.exe':
        return destination(leaf)
    return destination(('library/window/' if leaf == 'compose.exe' else 'windows/bin/') + leaf)


def matches(path, spec):
    try:
        with path.open('rb') as src:
            verify(src, spec, path.name)
        return True
    except (OSError, ValueError):
        return False


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def edited_example(path):
    """An example project the user has changed since it was installed."""
    if path.suffix != '.ember' or not path.is_file():
        return False
    known = read_json(ROOT / 'windows/examples.json', {}).get(path.relative_to(ROOT).as_posix())
    return not known or not matches(path, dict(sha256=known, bytes=path.stat().st_size))


def check_installed(source=None):
    notes = []
    if source:
        base = source
        text = (source / MANIFEST).read_bytes()
    else:
        with fetch(f'https://api.github.com/repos/{REPO}/commits/main', 'application/vnd.github+json') as src:
            head = json.load(src)
        if not re.fullmatch('[0-9a-f]{40}', head['sha']):
            raise UpdateError('GitHub sent an unexpected reply. Try again later.')
        # Every file comes from this one commit, even if main moves meanwhile.
        base = f'https://raw.githubusercontent.com/{REPO}/{head["sha"]}'
        notes = [head['commit']['message'].splitlines()[0]]
        with fetch(f'{base}/{MANIFEST}') as src:
            text = src.read()
    files = json.loads(text)['files']
    changed = {n: s for n, s in files.items()
               if not matches(placed(n), s) and not edited_example(placed(n))}
    old = (ROOT / 'windows/files.txt').read_text(encoding='utf-8').splitlines()
    removed = [n for n in old if n not in files and placed(n).is_file() and not edited_example(placed(n))]
    size = sum(s['bytes'] for s in changed.values())
    count = len(changed) + len(removed)
    return dict(kind='installed', available=bool(count), notes=notes, base=base, files=files, changed=changed,
                removed=removed, summary=f'{count} changed file{"s" * (count != 1)}, {size / 1e6:.1f} MB to download')


def stage(plan):
    """Download into content-named files. An interrupted update resumes from here."""
    STAGE.mkdir(exist_ok=True)
    specs = {s['sha256']: (n, s) for n, s in plan['changed'].items()}
    size = sum(s['bytes'] for _, s in specs.values())
    if shutil.disk_usage(ROOT).free < size * 2 + 200_000_000:
        raise UpdateError(f'Free at least {(size * 2 + 200_000_000) / 1e9:.1f} GB on this drive and update again.')

    def one(item):
        name, spec = item
        path = STAGE / spec['sha256']
        if matches(path, spec):
            return
        for attempt in range(3):
            try:
                opened = ((plan['base'] / name).open('rb') if isinstance(plan['base'], Path)
                          else fetch(f'{plan["base"]}/{quote(name)}'))
                with opened as src, path.open('wb') as out:
                    verify(src, spec, name, out)
                return
            except (OSError, ValueError):
                path.unlink(missing_ok=True)
                if attempt == 2:
                    raise

    with ThreadPoolExecutor(max_workers=8) as pool:
        for n, _ in enumerate(pool.map(one, specs.values()), 1):
            if n % 25 == 0 or n == len(specs):
                say(f'Downloaded {n} of {len(specs)} files')


def apply_installed(plan, in_app=False):
    changed = plan['changed']
    pins = 'windows/dependencies.json'
    new_runtime = pins in changed
    if new_runtime and in_app:
        raise UpdateError('This update includes a new runtime. Close Embercut and open '
                          'Start → Embercut → Update Embercut.')
    stage(plan)
    if new_runtime:
        new = read_json(STAGE / changed[pins]['sha256'])
        if new['python'] != read_json(ROOT / pins, {}).get('python'):
            raise UpdateError('This update needs a new Python. Download the latest source ZIP and run Install-Embercut.exe.')
    # A running Windows program can be renamed but not overwritten or deleted,
    # so originals move aside. Leftovers go when the next update starts.
    backup = STAGE / f'old-{os.getpid()}'
    moved, written = [], []

    def aside(path):
        if path.is_file():
            kept = backup / path.relative_to(ROOT)
            kept.parent.mkdir(parents=True, exist_ok=True)
            os.replace(path, kept)
            moved.append((path, kept))

    def write(name, data):
        path = destination(name)
        aside(path)
        written.append(path)
        path.write_text(data, encoding='utf-8')

    say('Installing the update')
    try:
        for name, spec in changed.items():
            path = placed(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            aside(path)
            written.append(path)
            shutil.copyfile(STAGE / spec['sha256'], path)
        for name in plan['removed']:
            aside(placed(name))
        app = [n for n in plan['files'] if not n.startswith('windows/')]
        write('windows/files.txt', ''.join(n + '\n' for n in app))
        write('windows/examples.json', json.dumps({n: plan['files'][n]['sha256'] for n in app if n.endswith('.ember')}))
        if new_runtime:
            say('Updating the runtime')
            if subprocess.run([python(), '-B', '-X', 'utf8', '-c',
                               'import sys,pathlib;sys.path.insert(0,"windows");import install;'
                               'install.dependencies(pathlib.Path("downloads"))'], cwd=ROOT).returncode:
                raise UpdateError('The new runtime could not be installed.')
        if WINDOWS:
            say('Checking the editor')
            env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
            if subprocess.run([ROOT / 'Embercut.exe', '--smoke-test'], cwd=ROOT, env=env, timeout=180).returncode:
                raise UpdateError('The updated editor did not start.')
    except BaseException as exc:
        say('Restoring the previous version')
        for path in written:
            path.unlink(missing_ok=True)
        for path, kept in reversed(moved):
            os.replace(kept, path)
        raise UpdateError(f'The update was undone. {exc}') from exc
    shutil.rmtree(STAGE, ignore_errors=True)


def wanted_media():
    """Whether packs are missing, and the options that fetch them. Extra music stays optional."""
    packs = json.loads((ROOT / 'media.json').read_text(encoding='utf-8'))['packs']
    extra = any((ROOT / n).exists() for key, p in packs.items() if key not in DEFAULT for n in p['files'])
    wanted = packs if extra else DEFAULT
    missing = not all((ROOT / n).exists() for key in wanted for n in packs[key]['files'])
    return missing, ['--all'] if extra else []


def media():
    missing, options = wanted_media()
    if not missing:
        return
    say('Installing new studio media')
    # A separate process, so the version just installed does the work.
    command = [python(), '-B', '-X', 'utf8', '-u', str(ROOT / 'fetch_media.py'), *options]
    if subprocess.run(command, cwd=ROOT).returncode:
        raise UpdateError('Embercut was updated, but some media is missing. Run the update again to finish.')


def check(source=None):
    """What an update would do. Unfinished media downloads count as an update."""
    plan = check_git() if kind() == 'git' else check_installed(source)
    plan['changes'] = plan['available']
    if not plan['changes'] and wanted_media()[0]:
        plan.update(available=True, summary='Studio media needs to be downloaded', notes=[])
    return plan


def main(argv=None):
    parser = argparse.ArgumentParser(description='Update Embercut from GitHub.')
    parser.add_argument('--check', action='store_true', help='report available changes without installing them')
    parser.add_argument('--no-media', action='store_true', help='skip downloads of new studio media')
    parser.add_argument('--from-dir', type=Path, metavar='DIR',
                        help='update a Windows installation from an extracted source ZIP')
    parser.add_argument('--in-app', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--pause', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    code = 0
    try:
        say('Looking for updates')
        if STAGE.is_dir():
            for old in STAGE.glob('old-*'):
                shutil.rmtree(old, ignore_errors=True)
        plan = check(args.from_dir)
        if plan['available']:
            say(plan['summary'])
            for note in plan['notes'][:12]:
                say('  ' + note)
        if not args.check:
            if plan['changes']:
                apply_git() if plan['kind'] == 'git' else apply_installed(plan, args.in_app)
            if plan['kind'] == 'git' and not WINDOWS:
                rebuild_window()
            if not args.no_media:
                media()
        if not plan['available']:
            say('Embercut is up to date.')
        elif not args.check:
            say('Embercut was updated. Restart it if it is open.')
    except (OSError, ValueError, KeyError, UpdateError, subprocess.SubprocessError) as exc:
        say(f'Update failed. {exc}')
        code = 1
    if args.pause:
        input('Press Enter to close.')
    return code


if __name__ == '__main__':
    sys.exit(main())
