"""Acceptance: contract promises that had no test before the format 1 freeze."""
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.gaps import gaps_line, gaps_path

CODE = """tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: "Search: *"
"""
GOOD = '"""Search: x\n"""\n'


def project(tmp_path, patterns, files=None, extra=None, project_text="format: 1\n"):
    """A git project with the given patterns, files and extra .lekalo14 files."""
    root = tmp_path / "proj"
    root.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text(project_text)
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def test_single_value_forms_stand_for_lists(tmp_path):
    """A single value stands for a list in except, validators and ignore files."""
    patterns = CODE.replace('  comment:', '  except: "tools/skip.py"\n'
                            '  validators: spot_check\n  comment:')
    root = project(tmp_path, patterns, {"tools/x.py": GOOD},
                   extra={"validators/spot_check.py":
                          '"""Spot."""\n\nBAD = "bad"\n\n\n'
                          'def spot_check(file):\n    """Spot."""\n'
                          '    return "bad" if "bad" in file.anywhere else True\n'},
                   project_text="format: 1\nignore:\n  files: vendor/**\n"
                                "  description: ignored\n")
    assert lekalo14_check(root) == []


def test_foreign_files_in_the_folder_are_errors(tmp_path):
    """A file that is not in the contract list is an error, with its line."""
    root = project(tmp_path, CODE, {"tools/x.py": GOOD}, extra={"zzz.txt": "hi\n"})
    assert any("zzz.txt" in e and "only the files" in e for e in lekalo14_check(root))


def test_removed_files_are_named_as_removed(tmp_path):
    """links.yaml, checks.py and read.yaml are gone and say so."""
    root = project(tmp_path, CODE, {"tools/x.py": GOOD},
                   extra={"links.yaml": "{}\n", "checks.py": "x = 1\n",
                          "read.yaml": "{}\n"})
    errors = lekalo14_check(root)
    for name in ("links.yaml", "checks.py", "read.yaml"):
        assert any(name in e for e in errors), errors


def test_patterns_split_and_single_form_are_not_both(tmp_path):
    """An unimported patterns/ file beside patterns.yaml is an unread file, not a second form."""
    root = project(tmp_path, CODE, {"tools/x.py": GOOD})
    (root / ".lekalo14/patterns").mkdir()
    (root / ".lekalo14/patterns/other.yaml").write_text(
        "other:\n  description: Other.\n  files: 'other/**'\n")
    assert any("nobody reads it; import it or remove it" in e for e in lekalo14_check(root))


def test_patterns_split_only_reads_each_topic(tmp_path):
    """A split patterns/ folder without patterns.yaml reads every topic file."""
    root = project(tmp_path, "", {"tools/x.py": GOOD, "other/a.py": "x = 1\n"})
    (root / ".lekalo14/patterns.yaml").unlink()
    folder = root / ".lekalo14/patterns"
    folder.mkdir()
    (folder / "tools.yaml").write_text(CODE)
    (folder / "other.yaml").write_text(
        "other:\n  description: Other.\n  files: 'other/**'\n")
    assert lekalo14_check(root) == []


def test_step1_errors_hide_step2_errors(tmp_path):
    """A step 1 error returns alone; step 2 is not run on a refused pattern."""
    patterns = CODE.replace("  description:", "  bogus: 1\n  description:") + \
        "other:\n  description: Other.\n  files: 'other/{name}.py'\n" \
        '  comment:\n    contain: "Search: *"\n'
    root = project(tmp_path, patterns, {"tools/x.py": GOOD})
    errors = lekalo14_check(root)
    assert any("did you mean" in e or "a known field" in e for e in errors)
    assert not any("a file of the pattern" in e for e in errors)


def test_old_spellings_say_what_to_write(tmp_path):
    """why, top-level text, type and removed fields each name the new form."""
    root = project(tmp_path, "tool:\n  why: Tools.\n  files: 'tools/{name}.py'\n"
                             "  docstring: 'Search: *'\n  contain:\n    code: 'def *(*'\n"
                             "  type: code\n",
                   {"tools/x.py": GOOD})
    errors = lekalo14_check(root)
    assert any("why" in e and "description" in e for e in errors)
    assert any("docstring" in e and "comment:" in e for e in errors)
    assert any("code:" in e and "contain" in e for e in errors)
    assert any("type" in e and "remove" in e for e in errors)


def test_a_forbidden_line_is_checked_in_the_named_zone(tmp_path):
    """not_contain text catches any line; docstring and code are separate zones."""
    patterns = CODE.replace('    contain: "Search: *"',
                            '    contain: "Search: *"\n    not_contain: "*TODO*"')
    root = project(tmp_path, patterns, {"tools/x.py": GOOD + "# TODO\n"})
    assert any("*TODO*" in e for e in lekalo14_check(root))


