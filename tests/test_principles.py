"""One test per principle, named after it."""
import subprocess

import pytest

from lekalo14 import lekalo14_check, lekalo14_report

TOOL = """tool:
  why: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  docstring: "Search: *"
  type: code
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""


@pytest.fixture()
def project(tmp_path):
    def make(patterns, files, extra=None):
        root = tmp_path / "proj"
        root.mkdir(exist_ok=True)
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
    return make


def test_registry(project):
    """Principle 1: a file without a pattern is an error."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
                          "stray.py": "x = 1\n"})
    assert any("stray.py" in e for e in lekalo14_check(root))


def test_structure_and_lint(project):
    """Principle 2: a pattern carries the rules that check its files."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read."""\n'})
    assert len(lekalo14_check(root)) == 1


def test_links_are_checked(project):
    """Principle 3: links between patterns are checked from both ends."""
    patterns = TOOL + """tool_test:
  why: Tests.
  files: "tools/{topic}_/{topic}_{matter?}_test.py"
  code: "def test_*(*"
  type: test
  tests: none, proves a tool
"""
    root = project(patterns, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
        {"links.yaml": "tool <-> tool_test: tools/{topic}_/{topic}_{matter?}_test.py\n"})
    assert any("tool -> tool_test" in e for e in lekalo14_check(root))


def test_a_change_pulls_its_neighbours(project):
    """Principle 4: --changed checks changed files and their linked neighbours."""
    from lekalo14.cli import main
    patterns = TOOL + """tool_test:
  why: Tests.
  files: "tools/{topic}_/{topic}_{matter?}_test.py"
  code: "def test_*(*"
  type: test
  tests: none, proves a tool
"""
    root = project(patterns, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
        "tools/db_/db_read_test.py": "def test_x():\n    pass\n"},
        {"links.yaml": "tool <-> tool_test: tools/{topic}_/{topic}_{matter?}_test.py\n"})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath("tools/db_/db_read_test.py").write_text("def test_x():\n    pass\n")
    root.joinpath("tools/db_/db_read.py").write_text('"""Read."""\n')
    assert main(["check", "--changed", str(root)]) == 1


def test_exactly_one_pattern_per_file(project):
    """Principle 5: two matching patterns are an error, like none."""
    patterns = """a:
  why: A.
  files: "src/{name}.py"
  type: free
b:
  why: B.
  files: "src/*.py"
  type: free
"""
    root = project(patterns, {"src/x.py": "x = 1\n"})
    assert any("not a, b" in e for e in lekalo14_check(root))


def test_a_link_is_data(project):
    """Principle 6: links live in links.yaml, not in rule code."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                   {"links.yaml": "tool -> doc: docs/{topic}_{matter}.md\n"})
    assert any("tool -> doc" in e for e in lekalo14_check(root))


def test_a_link_has_two_ends(project):
    """Principle 7: a reference to nothing and an unreferenced file both fail."""
    patterns = TOOL + """tool_test:
  why: Tests.
  files: "tools/{topic}_/{topic}_{matter?}_test.py"
  code: "def test_*(*"
  type: test
  tests: none, proves a tool
"""
    root = project(patterns, {
        "tools/db_/db_orphan_test.py": "def test_x():\n    pass\n"},
        {"links.yaml": "tool <-> tool_test: tools/{topic}_/{topic}_{matter?}_test.py\n"})
    assert any("db_orphan_test.py" in e for e in lekalo14_check(root))


def test_exact_answers_only(project):
    """Principle 8: same tree, same answer, twice in a row."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read."""\n'})
    assert lekalo14_check(root) == lekalo14_check(root)


def test_a_check_is_proven(project):
    """Principle 9: a line proves itself, and a check function carries BAD text."""
    patterns = """tool:
  why: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  docstring: "Search: *"
  check: spot_it
"""
    root = project(patterns, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                   {"checks.py": 'def spot_it(p):\n    """Spot."""\n    return []\n'})
    assert any("spot_it_BAD" in e for e in lekalo14_check(root))


def test_an_error_says_what_to_do(project):
    """Principle 10: file, line, expected and fix, never the file content."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Secret word here."""\n'})
    (error,) = lekalo14_check(root)
    assert error.startswith("tools/db_/db_read.py:1 ") and "Fix:" in error
    assert "Secret" not in error


def test_a_weakening_is_visible(project):
    """Principle 11: an exception needs a reason; an unused one is an error."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                   {"exceptions.yaml": 'other.py:\n  "Search: *": unused\n'})
    assert any("an exception that is needed" in e for e in lekalo14_check(root))


def test_old_debt_only_shrinks(project):
    """Principle 12: debt is forgiven up to its count; a paid entry errors."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read."""\n'},
                   {"debt.yaml": 'tools/db_/db_read.py:\n  "Search: *": "Search: *"\n'})
    assert lekalo14_check(root) == []
    assert len([e for e in lekalo14_check(root, profile="strict") if "Search" in e]) == 1


def test_a_pattern_is_a_few_lines(project):
    """Principle 13: reason and declaration stand together in one YAML file."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'})
    assert (root / ".lekalo14" / "patterns.yaml").read_text().count("why:") == 1
    assert lekalo14_check(root) == []


def test_the_package_obeys_itself():
    """Principle 14: this repository passes its own check, strict, without debt."""
    assert lekalo14_check(".", profile="strict") == []
