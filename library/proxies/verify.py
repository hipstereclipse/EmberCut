"""Verify the default scene preview graph and its separation from export paths."""
import copy
from pathlib import Path
import sys
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent.parent))
import engine
import player
import props


def arguments(project, preview):
    with tempfile.TemporaryDirectory() as work:
        cmd = engine.command(project, work, preview=preview)
        return {cmd[i+1] for i, item in enumerate(cmd) if item == '-i'}


for cabin in (False, True):
    original = props.winter_scene(cabin=cabin)
    before = copy.deepcopy(original)
    viewer = player.preview(original)
    assert original == before
    assert original['clips'][1:] == viewer['clips'][1:]
    assert str(here / 'props' / ('cabin.mp4' if cabin else 'room.mp4')) == viewer['clips'][0]['path']
    mapping = viewer['_prop_proxies']
    assert all(Path(path).is_file() and Path(proxy).is_file() for path, proxy in mapping.items())
    assert not any(path.endswith('-burn.mov') for path in mapping)
    paths = arguments(viewer, True)
    assert any(path.endswith('/proxies/animals/breathing.mov') for path in paths)
    assert any(path.endswith('/proxies/animals/nestle.mov') for path in paths)
    assert any(path.endswith('/proxies/smoke/wisp.mov') for path in paths)
    assert any(path.endswith('/proxies/props/beeswax.mov') for path in paths)
    assert not any('/proxies/' in path for path in arguments(original, False))
    assert not any(path in mapping.values() for path in arguments(viewer, False))
    print(original['title'], 'preview source checks passed')
