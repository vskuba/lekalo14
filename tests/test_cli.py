"""cli: check exit codes, --pay, --base, --changed, map, init fallback."""
import subprocess

from lekalo14.cli import main


def repo(tmp_path, files, patterns=None, extra=None):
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
        (folder / name).write_text(text)
    return root


PATTERNS = """tool:
  why: Tools need a search line.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  docstring: "Search: *"
  type: code
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""


def test_check_exit_codes(tmp_path, capsys):
    """check exits 1 with faults, 0 without."""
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


def test_base_names_a_deleted_rule(tmp_path, capsys):
    """--base names a rule deleted since the ref."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t",
                    "commit", "-q", "-m", "base"], cwd=root, check=True)
    root.joinpath(".lekalo14/patterns.yaml").write_text(
        'tool:\n  why: Tools.\n  files: "tools/{topic}_/{topic}_{matter?}.py"\n  type: free\n')
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    assert "Search: *" in capsys.readouterr().out


def test_map_shows_patterns_and_counts(tmp_path, capsys):
    """map lists patterns with their file counts."""
    root = repo(tmp_path, {"tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n'},
                PATTERNS)
    assert main(["map", str(root)]) == 0
    out = capsys.readouterr().out
    assert "tool: 1 file(s)" in out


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
    """init in an empty project writes the description and the test, and check has no error."""
    root = tmp_path / "empty"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    assert main(["init", str(root)]) == 0
    for name in (".lekalo14/project.yaml", ".lekalo14/patterns.yaml", "tests/test_lekalo14.py"):
        assert (root / name).exists(), name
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
