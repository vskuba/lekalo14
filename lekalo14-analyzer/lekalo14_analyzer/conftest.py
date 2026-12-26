"""What the tests of the package share: a plain map, written by the engine itself."""
import subprocess
import sys

import pytest

from lekalo14.cli import main


@pytest.fixture()
def plain_map(tmp_path, monkeypatch, capsys):
    """The map of a project with one pattern, without the analyzer."""
    root = tmp_path / 'described'
    files = {
        '.lekalo14/project.yaml': 'format: 1\n',
        '.lekalo14/patterns.yaml': 'module:\n  description: A module\n  files: "pkg/{name}.py"\n',
        'pkg/mod.py': 'x = 1\n',
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    for words in (['init', '-q'], ['add', '-A']):
        subprocess.run(['git', *words], cwd=root, check=True)
    with monkeypatch.context() as without:
        without.setitem(sys.modules, 'lekalo14_analyzer', None)
        assert main(['map', '--html', str(root)]) == 0
    capsys.readouterr()
    return root / '.lekalo14' / 'map.html'
