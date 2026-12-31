"""Tests for page.py: the language, the folders, the add-ons and the finished page."""
import json
import re
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from lekalo14.page import page_command

from lekalo14_analyzer.page import _add_ons, _detect_languages, _folders, _stopped, page_add


def test_detect_languages_puts_the_most_common_code_language_first():
    """Python goes before one Go file, equal ones keep the order of the page, no code files give nothing."""
    assert _detect_languages(['a.py', 'b.py', 'c.go', 'README.md']) == ['py', 'go']
    assert _detect_languages(['a.go', 'b.go', 'c.py']) == ['go', 'py']
    assert _detect_languages(['a.go', 'b.js', 'c.py']) == ['py', 'js', 'go']
    assert _detect_languages(['README.md', 'notes.txt']) == []


def test_folders_are_the_top_folders_holding_the_code():
    """A file at the root takes the whole project, else only the top folders."""
    assert _folders(['shop/cart.py', 'shop/rules.py', 'web/app.py'], 'py') == ['shop', 'web']
    assert _folders(['top.py', 'shop/cart.py'], 'py') == ['.']
    assert _folders(['shop/cart.py'], 'go') == ['.']


def test_add_ons_come_from_the_manifest_of_the_language(tmp_path):
    """Django is found in pyproject.toml, a Go project gets no Django."""
    (tmp_path / 'pyproject.toml').write_text('[project]\ndependencies = ["django"]\n')
    assert _add_ons(tmp_path, ['pyproject.toml', 'app.py'], 'py') == ['django']
    assert _add_ons(tmp_path, ['pyproject.toml', 'app.py'], 'go') == []


def test_page_add_writes_the_analyzer_over_the_plain_map(tmp_path, plain_map):
    """A small Python project gets its analyzer page, the plain map is replaced."""
    root = tmp_path / 'proj'
    (root / 'pkg').mkdir(parents=True)
    (root / 'pkg' / 'mod.py').write_text('import json\n\ndef fetch(url):\n    return json.loads(url)\n')
    page = plain_map
    lines = page_add(page, root, language='py')
    assert lines == ['the analyzer read 1 Python file']
    assert 'Design Pattern Analyzer' in page.read_text(encoding='utf-8')
    facts = re.search(r'<script id="logic-data"[^>]*>(.*?)</script>', page.read_text(encoding='utf-8'), re.S)[1]
    assert json.loads(facts)['run'].startswith('cd ')


def test_the_command_of_the_page_runs_from_any_folder(tmp_path, monkeypatch):
    """It goes into the project first and names the lekalo14 that drew the map."""
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    inside, beside = tmp_path / 'my shop' / '.venv' / 'bin', tmp_path / 'tools' / 'bin'
    for folder in (inside, beside):
        folder.mkdir(parents=True)
        (folder / 'lekalo14').write_text('')
    monkeypatch.setattr(sys, 'executable', str(inside / 'python'))
    assert page_command(tmp_path / 'my shop') == "cd ~/'my shop' && .venv/bin/lekalo14 map --html"
    monkeypatch.setattr(sys, 'executable', str(beside / 'python'))
    assert page_command(tmp_path / 'shop') == 'cd ~/shop && ~/tools/bin/lekalo14 map --html'
    monkeypatch.setattr(sys, 'executable', '/none/bin/python')
    assert page_command(Path('/srv/shop')) == 'cd /srv/shop && lekalo14 map --html'


def test_page_add_leaves_the_plain_map_when_the_language_is_unknown(tmp_path, plain_map):
    """An unknown language changes nothing and says so in one line."""
    page = plain_map
    before = page.read_bytes()
    assert page_add(page, tmp_path, language='cobol') == ['no reader for cobol']
    assert page.read_bytes() == before


def test_a_module_of_the_user_does_not_stand_in_for_one_of_python(tmp_path, plain_map, monkeypatch):
    """`json.py` in the current folder is the user's own file, the steps never run it."""
    root = tmp_path / 'proj'
    (root / 'pkg').mkdir(parents=True)
    (root / 'pkg' / 'mod.py').write_text('def fetch(url):\n    return [one for one in url if one]\n')
    (root / 'json.py').write_text("raise SystemExit('the json.py of the user was run')\n")
    monkeypatch.chdir(root)
    assert not [line for line in page_add(plain_map, root, language='py') if 'stopped' in line]
    assert 'function viewAnalyzer() {' in plain_map.read_text(encoding='utf-8')


