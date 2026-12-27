"""config_read: safe text YAML, four places, old spelling messages, validators and helpers."""
import subprocess

import pytest

from lekalo14.config import config_read

GOOD_PATTERN = """tool:
  description: One module, one job.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  except: "tools/*/*_test.py"
  comment:
    contain: "Search: *"
  code:
    contain: "def *(*"
  text:
    not_contain: "TODO*"
"""


_count = 0


def make(tmp_path, project="format: 1\n", patterns=GOOD_PATTERN, extra=None,
         files=None):
    """Write one case folder and return its .lekalo14 path."""
    global _count
    _count += 1
    root = tmp_path / f"case{_count}"
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    folder = root / ".lekalo14"
    folder.mkdir(parents=True)
    for name, text in (files or {}).items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    (folder / "project.yaml").write_text(project)
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return folder


def test_good_project_reads_with_no_errors(tmp_path):
    """A valid project reads clean and carries its patterns and four place lines."""
    config, errors = config_read(make(tmp_path))
    assert errors == []
    assert config.format == 1 and "tool" in config.patterns
    places = {req["place"] for req in config.patterns["tool"]["requirements"]}
    assert places == {"comment", "code", "text"}


def test_unknown_field_suggests_only_one_letter_off(tmp_path):
    """An unknown field names the nearest known one, by one letter only."""
    patterns = GOOD_PATTERN.replace("    contain:", "    contian:")
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert any("did you mean 'contain'" in e.expected for e in errors)


def test_old_spellings_say_what_to_write(tmp_path):
    """Every old field names the new line, or the sentence why it is gone."""
    cases = [
        ("tool:\n  why: One module.\n  files: 'tools/*.py'\n", "description: One module"),
        ("tool:\n  description: One module.\n  files: 'tools/*.py'\n  docstring: 'Search: *'\n",
         "comment:"),
        ("tool:\n  description: One module.\n  files: 'tools/*.py'\n  contain:\n    docstring: 'Search: *'\n",
         "comment:"),
        ("tool:\n  description: One module.\n  files: 'tools/*.py'\n  contain:\n    code: 'def *(*'\n",
         "code:"),
        ("tool:\n  description: One module.\n  files: 'tools/*.py'\n  not_contain:\n    text: TODO\n",
         "not_contain"),
        ("tool:\n  description: One module.\n  files: 'tools/*.py'\n  never:\n    text: TODO\n",
         "not_contain"),
        ("tool:\n  description: One module.\n  files: 'tools/*.py'\n  check: spot\n",
         "validators"),
    ]
    for patterns, new in cases:
        _config, errors = config_read(make(tmp_path, patterns=patterns))
        assert errors and any(new in e.fix or new in e.expected for e in errors), (patterns, errors)
    for field in ("type", "test", "doc", "tests", "read_by", "uses", "advice", "empty"):
        patterns = "tool:\n  description: One module.\n  files: 'tools/*.py'\n  %s: gone\n" % field
        _config, errors = config_read(make(tmp_path, patterns=patterns))
        assert errors and any("gone" in e.expected or "remove it" in e.fix for e in errors), field
    patterns = "tool:\n  description: One module.\n  files: 'tools/*.py'\n  test: none, no tests yet\n"
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors and any("links" in e.fix for e in errors)


def test_removed_files_are_errors(tmp_path):
    """checks.py, links.yaml, read.yaml and allowed.yaml are gone with their replacement."""
    for name, expected in (("checks.py", "validators"), ("links.yaml", "links"),
                           ("read.yaml", "pages"), ("allowed.yaml", "LEKALO14_CONSENT")):
        _config, errors = config_read(make(tmp_path, extra={name: "{}\n"}))
        assert errors and any(expected in (e.expected + e.fix) for e in errors), name


def test_repeated_key_and_anchor_and_tag_are_errors(tmp_path):
    """A repeated key, an anchor and a tag each fail with file and line."""
    patterns = GOOD_PATTERN + 'tool:\n  description: again\n'
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors and "one value per key" in errors[0].expected
    patterns = GOOD_PATTERN.replace('files: "tools/', 'files: &f "tools/')
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors and "anchor" in errors[0].expected
    patterns = GOOD_PATTERN.replace('description: One module', 'description: !!str One module')
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors and "tag" in errors[0].expected


