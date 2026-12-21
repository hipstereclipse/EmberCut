"""Test runs stay out of the user's drafts, recovery history, settings and temporary folder."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import ast
import os
from pathlib import Path
import tempfile
import unittest

from PySide6.QtCore import QSettings, QStandardPaths
import util

HERE = Path(__file__).resolve().parent


def imports_sandbox(node, relative=False):
    names = [alias.name for alias in getattr(node, 'names', ())]
    if relative:
        return isinstance(node, ast.ImportFrom) and node.level == 1 and node.module is None and names == ['user_sandbox']
    return isinstance(node, ast.Import) and names == ['user_sandbox']


def enters_sandbox_first(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    body = tree.body[1:] if ast.get_docstring(tree) is not None else tree.body
    first = body[0] if body else None
    if isinstance(first, ast.If) and isinstance(first.test, ast.Name) and first.test.id == '__package__':
        # Modules that also run as Embercut.test_x: if __package__: from . import user_sandbox
        return (len(first.body) == len(first.orelse) == 1
                and imports_sandbox(first.body[0], relative=True) and imports_sandbox(first.orelse[0]))
    return imports_sandbox(first)


class SandboxTests(unittest.TestCase):
    def test_every_test_module_enters_the_sandbox_first(self):
        # A module run on its own, as in python3 -m unittest test_x, is isolated only
        # when user_sandbox runs before anything reads the data or settings folders.
        # Discovery imports every test*.py file in name order, so check them all.
        missing = [path.name for path in sorted(HERE.glob('test*.py')) if not enters_sandbox_first(path)]
        self.assertEqual(missing, [], 'Start these test modules with "import user_sandbox".')

    def test_storage_locations_point_into_the_sandbox(self):
        root = os.environ['EMBERCUT_TEST_SANDBOX']
        locations = {
            'data': QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation),
            'settings': QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation),
            'temporary files': tempfile.gettempdir(),
            # Fixed at import or first use, so these catch a module that ran too early.
            'drafts and recovery': util.DATA,
            'preferences': QSettings('Embercut', 'sandbox-check').fileName(),
        }
        for name, path in locations.items():
            with self.subTest(name):
                self.assertTrue(Path(path).is_relative_to(root), path)


if __name__ == '__main__':
    unittest.main()
