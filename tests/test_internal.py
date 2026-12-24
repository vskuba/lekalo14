"""The built-in internal validators, their settings and file.line."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.config import config_read

TOOL = '"""Documentation: {doc}\n\nVersion: {version}\n"""\nversion = "{version}"\n'


def _project(tmp_path, patterns, files):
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


def test_file_exists_without_line(tmp_path):
    """internal.file_exists reports an error when the named file is not there."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  except: "tools/*_test.py"
  validators:
    - internal.file_exists: {path: "tools/{name}_test.py"}
test:
  description: Tests.
  files: "tools/*_test.py"
"""
    root = _project(tmp_path, patterns, {"tools/x.py": "x = 1\n"})
    assert any("tools/x_test.py" in error for error in lekalo14_check(root)), root
    (root / "tools" / "x_test.py").write_text("def test_x():\n    pass\n")
    assert lekalo14_check(root) == []


def test_file_exists_with_line(tmp_path):
    """internal.file_exists checks one file per value found on such lines."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - internal.file_exists: {line: "Documentation: *", path: "docs/*/{value}.md"}
docs:
  description: Pages.
  files: "docs/**/*.md"
"""
    root = _project(tmp_path, patterns, {
        "tools/x.py": TOOL.format(doc="gone", version="1.0"),
        "docs/other/gone.md": "# Gone\n",
    })
    assert lekalo14_check(root) == []
    (root / "docs" / "other" / "gone.md").unlink()
    errors = lekalo14_check(root)
    assert any("gone" in error and "docs/*/gone.md" in error for error in errors), errors


def test_value_found(tmp_path):
    """internal.value_found needs the value as a line in a file of `in`."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - internal.value_found: {line: "Version: *", in: "tools/**/*.py", as: 'version = "{value}"'}
"""
    root = _project(tmp_path, patterns, {
        "tools/x.py": '"""Version: 1.0\n"""\n',
    })
    assert any("1.0" in error for error in lekalo14_check(root))
    (root / "tools" / "lib.py").write_text('version = "1.0"\n')
    assert lekalo14_check(root) == []


def test_value_unique_twice_in_one_file(tmp_path):
    """internal.value_unique names both places when a value stands twice."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - internal.value_unique: {line: "Version: *", in: "tools/**/*.py"}
"""
    root = _project(tmp_path, patterns, {
        "tools/x.py": '"""Version: 1.0\nVersion: 1.0\n"""\n',
    })
    errors = lekalo14_check(root)
    assert any("1.0" in error and "line 1" in error and "line 2" in error
               for error in errors), errors


def test_value_unique_in_another_file(tmp_path):
    """internal.value_unique names the other file when the value is there too."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - internal.value_unique: {line: "Version: *", in: "tools/**/*.py"}
"""
    root = _project(tmp_path, patterns, {
        "tools/x.py": TOOL.format(doc="x", version="1.0"),
        "tools/y.py": TOOL.format(doc="y", version="1.0"),
    })
    errors = lekalo14_check(root)
    assert any("stands also in" in error and "tools/y.py" in error for error in errors), errors


def test_unknown_internal_name_lists_the_available(tmp_path):
    """An unknown name after internal. is an error listing the built-ins."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: [internal.nope]
"""
    root = _project(tmp_path, patterns, {"tools/x.py": "x = 1\n"})
    _config, errors = config_read(root)
    assert any("file_exists" in error.expected and "value_unique" in error.expected
               for error in errors), errors


def test_setting_errors_are_at_the_yaml_line(tmp_path):
    """A missing or unknown setting is an error at its YAML line."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - internal.value_found: {line: "Version: *", in: "tools/**/*.py"}
    - internal.file_exists: {path: "tools/x.py", surprise: "yes"}
"""
    root = _project(tmp_path, patterns, {"tools/x.py": "x = 1\n"})
    _config, errors = config_read(root)
    assert any(error.line == 5 and "as" in error.expected for error in errors), errors
    assert any(error.line == 6 and "surprise" in error.expected for error in errors), errors


def test_project_validator_takes_settings_by_name(tmp_path):
    """A project's own validator takes settings the same way as an internal one."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - marker_check: {marker: "needs work"}
