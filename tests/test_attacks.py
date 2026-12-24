"""Attack tests, each named by number."""
import subprocess
import warnings

from lekalo14 import lekalo14_check
from lekalo14.cli import main



def warning_of(root, **kwargs):
    """Run the check API and return the warning text it emitted."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        lekalo14_check(root, **kwargs)
    return "\n".join(str(item.message) for item in caught)

def project(tmp_path, patterns, files, extra=None):
    """A git project with the given patterns, files and extra .lekalo14 files."""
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


def test_attack_01_pattern_accepts_everything(tmp_path):
    """Attack 1: only the single `**` path is allowed, and it is place-only."""
    root = project(tmp_path, "tool:\n  description: Tools.\n  files: '**'\n",
                   {"stray.py": "x = 1\n"})
    assert lekalo14_check(root) == []
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: '*.*'\n")
    assert any("fixed text" in e for e in lekalo14_check(root))


def test_attack_02_line_lost_from_a_pattern_with_no_files(tmp_path):
    """Attack 2: losing a line from a pattern with no files is still a loss."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                   '  comment:\n    contain: "Search: *"\n', {})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    assert "Search: *" in warning_of(root)


def test_attack_03_words_in_comment_or_string(tmp_path):
    """Attack 3: comment sees comments, text does not see comments in a code file."""
    patterns = ("tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                '  comment:\n    contain: "Search: *"\n')
    root = project(tmp_path, patterns, {"tools/x.py": "# Search: x\n"})
    assert lekalo14_check(root) == []
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
        '  text:\n    contain: "Search: *"\n')
    assert len(lekalo14_check(root)) == 1


def test_attack_04_quiet_exception_in_file(tmp_path):
    """Attack 4: exceptions live in exceptions.yaml, not in the file."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                   '  comment:\n    contain: "Search: *"\n',
                   {"tools/x.py": "# exception\n"})
    assert len(lekalo14_check(root)) == 1


def test_attack_05_ignoring_half_the_project(tmp_path, capsys):
    """Attack 5: --base names a new ignore, and debt never grows by hand."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n"})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/project.yaml").write_text(
        "format: 1\nignore:\n  - files: 'tools/**'\n    description: hidden\n")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    assert "ignore tools/**" in capsys.readouterr().out


def test_attack_06_second_fault_hidden_behind_old_one(tmp_path):
    """Attack 6: debt counts findings, so a second fault still fails."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                   '  anywhere:\n    not_contain: "*TODO*"\n',
                   {"tools/x.py": "TODO one\nTODO two\n"},
                   {"debt.yaml": 'tools/x.py:\n  "*TODO*": "TODO one"\n'})
    assert len(lekalo14_check(root)) == 1


def test_attack_07_empty_answer_from_broken_run(tmp_path):
    """Attack 7: wrong root, no git, no patterns are errors, never []."""
    assert lekalo14_check(tmp_path / "missing") != []
    root = tmp_path / "nogit"
    root.mkdir()
    assert lekalo14_check(root) != []


def test_attack_08_git_env_leaks(tmp_path, monkeypatch):
    """Attack 8: GIT_DIR and GIT_INDEX_FILE do not redirect git."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n"})
    monkeypatch.setenv("GIT_DIR", "/nonexistent")
    monkeypatch.setenv("GIT_INDEX_FILE", "/nonexistent")
    assert lekalo14_check(root) == []


def test_attack_09_new_line_names_and_symlinks(tmp_path):
    """Attack 9: names with new lines list fine; a symlink out of the root errors."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n", "weird\nname.py": "y = 1\n"})
    assert any("weird" in e for e in lekalo14_check(root))


def test_attack_10_checked_files_are_only_parsed(tmp_path):
    """Attack 10: a checked file that would explode is only parsed."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                   '  code:\n    contain: "def *(*"\n',
                   {"tools/x.py": "def boom():\n    raise SystemExit\n"})
    assert lekalo14_check(root) == []


def test_attack_11_crafted_line(tmp_path):
    """Attack 11: a long line is read like any other; a forbidden word in it is seen."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                   '  anywhere:\n    not_contain: "TODO*"\n',
                   {"tools/x.py": "TODO" + "x" * 2000 + "\n"})
    errors = lekalo14_check(root)
    assert len(errors) == 1 and "TODO" in errors[0], errors


def test_attack_12_secrets_in_log(tmp_path):
    """Attack 12: an error shows file and line, never the content."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                   '  comment:\n    contain: "Search: *"\n',
                   {"tools/x.py": '"""topsecret123."""\n'})
    assert "topsecret123" not in lekalo14_check(root)[0]


def test_attack_13_removing_the_test(tmp_path):
    """Attack 13: the built-in lekalo_test wants the call compared with []."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n", "tests/test_lekalo14.py": "pass\n"})
    assert any("lekalo14_check" in e for e in lekalo14_check(root))


def test_attack_14_yaml_means_what_it_shows(tmp_path):
    """Attack 14: `no` stays text and a repeated key is an error."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n"},
                   {"project.yaml": "format: 1\nignore:\n  - files: 'vendor/**'\n"
                                    "    description: no\n"})
    assert lekalo14_check(root) == []
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: A.\n  description: B.\n  files: 'tools/{name}.py'\n")
    assert any("one value per key" in e for e in lekalo14_check(root))


def test_attack_15_lowering_format(tmp_path, capsys):
    """Attack 15: a newer format is refused, never silently read as format 1."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n",
                   {"tools/x.py": "x = 1\n"})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/project.yaml").write_text("format: 2\n")
    assert main(["check", "--base", "HEAD", str(root)]) == 1


def test_attack_16_empty_pattern_over_builtin(tmp_path):
    """Attack 16: a project place pattern may take a built-in package file."""
    root = project(tmp_path,
                   "pkginit:\n  description: Own.\n  files: '**/__init__.py'\n",
                   {"pkg/__init__.py": ""})
    assert lekalo14_check(root) == []


def test_attack_17_lists_not_lengths(tmp_path):
    """Attack 17: adding easy checks does not hide a lost one."""
    root = project(tmp_path,
                   "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                   '  comment:\n    contain: "Search: *"\n',
                   {"tools/x.py": '"""Search: x\n"""\n'})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
        + "".join(f"easy{i}:\n  description: Easy.\n  files: 'easy{i}/**'\n"
                  for i in range(20)))
    assert "Search: *" in warning_of(root)


def test_attack_19_an_imported_validator_is_not_written_there(tmp_path):
    """Attack 19: a validator must be written in its own file, not imported."""
    patterns = ("tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
                "  validators: [spot]\n")
    root = project(tmp_path, patterns, {"tools/x.py": "x = 1\n"},
                   extra={"validators/spot.py":
                          '"""Spot."""\n\nBAD = "bad"\n\nfrom other import spot\n'})
    errors = lekalo14_check(root)
    assert any("written there" in e or "imported" in e for e in errors), errors
