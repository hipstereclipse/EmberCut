"""Embercut's local Python extension API and per-window host. See PLUGINS.md."""
from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import inspect
import json
import math
import os
from pathlib import Path
import re
import sys
from types import ModuleType
import uuid

import engine
import util

API_VERSION = 1
EVENTS = ('project_opened', 'project_changed', 'project_saved', 'export_finished')
_MAX_BYTES = 256 * 1024
_ID = re.compile(r'[a-z][a-z0-9_.-]{0,79}')


@dataclass
class Context:
    """One callback's private snapshot. Only commands can apply changes."""
    project: dict
    selected_index: int
    playhead: float
    path: Path | None
    event: str | None = None
    output: Path | None = None
    _message: str = field(default='', init=False)

    @property
    def selected_clip(self) -> dict | None:
        clips = self.project['clips']
        if 0 <= self.selected_index < len(clips):
            return clips[self.selected_index]
        return None

    @property
    def duration(self) -> float:
        return engine.length(self.project)

    def notify(self, message: str) -> None:
        """Show a status message after successful completion."""
        self._message = str(message)


def _text(value, label, limit=80):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > limit:
        raise ValueError(f'{label} must be 1–{limit} printable characters.')
    return value.strip()


def _callback(fn, *args):
    if not callable(fn) or inspect.iscoroutinefunction(fn) or inspect.isgeneratorfunction(fn) or inspect.isasyncgenfunction(fn):
        raise TypeError('Use a synchronous callback.')
    inspect.signature(fn).bind(*args)


class PluginAPI:
    """The object passed to register(api). Command IDs are local to a plugin."""
    version = API_VERSION

    def __init__(self):
        self._commands = {}
        self._events = {}
        self._sealed = False

    def command(self, id: str, label: str, callback: Callable[[Context], None]) -> None:
        if self._sealed:
            raise RuntimeError('Declare commands inside register().')
        if not _ID.fullmatch(id) or id in self._commands:
            raise ValueError(f'Invalid or duplicate command ID {id!r}.')
        _callback(callback, None)
        self._commands[id] = (_text(label, 'Command label'), callback)

    def on(self, event: str, callback: Callable[[Context], None]) -> None:
        if self._sealed:
            raise RuntimeError('Declare events inside register().')
        if event not in EVENTS or event in self._events:
            raise ValueError(f'Unknown or duplicate event {event!r}.')
        _callback(callback, None)
        self._events[event] = callback


@dataclass(eq=False)
class PluginInfo:
    path: Path
    name: str = ''
    version: str = ''
    description: str = ''
    api: int = 0
    id: str = ''
    error: str = ''
    digest: str = ''
    approved: bool = False
    _module: str = ''
    _registry: PluginAPI | None = None
    _cleanup: Callable | None = None

    @property
    def enabled(self):
        return self._registry is not None

    @property
    def commands(self):
        if not self.enabled:
            return {}
        return {k: v[0] for k, v in self._registry._commands.items()}


def _source(path):
    if path.suffix != '.py' or path.is_symlink() or not path.is_file():
        raise ValueError('Choose a regular .py file.')
    with path.open('rb') as stream:
        data = stream.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError('Plugin files must be 256 KiB or smaller.')
    return data


def _inspect(path, data):
    # Inspect only literals. Neither import hooks nor a plugin-defined encoding
    # should execute while the user is deciding whether to trust the file.
    tree = ast.parse(data.decode('utf-8-sig'), filename=str(path))
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == 'PLUGIN']
    if len(values) != 1 or not isinstance(values[0], ast.Dict):
        raise ValueError('Declare one literal PLUGIN dictionary at module level.')
    meta = ast.literal_eval(values[0])
    if type(meta.get('api')) is not int or meta['api'] != API_VERSION:
        raise ValueError(f'Incompatible plugin API. This editor supports API {API_VERSION}.')
    if not isinstance(meta.get('id'), str) or not _ID.fullmatch(meta['id']):
        raise ValueError('Choose a lowercase plugin ID, e.g. studio.my-tool.')
    description = meta.get('description', '')
    return PluginInfo(path, name=_text(meta.get('name'), 'Name'),
                      version=_text(meta.get('version'), 'Version', 32),
                      description=_text(description, 'Description', 500) if description != '' else '',
                      id=meta['id'], api=meta['api'], digest=hashlib.sha256(data).hexdigest())


