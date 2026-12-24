"""Every file and folder in .lekalo14 that nobody reads is an error everywhere."""
import contextlib
import io
import subprocess

from lekalo14 import lekalo14_check, lekalo14_report
from lekalo14.cli import main
from lekalo14.config import config_read

PATTERNS = """app:
  description: App files.
  files: "app/{name}.py"
"""


def build(tmp_path):
    """A git project with one split pattern file."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    (root / "app/x.py").write_text("x = 1\n")
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    patterns = folder / "patterns"
    patterns.mkdir()
    (patterns / "app.yaml").write_text(PATTERNS)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    return root


def run(argv):
    """Run the command and return its exit code with its output."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(argv)
    return code, out.getvalue()


def test_a_nested_pattern_file_is_an_error_everywhere(tmp_path):
    """patterns/extra/hidden.yaml is named by the reader, both APIs and every command."""
    root = build(tmp_path)
    hidden = root / ".lekalo14/patterns/extra/hidden.yaml"
    hidden.parent.mkdir()
    hidden.write_text(PATTERNS.replace("app:", "secret:"))
    for errors in (config_read(root)[1], lekalo14_report(root), lekalo14_check(root)):
        assert any(".lekalo14/patterns/extra/hidden.yaml" in str(error)
                   for error in errors), errors
    for argv in (["check", str(root)], ["map", str(root)], ["init", str(root)]):
        code, output = run(argv)
        assert code == 1, argv
        assert ".lekalo14/patterns/extra/hidden.yaml" in output, argv


def test_an_unknown_folder_in_lekalo14_is_an_error(tmp_path):
    """A folder in .lekalo14 that no reader opens is named as an error."""
    root = build(tmp_path)
    (root / ".lekalo14/extra").mkdir()
    (root / ".lekalo14/extra/note.txt").write_text("x\n")
    errors = [str(error) for error in lekalo14_report(root)]
    assert any(".lekalo14/extra" in error for error in errors), errors