def test_a_validator_writes_no_bytecode(tmp_path):
    """Loading a validator writes no __pycache__, so a second check repeats the first."""
    patterns = CODE + "  validators: [spot]\n"
    root = project(tmp_path, patterns, {"tools/x.py": GOOD},
                   extra={"validators/spot.py":
                          '"""Spot."""\n\nBAD = "bad"\n\n\n'
                          'def spot(file):\n    """Spot."""\n'
                          '    return "bad" if "bad" in file.anywhere else True\n'})
    first = lekalo14_check(root)
    assert first == lekalo14_check(root)
    assert not any("__pycache__" in e for e in first)


def test_lekalo_test_call_has_no_only(tmp_path):
    """A test of a part does not stand for the whole: only= is not in the call."""
    root = project(tmp_path, CODE, {
        "tools/x.py": GOOD,
        "tests/test_lekalo14.py": "from lekalo14 import lekalo14_check\n\n"
                                  "def test_lekalo14():\n"
                                  '    assert lekalo14_check(".", only="files") == []\n'})
    assert any("only" in e for e in lekalo14_check(root))
    root.joinpath("tests/test_lekalo14.py").write_text(
        "from lekalo14 import lekalo14_check\n\n"
        "def test_lekalo14():\n"
        '    assert lekalo14_check(".") == []\n')
    assert not any("only" in e for e in lekalo14_check(root))


def test_same_name_in_a_line_must_repeat_its_text():
    """The same gap name twice in a line must capture the same text."""
    assert gaps_line('"{a}-{a}"').match('"x-x"') == {"a": "x"}
    assert gaps_line('"{a}-{a}"').match('"x-y"') is None


def test_optional_gap_in_a_line_may_be_empty():
    """{name?} in a line may be empty, and may hold text when it stands."""
    assert gaps_line("a {x?} b").match("a  b") == {"x": ""}
    assert gaps_line("a {x?} b").match("a z b") == {"x": "z"}


def test_path_gap_needs_fixed_text_and_two_gaps_never_touch():
    """A path of gaps only, or two gaps touching, is refused at once."""
    from lekalo14.gaps import GapError

    for raw in ("**", "{name}", "{a}{b}"):
        try:
            gaps_path(raw)
        except GapError:
            continue
        raise AssertionError(raw)


def test_debt_for_a_forbidden_line_records_the_line(tmp_path):
    """Debt for a not_contain line records the line itself, not the pattern."""
    patterns = CODE.replace('    contain: "Search: *"',
                            '    contain: "Search: *"\n    not_contain: "*TODO*"')
    root = project(tmp_path, patterns, {"tools/x.py": GOOD + "# TODO fix it\n"},
                   extra={"debt.yaml": 'tools/x.py:\n  "*TODO*": "# TODO fix it"\n'})
    assert not any("*TODO*" in e for e in lekalo14_check(root))
    assert any("*TODO*" in e for e in lekalo14_check(root, profile="strict"))


def test_check_base_names_a_lost_rule_once(tmp_path, capsys):
    """--base prints the summary once and each lost check once."""
    root = project(tmp_path, CODE, {"tools/x.py": GOOD})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert out.count("STOPPED  the deploy will not pass:") == 1
    assert out.count('"Search: *" is no longer checked in its comments (pattern tool)') == 1


def test_init_upgrade_rejects_a_newer_format(tmp_path):
    """--upgrade on a format the package does not know says so, exit 1."""
    root = project(tmp_path, "x:\n  description: X.\n  files: 'x/{name}.py'\n",
                   {"x/a.py": "x\n"}, project_text="format: 2\n")
    assert main(["init", "--upgrade", str(root)]) == 1


def test_config_read_accepts_a_mapping_files_value(tmp_path):
    """A mapping where a path belongs is a clean error, not a string of the mapping."""
    root = project(tmp_path, "x:\n  description: X.\n  files:\n    a: b\n",
                   {"x/a.py": "x\n"})
    _config, errors = config_read(root)
    assert any("a path" in e.expected for e in errors)


def test_only_categories_and_profiles_on_a_broken_pattern_file(tmp_path):
    """A broken pattern file is returned with any only, soft and strict alike."""
    root = project(tmp_path, CODE.replace("  description:", "  bogus: 1\n  description:"),
                   {"tools/x.py": GOOD})
    for only in (None, "files", "structure", "patterns"):
        assert any("a known field" in e for e in lekalo14_check(root, only=only))
        assert any("a known field" in e for e in
                   lekalo14_check(root, profile="strict", only=only))


def test_code_place_is_for_files_with_code_and_text_is_any_file(tmp_path):
    """A code requirement on a Markdown file names text; text works for any file."""
    root = project(tmp_path, "doc:\n  description: Docs.\n  files: 'docs/{name}.md'\n"
                             '  code:\n    contain: "Search: *"\n',
                   {"docs/a.md": "Search: x\n"})
    assert any("text" in e for e in lekalo14_check(root))
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "doc:\n  description: Docs.\n  files: 'docs/{name}.md'\n"
        '  text:\n    contain: "Search: *"\n')
    assert lekalo14_check(root) == []
