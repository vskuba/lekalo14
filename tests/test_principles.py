"""One test per principle, named after it."""
import subprocess

import pytest

from lekalo14 import lekalo14_check

TOOL = """tool:
  description: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  comment:
    contain: "Search: *"
"""


@pytest.fixture()
def project(tmp_path):
    """Return a maker of git projects with patterns and optional extra folder files."""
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
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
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


def test_many_patterns_per_file(project):
    """Principle 3: every pattern that names a file judges it; demands add up."""
    patterns = """a:
  description: A.
  files: "src/{name}.py"
  comment:
    contain: "Name: *"
b:
  description: B.
  files: "src/*.py"
  comment:
    contain: "Part: *"
"""
    root = project(patterns, {"src/x.py": "# Name: x\n# Part: y\n"})
    assert lekalo14_check(root) == []
    root.joinpath("src/x.py").write_text("# Name: x\n")
    errors = lekalo14_check(root)
    assert any("Part: * (pattern b)" in e for e in errors)
    assert not any("pattern a" in e for e in errors)


def test_exact_answers_only(project):
    """Principle 4: same tree, same answer, twice in a row."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read."""\n'})
    assert lekalo14_check(root) == lekalo14_check(root)


def test_a_check_is_proven(project):
    """Principle 5: a validator proves itself with BAD text and has a docstring."""
    patterns = TOOL + "  validators: [spot_it]\n"
    root = project(patterns, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                   {"validators/spot_it.py":
                    '"""Spot."""\n\nBAD = "bad"\n\n\ndef spot_it(file):\n    """Spot."""\n    return "bad" if "bad" in file.anywhere else True\n'})
    assert lekalo14_check(root) == []
    root.joinpath(".lekalo14/validators/spot_it.py").write_text(
        '"""Spot."""\n\nBAD = "bad"\n\n\ndef spot_it(file):\n    """Spot."""\n    return True\n')
    assert any("BAD" in e for e in lekalo14_check(root))


def test_an_error_says_what_to_do(project):
    """Principle 6: file, line, expected and fix, never the file content."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Secret word here."""\n'})
    (error,) = lekalo14_check(root)
    assert error == "tools/db_/db_read.py:1  Search: *: add the line"
    assert "Secret" not in error


def test_a_weakening_is_visible(project):
    """Principle 7: an exception needs a reason; an unused one is an error."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                   {"exceptions.yaml": 'other.py:\n  "Search: *": unused\n'})
    assert any("an exception that is needed" in e for e in lekalo14_check(root))


def test_old_debt_only_shrinks(project):
    """Principle 8: debt is forgiven in soft; strict keeps the exact old fault."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read."""\n'},
                   {"debt.yaml": 'tools/db_/db_read.py:\n  "Search: *": "Search: *"\n'})
    assert lekalo14_check(root) == []
    assert len([e for e in lekalo14_check(root, profile="strict") if "Search" in e]) == 1


def test_a_pattern_is_a_few_lines(project):
    """Principle 9: reason and declaration stand together in one YAML file."""
    root = project(TOOL, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'})
    assert (root / ".lekalo14" / "patterns.yaml").read_text().count("description:") == 1
    assert lekalo14_check(root) == []


def test_the_package_obeys_itself():
    """Principle 10: this repository passes its own check, strict, without debt."""
    assert lekalo14_check(".", profile="strict", only="files") == []
    assert lekalo14_check(".", profile="strict", only="structure") == []
