"""Executable and native module locations shared by the editor and its workers."""
import os
from pathlib import Path
import shutil
import subprocess

WINDOWS = os.name == 'nt'
BIN = Path(__file__).resolve().parent / 'windows' / 'bin'
SUFFIX = '.dll' if WINDOWS else '.so'
CHILD = {'creationflags': subprocess.CREATE_NO_WINDOW} if WINDOWS else {}

if WINDOWS:
    # The Windows installer puts all three frei0r plugins in one fixed location.
    # Windows has no env(1). Every renderer child inherits this same directory.
    os.environ['FREI0R_PATH'] = str(BIN)


def tool(name):
    path = BIN / (name + '.exe') if WINDOWS else shutil.which(name)
    if not path or not Path(path).is_file():
        hint = 'Run Install-Embercut.exe again.' if WINDOWS else 'Please install FFmpeg.'
        raise RuntimeError(f'{name} was not found. {hint}')
    return str(path)


def plugin_folder(name):
    if not (BIN / (name + SUFFIX)).is_file():
        raise RuntimeError(f'Missing {name}{SUFFIX}. Run Install-Embercut.exe again.')
    return BIN
