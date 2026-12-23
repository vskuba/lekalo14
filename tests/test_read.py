"""read: YAML as text with line numbers, and the slip guards."""
import subprocess
from pathlib import Path

from lekalo14.config import config_read
from lekalo14.read import read_yaml


def _project(tmp_path, patterns):
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    return root


def test_read_yaml_keeps_text_and_lines(tmp_path):
    """`no` stays text, and a repeated key names both lines."""
    path = tmp_path / "x.yaml"
    path.write_text("why: no\nwhy: yes\n")
    _value, errors = read_yaml(path)
    assert len(errors) == 1 and errors[0].line == 2 and "line 1" in errors[0].fix


def test_empty_value_and_hash_after_value_are_errors(tmp_path):
    """`text: # *` and `text:` are errors that show the corrected line."""
    root = _project(tmp_path, "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n"
                              "  text: # *\n  free: yes\n")
    _config, errors = config_read(root)
    assert any('"*"' in e.fix for e in errors)
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n  text:\n  free: yes\n")
    _config, errors = config_read(root)
    assert any(e.line == 4 and "a value" in e.expected for e in errors)


def test_list_item_that_reads_as_a_table_is_an_error(tmp_path):
    """`- Search: rows` is a table for YAML; the error says to quote the line."""
    root = _project(tmp_path, "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n"
                              "  docstring:\n    - Search: rows\n  free: yes\n")
    _config, errors = config_read(root)
    assert any("quotes" in e.fix for e in errors)


def test_yaml_error_carries_the_parser_reason(tmp_path):
    """A broken YAML file says the parser's reason, not just 'valid YAML'."""
    root = _project(tmp_path, "tool: [unclosed\n")
    _config, errors = config_read(root)
    assert any("valid YAML" in e.expected and "expected" in e.expected for e in errors)