def test_php_without_its_parser_leaves_the_plain_map_and_says_what_to_install(tmp_path, plain_map, monkeypatch):
    """No nikic/php-parser in the project and no LEKALO14_PHP_VENDOR: one line, the map stays."""
    monkeypatch.delenv('LEKALO14_PHP_VENDOR', raising=False)
    (tmp_path / 'proj').mkdir()
    (tmp_path / 'proj/shop.php').write_text('<?php class Shop {}')
    before = plain_map.read_bytes()
    lines = page_add(plain_map, tmp_path / 'proj')
    assert len(lines) == 1 and 'nikic/php-parser' in lines[0]
    assert plain_map.read_bytes() == before


@pytest.mark.parametrize('code', ['x = 1\n', '', 'def later():\n    pass\n', 'class Empty:\n    pass\n'])
def test_a_project_without_logic_keeps_the_plain_map_and_says_so(tmp_path, plain_map, code):
    """The first files of a new project hold no function yet: a plain sentence, not a traceback."""
    (tmp_path / 'proj').mkdir()
    (tmp_path / 'proj/settings.py').write_text(code, encoding='utf-8')
    before = plain_map.read_bytes()
    assert page_add(plain_map, tmp_path / 'proj') == [
        'no logic yet: the analyzer read 1 Python file and found no function that does something']
    assert plain_map.read_bytes() == before


def test_the_reason_of_a_stop_is_the_last_line_of_a_traceback():
    """A person reads the error itself, not the word Traceback."""
    said = 'Traceback (most recent call last):\n  File "a.py", line 1\nValueError: a bad number\n'
    assert _stopped('py', 'items', SimpleNamespace(stderr=said, stdout='')) == 'the py items stopped: ValueError: a bad number'
    assert _stopped('go', 'reader', SimpleNamespace(stderr='go: no space left\nexit status 1', stdout='')) == 'the go reader stopped: go: no space left'
    assert _stopped('py', 'logic', SimpleNamespace(stderr='', stdout='')) == 'the py logic stopped'


def two_languages(root):
    """A project with two Python files and one JavaScript file."""
    (root / 'pkg').mkdir(parents=True)
    for name in ('one', 'two'):
        (root / 'pkg' / f'{name}.py').write_text('import json\n\ndef fetch(url):\n    return json.loads(url) if url else None\n')
    (root / 'pkg/shop.js').write_text('export function total(rows) {\n  if (!rows) return 0;\n  return rows.map(r => r.sum).reduce((a, b) => a + b, 0);\n}\n')


def block(page, name):
    """One data block of the page."""
    return json.loads(re.search(f'<script id="{name}"[^>]*>(.*?)</script>', page.read_text(encoding='utf-8'), re.S)[1])


@pytest.mark.skipif(not shutil.which('node'), reason='the JavaScript reader needs node')
def test_every_language_of_the_project_has_its_own_logic(tmp_path, plain_map):
    """Each language keeps its own files, the main one stands first."""
    two_languages(tmp_path / 'proj')
    assert page_add(plain_map, tmp_path / 'proj') == ['the analyzer read 2 Python files, 1 JavaScript file']
    assert block(plain_map, 'logic-languages') == {'py': {'files': 2}, 'js': {'files': 1}}
    assert block(plain_map, 'logic-data')['files'] == ['pkg/one.py', 'pkg/two.py']
    assert block(plain_map, 'logic-data-js')['files'] == ['pkg/shop.js']


def test_a_language_without_its_reader_is_named_beside_the_others(tmp_path, plain_map, monkeypatch):
    """The other languages keep their page, the button says what to install."""
    two_languages(tmp_path / 'proj')
    monkeypatch.setattr('lekalo14_analyzer.page._reader_ready', lambda language, root: language != 'js')
    assert page_add(plain_map, tmp_path / 'proj') == ['the analyzer read 2 Python files', 'Node.js is missing: install node']
    assert block(plain_map, 'logic-languages') == {'py': {'files': 2}, 'js': {'missing': 'Node.js is missing: install node'}}
    assert 'id="logic-data-js"' not in plain_map.read_text(encoding='utf-8')

