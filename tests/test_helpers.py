"""Helpers, the file API and the order of requirements before validators."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main


def project(tmp_path, patterns, files):
    """A committed project with the given description and files."""
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    return root


def test_each_validator_child_has_a_fresh_helper_and_cache(tmp_path):
    """Two validators in separate children each load the helper fresh; a new check is fresh."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: [first_check, second_check]
"""
    files = {
        "tools/x.py": "x = 1\n",
        ".lekalo14/helpers/call_counter.py":
            '"""Count calls in one check."""\nimport functools\n\n'
            'CALLS = 0\n\n\n@functools.cache\ndef call_counter(key):\n'
            '    """Count one key once."""\n    global CALLS\n    CALLS += 1\n    return CALLS\n',
        ".lekalo14/validators/first_check.py":
            '"""First."""\nfrom ..helpers.call_counter import call_counter\n\nBAD = "BAD"\n\n\n'
            'def first_check(file):\n    """First."""\n    if "BAD" in file.anywhere:\n        return "bad"\n'
            '    return True if call_counter("same") == 1 else "not fresh"\n',
        ".lekalo14/validators/second_check.py":
            '"""Second."""\nfrom ..helpers.call_counter import call_counter\n\nBAD = "BAD"\n\n\n'
            'def second_check(file):\n    """Second."""\n    if "BAD" in file.anywhere:\n        return "bad"\n'
            '    return True if call_counter("same") == 1 else "not fresh"\n',
    }
    root = project(tmp_path, patterns, files)
    assert lekalo14_check(root) == []
    assert lekalo14_check(root) == []
    assert not list(root.rglob("__pycache__"))


def test_two_projects_with_the_same_helper_name_do_not_collide(tmp_path):
    """The private package keeps one project's helper away from another's."""
    def one(name, value):
        """One project whose validator wants the helper to return value."""
        patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: [value_check]
"""
        files = {
            "tools/x.py": "x = 1\n",
            ".lekalo14/helpers/same_value.py":
                '"""Same name in both projects."""\n\n\n'
                f'def same_value():\n    """Return {value}."""\n    return {value}\n',
            ".lekalo14/validators/value_check.py":
                '"""Value."""\nfrom ..helpers.same_value import same_value\n\nBAD = "BAD"\n\n\n'
                'def value_check(file):\n    """Value."""\n    if "BAD" in file.anywhere:\n        return "bad"\n'
                f'    return True if same_value() == {value} else "wrong helper"\n',
        }
        return project(tmp_path / name, patterns, files)
    first = one("one", 1)
    second = one("two", 2)
    assert lekalo14_check(first) == []
    assert lekalo14_check(second) == []


def test_missing_helper_is_an_error_at_the_validator(tmp_path):
    """A validator importing a missing helper cannot load."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: [missing_check]
"""
    files = {
        "tools/x.py": "x = 1\n",
        ".lekalo14/validators/missing_check.py":
            '"""Missing."""\nfrom ..helpers.nope_value import nope_value\n\nBAD = "BAD"\n\n\n'
            'def missing_check(file):\n    """Missing."""\n    return True\n',
    }
    root = project(tmp_path, patterns, files)
    errors = lekalo14_check(root)
    assert any("validator file that loads" in e and "nope_value" in e for e in errors), errors


def test_one_word_helper_name_says_what_it_must_be(tmp_path):
    """The fault names the helper shape and an example, not only the system pattern."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
"""
    files = {
        "tools/x.py": "x = 1\n",
        ".lekalo14/helpers/limit.py":
            '"""Limit."""\n\n\ndef limit():\n    """Return one."""\n    return 1\n',
    }
    root = project(tmp_path, patterns, files)
    errors = lekalo14_check(root)
    assert any("a helper is .lekalo14/helpers/{subject}_{what}.py, two words or more" in e
               and "line_limit.py" in e for e in errors), errors


def test_raising_helper_is_an_error_not_a_traceback(tmp_path):
    """A helper that raises makes the validator fail with its message."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: [raise_check]
"""
    files = {
        "tools/x.py": "x = 1\n",
        ".lekalo14/helpers/boom_now.py":
            '"""Boom."""\n\n\ndef boom_now():\n    """Raise."""\n    raise RuntimeError("boom")\n',
        ".lekalo14/validators/raise_check.py":
            '"""Raise."""\nfrom ..helpers.boom_now import boom_now\n\nBAD = "BAD"\n\n\n'
            'def raise_check(file):\n    """Raise."""\n    boom_now()\n    return True\n',
    }
    root = project(tmp_path, patterns, files)
    errors = lekalo14_check(root)
    assert any("boom" in e for e in errors), errors


