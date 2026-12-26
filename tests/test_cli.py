"""cli: check exit codes, --pay, --base, --changed, map, init."""
import subprocess

import yaml

from lekalo14.cli import main
from lekalo14.report import error_value, lekalo14_report


def repo(tmp_path, files, patterns=None, extra=None):
    """Create a git project with patterns and optional extra folder files."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    if patterns:
        (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


PATTERNS = """tool:
  description: Tools need a search line.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  comment:
    contain: "Search: *"
"""


def test_check_exit_codes(tmp_path, capsys):
    """check exits 1 with errors, 0 without."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read."""\n'}, PATTERNS)
    assert main(["check", str(root)]) == 1
    assert "Search: *" in capsys.readouterr().out
    root.joinpath("tools/db_/db_read.py").write_text(
        '"""Read.\n\nSearch: read\n"""\n')
    assert main(["check", str(root)]) == 0


def test_pay_shrinks_debt(tmp_path):
    """--pay removes paid debt from the record."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS, {"debt.yaml": 'tools/db_/db_read.py:\n  "Search: *": "Search: *"\n'})
    assert main(["check", "--pay", str(root)]) == 0
    assert not (root / ".lekalo14" / "debt.yaml").exists()


def test_pay_keeps_the_debt_of_a_missing_file(tmp_path):
    """--pay keeps the debt of a design pattern error that still stands."""
    root = repo(tmp_path, {"pay/One/client.py": "x = 1\n"},
                'client:\n  description: Sends\n  files: "pay/{pay}/client.py"\n'
                'builder:\n  description: Builds\n  files: "pay/{pay}/builder.py"\n',
                {"design_patterns.yaml": 'way:\n  description: One way to pay\n  kind: adapter\n'
                                         '  patterns: [client, builder]\n'})
    error = next(one for one in lekalo14_report(root) if "builder" in one.expected)
    debt = root / ".lekalo14" / "debt.yaml"
    entry = {error.file: {error.name: error_value(error)}}
    debt.write_text(yaml.safe_dump(entry), encoding="utf-8")
    assert main(["check", "--profile", "soft", "--pay", str(root)]) == 0
    assert yaml.safe_load(debt.read_text(encoding="utf-8")) == entry


def test_a_second_description_after_a_line_of_dashes_is_an_error(tmp_path, capsys):
    """Rules behind `---` were read by nobody and nobody said so."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS + '---\nlost:\n  description: Lost\n  files: "*.txt"\n')
    assert main(["check", str(root)]) == 1
    output = capsys.readouterr().out
    assert "one description in a file" in output and "remove the line ---" in output


def test_base_names_a_deleted_rule(tmp_path, capsys):
    """--base names a rule deleted since the ref."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/{topic}_/{topic}_{matter?}.py"\n')
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    assert "Search: *" in capsys.readouterr().out


def test_map_shows_patterns_and_counts(tmp_path, capsys):
    """map lists name, files count, place marker and description per pattern."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    assert main(["map", str(root)]) == 0
    out = capsys.readouterr().out
    assert "tool: files=1 description=Tools need a search line." in out
    assert all(len(line) <= 100 for line in out.splitlines())


VALIDATOR = '''"""Spot."""

BAD = "bad"


def spot(file):
    """Spot."""
    return "bad" if "bad" in file.anywhere else True
'''

MAP_PATTERNS = """tool:
  description: Tools need a search line.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  except: "tools/*/*_test.py"
  comment:
    contain: "Search: *"
  validators: [spot]
tool_test:
  description: Tests prove a tool.
  files: "tools/{topic}_/{topic}_{matter?}_test.py"
  code:
    contain: "def test_*(*"
"""


def test_map_for_a_path_says_what_the_file_must_have(tmp_path, capsys, monkeypatch):
    """`map <path>` names the pattern and its lines, even before the file exists."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                MAP_PATTERNS, {"validators/spot.py": VALIDATOR})
    monkeypatch.chdir(root)
    assert main(["map", "tools/db_/db_new.py"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("tools/db_/db_new.py  1 pattern, ")
    assert "\ntool: " in out
    assert "\n  comment: contain: Search: *\n" in out
    assert "\n  validators: spot\n" in out
    assert all(len(line) <= 100 for line in out.splitlines())
    assert main(["map", "tools/db_/db_read.py"]) == 0
    assert "\ntool: " in capsys.readouterr().out
    assert main(["map", "stray.py"]) == 1
    assert "no pattern for stray.py" in capsys.readouterr().out


def test_init_says_what_it_wrote(tmp_path, capsys):
    """init prints the files written, pattern and file counts, TODO and the next step."""
    root = tmp_path / "docsproj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "docs").mkdir()
    for name in ("a", "b", "c"):
        (root / "docs" / f"{name}.md").write_text("# Page — x\n\nSearch: x\n")
    assert main(["init", str(root)]) == 0
    out = capsys.readouterr().out
    assert ".lekalo14/patterns.yaml" in out
    assert "patterns: 1" in out and "files: 3" in out
    assert "debt:" in out and "TODO:" in out and "next:" in out
    assert len(out.strip().splitlines()) <= 10


def test_init_writes_a_green_project(tmp_path):
    """init in an empty project writes only .lekalo14/, and check has no error."""
    root = tmp_path / "empty"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    assert main(["init", str(root)]) == 0
    for name in (".lekalo14/project.yaml", ".lekalo14/patterns.yaml"):
        assert (root / name).exists(), name
    assert not (root / "tests/test_lekalo14.py").exists()
    assert main(["check", "--profile", "soft", str(root)]) == 0


def test_pay_then_check_ignores_the_removed_debt_file(tmp_path, capsys):
    """After --pay removes debt.yaml, the next check has no read error for it."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS, {"debt.yaml": 'tools/db_/db_read.py:\n  "Search: *": "Search: *"\n'})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    assert main(["check", "--pay", str(root)]) == 0
    assert not (root / ".lekalo14" / "debt.yaml").exists()
    capsys.readouterr()
    assert main(["check", str(root)]) == 0
    assert "read:" not in capsys.readouterr().out