def _problem(exc):
    try:
        return f'{type(exc).__name__}: {exc}'[:1000]
    except Exception:
        return type(exc).__name__


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _validate(project):
    # The on-disk validator also handles complex content such as 3D shots
    # and burn schedules. Check the editor's required in-memory fields first.
    json.dumps(project, allow_nan=False, ensure_ascii=False).encode('utf-8')
    if not isinstance(project, dict) or not isinstance(project.get('title'), str):
        raise ValueError('A project needs a title.')
    for key in ('description', 'tags', 'quality', 'prompt'):
        if not isinstance(project.get(key, ''), str):
            raise ValueError(f'{key} must be text.')
    for key in ('width', 'height', 'fps'):
        if type(project.get(key)) is not int:
            raise ValueError(f'{key} must be an integer.')
    for key in ('markers', 'clips', 'media'):
        if not isinstance(project.get(key), list):
            raise ValueError(f'{key} must be a list.')
    if any(not _number(t) or not 0 <= t <= engine.MAX_REPEAT for t in project['markers']):
        raise ValueError('Markers must be timeline times in seconds.')
    if not all(isinstance(item, str) and Path(item).is_absolute() for item in project['media']):
        raise ValueError('Use absolute paths in the media bin.')
    if not isinstance(project.get('mix'), dict):
        raise ValueError('Invalid mixer.')
    for track, mixer in project['mix'].items():
        if track not in util.TRACKS or not isinstance(mixer, dict) or not _number(mixer.get('level', 1)):
            raise ValueError('Invalid mixer track.')
    for clip in project['clips']:
        if not isinstance(clip, dict) or not isinstance(clip.get('name'), str):
            raise ValueError('Each clip needs a name.')
        if not all(isinstance(clip.get(k, ''), str) for k in ('path', 'text', 'color', 'position')):
            raise ValueError('Clip paths and text must be strings.')
        for key in ('start', 'duration', 'offset', 'speed', 'volume', 'opacity', 'fade',
                    'x', 'y', 'w', 'size', 'rotation', 'brightness', 'contrast', 'saturation', 'zoom'):
            if key in clip and not _number(clip[key]):
                raise ValueError(f'Clip {key} must be a number.')
        if clip['start'] + clip['duration'] > engine.MAX_REPEAT + .0005:
            raise ValueError('The timeline would exceed 12 hours.')
        if not .5 <= clip.get('speed', 1) <= 2:
            raise ValueError('Clip speed must be between 0.5 and 2.')
        cuts = clip.get('cuts', [])
        if not isinstance(cuts, list) or not all(_number(t) for t in cuts):
            raise ValueError('Music cuts must be times in seconds.')
        songs = clip.get('playlist', [])
        if not isinstance(songs, list) or not all(isinstance(song, dict) for song in songs):
            raise ValueError('Invalid music queue.')
    util.validate_project(project)


