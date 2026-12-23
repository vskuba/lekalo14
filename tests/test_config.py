"""config_read: safe text YAML, one field table, steps 1 and 2."""
from pathlib import Path

import pytest

from lekalo14.config import config_read

GOOD_PATTERN = """tool:
  why: One module, one job.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  except: "tools/*/*_test.py"
  docstring: "Search: *"
  type: code
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""


_count = 0


def make(tmp_path, project="format: 1\n", patterns=GOOD_PATTERN, extra=None):
    global _count
    _count += 1
    folder = tmp_path / f"case{_count}" / ".lekalo14"
    folder.mkdir(parents=True)
    (folder / "project.yaml").write_text(project)
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        (folder / name).write_text(text)
    return folder


def test_good_project_reads_with_no_errors(tmp_path):
    """A valid format 1 project reads clean and carries its patterns."""
    config, errors = config_read(make(tmp_path))
    assert errors == []
    assert config.format == 1 and "tool" in config.patterns


def test_unknown_field_suggests_only_one_letter_off(tmp_path):
    """An unknown field names the nearest known one, by one letter only."""
    patterns = GOOD_PATTERN.replace("docstring:", "docstrin:")
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert any("did you mean 'docstring'" in e.expected for e in errors)
    assert errors[0].line == 5


def test_repeated_key_and_anchor_and_tag_are_errors(tmp_path):
    """A repeated key, an anchor and a tag each fail with file and line."""
    patterns = GOOD_PATTERN + 'tool:\n  why: again\n'
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors and errors[0].line == 10
    patterns = GOOD_PATTERN.replace('files: "tools/', 'files: &f "tools/')
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors and "anchor" in errors[0].expected
    patterns = GOOD_PATTERN.replace('why: One module', 'why: !!str One module')
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors and "tag" in errors[0].expected


def test_values_stay_text_and_format_must_be_known(tmp_path):
    """`no` stays text in an ignore entry; a missing or newer format is clear."""
    extra = {"project.yaml": ""}
    folder = make(tmp_path, project="format: 1\nignore:\n  - files: vendor/**\n    why: no\n")
    config, errors = config_read(folder)
    assert errors == [] and config.ignore[0]["why"] == "no"
    _config, errors = config_read(make(tmp_path, project="format: 2\n"))
    assert any("format 2" in e.expected for e in errors)
    _config, errors = config_read(make(tmp_path, project="ignore: []\n"))
    assert any("format" in e.expected for e in errors)


def test_pattern_without_requirement_is_an_error(tmp_path):
    """A pattern that checks nothing must say free: yes."""
    patterns = "tool:\n  why: Nothing.\n  files: 'tools/*.py'\n"
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert any("the 'type' field" in e.expected for e in errors)
    patterns = "tool:\n  type: free\n  why: Nothing.\n  files: 'tools/*.py'\n"
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors == []


def test_link_target_and_gaps_are_checked_in_step_2(tmp_path):
    """A link names an existing pattern and only gaps the source can fill."""
    extra = {"links.yaml": "tool -> missing: docs/{page}.md\n"}
    _config, errors = config_read(make(tmp_path, extra=extra))
    assert any("missing" in e.expected for e in errors)
    extra = {"links.yaml": "tool -> doc: docs/tool/{other}.md\n"}
    _config, errors = config_read(make(tmp_path, extra=extra))
    assert any("'other'" in e.expected for e in errors)


def test_check_function_needs_docstring_and_bad_text(tmp_path):
    """A check function carries its reason as docstring and a BAD text it catches."""
    patterns = GOOD_PATTERN.replace('docstring: "Search: *"\n', 'check: spot_it\n')
    checks = 'def spot_it(path):\n    \"\"\"Spot it.\"\"\"\n    return [(1, "x", "y")] if "BAD" in path.read_text() else []\n'
    folder = make(tmp_path, patterns=patterns, extra={"checks.py": checks})
    _config, errors = config_read(folder)
    assert any("_BAD" in e.expected for e in errors)
    checks += 'spot_it_BAD = "BAD"\n'
    folder = make(tmp_path, patterns=patterns, extra={"checks.py": checks})
    _config, errors = config_read(folder)
    assert errors == []
