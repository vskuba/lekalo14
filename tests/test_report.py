"""report: exceptions, debt counts, profiles, only, and the public function."""
import subprocess

from lekalo14 import lekalo14_check, lekalo14_report
from lekalo14.config import config_read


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
    return root


PATTERNS = """tool:
  why: Tools need a search line.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  docstring: "Search: *"
  type: code
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""


def test_missing_search_line_is_one_error(tmp_path):
    """A file without the Search line fails with file, line, name and fix."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n'})
    errors = lekalo14_check(root)
    assert len(errors) == 1 and errors[0].startswith("tools/db_/db_read.py:1 Search: *")
    assert "Fix:" in errors[0]


def test_debt_counts_and_payable(tmp_path):
    """Debt forgives up to its count in soft; strict keeps them all."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n',
    }, extra={"debt.yaml": 'tools/db_/db_read.py:\n  "Search: *": "Search: *"\n'})
    assert lekalo14_check(root) == []
    assert len([e for e in lekalo14_check(root, profile="strict") if "Search" in e]) == 1
    root.joinpath(".lekalo14/debt.yaml").write_text(
        'tools/db_/db_read.py:\n  "Search: *": "other"\n')
    assert any("paid" in error for error in lekalo14_check(root))


def test_exception_with_reason_takes_a_fault_away(tmp_path):
    """An exception removes its fault; one nothing needs is an error."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n',
    }, extra={"exceptions.yaml": 'tools/db_/db_read.py:\n  "Search: *": old import\n'})
    assert lekalo14_check(root) == []
    root.joinpath(".lekalo14/exceptions.yaml").write_text(
        'tools/db_/db_read.py:\n  "Search: *": old import\nother.py:\n  "Search: *": unused\n')
    assert any("an exception that is needed" in error for error in lekalo14_check(root))


def test_only_filters_kinds(tmp_path):
    """only=files reports ownership only; only=structure reports the rules."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n',
        "stray.txt": "hello\n",
    })
    assert all(f.name == "files" for f in lekalo14_report(root, only="files"))
    assert all("Search" in f.name for f in lekalo14_report(root, only="structure"))