def test_values_stay_text_and_format_must_be_known(tmp_path):
    """`no` stays text in an ignore entry; a missing or newer format is clear."""
    folder = make(tmp_path, project="format: 1\nignore:\n  - files: vendor/**\n    description: no\n")
    config, errors = config_read(folder)
    assert errors == [] and config.ignore[0]["description"] == "no"
    _config, errors = config_read(make(tmp_path, project="format: 2\n"))
    assert any("format 2" in e.expected for e in errors)
    _config, errors = config_read(make(tmp_path, project="ignore: []\n"))
    assert any("format" in e.expected for e in errors)


def test_profile_is_soft_or_strict(tmp_path):
    """The project profile is a setting, soft by default, strict when written."""
    config, errors = config_read(make(tmp_path))
    assert errors == [] and config.profile == "soft"
    config, errors = config_read(make(tmp_path, project="format: 1\nprofile: strict\n"))
    assert errors == [] and config.profile == "strict"
    _config, errors = config_read(make(tmp_path, project="format: 1\nprofile: loud\n"))
    assert any("soft or strict" in e.expected for e in errors)


def test_place_only_pattern_is_valid(tmp_path):
    """A pattern with files and no lines checks the place only; files is required."""
    patterns = "tool:\n  description: Nothing.\n  files: 'tools/*.py'\n"
    config, errors = config_read(make(tmp_path, patterns=patterns))
    assert errors == [] and config.patterns["tool"]["requirements"] == []
    patterns = "tool:\n  description: Nothing.\n"
    _config, errors = config_read(make(tmp_path, patterns=patterns))
    assert any("files" in e.expected for e in errors)


def test_validator_needs_function_docstring_and_bad_text(tmp_path):
    """A validator is written there, has a docstring and a BAD text it catches."""
    patterns = GOOD_PATTERN + "  validators: [spot_it]\n"
    good = '''"""Spot it."""

BAD = "BAD"


def spot_it(file):
    """Spot it."""
    return "found" if "BAD" in file.anywhere else True
'''
    folder = make(tmp_path, patterns=patterns, extra={"validators/spot_it.py": good})
    _config, errors = config_read(folder)
    assert errors == []
    bad = good.replace('def spot_it(file):\n    """Spot it."""\n', 'def spot_it(file):\n')
    _config, errors = config_read(make(tmp_path, patterns=patterns,
                                       extra={"validators/spot_it.py": bad}))
    assert any("docstring" in e.expected for e in errors)
    bad = good.replace('BAD = "BAD"', 'spot_it_BAD = "BAD"')
    _config, errors = config_read(make(tmp_path, patterns=patterns,
                                       extra={"validators/spot_it.py": bad}))
    assert any("BAD" in e.expected for e in errors)
    bad = good.replace('return "found" if "BAD" in file.anywhere else True', 'return True')
    folder = make(tmp_path, patterns=patterns,
                  extra={"validators/spot_it.py": bad},
                  files={"tools/db_/db_read.py": '"""Search: x\n"""\ndef db_read():\n    pass\n'})
    from lekalo14 import lekalo14_check
    errors = lekalo14_check(folder.parent)
    assert any("BAD" in e for e in errors), errors


def test_validator_bad_may_be_a_list_and_every_sample_must_be_caught(tmp_path):
    """BAD is one text or a list of texts; each sample that gets through is named."""
    patterns = GOOD_PATTERN + "  validators: [spot_it]\n"
    good = '''"""Spot it."""

BAD = ["first line\\nsecond", "another line"]


def spot_it(file):
    """Spot it."""
    return "found" if "first line" in file.anywhere else True
'''
    folder = make(tmp_path, patterns=patterns, extra={"validators/spot_it.py": good},
                  files={"tools/db_/db_read.py": '"""Search: x\n"""\ndef db_read():\n    pass\n'})
    from lekalo14 import lekalo14_check
    errors = lekalo14_check(folder.parent)
    assert any("sample 2" in e and "another line" in e for e in errors), errors
    good = good.replace('"first line" in file.anywhere', '"line" in file.anywhere')
    folder = make(tmp_path, patterns=patterns, extra={"validators/spot_it.py": good},
                  files={"tools/db_/db_read.py": '"""Search: x\n"""\ndef db_read():\n    pass\n'})
    assert lekalo14_check(folder.parent) == []