def test_unused_validator_and_helper_are_allowed_and_map_shows_them(tmp_path, capsys):
    """Unused files are not errors; map names them and shows a helper's users."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: [first_check]
"""
    files = {
        "tools/x.py": "x = 1\n",
        ".lekalo14/helpers/counter_value.py":
            '"""Counter."""\n\n\ndef counter_value():\n    """Return one."""\n    return 1\n',
        ".lekalo14/helpers/spare_value.py":
            '"""Spare."""\n\n\ndef spare_value():\n    """Return one."""\n    return 1\n',
        ".lekalo14/validators/first_check.py":
            '"""First."""\nfrom ..helpers.counter_value import counter_value\n\nBAD = "BAD"\n\n\n'
            'def first_check(file):\n    """First."""\n    if "BAD" in file.anywhere:\n        return "bad"\n'
            '    return True if counter_value() == 1 else "bad"\n',
        ".lekalo14/validators/extra_check.py":
            '"""Extra."""\n\nBAD = "BAD"\n\n\ndef extra_check(file):\n    """Extra."""\n    return "bad"\n',
    }
    root = project(tmp_path, patterns, files)
    assert lekalo14_check(root) == []
    assert main(["map", str(root)]) == 0
    out = capsys.readouterr().out
    assert "unused validator: extra_check" in out
    assert "unused helper: spare_value" in out
    assert "helper counter_value: used by first_check" in out


def test_file_api_has_exact_names_and_read_only(tmp_path):
    """The file object exposes the contract names, four places, find, open and files."""
    patterns = """docs:
  description: Pages.
  files: "docs/{name}.md"
  comment:
    contain: "generated by x"
  validators: [api_check]
other:
  description: Other files.
  files: "docs/*.txt"
"""
    page = "# Page — x\n\nDocumentation: one two\nSearch: a\n\n<!-- generated by x -->\n"
    files = {
        "docs/a.md": page,
        "docs/b.md": "# Other — y\n\nDocumentation: b\nSearch: b\n\n<!-- generated by x -->\n",
        "docs/c.txt": "other\n",
        ".lekalo14/validators/api_check.py":
            '"""API."""\n\nBAD = "BAD"\n\n\n'
            'def api_check(file):\n    """API."""\n    if "BAD" in file.anywhere:\n        return "bad"\n'
            '    if file.path.name == "b.md":\n        return True\n'
            '    wanted = {"path", "root", "comment", "code", "text", "anywhere", "find", "line", "open", "files"}\n'
            '    names = {name for name in dir(file) if not name.startswith("_")}\n'
            '    if names != wanted:\n        return f"names {sorted(names)}"\n'
            '    if str(file.path) != "docs/a.md":\n        return "path"\n'
            '    if not str(file.root).endswith("proj"):\n        return "root"\n'
            '    if file.comment.strip() != "generated by x":\n        return f"comment {file.comment!r}"\n'
            '    if file.find("Documentation: *") != ["one two"]:\n        return "find"\n'
            '    if file.find("Search: * *") != []:\n        return "find tuple"\n'
            '    if file.files("docs/**/*.md") != ["docs/a.md", "docs/b.md"]:\n        return "files"\n'
            '    if file.open("docs/b.md").path.name != "b.md":\n        return "open"\n'
            '    if hasattr(file, "read_text"):\n        return "read_text exists"\n'
            '    try:\n        file.path = "x"\n        return "writable"\n    except AttributeError:\n        pass\n'
            '    try:\n        file.open("../outside")\n        return "outside allowed"\n    except Exception:\n        pass\n'
            '    return True\n',
    }
    root = project(tmp_path, patterns, files)
    assert lekalo14_check(root) == []


def test_code_requirement_on_a_file_without_code_names_text(tmp_path):
    """Asking code of Markdown is an error that tells the pattern to use text."""
    patterns = """docs:
  description: Pages.
  files: "docs/{name}.md"
  code:
    contain: "def *(*"
"""
    root = project(tmp_path, patterns, {"docs/a.md": "# Page — x\n"})
    errors = lekalo14_check(root)
    assert any("text" in e and "code" in e for e in errors), errors


def test_requirements_run_before_validators(tmp_path):
    """A missing line stops the validator, so one fault gives one error."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
  validators: [a_check]
"""
    files = {
        "tools/x.py": "x = 1\n",
        ".lekalo14/validators/a_check.py":
            '"""A."""\n\nBAD = "BAD"\n\n\ndef a_check(file):\n    """A."""\n'
            '    return "validator was asked"\n',
    }
    root = project(tmp_path, patterns, files)
    errors = lekalo14_check(root)
    assert any("Search: *" in e for e in errors)
    assert not any("validator was asked" in e for e in errors)


def test_anywhere_still_works_when_a_place_cannot_be_taken_apart(tmp_path):
    """An open quote is one error at its line, and an anywhere line is still judged."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
  anywhere:
    not_contain: "*password=*"
"""
    root = project(tmp_path, patterns, {"tools/x.py": 'a = "Search: open\npassword=1\n'})
    errors = lekalo14_check(root)
    assert any("Python that parses" in e and "x.py:1" in e for e in errors), errors
    assert any("password=" in e for e in errors), errors
