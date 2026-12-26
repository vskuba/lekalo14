"""files: git listing, matching patterns, nearest pattern, symlinks."""
import os
import shutil
import subprocess

from lekalo14 import lekalo14_check, lekalo14_report
from lekalo14.cli import main
from lekalo14.config import config_read
from lekalo14.files import _segment_fits, assign, list_files
from lekalo14.ratchet import ratchet_result
from lekalo14.report import Stats


def repo(tmp_path, files):
    """Create a git project with the given files."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def config_of(root, patterns):
    """Write the folder and return the read config, asserting no errors."""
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
    names, _expected, error = list_files(root)
    assert error is None and "a.py" in names and "weird\nname.py" in names


def test_exactly_one_pattern_and_nearest(tmp_path):
    """Two matches and none both report an error; the none error names the nearest pattern."""
    patterns = """tool:
  description: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
other:
  description: Others.
  files: "src/{name}.py"
"""
    root = repo(tmp_path, {"tools/db_/db_read.py": "", "tools/db_/db_read.py.bak": "",
                           "elsewhere/deep.py": "x = 1\n"})
    config = config_of(root, patterns)
    infos, errors = assign(root, list_files(root)[0], config)
    by_path = {info.path: info for info in infos}
    assert by_path["tools/db_/db_read.py"].owner == "tool"
    assert any("nearest is 'other'" in f.expected for f in errors
               if f.file == "elsewhere/deep.py")


def test_an_unmatched_brace_is_a_literal_not_a_hang():
    """An unmatched `{` in a pattern segment is text, not an endless loop."""
    assert _segment_fits("a{b", "x") is False


def test_symlink_out_of_root_is_an_error_and_not_read(tmp_path):
    """A symlink leaving the root is named, and its target is not read."""
    root = repo(tmp_path, {"tools/db_/db_read.py": "", "ok.py": ""})
    os.symlink("/etc/hostname", root / "tools/db_/link.py")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    patterns = """tool:
  description: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
"""
    config = config_of(root, patterns)
    infos, _errors = assign(root, list_files(root)[0], config)
    info = next(i for i in infos if i.path == "tools/db_/link.py")
    assert info.symlink_out and info.text is None


def test_a_link_to_a_folder_inside_is_one_judged_path(tmp_path):
    """A link to a folder inside is counted, owned, and its target files judged by their names."""
    root = repo(tmp_path, {"real/a.py": "x = 1\n"})
    (root / "linkdir").symlink_to("real", target_is_directory=True)
    patterns = """tool:
  description: Real files.
  files: "real/*.py"
folders:
  description: Folder links.
  files: "link{name}"
"""
    config = config_of(root, patterns)
    infos, errors = assign(root, list_files(root)[0], config)
    by_path = {info.path: info for info in infos}
    assert errors == []
    assert by_path["linkdir"].owner == "folders"
    assert by_path["linkdir"].text is None and by_path["linkdir"].read_error is None
    assert by_path["real/a.py"].owner == "tool"
    assert lekalo14_check(root) == []
    stats = Stats()
    assert lekalo14_report(root, stats=stats) == []
    assert stats.files == 4 and stats.patterns == 2


def test_a_link_to_a_folder_without_a_pattern_is_a_no_owner_error(tmp_path):
    """An unowned link to a folder gets the ordinary no-owner error."""
    root = repo(tmp_path, {"real/a.py": "x = 1\n"})
    (root / "linkdir").symlink_to("real", target_is_directory=True)
    config = config_of(root, """tool:
  description: Real files.
  files: "real/*.py"
""")
    _infos, errors = assign(root, list_files(root)[0], config)
    assert any(f.file == "linkdir" and "a pattern" in f.expected for f in errors)


def test_a_link_to_a_file_inside_is_read_through(tmp_path):
    """A link to a file inside is read through and judged like the file it points at."""
    root = repo(tmp_path, {"real/a.py": '"""Search: a\n"""\n'})
    (root / "link.py").symlink_to("real/a.py")
    config = config_of(root, """tool:
  description: Real files.
  files: "real/*.py"
links:
  description: Root files.
  files: "{name}.py"
  anywhere:
    contain: "Search: *"
""")
    infos, errors = assign(root, list_files(root)[0], config)
    info = next(i for i in infos if i.path == "link.py")
    assert errors == [] and info.text == '"""Search: a\n"""\n'


def test_a_dead_link_is_an_error_and_is_not_read(tmp_path):
    """A link that leads nowhere is one error in the given words, and nothing is read."""
    root = repo(tmp_path, {"real/a.py": "x = 1\n"})
    (root / "dead.py").symlink_to("nowhere")
    config = config_of(root, """tool:
  description: Real files.
  files: "real/*.py"
