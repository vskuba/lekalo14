"""report: exceptions, debt counts, profiles, only, and the public function."""
import subprocess
from pathlib import Path

from lekalo14 import lekalo14_check, lekalo14_report
from lekalo14.config import config_read


def project(tmp_path, patterns, files, extra=None):
    """Create a git project with the given patterns, files and extra folder files."""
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
    (folder / "patterns.yaml").write_text(patterns)
    for name, text in (extra or {}).items():
        (folder / name).write_text(text)
    return root


PATTERNS = """tool:
  description: Tools need a search line.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  comment:
    contain: "Search: *"
"""


def test_missing_search_line_is_one_error(tmp_path):
    """A file without the Search line fails with file, line, name and fix."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n'})
    errors = lekalo14_check(root)
    assert len(errors) == 1 and errors[0] == "tools/db_/db_read.py:1  Search: *: add the line"


def test_report_stats_count_what_was_judged(tmp_path):
    """Stats count judged files, patterns owning files and validators asked."""
    from lekalo14.report import Stats
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows.\n\nSearch: read\n"""'})
    stats = Stats()
    assert lekalo14_report(root, stats=stats) == []
    assert stats.files >= 1 and stats.patterns == 1 and stats.validators == 0


def test_debt_counts_and_payable(tmp_path):
    """Debt forgives up to its count in soft; strict keeps them all."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n',
    }, extra={"debt.yaml": 'tools/db_/db_read.py:\n  "Search: *": "Search: *"\n'})
    assert lekalo14_check(root) == []
    assert len([e for e in lekalo14_check(root, profile="strict") if "Search" in e]) == 1
    root.joinpath(".lekalo14/debt.yaml").write_text(
        'tools/db_/db_read.py:\n  "Search: *": "other"\n')
    assert any("paid" in error for error in lekalo14_check(root))


def test_exception_with_reason_takes_an_error_away(tmp_path):
    """An exception removes its error; one nothing needs is an error."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n',
    }, extra={"exceptions.yaml": 'tools/db_/db_read.py:\n  "Search: *": old import\n'})
    assert lekalo14_check(root) == []
    root.joinpath(".lekalo14/exceptions.yaml").write_text(
        'tools/db_/db_read.py:\n  "Search: *": old import\nother.py:\n  "Search: *": unused\n')
    assert any("an exception that is needed" in error for error in lekalo14_check(root))


def test_only_filters_kinds(tmp_path):
    """only=files reports ownership only; only=structure reports the rules."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows."""\n',
        "stray.txt": "hello\n",
    })
    assert all(f.name == "files" for f in lekalo14_report(root, only="files"))
    assert all("Search" in f.name for f in lekalo14_report(root, only="structure"))


def test_a_name_lost_between_git_and_the_judge_is_an_error(tmp_path, monkeypatch):
    """A name the git listing has but the judged list misses is an error of the check."""
    import lekalo14.report as report_module
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows.\n\nSearch: read\n"""',
        "tools/db_/other.py": '"""Search: other\n"""\n'})
    real = report_module.list_files

    def lossy(root):
        listed = real(root)
        names = [name for name in listed[0] if name != "tools/db_/other.py"]
        return (names, *listed[1:])

    monkeypatch.setattr(report_module, "list_files", lossy)
    listed = lossy(root)
    errors = [str(error) for error in
              report_module.lekalo14_report(root, names=listed[0], expected=listed[1])]
    assert any("every file git knows judged" in str(error) for error in errors)


def test_a_heavy_caller_keeps_its_children_light(tmp_path):
    """A caller holding 300 MB judges in a fresh child, not in its own pages."""
    import sys
    import time

    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read rows.\n\nSearch: read\n"""'})
    script = (
        "from lekalo14 import lekalo14_check\n"
        "hold = bytearray(300 * 1024 * 1024)\n"
        f"assert lekalo14_check({str(root)!r}) == [], 'expected a clean check'\n"
        "print('DONE')\n"
    )
    proc = subprocess.Popen([sys.executable, "-P", "-c", script],
                            stdout=subprocess.PIPE, text=True,
                            env={"PYTHONPATH": str(Path(__file__).parents[1]),
                                 "PATH": "/usr/bin:/bin"})
    peak, seen = 0, False
    while proc.poll() is None:
        for child in _children_of(proc.pid):
            if _is_report_child(child):
                seen = True
                peak = max(peak, _rss(child))
        time.sleep(0.005)
    out, _err = proc.communicate()
    assert proc.returncode == 0 and "DONE" in out
    # The report child's own peak stays far under the caller's 300 MB.
    assert seen and peak < 150 * 1024 * 1024


def test_a_phase_one_error_stops_before_git(tmp_path, monkeypatch):
    """An error in .lekalo14 ends the check before listing files or reading the ratchet."""
    import lekalo14.ratchet as ratchet
    import lekalo14.report as report_module

    root = tmp_path / "proj"
    (root / ".lekalo14").mkdir(parents=True)
    (root / ".lekalo14/project.yaml").write_text("format: 1\n", encoding="utf-8")

    def stop(*args, **kwargs):
        """Fail when the check reaches git or the ratchet."""
        raise AssertionError("phase one error must stop before git")

    monkeypatch.setattr(report_module, "list_files", stop)
    monkeypatch.setattr(ratchet, "ratchet_result", stop)
    outcome = report_module.check_outcome(root)
    assert outcome.errors and not outcome.checked


def _is_report_child(pid):
    """Whether the child has already run its own interpreter, not the caller's fork only."""
    try:
        argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return False
    return any(b"_child_main" in part for part in argv)


def _children_of(pid):
    """Direct child pids of one process, or none when it is gone."""
    try:
        return [int(item) for item in Path(f"/proc/{pid}/task/{pid}/children")
                .read_text().split()]
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return []


def _rss(pid):
    """Resident bytes of one process, or zero when it is gone."""
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        pass
    return 0