def test_validator_bad_mapping_first_file_needs_a_text(tmp_path):
    """Only the first file of a BAD mapping needs a text; any later file may be empty."""
    from lekalo14.config import bad_literal
    samples, error, _line = bad_literal('BAD = {"a.py": "bad", "b.py": ""}')
    assert error is None and samples == [({}, [("a.py", "bad"), ("b.py", "")])]
    samples, error, _line = bad_literal('BAD = {"__init__.py": "", "a.py": "bad"}')
    assert samples is None and "non-empty" in error


def test_validator_bad_list_may_mix_texts_and_mappings(tmp_path):
    """A BAD list holds texts and mappings together, each as its own sample."""
    from lekalo14.config import bad_literal
    samples, error, _line = bad_literal('BAD = ["one", {"b.py": "two", "__init__.py": ""}]')
    assert error is None
    assert samples == [({}, [("sample.txt", "one")]),
                       ({}, [("b.py", "two"), ("__init__.py", "")])]
    samples, error, _line = bad_literal('BAD = ["one", 2]')
    assert samples is None


def test_validator_bad_empty_or_not_literal_is_an_error(tmp_path):
    """An empty BAD, a mapping or a bad repetition is an error, without running the file."""
    patterns = GOOD_PATTERN + "  validators: [spot_it]\n"
    good = '''"""Spot it."""

BAD = {bad}


def spot_it(file):
    """Spot it."""
    return "bad" if "bad" in file.anywhere else True
'''
    for bad in ('""', "[]", "{}", '{"": "bad"}', '{"../out": "bad"}', '"bad" * 0', '"bad" * -1'):
        folder = make(tmp_path, patterns=patterns,
                      extra={"validators/spot_it.py": good.format(bad=bad)})
        _config, errors = config_read(folder)
        assert errors and any("BAD" in e.expected for e in errors), (bad, errors)
    marker = tmp_path / "marker"
    side_effect = '''"""Spot it."""

import subprocess
from pathlib import Path

BAD = Path({path!r}).write_text("x")


def spot_it(file):
    """Spot it."""
    return "bad"
'''.format(path=str(marker))
    folder = make(tmp_path, patterns=patterns,
                  extra={"validators/spot_it.py": side_effect})
    _config, errors = config_read(folder)
    assert errors and any("literal" in e.expected for e in errors), errors
    assert not marker.exists()


def test_bad_built_by_multiply_and_add_is_read_from_the_tree(tmp_path):
    """BAD may be a text repeated by a whole number, or texts added together."""
    from lekalo14 import lekalo14_check
    patterns = GOOD_PATTERN + "  validators: [spot_it]\n"
    validator = '''"""Spot it."""

BAD = "bad\\n" * 3 + "more"


def spot_it(file):
    """Spot it."""
    return "bad" if "bad" in file.anywhere else True
'''
    folder = make(tmp_path, patterns=patterns,
                  extra={"validators/spot_it.py": validator})
    _config, errors = config_read(folder)
    assert errors == [], errors
    assert lekalo14_check(folder.parent) == []


