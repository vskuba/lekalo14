"""Changed rules and what a person sees of them: before, after, files to fix."""
import os
import re
import subprocess
from pathlib import Path

from lekalo14.change import rules_change
from lekalo14.cli import main
from lekalo14.ratchet import PUT_BACK, ratchet_result, ways

PATTERN = '''tool:
  description: Tools.
  files: "tools/*.py"
  comment:
    contain: "Search: *"
'''


def test_moved_patterns_comment_indent_and_yaml_spellings_are_no_change(tmp_path):
    """A move, a comment, an indent, CRLF, BOM, a quoted key or flow style is no change."""
    old = {".lekalo14/project.yaml": b"format: 1\n",
           ".lekalo14/patterns.yaml": PATTERN.encode()}
    cases = (
        ("moved", {".lekalo14/patterns/tool.yaml": PATTERN}),
        ("indent", {".lekalo14/patterns.yaml":
                    'tool:\n    description: Tools.\n    files: "tools/*.py"\n'
                    '    comment:\n        contain: "Search: *"\n'}),
        ("comment", {".lekalo14/patterns.yaml":
                     '# head\ntool: # one\n  description: Tools. # two\n'
                     '  # inside\n  files: "tools/*.py"\n\n'
                     '  comment:\n    contain: "Search: *"\n'}),
        ("crlf", {".lekalo14/patterns.yaml": PATTERN.replace("\n", "\r\n")}),
        ("bom", {".lekalo14/patterns.yaml": "\ufeff" + PATTERN}),
        ("quoted", {".lekalo14/patterns.yaml":
                    '"tool":\n  description: Tools.\n  files: "tools/*.py"\n'
                    '  comment:\n    contain: "Search: *"\n'}),
        ("flow", {".lekalo14/patterns.yaml":
                  'tool: {description: Tools., files: "tools/*.py", '
                  'comment: {contain: "Search: *"}}\n'}),
    )
    for label, files in cases:
        root = _current(tmp_path / label, files)
        assert rules_change(old, root, []) == [], label


def test_changed_entries_in_debt_exceptions_and_project_are_shown(tmp_path):
    """Debt, exceptions and settings show the old entry and the new one."""
    cases = (
        (".lekalo14/debt.yaml",
         'tools/x.py:\n  "Search: *": "Search: *"\n',
         'tools/x.py:\n  "Search: *": "Search: *"\n  "Owner: *": "Owner: *"\n',
         '+   "Owner: *": "Owner: *"\n'),
        (".lekalo14/exceptions.yaml",
         'tools/x.py:\n  "Search: *": old\n',
         'tools/x.py:\n  "Search: *": old\n  "Owner: *": new\n',
         '+   "Owner: *": new\n'),
        (".lekalo14/project.yaml", "format: 1\nprofile: strict\n",
         "format: 1\nprofile: soft\n", "+ profile: soft\n"),
    )
    for rel, before, after, plus in cases:
        root = _current(tmp_path / Path(rel).stem, {rel: after})
        shown = rules_change({rel: before.encode()}, root, [])
        text = "\n".join(shown)
        assert f"BEFORE, {rel}:" in text, rel
        assert f"AFTER, {rel}:" in text, rel
        assert plus.strip() in text, rel


def test_the_lost_pattern_comes_first_among_forty_reworded_patterns(tmp_path):
    """Forty reworded patterns do not put the lost one below the cut."""
    old = []
    new = []
    for number in range(40):
        old.append(f'p{number}:\n  description: Old {number}.\n  files: "p{number}/*.py"\n')
        new.append(f'p{number}:\n  description: New {number}.\n  files: "p{number}/*.py"\n')
    old.append('lost:\n  description: Lost.\n  files: "lost/*.py"\n  text:\n'
               '    not_contain: "*bad*"\n')
    new.append('lost:\n  description: Lost.\n  files: "lost/*.py"\n')
    root = _current(tmp_path, {".lekalo14/patterns.yaml": "".join(new)})
    shown = rules_change({".lekalo14/patterns.yaml": "".join(old).encode()}, root,
                         ['lost/x.py: "*bad*" is no longer forbidden in its text (pattern lost)'])
    text = "\n".join(shown)
    assert text.index("lost:") < text.index("p0:")
    assert "and " in text and "more changed entries" in text


