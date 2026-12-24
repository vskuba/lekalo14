"""Small review fixes: a link with no demand, a BOM, and Windows."""
import contextlib
import io
import subprocess
import sys
from pathlib import Path

from lekalo14 import lekalo14_check, lekalo14_report
from lekalo14.cli import main


def git_project(root, patterns, files):
    """A git project with the given patterns and files."""
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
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


def test_a_link_to_a_binary_is_not_read_without_a_demand(tmp_path):
    """A link to a binary file is not read when its pattern asks for nothing."""
    root = git_project(
        tmp_path / "proj",
        'bin:\n  description: Binary files.\n  files: "*.bin"\n',
        {"real.bin": b"\x00\xff\x00"})
    (root / "link.bin").symlink_to(root / "real.bin")
    assert lekalo14_check(root) == []
    assert [str(fault) for fault in lekalo14_report(root)] == []


def test_a_python_file_with_a_bom_is_read(tmp_path):
    """A Python file with a UTF-8 BOM is text, as Python itself accepts it."""
    root = git_project(
        tmp_path / "bom",
        'app:\n  description: Python files.\n  files: "*.py"\n'
        '  comment:\n    contain: "Search: *"\n',
        {"bom.py": b'\xef\xbb\xbf"""Search: a\n"""\n'})
    assert lekalo14_check(root) == []