VALIDATOR_ONE = '''"""Spot."""

BAD = "bad"


def spot_check(file):
    """Spot."""
    return "bad" if "bad" in file.anywhere else True
'''


def test_singular_words_in_statistics_and_new_pattern_note(tmp_path, capsys):
    """One pattern, validator and file are counted in the singular."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                'tool:\n  description: Tools.\n  files: "tools/db_/{name}.py"\n'
                "  validators: [spot_check]\n",
                {"validators/spot_check.py": VALIDATOR_ONE})
    _commit_all(root)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert first.startswith("OK      ") and "1 pattern" in first and "1 validator" in first
    assert "1 patterns" not in first and "1 validators" not in first
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        root.joinpath(".lekalo14/patterns.yaml").read_text()
        + 'extra:\n  description: Extra.\n  files: "extra/{name}.py"\n')
    root.joinpath("extra").mkdir()
    root.joinpath("extra/e.py").write_text("x = 1\n")
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    out = capsys.readouterr().out
    assert "note    new pattern extra: 1 file, demands nothing" in out
    assert "file(s)" not in out


def test_singular_rule_in_the_lock_line():
    """A lock over one rule says one rule, not one rules."""
    from types import SimpleNamespace
    from lekalo14.commands.check_report import _lock_line
    from lekalo14.report import Lock
    result = SimpleNamespace(after=1, status="ok", losses=[], added=0, ref="HEAD")
    lock = Lock(result, False, False, None)
    assert _lock_line(lock, True) == "lock    1 rule, 0 lost, 0 added since the last deploy (HEAD)"


def test_lock_line_names_permitted_rules(tmp_path, capsys, monkeypatch):
    """A consented loss reads 0 lost, 1 permitted on the lock line."""
    from lekalo14.ratchet import ratchet_result
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    _commit_all(root)
    root.joinpath("tools/db_/db_read.py").unlink()
    monkeypatch.setenv("LEKALO14_CONSENT", ratchet_result(root, "HEAD").code)
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    out = capsys.readouterr().out
    assert "0 lost, 1 permitted, 0 added since the last deploy (HEAD)" in out


def test_a_commit_in_the_lost_block_is_shown_by_twelve_chars(tmp_path, capsys):
    """The LOST block shows a commit by its first 12 characters, not all 40."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    _commit_all(root)
    full = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        'tool:\n  description: Tools.\n  files: "tools/db_/{name}.py"\n')
    assert main(["check", str(root)]) == 0
    out = capsys.readouterr().out
    assert full not in out
    assert f"This check compared with {full[:12]};" in out


def test_the_lock_line_shows_the_automatic_base_by_twelve_chars(tmp_path, capsys):
    """The lock line shows an automatically chosen base commit by its first 12 characters."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    _commit_all(root)
    full = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()
    assert main(["check", str(root)]) == 0
    out = capsys.readouterr().out
    lock = next(line for line in out.splitlines() if line.startswith("lock"))
    assert lock.endswith(f"since {full[:12]}")


def test_an_unreadable_base_shows_the_commit_by_twelve_chars(tmp_path, capsys):
    """A full base commit in the unreadable LOST line is cut to 12 characters."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    _commit_all(root)
    root.joinpath(".lekalo14/patterns.yaml").write_text("tool: [unclosed\n")
    _commit_all(root)
    full = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()
    root.joinpath(".lekalo14/patterns.yaml").write_text(PATTERNS)
    assert main(["check", "--base", full, str(root)]) == 1
    out = capsys.readouterr().out
    assert full not in out
    assert f"LOST     the earlier description at {full[:12]} cannot be read:" in out


def _commit_all(root):
    """Commit everything in the project as a base."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