def test_bad_repeated_fifty_one_lines_is_probed(tmp_path):
    """BAD = "x = 1\n" * 51 is a sample of fifty-one lines, probed like any other."""
    from lekalo14 import lekalo14_check
    patterns = GOOD_PATTERN + "  validators: [spot_it]\n"
    validator = '''"""Spot it."""

BAD = "x = 1\\n" * 51


def spot_it(file):
    """Spot it."""
    return True
'''
    folder = make(tmp_path, patterns=patterns,
                  extra={"validators/spot_it.py": validator},
                  files={"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n\ndef read():\n    return 1\n'})
    _config, errors = config_read(folder)
    assert errors == [], errors
    assert any("BAD" in error for error in lekalo14_check(folder.parent))


def test_unused_and_imported_validators(tmp_path):
    """An unused validator is fine; an imported function is not written there."""
    folder = make(tmp_path, extra={"validators/dead.py": '"""Dead."""\nBAD = "x"\ndef dead(file):\n    """Dead."""\n    return "x"\n'})
    _config, errors = config_read(folder)
    assert errors == []
    patterns = GOOD_PATTERN + "  validators: [spot_it]\n"
    imported = '''"""Imported."""

from other import spot_it

BAD = "x"
'''
    _config, errors = config_read(make(tmp_path, patterns=patterns,
                                       extra={"validators/spot_it.py": imported}))
    assert any("written in" in e.expected for e in errors)


def test_helper_needs_function_docstring_and_loads(tmp_path):
    """A helper has the function named after its file and a docstring, and loads."""
    patterns = GOOD_PATTERN + "  validators: [spot_it]\n"
    good_validator = '''"""Spot it."""

from ..helpers.code_hash import code_hash

BAD = "bad"


def spot_it(file):
    """Spot it."""
    return "bad" if code_hash(file.text) == "x" else True
'''
    helper = '''"""Hash code."""


def code_hash(text):
    """Hash code."""
    return "x" if text else "y"
'''
    folder = make(tmp_path, patterns=patterns,
                  extra={"validators/spot_it.py": good_validator,
                         "helpers/code_hash.py": helper})
    _config, errors = config_read(folder)
    assert errors == []
    folder = make(tmp_path, patterns=patterns,
                  extra={"validators/spot_it.py": good_validator},
                  files={"tools/db_/db_read.py": '"""Search: x\n"""\ndef db_read():\n    pass\n'})
    from lekalo14 import lekalo14_check
    errors = lekalo14_check(folder.parent)
    assert any("code_hash" in e for e in errors), errors
    bad = helper.replace('def code_hash(text):\n    """Hash code."""\n', 'def code_hash(text):\n')
    _config, errors = config_read(make(tmp_path, patterns=patterns,
                                       extra={"validators/spot_it.py": good_validator,
                                              "helpers/code_hash.py": bad}))
    assert any("docstring" in e.expected for e in errors)


def test_a_comment_may_follow_a_closed_list_but_not_a_plain_value(tmp_path):
    """After `[a, b]` nothing can vanish; after a plain value a `#` stays an error."""
    head = "tool:\n  description: Tools.\n  files: 'app/*.py'\n  comment:\n    contain: "
    good, errors = config_read(make(tmp_path, patterns=head + "[one, two]  # both\n").parent)
    assert errors == []
    assert [one["gap"].raw for one in good.patterns["tool"]["requirements"]] == ["one", "two"]
    for value in ("# *", "one  # two", "[one # two]", "[one] two  # three"):
        _config, errors = config_read(make(tmp_path, patterns=head + value + "\n").parent)
        assert errors, value


@pytest.mark.parametrize("line", ['files: !!seq ["a.py"]', "code: !!map\n    contain: x"])
def test_a_tag_on_a_list_or_a_mapping_is_an_error(tmp_path, line):
    """No tag stands anywhere, not only on a plain value."""
    from lekalo14.read import read_yaml
    file = tmp_path / "patterns.yaml"
    file.write_text(f"one:\n  description: One thing\n  {line}\n", encoding="utf-8")
    _value, errors = read_yaml(file)
    assert [(error.line, error.expected) for error in errors] == [(3, "no tag")]


@pytest.mark.parametrize("line", ["{name?}y", "x{name?}", "x{name?}y", "{name}x", "* x *", "{a}-{b}-{a}"])
def test_a_line_with_fixed_text_proves_itself(line):
    """An empty gap at the start or the end leaves the fixed text to prove the line."""
    from lekalo14.config import _prove
    from lekalo14.gaps import gaps_line
    assert _prove(gaps_line(line))
