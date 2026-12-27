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
    assert [str(error) for error in lekalo14_report(root)] == []


def test_a_python_file_with_a_bom_is_read(tmp_path):
    """A Python file with a UTF-8 BOM is text, as Python itself accepts it."""
    root = git_project(
        tmp_path / "bom",
        'app:\n  description: Python files.\n  files: "*.py"\n'
        '  comment:\n    contain: "Search: *"\n',
        {"bom.py": b'\xef\xbb\xbf"""Search: a\n"""\n'})
    assert lekalo14_check(root) == []


def test_windows_stops_in_words(tmp_path, monkeypatch):
    """On Windows every command stops in words and says which systems work."""
    monkeypatch.setattr(sys, "platform", "win32")
    for argv in (["check", str(tmp_path)], ["init", str(tmp_path)], ["map"]):
        code, output = run(argv)
        assert code == 2, (argv, output)
        assert "Windows" in output and "Linux" in output and "macOS" in output


def test_the_readme_and_classifiers_name_linux_and_macos():
    """The README and the package classifiers say Linux and macOS."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "Linux" in readme and "macOS" in readme and "Windows" in readme
    project = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert "Operating System :: POSIX :: Linux" in project
    assert "Operating System :: MacOS" in project


def test_review_doc_sentences_are_corrected():
    """The guide, README, contract and internal examples say the true thing."""
    repo = Path(__file__).resolve().parents[1]
    guide = (repo / "docs/guide.md").read_text(encoding="utf-8")
    readme = (repo / "README.md").read_text(encoding="utf-8")
    contract = (repo / "docs/contract.md").read_text(encoding="utf-8")
    internal = (repo / "docs/internal.md").read_text(encoding="utf-8")
    assert "note    no pattern watches the file that starts lekalo14" in guide
    assert "str(file.root / file.path)" in guide
    assert "`check` only checks: it repairs nothing except `--pay`" in guide
    assert "1 passed in 0.15s" in guide
    assert "Adding a pattern or new files is always free." in readme
    assert "an error names the pattern that asked when more than one asks" in readme
    assert "last version that was deployed" not in readme
    assert "last deployed version" not in readme
    assert "Adding a pattern or new files is always free." in contract
    assert "an error names its pattern when more than one asks" in contract
    assert "built-in validators ship with the installed package" in " ".join(contract.split())
    assert "app/tool.py:1  the value tool is named here" in internal


def test_one_statement_sees_every_body_behind_a_colon():
    """The project's own validator reads else, except, finally and case, not only the head."""
    import runpy
    from types import SimpleNamespace
    place = Path(__file__).parents[1] / ".lekalo14/validators/one_statement.py"
    check = runpy.run_path(str(place))["one_statement"]
    head = {"if a:\n    b()\nelse: c()\n": 3, "try:\n    b()\nexcept E: c()\n": 3,
            "try:\n    b()\nfinally: c()\n": 3, "match a:\n    case 1: b()\n": 2, "class A: pass\n": 1}
    for text, line in head.items():
        assert check(SimpleNamespace(anywhere=text)) == f"a body behind the colon on line {line}"
    assert check(SimpleNamespace(anywhere="a = 1; b = 2\n")) == "two statements on line 1"
    fine = "if a:\n    b()\nelif c:\n    d()\nelse:\n    e = 'é'\n\n\n@f\ndef g():\n    return 1\n"
    assert check(SimpleNamespace(anywhere=fine)) is True
