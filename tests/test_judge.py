"""judge: text, docstring and code zones, never, empty, checks."""
import subprocess

from lekalo14.config import config_read
from lekalo14.files import assign, list_files
from lekalo14.judge import judge_requirements


def project(tmp_path, patterns, files, extra=None):
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        (folder / name).write_text(text)
    config, errors = config_read(folder)
    assert errors == [], errors
    return root, config


def judge(root, config):
    infos, _faults = assign(root, list_files(root)[0], config)
    return judge_requirements(root, infos, config)[0]


PATTERNS = """tool:
  why: Tools need a search line in the docstring.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  docstring: "Search: *"
  type: code
  test: none, no tests yet
  doc: none, no page yet
  uses: []
  never:
    text: "*TODO*"
"""


def test_docstring_zone_requires_the_line(tmp_path):
    """A Search line in the docstring passes; one in a comment does not."""
    root, config = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows.\n\nSearch: read rows.\n"""\n',
        "tools/db_/db_bad.py": '# Search: read rows\n"""Read rows."""\n',
    })
    faults = judge(root, config)
    assert [f.file for f in faults] == ["tools/db_/db_bad.py"]
    assert faults[0].line == 1 and "Search: *" in faults[0].name


def test_never_line_names_the_line_it_stands_on(tmp_path):
    """A forbidden line reports the line it stands on, not line 1."""
    root, config = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows.\n\nSearch: read rows.\n"""\n# TODO fix\n',
    })
    faults = judge(root, config)
    assert [(f.file, f.line, f.name) for f in faults] == [
        ("tools/db_/db_read.py", 5, "*TODO*")]


def test_code_zone_ignores_comments_and_strings(tmp_path):
    """Code requirements do not see words in comments or strings."""
    patterns = """tool:
  why: Tools define tests.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  code: "def test_*(*"
  type: test
  tests: none, proves a tool
"""
    root, config = project(tmp_path, patterns, {
        "tools/db_/db_read.py": '# def test_x(:\n"""def test_x(:"""\ndef real():\n    pass\n',
    })
    assert len(judge(root, config)) == 1


def test_empty_pattern_and_check_function(tmp_path):
    """An empty pattern wants no content; a check returns its own faults."""
    patterns = """marker:
  why: Marks a package.
  type: free
  files: "**/__init__.py"
  empty: yes
tool:
  why: Tools are checked by a function.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  check: spot_it
  type: code
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""
    root, config = project(tmp_path, patterns, {
        "pkg/__init__.py": "x = 1\n",
        "tools/db_/db_read.py": "BAD\n",
    }, extra={"checks.py": (
        'def spot_it(path):\n    """Spot the bad word."""\n'
        '    return [(1, "no BAD word", "remove it")] if "BAD" in path.read_text() else []\n'
        'spot_it_BAD = "BAD"\n')})
    faults = judge(root, config)
    assert {(f.file, f.name) for f in faults} == {
        ("pkg/__init__.py", "empty"), ("tools/db_/db_read.py", "spot_it")}


def test_a_name_of_the_path_is_the_same_text_in_a_line(tmp_path):
    """`order_item_send.py` in `order_item_` must hold `def order_item_send(`, no other function."""
    patterns = """tool:
  why: The function is called like its file.
  files: "app/{topic}_/{topic}_{matter}.py"
  code: "def {topic}_{matter}(*"
  type: free
unit:
  why: A unit is called like its file.
  files: "deploy/{name}.service"
  text: "Description={name} *"
  type: free
"""
    root, config = project(tmp_path, patterns, {
        "app/order_item_/order_item_send.py": "def order_item_send():\n    return 1\n",
        "app/order_/order_send.py": "def other_name():\n    return 1\n",
        "deploy/order.service": "Description=wrong one\n"})
    faults = judge(root, config)
    assert [(fault.file, fault.expected) for fault in faults] == [
        ("app/order_/order_send.py", "a line matching 'def order_send(*'"),
        ("deploy/order.service", "a line matching 'Description=order *'")]