class PluginHost:
    """Load approved source files without adding the plugin folder to sys.path."""
    def __init__(self, studio):
        self.studio = studio
        self.folder = util.DATA / 'plugins'
        self._settings = util.DATA / 'enabled-plugins.json'
        self.entries = []
        self.error = ''
        self._busy = False
        self.safe_mode = os.environ.get('EMBERCUT_NO_PLUGINS') == '1'

    def _approvals(self):
        try:
            values = json.loads(self._settings.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return {}
        if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
            raise ValueError('Invalid plugin approvals.')
        return values

    def install(self, source: Path) -> Path:
        data = _source(source)
        candidate = _inspect(source, data)
        if any(e.id == candidate.id for e in self.entries):
            raise ValueError('That plugin ID is already installed. Open the folder to update it.')
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / source.name
        # If a file was manually removed, installing a fresh copy is still opt-in.
        approved = self._approvals()
        if not path.exists() and path.name in approved:
            del approved[path.name]
            util.savejson(self._settings, approved)
        with path.open('xb') as stream:
            stream.write(data)
        self.rescan()
        return path

    def rescan(self):
        self.error = ''
        try:
            approved = self._approvals()
        except Exception as exc:
            approved = {}
            self.error = f'Could not read {self._settings.name}. {_problem(exc)}'
        try:
            files = sorted(self.folder.glob('*.py')) if self.folder.is_dir() else []
        except OSError as exc:
            self.error = _problem(exc)
            files = []
        fresh = []
        for path in files:
            try:
                fresh.append(_inspect(path, _source(path)))
            except Exception as exc:
                fresh.append(PluginInfo(path, error=_problem(exc)))
        counts = Counter(e.id for e in fresh)
        previous = {e.path: e for e in self.entries if e.enabled}
        if self.safe_mode:
            self.error = 'Plugins are paused for this session (EMBERCUT_NO_PLUGINS=1).'
        for i, entry in enumerate(fresh):
            if not entry.id:
                continue
            if counts[entry.id] > 1:
                entry.error = f'Duplicate ID {entry.id!r}. Keep just one copy in the plugin folder.'
                entry.id = ''
                continue
            digest = approved.get(entry.path.name)
            entry.approved = digest == entry.digest
            if digest and digest != entry.digest:
                entry.error = 'This file changed. Review the new code before enabling it again.'
            if not self.safe_mode and entry.approved and entry.path in previous:
                old = previous[entry.path]
                if old.digest == digest:
                    fresh[i] = previous.pop(entry.path)
        for old in previous.values():
            self._unload(old)
        self.entries = fresh
        for entry in fresh:
            if entry.approved and not self.safe_mode and not entry.enabled:
                try:
                    self._load(entry)
                except Exception as exc:
                    entry.error = _problem(exc)

    def source(self, entry):
        data = _source(entry.path)
        if hashlib.sha256(data).hexdigest() != entry.digest:
            raise ValueError('File changed since discovery. Rescan and review it first.')
        return data.decode('utf-8-sig')

    def _load(self, entry):
        source = self.source(entry)
        # Compile the exact approved bytes instead of accepting a cached .pyc.
        module = ModuleType('_embercut_plugin_' + uuid.uuid4().hex)
        module.__file__ = str(entry.path)
        name = module.__name__
        sys.modules[name] = module
        try:
            exec(compile(source, str(entry.path), 'exec', dont_inherit=True), vars(module))
            api = PluginAPI()
            _callback(module.register, api)
            cleanup = module.register(api)
            api._sealed = True
            if cleanup is not None:
                _callback(cleanup)
            if not api._commands and not api._events:
                raise ValueError('Register at least one command or event.')
            entry._registry, entry._module, entry._cleanup = api, name, cleanup
            entry.error = ''
        except (Exception, SystemExit) as exc:
            sys.modules.pop(name, None)
            raise RuntimeError(_problem(exc)) from exc

    def _unload(self, entry):
        cleanup, name = entry._cleanup, entry._module
        entry._registry = entry._cleanup = None
        entry._module = ''
        try:
            if cleanup is not None:
                cleanup()
        except (Exception, SystemExit) as exc:
            entry.error = 'Cleanup failed. ' + _problem(exc)
        finally:
            sys.modules.pop(name, None)

    def enable(self, entry):
        if self.safe_mode:
            raise ValueError(self.error)
        if entry not in self.entries or not entry.id or entry.enabled:
            raise ValueError('Rescan and choose a disabled plugin.')
        try:
            approved = self._approvals()
            self._load(entry)
            approved[entry.path.name] = entry.digest
            util.savejson(self._settings, approved)
            entry.approved = True
        except Exception as exc:
            if entry.enabled:
                self._unload(entry)
            entry.error = _problem(exc)
            raise

    def disable(self, entry):
        if entry not in self.entries or not entry.approved:
            raise ValueError('This plugin is no longer enabled.')
        approved = self._approvals()
        approved.pop(entry.path.name, None)
        util.savejson(self._settings, approved)
        entry.approved = False
        entry.error = ''
        if entry.enabled:
            self._unload(entry)

    def close(self):
        for entry in self.entries:
            if entry.enabled:
                self._unload(entry)

    def _context(self, event=None, output=None):
        w = self.studio
        return Context(deepcopy(w.p), w.idx, w.t, Path(w.path) if w.path else None, event, output)

    def _notify(self, entry, ctx):
        if ctx._message:
            self.studio.note(f'Plugin · {entry.name} · {ctx._message}')

    def emit(self, event, output=None):
        # Do no snapshot work on the normal editing path without a listener.
        for entry in self.entries:
            registry = entry._registry
            if not registry or event not in registry._events:
                continue
            try:
                ctx = self._context(event, output)
                registry._events[event](ctx)
                self._notify(entry, ctx)
            except (Exception, SystemExit) as exc:
                # Stop a broken listener from firing on every keystroke.
                registry._events.pop(event, None)
                entry.error = f'{event} stopped. {_problem(exc)}'
                self.studio.note(f'Plugin · {entry.name} · {entry.error}')

    def run(self, entry, command_id):
        if self._busy or entry not in self.entries or command_id not in entry.commands:
            raise ValueError('Plugin command unavailable.')
        self._busy = True
        try:
            original = self.studio.p
            ctx = self._context()
            entry._registry._commands[command_id][1](ctx)
            if self.studio.p is not original or not entry.enabled:
                raise ValueError('The project or plugin changed while this command was running.')
            if entry.error.startswith(f'{command_id} failed.'):
                entry.error = ''
            self._apply(ctx)
            self._notify(entry, ctx)
        except (Exception, SystemExit) as exc:
            entry.error = f'{command_id} failed. {_problem(exc)}'
            raise RuntimeError(f'{entry.name} · {entry.error}') from exc
        finally:
            self._busy = False

    def _apply(self, ctx):
        w = self.studio
        if not _number(ctx.playhead) or not 0 <= ctx.playhead <= engine.MAX_REPEAT:
            raise ValueError('Invalid playhead time.')
        changed = ctx.project != w.p
        if changed:
            _validate(ctx.project)
        index = ctx.selected_index
        if type(index) is not int or index < -1:
            raise ValueError('Invalid clip selection.')
        if index >= len(ctx.project['clips']):
            if index != w.idx:
                raise ValueError('Selected clip does not exist.')
            index = len(ctx.project['clips']) - 1
        if changed:
            # A specialized inspector may reject additional clip attributes.
            # Restore the original project and both history stacks if it does.
            before = w.p, w.idx, w.t, w.back, w.next, w.dirty, w.last
            remaining = w.autosave.remainingTime()
            try:
                w.commit(ctx.project, index)
            except Exception:
                w.p, w.idx, w.t, w.back, w.next, w.dirty, w.last = before
                if remaining < 0:
                    w.autosave.stop()
                w.refresh()
                raise
        elif index != w.idx:
            w.timeline.select_clip(index)
        if ctx.playhead != w.t:
            w.seek(ctx.playhead)
