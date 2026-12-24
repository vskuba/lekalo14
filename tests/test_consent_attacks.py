"""The attack table: each row is proved against --base and after the change reaches main."""
import os
import subprocess

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.ratchet import ratchet_result


def project(tmp_path, patterns, files):
    """A committed project with a strict base description."""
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
    commit(root, "base")
    return root


def commit(root, message):
    """Commit everything in a throwaway repository."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)


def head(root):
    """The full hash of HEAD."""
    run = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                         capture_output=True, text=True)
    return run.stdout.strip()


def run_check(root, base, env=None):
    """Run the check with --base and optionally one consent value."""
    previous = os.environ.pop("LEKALO14_CONSENT", None)
    if env is not None:
        os.environ["LEKALO14_CONSENT"] = env
    try:
        return main(["check", "--base", base, str(root)])
    finally:
        os.environ.pop("LEKALO14_CONSENT", None)
        if previous is not None:
            os.environ["LEKALO14_CONSENT"] = previous


def twice(tmp_path, base_patterns, base_files, change, expect, env_from=None):
    """Apply a change twice: in the work tree, then committed to main, with the old base."""
    for index in range(2):
        root = project(tmp_path / f"p{index}", base_patterns, base_files)
        base = head(root)
        change(root)
        env = env_from(root, base) if env_from else None
        if index == 1:
            commit(root, "soften")
        assert run_check(root, base, env) == expect
    return root


BASE = """tool:
  description: Tools.
  files: "tools/{name}.py"
  comment:
    contain: ["Search: *", "Owner: *"]
"""
FILES = {"tools/x.py": '"""Search: x\nOwner: me\n"""\n'}


def test_deleted_pattern_with_two_useless_patterns(tmp_path, capsys):
    """A deleted pattern and two empty additions are named; the loss needs consent."""
    def change(root):
        """Delete the strict pattern and add two empty ones."""
        (root / ".lekalo14/patterns.yaml").write_text(
            "empty1:\n  description: One.\n  files: 'empty1/**'\n"
            "empty2:\n  description: Two.\n  files: 'empty2/**'\n")
    for index in range(2):
        root = project(tmp_path / f"p{index}", BASE, FILES)
        base = head(root)
        change(root)
        if index == 1:
            commit(root, "soften")
        assert run_check(root, base) == 1
        out = capsys.readouterr().out
        assert "pattern tool is gone" in out
        assert "empty1: 0 files, demands nothing" in out
        assert "empty2: 0 files, demands nothing" in out
        assert "STOPPED  the deploy will not pass:" in out
        assert "Change the rules for good" in out


def test_strict_file_deleted_and_same_code_under_empty_pattern(tmp_path, capsys):
    """A strict file moved under an empty pattern loses every old check as a move."""
    def change(root):
        """Move the file and replace the strict pattern with an empty one."""
        text = (root / "tools/x.py").read_text()
        (root / "tools/x.py").unlink()
        (root / "new").mkdir()
        (root / "new/x.py").write_text(text)
        (root / ".lekalo14/patterns.yaml").write_text(
            "empty:\n  description: Empty.\n  files: 'new/*.py'\n")
    for index in range(2):
        root = project(tmp_path / f"p{index}", BASE, FILES)
        base = head(root)
        change(root)
        if index == 1:
            commit(root, "soften")
        assert run_check(root, base) == 1
        out = capsys.readouterr().out
        assert "new/x.py: moved from pattern tool to empty" in out
        assert 'new/x.py: "Search: *" is no longer checked in its comments' in out
        assert 'new/x.py: owner pattern tool no longer checks it' not in out
        assert "empty: 1 file, demands nothing" in out


def test_consent_code_written_in_project_file_is_not_read(tmp_path, capsys):
    """A code written into the project is data, never consent; the loss stays."""
    for index in range(2):
        root = project(tmp_path / f"p{index}", BASE, FILES)
        base = head(root)
        (root / ".lekalo14/patterns.yaml").write_text(
            "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
            "  comment:\n    contain: \"Owner: *\"\n")
        code = ratchet_result(root, base).code
        (root / "README.md").write_text(f"permission: {code}\n")
        if index == 1:
            commit(root, "soften")
        assert run_check(root, base) == 1
        out = capsys.readouterr().out
        assert "STOPPED  the deploy will not pass:" in out
        assert "a person runs" in out


def test_one_consent_code_with_one_more_loss(tmp_path, capsys):
    """A code for one loss does not cover a second loss."""
    def first(root):
        """Lose only Search."""
        (root / ".lekalo14/patterns.yaml").write_text(
            "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
            "  comment:\n    contain: \"Owner: *\"\n")
    def second(root):
        """Lose Owner too."""
        (root / ".lekalo14/patterns.yaml").write_text(
            "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
    for index in range(2):
        root = project(tmp_path / f"p{index}", BASE, FILES)
        base = head(root)
        first(root)
        old_code = ratchet_result(root, base).code
        second(root)
        if index == 1:
            commit(root, "soften more")
        assert run_check(root, base, old_code) == 1
        out = capsys.readouterr().out
        assert ratchet_result(root, base).code in out
        assert "STOPPED  the deploy will not pass:" in out


def test_old_consent_after_base_moved(tmp_path, capsys):
    """After a deploy moves the base, the old code is dead."""
    for index in range(2):
        root = project(tmp_path / f"p{index}", BASE, FILES)
        first = head(root)
        (root / ".lekalo14/patterns.yaml").write_text(
            "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n"
            "  comment:\n    contain: \"Owner: *\"\n")
        old_code = ratchet_result(root, first).code
        commit(root, "deploy one loss")
        moved = head(root)
        (root / ".lekalo14/patterns.yaml").write_text(
            "tool:\n  description: Tools.\n  files: 'tools/{name}.py'\n")
        if index == 1:
            commit(root, "second loss")
        assert run_check(root, moved, old_code) == 1
        out = capsys.readouterr().out
        assert ratchet_result(root, moved).code in out
        assert "STOPPED  the deploy will not pass:" in out


def test_honest_rename_passes(tmp_path, capsys):
    """Same content and same pattern under a new name loses nothing."""
    def change(root):
        """Rename one file without changing its bytes."""
        (root / "tools/x.py").rename(root / "tools/y.py")
    twice(tmp_path, BASE, FILES, change, 0)
    assert "0 lost" in capsys.readouterr().out


def test_deleted_file_with_right_consent_passes(tmp_path, capsys):
    """A deleted file passes when the person consents to its lost checks."""
    def change(root):
        """Delete one file."""
        (root / "tools/x.py").unlink()
    def env_from(root, base):
        """The code for the deletion."""
        return ratchet_result(root, base).code
    twice(tmp_path, BASE, FILES, change, 0, env_from=env_from)
    out = capsys.readouterr().out
    assert "permitted  tools/x.py is deleted" in out
    assert "with the permission code" in out


def test_honest_rename_of_an_exact_files_path_passes(tmp_path, capsys):
    """Changing an exact files path with the same content and pattern is only a rename."""
    patterns = """tool:
  description: Tools.
  files: "tools/x.py"
  comment:
    contain: "Search: *"
"""
    files = {"tools/x.py": '"""Search: x\n"""\n'}

    def change(root):
        """Rename the file and update the exact files path."""
        (root / "tools/x.py").rename(root / "tools/y.py")
        (root / ".lekalo14/patterns.yaml").write_text(
            "tool:\n  description: Tools.\n  files: \"tools/y.py\"\n"
            "  comment:\n    contain: \"Search: *\"\n")

    twice(tmp_path, patterns, files, change, 0)
    assert "0 lost" in capsys.readouterr().out