def test_a_tab_or_broken_yaml_is_shown_as_before_and_after(tmp_path):
    """A tab indentation and broken YAML do not crash the change reader."""
    old = {".lekalo14/project.yaml": b"format: 1\n",
           ".lekalo14/patterns.yaml": PATTERN.encode()}
    for label, current in (("tab", 'tool:\n\tdescription: Tools.\n\tfiles: "tools/*.py"\n'),
                           ("broken", "tool: [unclosed\n")):
        root = _current(tmp_path / label, {".lekalo14/patterns.yaml": current})
        text = "\n".join(rules_change(old, root, []))
        assert "BEFORE, .lekalo14/patterns.yaml:" in text, label
        assert "AFTER, .lekalo14/patterns.yaml:" in text, label
        assert current.splitlines()[0] in text, label


def test_a_deleted_yaml_file_is_shown_as_deleted(tmp_path):
    """Deleting .lekalo14/patterns.yaml shows the last entry and that it is gone."""
    root = _current(tmp_path, {".lekalo14/project.yaml": "format: 1\n"})
    text = "\n".join(rules_change({".lekalo14/patterns.yaml": PATTERN.encode()}, root, []))
    assert "BEFORE, .lekalo14/patterns.yaml:" in text
    assert "AFTER, .lekalo14/patterns.yaml:" in text
    assert "(tool is deleted)" in text


def test_a_very_long_entry_keeps_changed_lines_and_a_count(tmp_path):
    """A long entry stays readable: changed lines first, the rest counted."""
    old = ("tool:\n  description: Tools.\n  files: \"tools/*.py\"\n  text:\n"
           "    not_contain:\n" +
           "".join(f'      - "bad {number}"\n' for number in range(80)))
    new = old.replace('"bad 40"', '"good 40"')
    root = _current(tmp_path, {".lekalo14/patterns.yaml": new})
    shown = rules_change({".lekalo14/patterns.yaml": old.encode()}, root, [])
    text = "\n".join(shown)
    assert '..."' in text or "more lines" in text
    assert 'bad 40' in text and 'good 40' in text
    assert len(shown) < 80


def test_a_changed_validator_or_helper_shows_no_code_and_names_it(tmp_path, capsys):
    """Changed validator and helper code is not shown; LOST names the file's owner."""
    validator = '''"""Spot."""

BAD = "bad"


def spot_check(file):
    """Spot."""
    return "bad" if "bad" in file.anywhere else True
'''
    helper = '''"""Hash."""


def code_hash(text):
    """Hash."""
    return "bad" if text else "other"
'''
    user = '''"""Spot."""

from ..helpers.code_hash import code_hash

BAD = "bad"


def spot_check(file):
    """Spot."""
    return "bad" if code_hash(file.anywhere) == "bad" else True
'''
    cases = (
        ("validator", PATTERN + "  validators: [spot_check]\n", validator,
         "validator spot_check text changed", "def spot_check",
         "put the old validator spot_check back"),
        ("helper", PATTERN + "  validators: [spot_check]\n", user,
         "helper code_hash text changed", "def code_hash",
         "put the old helper code_hash back"),
    )
    for label, patterns, code, lost, absent, first in cases:
        files = {"tools/x.py": '"""Search: x\n"""\n',
                 ".lekalo14/validators/spot_check.py": code}
        if label == "helper":
            files[".lekalo14/helpers/code_hash.py"] = helper
        root, base = _base(tmp_path / label, patterns, files)
        if label == "helper":
            (root / ".lekalo14/helpers/code_hash.py").write_text(
                helper.replace('"other"', '"other2"'))
        elif label == "validator":
            (root / ".lekalo14/validators/spot_check.py").write_text(
                code.replace('return "bad" if', 'return "bad found" if'))
        code_run = main(["check", "--base", base, str(root)])
        out = capsys.readouterr().out
        assert code_run == 1, label
        assert lost in out, label
        assert "BEFORE," not in out and "AFTER," not in out, label
        assert "as in AFTER" not in out, label
        assert first in out, label
        assert "put back the file that was deleted or moved" not in out, label
        assert absent not in out, label


def test_the_first_way_shows_lines_to_put_back_and_the_file_repairs(tmp_path, capsys):
    """One short lost entry shows the plus lines and the old rules' file repairs."""
    root, base = _base(tmp_path, PATTERN, {"tools/x.py": '"""Search: x\n"""\n'})
    (root / ".lekalo14/patterns.yaml").write_text(PATTERN.split("  comment:")[0])
    (root / "tools/new.py").write_text("x = 1\n")
    code = main(["check", "--base", base, str(root)])
    out = capsys.readouterr().out
    assert code == 1
    assert "1. Keep the rule. Put the lines marked + back into .lekalo14/patterns.yaml:" in out
    assert "+   comment:" in out and '+     contain: "Search: *"' in out
    assert "Then fix the file:" in out
    assert "tools/new.py  add a line to a comment, for example: Search: ... (pattern tool)" in out
    assert "as in BEFORE below" not in out