def test_the_go_reader_runs_from_the_package_without_a_workspace(tmp_path):
    """The Go reader is named as a package, with absolute root and facts, and no workspace file."""
    from lekalo14_analyzer import page
    root = tmp_path / 'shop'
    root.mkdir()
    facts = tmp_path / 'facts.json'
    command = page._reader_command('go', root, facts, ['cmd', 'pkg'])
    assert command == ['go', '-C', str(page.PACKAGE_DIR), 'run', '-buildvcs=false', './golang',
                       str(root.resolve()), str(facts.resolve()), 'cmd', 'pkg']
    assert page._reader_env('go')['GOWORK'] == 'off'
    assert page._reader_env('py') is None


CODE = {
    'py': ('py', 'import json\n\ndef fetch(url):\n    return json.loads(url) if url else None\n'),
    'js': ('js', 'export function total(rows) {\n  if (!rows) return 0;\n  return rows.map(r => r.sum).length;\n}\n'),
    'go': ('go', 'package shop\n\nimport "os"\n\nfunc Fetch(name string) string {\n\tif name == "" {\n\t\treturn ""\n\t}\n\treturn os.Getenv(name)\n}\n'),
    'java': ('java', 'package shop;\nclass Cart {\n  int total(int a) { if (a > 1) { return a * 2; } return 0; }\n}\n'),
    'cs': ('cs', 'namespace Shop;\nclass Cart {\n  int Total(int a) { if (a > 1) { return a * 2; } return 0; }\n}\n'),
    'rust': ('rs', 'pub fn total(a: i32) -> i32 {\n    if a > 1 { return a * 2; }\n    0\n}\n'),
    'php': ('php', '<?php\nnamespace Shop;\nclass Cart { function total($a) { if ($a > 1) { return $a * 2; } return 0; } }\n'),
}


@pytest.mark.parametrize('language', sorted(CODE))
def test_the_analyzer_reads_only_the_files_the_check_reads(tmp_path, plain_map, language):
    """A copy hidden from git and a folder under `ignore` stay out, though their top folders hold project files."""
    from lekalo14_analyzer.page import _reader_ready
    root = tmp_path / 'proj'
    if not _reader_ready(language, root):
        pytest.skip(f'no reader for {language} here')
    ending, code = CODE[language]
    for place in ('app/real', 'app/copies/one/real', 'app/old/real', 'app/new/real'):
        path = root / f'{place}.{ending}'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code.replace('Cart', 'Cart' + path.parent.name.title()))  # one class name would be one record
    (root / '.gitignore').write_text('copies/\n')
    (root / '.lekalo14').mkdir()
    (root / '.lekalo14/project.yaml').write_text(
        'format: 1\nignore:\n  - files: "app/old/**"\n    description: code nobody runs any more\n')
    (root / '.lekalo14/patterns.yaml').write_text('code:\n  description: all code\n  files: "app/**"\n')
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    subprocess.run(['git', 'init', '-q', str(root)], check=True, env=env)
    subprocess.run(['git', '-C', str(root), 'add', f'app/real.{ending}'], check=True, env=env)
    lines = page_add(plain_map, root)
    assert re.match(r'the analyzer read 2 \S+ files$', lines[0]), lines
    assert block(plain_map, 'logic-data')['files'] == [f'app/new/real.{ending}', f'app/real.{ending}']


def test_ignore_works_in_a_folder_without_git(tmp_path):
    """The paths of `ignore` stay out there too."""
    from lekalo14_analyzer.page import _project_files
    for place in ('app/real.py', 'old/real.py'):
        (tmp_path / place).parent.mkdir()
        (tmp_path / place).write_text('')
    (tmp_path / '.lekalo14').mkdir()
    (tmp_path / '.lekalo14/project.yaml').write_text(
        'format: 1\nignore:\n  - files: "old/**"\n    description: code nobody runs any more\n')
    (tmp_path / '.lekalo14/patterns.yaml').write_text('code:\n  description: all code\n  files: "app/**"\n')
    assert [one for one in _project_files(tmp_path) if one.endswith('.py')] == ['app/real.py']
