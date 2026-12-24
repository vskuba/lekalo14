"""Writes never pass through a link, and one function is the only file writer."""
import ast
import contextlib
import io
import subprocess
from pathlib import Path

import pytest

from lekalo14.cli import main
from lekalo14.files import WriteRefused, files_file_write


def build(root, missing=None):
    """A git project with ten app files, one of which may miss the Search line."""
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    (root / "app").mkdir()
    for name in "abcdefghij":
        text = '"""App."""\n' if name == missing else f'"""Search: app {name}."""\n'
        (root / f"app/{name}.py").write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)


def run(argv):
    """Run the command and return its exit code with the output."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(argv)
    return code, out.getvalue()


def test_write_helper_refuses_links(tmp_path):
    """The writer refuses a link at the name or in any parent folder."""
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    (root / "dangling").symlink_to(outside)
    with pytest.raises(WriteRefused):
        files_file_write(root, "dangling", "x", replace=True)
    assert not outside.exists()
    (root / "inside").mkdir()
    (root / "inside/x").write_text("keep")
    (root / "linkdir").symlink_to(root / "inside", target_is_directory=True)
    with pytest.raises(WriteRefused):
        files_file_write(root, "linkdir/x", "new", replace=True)
    assert (root / "inside/x").read_text() == "keep"
    files_file_write(root, "new/file.txt", "hello")
    assert (root / "new/file.txt").read_text() == "hello"
    with pytest.raises(FileExistsError):
        files_file_write(root, "new/file.txt", "again")
    assert (root / "new/file.txt").read_text() == "hello"


def test_init_does_not_write_through_a_dangling_project_link(tmp_path):
    """init leaves a dangling project.yaml link alone and writes nothing outside."""
    root = tmp_path / "proj"
    build(root)
    outside = tmp_path / "outside.yaml"
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").symlink_to(outside)
    code, output = run(["init", str(root)])
    assert code == 1
    assert not outside.exists()
    assert "left alone: .lekalo14/project.yaml" in output


def test_init_does_not_write_through_a_dangling_debt_link(tmp_path):
    """init leaves a dangling debt.yaml link alone and writes nothing outside."""
    root = tmp_path / "proj"
    build(root, missing="j")
    outside = tmp_path / "outside.yaml"
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "debt.yaml").symlink_to(outside)
    code, output = run(["init", str(root)])
    assert code == 1
    assert not outside.exists()
    assert "no symlink in .lekalo14" in output


def test_pay_does_not_write_through_a_link(tmp_path):
    """--pay refuses a description that has a link in .lekalo14."""
    root = tmp_path / "proj"
    build(root)
    outside = tmp_path / "outside.yaml"
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(
        'app:\n  description: App files.\n  files: "app/{name}.py"\n')
    (folder / "debt.yaml").symlink_to(outside)
    code, _output = run(["check", "--pay", str(root)])
    assert code == 1
    assert not outside.exists()


def write_sites():
    """Every place outside files.py that opens a path for writing."""
    found = []
    package = Path(__file__).resolve().parents[1] / "lekalo14"
    for path in sorted(package.glob("*.py")):
        if path.name == "files.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in ("write_text", "write_bytes"):
                found.append(f"{path.name}:{node.lineno}")
            elif isinstance(func, ast.Attribute) and func.attr == "open" \
                    and isinstance(func.value, ast.Name) and func.value.id == "os":
                if node.args and not (isinstance(node.args[0], ast.Attribute)
                                      and node.args[0].attr == "devnull"):
                    found.append(f"{path.name}:{node.lineno}")
            elif (isinstance(func, ast.Name) and func.id == "open") \
                    or (isinstance(func, ast.Attribute) and func.attr == "open"):
                mode = next((arg.value for arg in node.args[1:]
                             if isinstance(arg, ast.Constant) and isinstance(arg.value, str)), "")
                for keyword in node.keywords:
                    if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                        mode = keyword.value.value
                if any(letter in mode for letter in "wax+"):
                    found.append(f"{path.name}:{node.lineno}")
    return found


def test_only_the_files_module_opens_files_for_writing():
    """No module other than files.py opens a file for writing."""
    assert write_sites() == []