def test_the_first_way_falls_back_after_ten_lines_or_more_than_one_entry():
    """More than ten lines or more than one entry is sent to BEFORE below, with repairs."""
    change = ["BEFORE, .lekalo14/patterns.yaml:", *[f"-   line {n}" for n in range(11)],
              "", "AFTER, .lekalo14/patterns.yaml:", "  tool:", ""]
    out = "\n".join(ways(PUT_BACK, "abc", change=change,
                         broken=["tools/x.py  add a line to a comment, for example: Search: ... (pattern tool)"]))
    assert "put them back as in BEFORE below" in out
    assert "Put the lines marked +" not in out
    assert "Then fix the file:" in out
    assert "tools/x.py  add a line to a comment" in out
    two = ["BEFORE, .lekalo14/patterns.yaml:", "-   one", "",
           "AFTER, .lekalo14/patterns.yaml:", "  one", "",
           "BEFORE, .lekalo14/patterns.yaml:", "-   two", "",
           "AFTER, .lekalo14/patterns.yaml:", "  two", ""]
    out = "\n".join(ways(PUT_BACK, "abc", change=two,
                         broken=["tools/a.py  add a line (pattern tool)"]))
    assert "put them back as in BEFORE below" in out
    assert "Then fix the file:" in out
    assert "tools/a.py  add a line" in out


def test_broken_files_are_named_by_earlier_rules_but_not_secret_lines(tmp_path, capsys):
    """Old place rules name contain, not_contain, new, binary and link files; debt stays debt."""
    patterns = (
        'tool:\n  description: Tools.\n  files: "tools/*.py"\n'
        '  comment:\n    contain: "Search: *"\n'
        'doc:\n  description: Docs.\n  files: "docs/*.md"\n'
        '  text:\n    not_contain: "*forbidden*"\n'
    )
    files = {
        "tools/missing.py": '"""Search: x\n"""\n',
        "tools/debt.py": "x = 1\n",
        "docs/clean.md": "ordinary text\n",
        ".lekalo14/debt.yaml": 'tools/debt.py:\n  "Search: *": "Search: *"\n',
    }
    root, base = _base(tmp_path / "docs-link", patterns, files)
    (root / "tools/missing.py").write_text('"""Search: x\n"""\n')
    (root / ".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/*.py"\n'
        'doc:\n  description: Docs.\n  files: "docs/*.md"\n')
    (root / "tools/new.py").write_text("x = 1\n")
    (root / "docs/forbidden.md").write_text("forbidden do-not-print-me\n")
    (root / "docs/blob.md").write_bytes(b"\x00\xff\xfe binary")
    os.symlink(root / "docs/forbidden.md", root / "docs/link.md")
    for number in range(12):
        (root / f"tools/many{number}.py").write_text("x = 1\n")
    result = ratchet_result(root, base)
    broken = "\n".join(result.broken)
    assert "tools/new.py  add a line to a comment" in broken
    assert "tools/many0.py  add a line to a comment" in broken
    assert 'docs/forbidden.md:1  remove this line: "*forbidden*" is forbidden (pattern doc)' in broken
    assert "docs/blob.md:1  not a text file" in broken
    assert "docs/link.md" in broken and "docs/link.md:1  remove this line" in broken
    assert "tools/debt.py" not in broken
    assert "do-not-print-me" not in broken
    out_run = main(["check", "--base", base, str(root)])
    out = capsys.readouterr().out
    assert out_run == 1
    assert "do-not-print-me" not in out
    assert all(f"tools/many{number}.py  add a line" in out for number in range(12))
    assert "Then fix the files:" in out


def _current(root, files):
    """A root with the current .lekalo14 files and a minimal project file."""
    root = Path(root)
    folder = root / ".lekalo14"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def _run_git(root, *args):
    """Run git in a throwaway project."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=root, check=True, capture_output=True)


def _head(root):
    """The full hash of HEAD."""
    run = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                         capture_output=True, text=True)
    return run.stdout.strip()


def _base(root, patterns, files):
    """A committed base project with these files and patterns; return root and hash."""
    root = Path(root)
    files = {".lekalo14/patterns.yaml": patterns, **files}
    _current(root, files)
    _run_git(root, "init", "-q", "-b", "master")
    _run_git(root, "add", "-A")
    _run_git(root, "commit", "-qm", "base")
    return root, _head(root)

