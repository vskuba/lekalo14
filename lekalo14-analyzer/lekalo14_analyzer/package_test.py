"""The package speaks English only, knows no private project and ships its sources without
tests: no Cyrillic letter and no path of one machine in any file but the vendored parser."""
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
CYRILLIC = re.compile(r'[\u0400-\u04ff]')
# built in parts, so the test itself holds no such path
HOME_PATH = '/' + 'home' + '/'
VAR_PATH = '/var' + '/www'
TEST_SUFFIXES = ('_test.py', '_test.go', '_test.js', '_test.php')
BUILD_WHEEL = ('import sys; from setuptools import build_meta; '
               'build_meta.build_wheel(sys.argv[1])')


def _is_test(name):
    base = Path(name).name
    return base == 'conftest.py' or base.endswith(TEST_SUFFIXES)


def test_package_has_no_cyrillic_or_private_paths():
    bad = []
    for path in sorted(PACKAGE_DIR.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts or 'js/vendor' in path.parts:
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (UnicodeDecodeError, OSError):
            continue
        if CYRILLIC.search(text) or HOME_PATH in text or VAR_PATH in text:
            bad.append(str(path.relative_to(PACKAGE_DIR)))
    assert not bad, bad


def test_wheel_carries_every_source_file_and_no_test(tmp_path):
    """Every source of signs, golang, js and trees is in the wheel; no test file is."""
    source = tmp_path / 'analyzer'
    shutil.copytree(PACKAGE_DIR.parent, source, ignore=shutil.ignore_patterns(
        '__pycache__', '*.pyc', '*.egg-info', 'build', 'dist', '.pytest_cache'))
    out = tmp_path / 'wheel'
    out.mkdir()
    result = subprocess.run([sys.executable, '-B', '-c', BUILD_WHEEL, str(out)],
                            cwd=source, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr[-2000:]
    wheels = list(out.glob('lekalo14_analyzer-*.whl'))
    assert len(wheels) == 1
    names = set(zipfile.ZipFile(wheels[0]).namelist())
    expected = []
    for folder in ('signs', 'golang', 'js', 'trees'):
        root = PACKAGE_DIR / folder
        for path in sorted(root.rglob('*')):
            if not path.is_file() or '__pycache__' in path.parts:
                continue
            relative = path.relative_to(PACKAGE_DIR).as_posix()
            if 'vendor' in path.relative_to(root).parts or _is_test(relative):
                continue
            expected.append(relative)
    assert expected
    missing = ['lekalo14_analyzer/' + one for one in expected
               if 'lekalo14_analyzer/' + one not in names]
    assert not missing, missing
    assert 'lekalo14_analyzer/go.mod' in names
    tests = sorted(name for name in names if _is_test(name))
    assert not tests, tests
