"""Order of the whole answer: file fixes first, then the lock block whole, then only notes."""
from lekalo14.cli import main


OLD = '''tool:
  description: Tools.
  files: "tools/*.py"
  comment:
    contain: "Search: *"
'''


def test_many_file_errors_keep_the_lock_block_whole_and_last(tmp_path, monkeypatch, capsys):
    """With many file errors the LOST block stays contiguous after the fixes and before the notes."""
    root = _project(tmp_path)
    out = _run(capsys, monkeypatch, root)
    fixes = out.index("Fix the files:")
    lost = out.index("LOST     pattern tool is gone")
    note = out.index("note     ")
    block = out[lost:note]
    assert fixes < lost
    assert "1. Keep the rule." in block and "2. Change the rules for good:" in block
    assert "The code fits only this change" in block
    assert "note " not in block
    assert all(line.startswith("note") for line in out[note:].splitlines() if line.strip())


def _project(tmp_path):
    """A project whose lost rule breaks many files and has notes after the block."""
    root = tmp_path / "project"
    (root / ".lekalo14").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n")
    (root / ".lekalo14/patterns.yaml").write_text(OLD)
    (root / "tools").mkdir()
    for number in range(15):
        (root / f"tools/t{number}.py").write_text("x = 1\n")
    _git(root, "init", "-q", "-b", "master")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    _git(root, "tag", "deployed")
    (root / ".lekalo14/patterns.yaml").write_text(
        "extra:\n  description: Extra.\n  files: \"extra/*.py\"\n")
    return root


def _git(root, *args):
    """Run git in the throwaway project."""
    import subprocess
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=root, check=True, capture_output=True)


def _run(capsys, monkeypatch, root):
    """Run the deploy check and return its whole output."""
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("LEKALO14_CONSENT", raising=False)
    main(["check", "--base", "deployed", "--deploy", "./deploy.sh", str(root)])
    return capsys.readouterr().out