"""
    root = _project(tmp_path, patterns, {
        "tools/x.py": "x = 1\n",
        ".lekalo14/validators/marker_check.py":
            '"""Check for a marker."""\n\nBAD = [({"marker": "absent"}, "bad text")]\n\n\n'
            'def marker_check(file, marker):\n'
            '    """The file holds the marker."""\n'
            '    return True if marker in file.anywhere else f"no {marker!r} here"\n',
    })
    errors = lekalo14_check(root)
    assert any("needs work" in error for error in errors), errors
    (root / "tools" / "x.py").write_text('MARKER = "needs work"\n')
    assert lekalo14_check(root) == []


def test_file_line_returns_a_number_and_an_error(tmp_path):
    """file.line is the first raw line holding the text, or an error when none does."""
    from lekalo14.view import FileView, ViewError
    root = _project(tmp_path, "tool:\n  description: T.\n  files: \"tools/{name}.py\"\n",
                   {"tools/x.py": '"""Version: 1.0\n"""\n'})
    view = FileView(root, "tools/x.py", __import__("lekalo14.view", fromlist=["Cache"]).Cache(),
                    ["tools/x.py"])
    assert view.line("Version: 1.0") == 1
    assert view.line("Version: *") == 1
    try:
        view.line("Missing: *")
    except ViewError:
        pass
    else:
        raise AssertionError("no error for a missing line")


def test_validator_text_is_printed_alone(tmp_path):
    """A validator's text is printed after the file and line, with no expected or Fix."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: flag_me
"""
    root = _project(tmp_path, patterns, {
        "tools/x.py": '"""Flag me.\n"""\n',
        ".lekalo14/validators/flag_me.py": '"""Flag one word."""\nBAD = "flagged"\n\n\n'
        'def flag_me(file):\n    """Flag one word."""\n'
        '    if "Flag me" in file.comment or "flagged" in file.anywhere:\n'
        '        return "flagged on purpose"\n'
        '    return True\n',
    })
    assert lekalo14_check(root) == ["tools/x.py:1  flagged on purpose"]


def test_validator_line_prefix_gives_the_number(tmp_path):
    """A validator text starting with `line N: ` prints at line N, without the prefix."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators: flag_me
"""
    root = _project(tmp_path, patterns, {
        "tools/x.py": '"""Flag me.\n"""\n',
        ".lekalo14/validators/flag_me.py": '"""Flag one word."""\nBAD = "flagged"\n\n\n'
        'def flag_me(file):\n    """Flag one word."""\n'
        '    if "Flag me" in file.comment or "flagged" in file.anywhere:\n'
        '        return "line 7: the page is old\\nline 9: the page is older"\n'
        '    return True\n',
    })
    assert lekalo14_check(root) == ["tools/x.py:7  the page is old",
                                    "tools/x.py:9  the page is older"]


def test_find_and_line_skip_the_take_apart_when_the_fixed_part_is_absent(tmp_path):
    """find and line answer without taking the file apart when the fixed part is absent."""
    from lekalo14.view import Cache, FileView, ViewError
    (tmp_path / "x.py").write_text("def broken(:\n    pass\n")
    view = FileView(tmp_path, "x.py", Cache(), ["x.py"])
    assert view.find("Documentation: *") == []
    try:
        view.line("Documentation: *")
    except ViewError:
        pass
    else:
        raise AssertionError("no error for a missing line")
    (tmp_path / "y.py").write_text('"""Documentation: docs/a.md\n"""\n')
    view = FileView(tmp_path, "y.py", Cache(), ["y.py"])
    assert view.find("Documentation: *") == ["docs/a.md"]
    assert view.line("Documentation: *") == 1


def test_ratchet_compares_settings_name_by_name(tmp_path):
    """A changed setting value is a loss, like a changed line."""
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - internal.file_exists: {path: "docs/{name}.md"}
docs:
  description: Pages.
  files: "docs/**/*.md"
"""
    root = _project(tmp_path, patterns, {"tools/x.py": "x = 1\n", "docs/x.md": "# x\n"})
    assert lekalo14_check(root) == []
    (root / ".lekalo14" / "patterns.yaml").write_text(patterns.replace(
        "docs/{name}.md", "docs/other.md"))
    from lekalo14.ratchet import ratchet_result
    result = ratchet_result(root)
    assert result.status == "lost"
    assert any("path=docs/{name}.md" in loss.detail for loss in result.losses), result.losses


def test_map_shows_internal_validators_with_settings(tmp_path, capsys, monkeypatch):
    """lekalo14 map says which internal validators a file has, with settings."""
    from lekalo14.cli import main
    patterns = """tool:
  description: Tools.
  files: "tools/{name}.py"
  validators:
    - internal.file_exists: {path: "tools/{name}_test.py"}
"""
    root = _project(tmp_path, patterns, {"tools/x.py": "x = 1\n"})
    monkeypatch.chdir(root)
    assert main(["map", "tools/x.py"]) == 0
    out = capsys.readouterr().out
    assert "internal.file_exists" in out and "path=tools/{name}_test.py" in out, out
