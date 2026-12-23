"""files: git listing, exactly one owner, nearest pattern, symlinks."""
import os
import subprocess

from lekalo14.config import config_read
from lekalo14.files import assign, list_files


def repo(tmp_path, files):
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def config_of(root, patterns):
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    config, errors = config_read(folder)
    assert errors == [], errors
    return config


def test_git_listing_includes_new_files_with_new_lines(tmp_path):
    """Tracked, unstaged and new files come back, NUL-separated."""
    root = repo(tmp_path, {"a.py": "x = 1\n", "weird\nname.py": "y = 2\n"})
    names, fault = list_files(root)
    assert fault is None and "a.py" in names and "weird\nname.py" in names


def test_exactly_one_pattern_and_nearest(tmp_path):
    """Two matches and none both error; the none error names the nearest pattern."""
    patterns = """tool:
  why: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  type: free
other:
  why: Others.
  files: "src/{name}.py"
  type: free
"""
    root = repo(tmp_path, {"tools/db_/db_read.py": "", "tools/db_/db_read.py.bak": "",
                           "elsewhere/deep.py": "x = 1\n"})
    config = config_of(root, patterns)
    infos, faults = assign(root, list_files(root)[0], config)
    by_path = {info.path: info for info in infos}
    assert by_path["tools/db_/db_read.py"].owner == "tool"
    assert any("nearest is 'other'" in f.expected for f in faults
               if f.file == "elsewhere/deep.py")


def test_symlink_out_of_root_is_an_error_and_not_read(tmp_path):
    """A symlink leaving the root is named, and its target is not read."""
    root = repo(tmp_path, {"tools/db_/db_read.py": "", "ok.py": ""})
    os.symlink("/etc/hostname", root / "tools/db_/link.py")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    patterns = """tool:
  why: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  type: free
"""
    config = config_of(root, patterns)
    infos, _faults = assign(root, list_files(root)[0], config)
    info = next(i for i in infos if i.path == "tools/db_/link.py")
    assert info.symlink_out and info.text is None


def test_project_pattern_wins_over_builtin(tmp_path):
    """A project pattern for __init__.py wins over the built-in package pattern."""
    root = repo(tmp_path, {"pkg/__init__.py": ""})
    patterns = """pkginit:
  type: free
  why: Package marker with its own rules.
  files: "**/__init__.py"
  empty: yes
"""
    config = config_of(root, patterns)
    infos, _faults = assign(root, list_files(root)[0], config)
    assert next(i for i in infos if i.path == "pkg/__init__.py").owner == "pkginit"


def test_builtin_test_and_description_files_stay_with_their_patterns(tmp_path):
    """A project pattern cannot take test_lekalo14.py or .lekalo14 files from built-ins."""
    root = repo(tmp_path, {"tests/test_lekalo14.py": "pass\n", "app/a.py": "x = 1\n"})
    patterns = """tests:
  type: free
  why: Tests.
  files: "tests/test_{name}.py"
config:
  type: free
  why: Config.
  files: ".lekalo14/**"
"""
    config = config_of(root, patterns)
    infos, _faults = assign(root, list_files(root)[0], config)
    owners = {info.path: info.owner for info in infos}
    assert owners["tests/test_lekalo14.py"] == "lekalo_test"
    assert owners[".lekalo14/project.yaml"] == "lekalo"
    assert owners[".lekalo14/patterns.yaml"] == "lekalo"


def test_a_tracked_file_gone_from_disk_is_not_listed(tmp_path):
    """git still lists a deleted file; the project listing does not."""
    root = repo(tmp_path, {"app/a.py": "x = 1\n"})
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    (root / "app/a.py").unlink()
    names, fault = list_files(root)
    assert fault is None
    assert "app/a.py" not in names
