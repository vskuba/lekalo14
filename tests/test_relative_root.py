"""A relative root works: the root is made absolute once at the entrance."""
import contextlib
import io
import subprocess
import warnings
from pathlib import Path

from lekalo14 import lekalo14_check, lekalo14_report
from lekalo14.cli import main

BASE_RULE = """app:
  description: App files.
  files: "app/{name}.py"
  comment:
    contain: "Search: *"
"""
LOST_RULE = """app:
  description: App files.
  files: "app/{name}.py"
"""


def build(tmp_path):
    """A git project named proj whose working tree lost one rule."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    (root / "app/x.py").write_text("x = 1\n")
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(BASE_RULE)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    (folder / "patterns.yaml").write_text(LOST_RULE)
    return root


def run(argv):
    """Run the command and return its exit code with its output."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(argv)
    return code, out.getvalue()


def test_relative_root_with_base_reads_the_base(tmp_path, monkeypatch):
    """check --base HEAD proj from its parent names the lost rule, not a missing commit."""
    build(tmp_path)
    monkeypatch.chdir(tmp_path)
    code, output = run(["check", "--base", "HEAD", "proj"])
    assert code == 1
    assert "Search: *" in output
    assert "cannot be read" not in output


def test_relative_root_init_writes_inside_it(tmp_path, monkeypatch):
    """init proj from its parent writes .lekalo14 inside proj, not proj/proj."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app.py").write_text('"""App."""\n')
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    monkeypatch.chdir(tmp_path)
    code, _output = run(["init", "proj"])
    assert code == 0
    assert (root / ".lekalo14/project.yaml").is_file()
    assert not (root / "proj").exists()


def test_relative_root_check_api_warns_about_the_loss(tmp_path, monkeypatch):
    """lekalo14_check on a relative root still warns about a lost rule."""
    build(tmp_path)
    monkeypatch.chdir(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        lekalo14_check(Path("proj"))
    message = "\n".join(str(item.message) for item in caught)
    assert "softer" in message and "Search: *" in message


def test_relative_root_report_with_base_names_the_loss(tmp_path, monkeypatch):
    """lekalo14_report on a relative root with a base names the lost rule."""
    build(tmp_path)
    monkeypatch.chdir(tmp_path)
    errors = [str(error) for error in lekalo14_report(Path("proj"), base="HEAD")]
    assert any("Search: *" in error for error in errors)