links:
  description: Root files.
  files: "{name}.py"
""")
    infos, errors = assign(root, list_files(root)[0], config)
    info = next(i for i in infos if i.path == "dead.py")
    assert info.text is None and info.read_error is None and info.owner == "links"
    assert [str(f) for f in errors] == [
        "dead.py:1  the link leads nowhere: remove it or correct its target"]


def test_a_link_outside_is_named_in_the_given_words(tmp_path):
    """A link whose target is outside the project gets the given outside error."""
    root = repo(tmp_path, {"real/a.py": "x = 1\n"})
    outside = tmp_path / "outside.txt"
    outside.write_text("secret\n")
    (root / "out.py").symlink_to(outside)
    config = config_of(root, """tool:
  description: Real files.
  files: "real/*.py"
links:
  description: Root files.
  files: "{name}.py"
""")
    infos, errors = assign(root, list_files(root)[0], config)
    info = next(i for i in infos if i.path == "out.py")
    assert info.symlink_out and info.text is None
    assert [str(f) for f in errors] == [
        "out.py:1  the link leads outside the project: replace it with a regular file or remove it"]


def test_a_submodule_is_counted_and_owned_without_reading(tmp_path):
    """A submodule is one judged path with an owner, counted, and its content is not read."""
    root = repo(tmp_path, {"a.py": "x = 1\n"})
    _add_submodule(root, tmp_path)
    patterns = """mod:
  description: Submodule.
  files: "sub"
gitfile:
  description: Git metadata.
  files: ".gitmodules"
python:
  description: Python files.
  files: "{name}.py"
"""
    config = config_of(root, patterns)
    names, _expected, error = list_files(root)
    assert error is None and "sub" in names
    infos, errors = assign(root, names, config)
    info = next(i for i in infos if i.path == "sub")
    assert errors == [] and info.owner == "mod"
    assert info.text is None and info.read_error is None
    assert lekalo14_check(root) == []


def test_project_pattern_wins_over_builtin(tmp_path):
    """A project pattern for __init__.py wins over the built-in package pattern."""
    root = repo(tmp_path, {"pkg/__init__.py": ""})
    patterns = """pkginit:
  description: Package marker with its own rules.
  files: "**/__init__.py"
"""
    config = config_of(root, patterns)
    infos, _errors = assign(root, list_files(root)[0], config)
    assert next(i for i in infos if i.path == "pkg/__init__.py").owner == "pkginit"


def test_builtin_test_and_description_files_stay_with_their_patterns(tmp_path):
    """A project pattern cannot take test_lekalo14.py or .lekalo14 files from built-ins."""
    root = repo(tmp_path, {"tests/test_lekalo14.py": "pass\n", "app/a.py": "x = 1\n"})
    patterns = """tests:
  description: Tests.
  files: "tests/test_{name}.py"
config:
  description: Config.
  files: ".lekalo14/**"
"""
    config = config_of(root, patterns)
    infos, _errors = assign(root, list_files(root)[0], config)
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
    names, _expected, error = list_files(root)
    assert error is None
    assert "app/a.py" not in names


def test_a_directory_named_like_a_file_hides_it(tmp_path):
    """A directory at a tracked file's path is not that file: its checks are lost."""
    root = repo(tmp_path, {"app/a.py": "x = 1\n"})
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n')
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)
    (root / "app/a.py").unlink()
    (root / "app/a.py").mkdir()
    names, expected, error = list_files(root)
    assert error is None and "app/a.py" not in names and "app/a.py" not in expected
    errors = [str(error) for error in lekalo14_report(root, base="HEAD")]
    assert any("app/a.py is deleted" in error for error in errors)
    assert not any("every file git knows judged" in error for error in errors)


