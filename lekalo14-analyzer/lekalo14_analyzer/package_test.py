"""The package speaks English only and knows no private project: no Cyrillic letter
and no path of one machine in any of its files but the vendored parser."""
import re
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
CYRILLIC = re.compile(r'[\u0400-\u04ff]')
# built in parts, so the test itself holds no such path
HOME_PATH = '/' + 'home' + '/'
VAR_PATH = '/var' + '/www'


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