def test_a_folder_link_under_a_demanding_pattern_has_no_content_to_check(tmp_path, capsys):
    """A link to a folder under demands reports an error exactly as the contract says and loses its checks."""
    root = _links_repo(tmp_path)
    _replace_send_with_folder_link(root)
    _commit_all(root, "attack")
    assert main(["check", "--base", "HEAD~1", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("app/send.py:1  a link to a folder has no content to check: "
            "put the file here, or give the link its own pattern without demands") in out
    assert "STOPPED  the deploy will not pass: 3 rules are lost" in out
    result = ratchet_result(root, "HEAD~1")
    assert result.after == 4 and len(result.losses) == 3


def test_a_submodule_under_a_demanding_pattern_has_no_content_to_check(tmp_path, capsys):
    """A submodule under demands reports an error exactly as the contract says and loses its checks."""
    root = _links_repo(tmp_path)
    _replace_with_submodule(root, tmp_path, "app/send.py")
    _commit_all(root, "attack")
    assert main(["check", "--base", "HEAD~1", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("app/send.py:1  a submodule is not checked: check it in its own repository, "
            "and give it its own pattern without demands") in out
    assert "STOPPED  the deploy will not pass: 3 rules are lost" in out
    result = ratchet_result(root, "HEAD~1")
    assert result.after == 4 and len(result.losses) == 3


def test_a_new_submodule_under_a_demanding_pattern_adds_no_rules(tmp_path, capsys):
    """A new submodule under demands reports an error and is not counted as added rules."""
    root = _links_repo(tmp_path)
    _add_submodule(root, tmp_path, "app/new", "b.py", "eval(1)\n")
    _commit_all(root, "attack")
    assert main(["check", "--base", "HEAD~1", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("app/new:1  a submodule is not checked: check it in its own repository, "
            "and give it its own pattern without demands") in out
    assert "STOPPED  the deploy will not pass: 2 errors in 2 files" in out
    assert "9 rules" not in out and "2 added" not in out
    result = ratchet_result(root, "HEAD~1")
    assert result.after == 7 and result.added == 0 and result.losses == []


def test_an_unchecked_out_submodule_under_demands_still_reports_an_error(tmp_path, capsys):
    """A submodule whose folder is missing reports an error like a checked-out submodule."""
    root = _links_repo(tmp_path)
    _add_submodule(root, tmp_path, "app/new", "b.py", "eval(1)\n")
    _commit_all(root, "attack")
    shutil.rmtree(root / "app/new")
    assert main(["check", "--base", "HEAD~1", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("app/new:1  a submodule is not checked: check it in its own repository, "
            "and give it its own pattern without demands") in out
    assert "STOPPED  the deploy will not pass: 2 errors in 2 files" in out
    result = ratchet_result(root, "HEAD~1")
    assert result.after == 7 and result.added == 0 and result.losses == []


def test_moving_a_folder_link_to_a_demand_free_pattern_is_lost(tmp_path, capsys):
    """Moving a folder link to a pattern without demands loses the old demands."""
    root = _links_repo(tmp_path)
    _replace_send_with_folder_link(root)
    _commit_all(root, "attack")
    (root / ".lekalo14/patterns.yaml").write_text(_MOVED_PATTERNS)
    _commit_all(root, "move")
    assert main(["check", "--base", "HEAD~1", str(root)]) == 1
    out = capsys.readouterr().out
    assert "LOST" in out and "pattern send" in out
    assert "a link to a folder has no content to check" not in out


def test_moving_a_submodule_to_a_demand_free_pattern_is_lost(tmp_path, capsys):
    """Moving a submodule to a pattern without demands loses the old demands."""
    root = _links_repo(tmp_path)
    _replace_with_submodule(root, tmp_path, "app/send.py")
    _commit_all(root, "attack")
    (root / ".lekalo14/patterns.yaml").write_text(_MOVED_PATTERNS)
    _commit_all(root, "move")
    assert main(["check", "--base", "HEAD~1", str(root)]) == 1
    out = capsys.readouterr().out
    assert "LOST" in out and "pattern send" in out
    assert "a submodule is not checked" not in out


def test_an_unreadable_file_is_a_read_error(tmp_path):
    """A file with no read permission gets a read error, never a silent pass."""
    root = repo(tmp_path, {"app/x.py": "Magic\n"})
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n  anywhere:\n    contain: "Magic"\n')
    _commit_all(root, "base")
    path = root / "app/x.py"
    path.chmod(0)
    try:
        errors = [str(error) for error in lekalo14_report(root, base="HEAD")]
    finally:
        path.chmod(0o644)
    assert any("app/x.py:1  not a text file, so its content cannot be checked: "
               "give it its own pattern without demands" in error for error in errors)


def test_a_binary_file_is_not_read_as_text(tmp_path):
    """A file with a NUL byte gets a read error even when the bytes would contain the demand."""
    root = repo(tmp_path, {"app/x.py": "Magic\n"})
    (root / "app/x.py").write_bytes(b"Magic\x00\n")
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n  anywhere:\n    contain: "Magic"\n')
    _commit_all(root, "base")
    errors = [str(error) for error in lekalo14_report(root, base="HEAD")]
    assert any("app/x.py:1  not a text file, so its content cannot be checked: "
               "give it its own pattern without demands" in error for error in errors)


def test_wrong_encoding_is_a_read_error(tmp_path):
    """A UTF-16 file is not read as UTF-8 text; it gets the encoding error."""
    root = repo(tmp_path, {"app/x.py": "Magic\n"})
    (root / "app/x.py").write_bytes("Magic\n".encode("utf-16"))
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n  anywhere:\n    contain: "Magic"\n')
    _commit_all(root, "base")
    errors = [str(error) for error in lekalo14_report(root, base="HEAD")]
    assert any("app/x.py:1  not a text file, so its content cannot be checked: "
               "give it its own pattern without demands" in error for error in errors)


def test_a_picture_without_demands_is_not_read(tmp_path, capsys):
    """A picture under a description-only pattern is no error and is not read."""
    root = repo(tmp_path, {})
    (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
    config_of(root, 'pic:\n  description: A picture\n  files: "*.png"\n')
    _commit_all(root, "base")
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert "logo.png" not in capsys.readouterr().out


def test_a_picture_with_demands_says_not_a_text_file(tmp_path, capsys):
    """A picture under a demanding pattern reports an error with the not-a-text-file text."""
    root = repo(tmp_path, {})
    (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
    config_of(root, 'pic:\n  description: A picture\n  files: "*.png"\n'
                    '  anywhere:\n    contain: "Magic"\n')
    _commit_all(root, "base")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("logo.png:1  not a text file, so its content cannot be checked: "
            "give it its own pattern without demands") in out
    assert "STOPPED  the deploy will not pass: 1 error in 1 file" in out
    result = ratchet_result(root, "HEAD")
    assert result.after == 2 and result.added == 0 and result.losses == []


def test_a_font_without_demands_is_not_read(tmp_path, capsys):
    """A font under a description-only pattern is no error and is not read."""
    root = repo(tmp_path, {})
    (root / "font.ttf").write_bytes(b"\x00\x01\x00\x00\x00\x10\x00\x00TTF data")
    config_of(root, 'font:\n  description: A font\n  files: "*.ttf"\n')
    _commit_all(root, "base")
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert "font.ttf" not in capsys.readouterr().out


def test_a_font_with_demands_says_not_a_text_file(tmp_path, capsys):
    """A font under a demanding pattern reports an error with the not-a-text-file text."""
    root = repo(tmp_path, {})
    (root / "font.ttf").write_bytes(b"\x00\x01\x00\x00\x00\x10\x00\x00TTF data")
    config_of(root, 'font:\n  description: A font\n  files: "*.ttf"\n'
                    '  anywhere:\n    contain: "Magic"\n')
    _commit_all(root, "base")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("font.ttf:1  not a text file, so its content cannot be checked: "
            "give it its own pattern without demands") in out


def test_a_utf16_file_without_demands_is_not_read(tmp_path, capsys):
    """A UTF-16 file under a description-only pattern is no error and is not read."""
    root = repo(tmp_path, {})
    (root / "doc.txt").write_bytes("Magic\n".encode("utf-16"))
    config_of(root, 'plain:\n  description: Plain text, nothing checked\n  files: "*.txt"\n')
    _commit_all(root, "base")
    assert main(["check", "--base", "HEAD", str(root)]) == 0
    assert "doc.txt" not in capsys.readouterr().out


def test_a_utf16_file_with_demands_says_not_a_text_file(tmp_path, capsys):
    """A UTF-16 file under a demanding pattern reports an error with the not-a-text-file text."""
    root = repo(tmp_path, {})
    (root / "doc.txt").write_bytes("Magic\n".encode("utf-16"))
    config_of(root, 'plain:\n  description: Plain text\n  files: "*.txt"\n'
                    '  anywhere:\n    contain: "Magic"\n')
    _commit_all(root, "base")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert ("doc.txt:1  not a text file, so its content cannot be checked: "
            "give it its own pattern without demands") in out


def test_an_ignored_folder_is_not_listed_for_specials(tmp_path, monkeypatch):
    """An ignored folder of many files and a pipe is never listed by the check."""
    root = repo(tmp_path, {"app/a.py": "Magic\n"})
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n'
                    '  anywhere:\n    contain: "Magic"\n')
    (root / ".gitignore").write_text("ignored/\n")
    ignored = root / "ignored"
    ignored.mkdir()
    for index in range(50):
        (ignored / f"file-{index}.txt").write_text("x")
    os.mkfifo(ignored / "pipe.py")
    _commit_all(root, "base")
    seen: list[str] = []
    real_scandir = os.scandir

    def spy(path, *args, **kwargs):
        seen.append(str(path))
        return real_scandir(path, *args, **kwargs)

    monkeypatch.setattr(os, "scandir", spy)
    assert main(["check", str(root)]) == 0
    assert not any(f"{os.sep}ignored{os.sep}" in path or path.endswith(f"{os.sep}ignored")
                   for path in seen)


def test_an_empty_file_is_read_and_fails_a_demand(tmp_path, capsys):
    """An empty file has read its content as empty text, so a demand for a line fails."""
    root = repo(tmp_path, {"app/x.py": ""})
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n  anywhere:\n    contain: "Magic"\n')
    assert main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert "app/x.py:1  Magic: add the line" in out


def test_a_too_large_file_is_read_in_full(tmp_path, capsys):
    """A large file is read whole, so a forbidden text at its end still reports an error."""
    root = repo(tmp_path, {"app/x.py": "x" * 300_000 + "\nBAD\n"})
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n  anywhere:\n    not_contain: "BAD"\n')
    assert main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert "app/x.py:2  BAD" in out


def test_a_tracked_named_pipe_replacement_loses_its_checks(tmp_path, capsys):
    """A tracked file replaced by a named pipe reports an error and its checks become lost."""
    root = repo(tmp_path, {"app/x.py": "Magic\n"})
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n  anywhere:\n    contain: "Magic"\n')
    _commit_all(root, "base")
    (root / "app/x.py").unlink()
    os.mkfifo(root / "app/x.py")
    assert main(["check", "--base", "HEAD", str(root)]) == 1
    out = capsys.readouterr().out
    assert "app/x.py:1  a named pipe has no content to check" in out
    assert "LOST" in out


def test_a_file_that_vanishes_during_the_check_is_an_error(tmp_path):
    """A path listed before it vanished gets an error instead of a silent pass."""
    root = repo(tmp_path, {"app/x.py": "Magic\n"})
    config_of(root, 'app:\n  description: App.\n  files: "app/{name}.py"\n  anywhere:\n    contain: "Magic"\n')
    names, _expected, _error = list_files(root)
    (root / "app/x.py").unlink()
    errors = [str(error) for error in lekalo14_report(root, names=names)]
    assert any("app/x.py:1  read: expected a file that stays while the check runs. "
               "Fix: run the check again" in error for error in errors)


def _add_submodule(root, tmp_path, name="sub", file="s.py", content="x = 1\n"):
    """Add a committed submodule at name, with one file of the given content."""
    source = tmp_path / ("subsource-" + name.replace("/", "-"))
    source.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=source, check=True)
    (source / file).write_text(content)
    subprocess.run(["git", "add", "-A"], cwd=source, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "s"],
                   cwd=source, check=True)
    subprocess.run(["git", "-c", "protocol.file.allow=always", "submodule", "add", "-q",
                    str(source), name], cwd=root, check=True)


def _replace_with_submodule(root, tmp_path, name, file="z.py", content="x = 1\n"):
    """Replace a tracked file with a gitlink to a submodule, then stage both."""
    (root / name).unlink()
    subprocess.run(["git", "rm", "-q", name], cwd=root, check=True)
    _add_submodule(root, tmp_path, name, file, content)


def _commit_all(root, message):
    """Stage everything and commit it with the test identity."""
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", message], cwd=root, check=True)


_LINK_PATTERNS = """app:
  description: App files.
  files: "app/**"
  except: "app/send.py"
  code:
    not_contain: "eval(*"
send:
  description: Send files.
  files: "app/send.py"
  comment:
    contain: "Search: *"
  code:
    not_contain: "eval(*"
"""

_MOVED_PATTERNS = """app:
  description: App files.
  files: "app/**"
  except: "app/send.py"
  code:
    not_contain: "eval(*"
send:
  description: Send files.
  files: "app/send.py"
  except: "app/send.py"
plain:
  description: A plain file, nothing checked.
  files: "app/send.py"
"""


def _links_repo(tmp_path):
    """The sample project: a regular file under send with search and forbidding eval."""
    root = repo(tmp_path, {
        "app/send.py": '"""Search: send\n"""\n',
        "app/pkg/a.py": "x = 1\n",
    })
    config_of(root, _LINK_PATTERNS)
    _commit_all(root, "base")
    return root


def _replace_send_with_folder_link(root):
    """Replace app/send.py with a link to the app/pkg folder."""
    path = root / "app/send.py"
    path.unlink()
    path.symlink_to("pkg", target_is_directory=True)
