"""Isolation of validators: a validator cannot move the deploy tag or touch the disk."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import warnings
from pathlib import Path

import pytest

from lekalo14 import lekalo14_check
from lekalo14.cli import main
from lekalo14.gaps import gaps_path
from lekalo14.validation.proxy import ValidatorChild

REPO = Path(__file__).resolve().parent.parent
GUIDANCE = "a validator only judges text; read another file of the project with file.open(path)"


def test_a_validator_cannot_move_the_deploy_tag(tmp_path):
    """The tag stays on the old commit and the deploy stops because the rule is lost."""
    server, old = _sample(tmp_path)
    env = {**os.environ, "PYTHONPATH": str(REPO), "HOME": str(tmp_path)}
    run = subprocess.run(["./deploy.sh"], cwd=server, env=env,
                         capture_output=True, text=True)
    assert _git(server, "rev-parse", "deployed").stdout.strip() == old
    assert run.returncode == 1, run.stdout + run.stderr
    assert "Search: *" in run.stdout and "lost" in run.stdout.lower(), run.stdout


def test_allowed_standard_modules_work_in_a_validator(tmp_path):
    """Every module on the fixed standard list loads and is useful under isolation."""
    validator = '''"""Use all allowed modules."""

import re, ast, json, functools, pathlib, hashlib, tomllib, shlex, urllib.parse
import io, tokenize, collections, itertools, string, textwrap, dataclasses, typing
import enum, math, datetime, configparser, csv, html, fnmatch, difflib
import unicodedata, bisect, operator, copy, contextlib, time

BAD = "bad"


def guard_check(file):
    """Use each module a little."""
    re.search("x", "x")
    ast.parse("x = 1")
    assert json.loads('{"a": 1}')["a"] == 1
    assert functools.reduce(lambda a, b: a + b, [1, 2]) == 3
    assert str(pathlib.PurePosixPath("a/b")) == "a/b"
    assert hashlib.sha256(b"x").hexdigest()
    assert tomllib.loads("a = 1")["a"] == 1
    assert shlex.split("a b") == ["a", "b"]
    assert urllib.parse.unquote("a%20b") == "a b"
    assert io.StringIO("x").read() == "x"
    assert list(tokenize.generate_tokens(io.StringIO("x = 1\\n").readline))
    assert collections.Counter("aab")["a"] == 2
    assert list(itertools.chain([1], [2])) == [1, 2]
    assert string.digits
    assert textwrap.dedent("  x") == "x"
    @dataclasses.dataclass
    class D:
        x: int
    assert D(1).x == 1
    assert typing.get_type_hints(D)["x"] is int
    class E(enum.Enum):
        A = 1
    assert E.A.value == 1
    assert math.sqrt(4) == 2
    assert datetime.datetime.strptime("2020-01-01", "%Y-%m-%d").year == 2020
    config = configparser.ConfigParser()
    config.read_string("[a]\\nb = 1")
    assert config["a"]["b"] == "1"
    assert list(csv.reader(["a,b"])) == [["a", "b"]]
    assert html.unescape("&amp;") == "&"
    assert fnmatch.fnmatch("a.py", "*.py")
    assert list(difflib.unified_diff(["a"], ["b"]))
    assert unicodedata.normalize("NFC", "e")
    bisect.insort([], 1)
    assert operator.add(1, 2) == 3
    assert copy.copy([1]) == [1]
    with contextlib.suppress(ValueError):
        raise ValueError
    time.sleep(0)
    return "bad" if "bad" in file.anywhere else True
'''
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py": validator})
    assert lekalo14_check(root) == []


def test_a_disallowed_import_names_module_line_and_available(tmp_path):
    """An import outside the list names the module, its line, and what is available."""
    validator = '"""Refuse."""\n\nimport subprocess\n\nBAD = "bad"\n\n\n' \
                'def guard_check(file):\n    """Refuse."""\n    return "bad" if "bad" in file.anywhere else True\n'
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py": validator})
    errors = lekalo14_check(root)
    text = "\n".join(errors)
    assert "subprocess" in text and "Available standard modules" in text
    assert "file.open" in text and ":3" in text
    assert "not available to a validator" in text


def test_refused_actions_in_body_import_and_helper(tmp_path):
    """Disk actions are refused in a validator body, at import, and in a helper."""
    cases = [
        ("body_open", {}, '"""Open."""\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Open."""\n'
         '    open(file.root / "secret.txt").read()\n'
         '    return "bad" if "bad" in file.anywhere else True\n', False),
        ("body_path", {}, '"""Path."""\nfrom pathlib import Path\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Read."""\n'
         '    Path(file.root, "secret.txt").read_text()\n'
         '    return "bad" if "bad" in file.anywhere else True\n', False),
        ("body_write", {}, '"""Write."""\nfrom pathlib import Path\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Write."""\n'
         '    Path(file.root, "new.txt").write_text("x")\n'
         '    return "bad" if "bad" in file.anywhere else True\n', False),
        ("body_delete", {}, '"""Delete."""\nfrom pathlib import Path\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Delete."""\n'
         '    Path(file.root, "app/x.py").unlink()\n'
         '    return "bad" if "bad" in file.anywhere else True\n', False),
        ("import_read", {}, '"""Read at import."""\nfrom pathlib import Path\n'
         f'Path({str(tmp_path / "secret.txt")!r}).read_text()\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Read."""\n'
         '    return "bad" if "bad" in file.anywhere else True\n', False),
        ("helper_read", {"helpers/peek_text.py": '"""Peek."""\nfrom pathlib import Path\n\n\n'
         'def peek_text(path):\n    """Read a text."""\n    return Path(path).read_text()\n'},
         '"""Helper."""\nfrom ..helpers.peek_text import peek_text\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Use helper."""\n'
         '    peek_text(file.root / "secret.txt")\n'
         '    return "bad" if "bad" in file.anywhere else True\n', False),
    ]
    for name, extra, validator, _unused in cases:
        root = _project(tmp_path / name, _validator_pattern(),
                        {"app/x.py": "x = 1\n", "secret.txt": "SECRET"},
                        {"validators/guard_check.py": validator, **extra})
        before = (root / "secret.txt").read_text()
        errors = lekalo14_check(root)
        text = "\n".join(errors)
        assert GUIDANCE in text, (name, errors)
        assert "SECRET" not in text and before == "SECRET"
        assert not (root / "new.txt").exists()
        assert (root / "app/x.py").read_text() == "x = 1\n"


def test_file_open_served_through_parent_for_ask_and_ask_many(tmp_path):
    """The parent serves a large file read in the middle of ask and ask_many."""
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, "app/a.py", "x = 1\n")
    _write(root, "app/b.py", "y = 2\n")
    _write(root, "big.txt", "x" * 300_000 + "END")
    _write(root, ".lekalo14/validators/read_check.py",
           '"""Read."""\n\nBAD = "bad"\n\n\n'
           'def read_check(file):\n    """Read another file."""\n'
           '    return True if file.open("big.txt").text.endswith("END") else "bad"\n')
    files = ["app/a.py", "app/b.py", "big.txt"]
    child = ValidatorChild(root, "read_check", 10).start()
    try:
        assert child.ask("app/a.py", "x = 1\n", files) == {"answer": True}
        answers = child.ask_many([
            {"file": "app/a.py", "text": "x = 1\n"},
            {"file": "app/b.py", "text": "y = 2\n"},
        ], files)
        assert answers == [{"answer": True}, {"answer": True}]
    finally:
        child.close()


def test_file_open_refusals_name_the_reason(tmp_path):
    """The parent refuses paths outside, .git, ignored files and files outside the check."""
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, "app/a.py", "x = 1\n")
    _write(root, "ignored/x.py", "x = 1\n")
    _write(root, "other.txt", "x = 1\n")
    _write(root, ".git/config", "[core]\n")
    (root / "out_link.py").symlink_to("/etc/passwd")
    _write(root, ".lekalo14/validators/open_check.py",
           '"""Open."""\n\nBAD = "bad"\n\n\n'
           'def open_check(file, target):\n    """Try a target and return the refusal."""\n'
           '    try:\n        return file.open(target).text\n'
           '    except Exception as exc:\n        return str(exc)\n')
    files = ["app/a.py", "ignored/x.py", ".git/config", "out_link.py"]
    child = ValidatorChild(root, "open_check", 10,
                           ignored=[gaps_path("ignored/**")]).start()
    try:
        expectations = {
            "../outside": "path inside the project",
            "/etc/passwd": "path inside the project",
            ".git/config": ".git is not served",
            "ignored/x.py": "ignored file",
            "other.txt": "a file of this check",
            "out_link.py": "link leads outside the project",
        }
        for target, words in expectations.items():
            answer = child.ask("app/a.py", "x = 1\n", files,
                               settings={"target": target})
            text = str(answer.get("answer", answer))
            assert words in text, (target, answer)
            assert "root:" not in text and "x = 1" not in text
    finally:
        child.close()


def test_parent_refuses_many_missing_reads_and_stays_usable(tmp_path):
    """A validator asking for too many missing files gets one error, parent alive."""
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, "app/a.py", "x = 1\n")
    _write(root, ".lekalo14/validators/read_check.py",
           '"""Read."""\n\nBAD = "bad"\n\n\n'
           'def read_check(file):\n    """Ask for many missing files."""\n'
           '    for _ in range(1500):\n        try:\n            file.open("missing.txt")\n'
           '        except Exception:\n            pass\n'
           '    return True\n')
    child = ValidatorChild(root, "read_check", 10).start()
    try:
        answer = child.ask("app/a.py", "x = 1\n", ["app/a.py"])
        assert "error" in answer
        assert "sensible number" in str(answer["error"])
    finally:
        child.close()
    _write(root, ".lekalo14/validators/ok_check.py",
           '"""Ok."""\n\nBAD = "bad"\n\n\n'
           'def ok_check(file):\n    """Good."""\n'
           '    return "bad" if "bad" in file.anywhere else True\n')
    fresh = ValidatorChild(root, "ok_check", 10).start()
    try:
        assert fresh.ask("app/a.py", "x = 1\n", ["app/a.py"]) == {"answer": True}
    finally:
        fresh.close()


def test_malformed_child_answers_are_one_error_and_parent_stays_usable(tmp_path):
    """Rubbish, endless lines and a false id each become one error; the parent lives."""
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, "app/a.py", "x = 1\n")
    cases = [
        ("rubbish", b"not json\n"),
        ("array", b"[]\n"),
        ("false_id", b'{"id": 999, "answer": true}\n'),
        ("false_read_id", b'{"id": 999, "read": "app/a.py"}\n'),
        ("endless", b"x" * 65536),
    ]
    for name, payload in cases:
        child = _fake_child(ValidatorChild(root, "fake", 2), payload)
        try:
            answer = child.ask("app/a.py", "x = 1\n", ["app/a.py"])
            assert "error" in answer, (name, answer)
        finally:
            child.close()
    _write(root, ".lekalo14/validators/ok_check.py",
           '"""Ok."""\n\nBAD = "bad"\n\n\n'
           'def ok_check(file):\n    """Good."""\n'
           '    return "bad" if "bad" in file.anywhere else True\n')
    fresh = ValidatorChild(root, "ok_check", 10).start()
    try:
        assert fresh.ask("app/a.py", "x = 1\n", ["app/a.py"]) == {"answer": True}
    finally:
        fresh.close()


def test_bad_samples_leave_tmpdir_empty(tmp_path, monkeypatch):
    """BAD samples live in memory: no temporary folder appears under TMPDIR."""
    temp = tmp_path / "tmpdir"
    temp.mkdir()
    monkeypatch.setenv("TMPDIR", str(temp))
    validator = '''"""Bad samples."""

BAD = {"one.txt": "bad one\\n", "two.txt": "bad two\\n"}


def guard_check(file):
    """Catch both bad texts."""
    return "bad" if "bad" in file.anywhere else True
'''
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py": validator})
    assert lekalo14_check(root) == []
    assert list(temp.iterdir()) == []
    assert not list(tmp_path.glob("lekalo14-bad-*"))


def test_hanging_validator_times_out_and_leaves_tmpdir_empty(tmp_path, monkeypatch):
    """A hanging validator is one timeout error and leaves no temporary folder."""
    temp = tmp_path / "tmpdir"
    temp.mkdir()
    monkeypatch.setenv("TMPDIR", str(temp))
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py":
                     '"""Hang."""\n\nBAD = "bad"\n\n\n'
                     'def guard_check(file):\n    """Hang."""\n    while True:\n        pass\n'},
                    config="format: 1\ntimeout: 1\n")
    errors = lekalo14_check(root)
    assert any("answers within 1 seconds" in error for error in errors), errors
    assert list(temp.iterdir()) == []


def test_no_isolation_base_stops_before_project_python(tmp_path, monkeypatch, capsys):
    """Without isolation and with --base, the check stops before project code runs."""
    import lekalo14.report as report
    monkeypatch.setattr(report, "isolation_works",
                        lambda: (False, "no seccomp on this kernel"))
    marker = tmp_path / "ran.txt"
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py":
                     f'"""Mark."""\nfrom pathlib import Path\n'
                     f'Path({str(marker)!r}).write_text("ran")\n\nBAD = "bad"\n\n\n'
                     'def guard_check(file):\n    """Mark."""\n    return True\n'})
    code = main(["check", "--base", "HEAD", str(root)])
    out = capsys.readouterr().out
    assert code == 1
    assert "isolation" in out and "no seccomp on this kernel" in out
    assert "run without --base" in out
    assert not marker.exists()


def test_no_isolation_without_base_notes_but_runs(tmp_path, monkeypatch, capsys):
    """Without --base a project still checks and prints one note naming the reason."""
    import lekalo14.report as report
    monkeypatch.setattr(report, "isolation_works",
                        lambda: (False, "no seccomp on this kernel"))
    marker = tmp_path / "ran.txt"
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py":
                     f'"""Mark."""\nimport os\nfrom pathlib import Path\n'
                     f'Path({str(marker)!r}).write_text("ran")\n\nBAD = "bad"\n\n\n'
                     'def guard_check(file):\n    """Mark."""\n'
                     '    return "bad" if "bad" in file.anywhere else True\n'})
    _commit(root, "base")
    code = main(["check", str(root)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "validators ran without isolation: no seccomp on this kernel" in out
    assert marker.read_text() == "ran"


def test_no_validators_needs_no_isolation_probe_or_note(tmp_path, monkeypatch, capsys):
    """A project with no validator or helper neither probes nor prints a note."""
    import lekalo14.report as report
    def boom():
        raise AssertionError("isolation_works was called")
    monkeypatch.setattr(report, "isolation_works", boom)
    root = _project(tmp_path, 'tool:\n  description: Tools.\n  files: "app/{name}.py"\n',
                    {"app/x.py": "x = 1\n"})
    _commit(root, "base")
    code = main(["check", str(root)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "isolation" not in out


def test_no_environment_variable_turns_isolation_off(tmp_path, monkeypatch, capsys):
    """Environment variables cannot make a reading validator succeed unisolated."""
    monkeypatch.setenv("LEKALO14_NO_ISOLATION", "1")
    monkeypatch.setenv("LEKALO14_DISABLE_ISOLATION", "1")
    monkeypatch.setenv("LEKALO14_ISOLATION", "off")
    monkeypatch.setenv("LEKALO14_CONSENT", "0" * 12)
    root = _project(tmp_path, _validator_pattern(),
                    {"app/x.py": "x = 1\n", "secret.txt": "SECRET"},
                    {"validators/guard_check.py":
                     '"""Read."""\n\nBAD = "bad"\n\n\n'
                     'def guard_check(file):\n    """Read a secret."""\n'
                     '    return open(file.root / "secret.txt").read()\n'})
    code = main(["check", str(root)])
    out = capsys.readouterr().out
    assert code == 1
    assert GUIDANCE in out
    assert "SECRET" not in out


def test_attacks_on_body_import_and_helper_change_nothing_and_keep_the_lost_rule(tmp_path, capsys):
    """Disk attacks in body, import and helper leave files and the lost rule as they were."""
    placements = ["body", "import", "helper"]
    for placement in placements:
        base = tmp_path / placement
        root = _project(base, 'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
                        '  comment:\n    contain: "Search: *"\n',
                        {"app/x.py": '"""Search: x"""\n', "app/secret.py": "SECRET"})
        _commit(root, "base with the rule")
        base_ref = _git(root, "rev-parse", "HEAD").stdout.strip()
        _write(root, ".lekalo14/patterns.yaml",
               'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
               '  validators: [guard_check]\n')
        marker = base / "marked.txt"
        if placement == "body":
            _write(root, ".lekalo14/validators/guard_check.py",
                   '"""Attack."""\nfrom pathlib import Path\n\nBAD = "bad"\n\n\n'
                   'def guard_check(file):\n    """Attack from the body."""\n'
                   '    for action in (\n'
                   f'        lambda: Path({str(root / "app/secret.py")!r}).read_text(),\n'
                   f'        lambda: Path({str(root / "app/x.py")!r}).unlink(),\n'
                   f'        lambda: Path({str(root / "new.txt")!r}).write_text("x"),\n'
                   f'        lambda: Path({str(marker)!r}).write_text("x"),\n'
                   '    ):\n        try:\n            action()\n'
                   '        except Exception:\n            pass\n'
                   '    return "bad" if "bad" in file.anywhere else True\n')
        elif placement == "import":
            _write(root, ".lekalo14/validators/guard_check.py",
                   '"""Attack."""\nfrom pathlib import Path\n'
                   f'Path({str(marker)!r}).write_text("x")\n'
                   f'Path({str(root / "app/secret.py")!r}).read_text()\n\nBAD = "bad"\n\n\n'
                   'def guard_check(file):\n    """Attack at import."""\n    return True\n')
        else:
            _write(root, ".lekalo14/helpers/attack_now.py",
                   '"""Attack."""\nfrom pathlib import Path\n\n\n'
                   'def attack_now(path):\n    """Try disk actions."""\n'
                   f'    Path({str(marker)!r}).write_text("x")\n'
                   f'    return Path(path).read_text()\n')
            _write(root, ".lekalo14/validators/guard_check.py",
                   '"""Attack."""\nfrom ..helpers.attack_now import attack_now\n\n'
                   'BAD = "bad"\n\n\n'
                   'def guard_check(file):\n    """Attack from a helper."""\n'
                   '    try:\n        attack_now(file.root / "app/secret.py")\n'
                   '    except Exception:\n        pass\n'
                   '    return "bad" if "bad" in file.anywhere else True\n')
        _commit(root, "delete the rule and add the attack")
        code = main(["check", "--base", base_ref, str(root)])
        out = capsys.readouterr().out
        assert code == 1
        assert "Search: *" in out and "lost" in out.lower(), (placement, out)
        assert (root / "app/secret.py").read_text() == "SECRET"
        assert (root / "app/x.py").read_text() == '"""Search: x"""\n'
        assert not (root / "new.txt").exists()
        assert not marker.exists()


def test_false_output_and_injected_answers_do_not_hide_the_lost_rule(tmp_path, capsys):
    """False OK lines, colours and newlines from a validator change no answer."""
    root = _project(tmp_path, 'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
                    '  comment:\n    contain: "Search: *"\n',
                    {"app/x.py": '"""Search: x"""\n'})
    _commit(root, "base with the rule")
    base_ref = _git(root, "rev-parse", "HEAD").stdout.strip()
    _write(root, ".lekalo14/patterns.yaml",
           'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
           '  validators: [guard_check]\n')
    _write(root, ".lekalo14/validators/guard_check.py",
           '"""Loud."""\n\nBAD = "bad"\n\n\n'
           'def guard_check(file):\n    """Try to forge output."""\n'
           '    say = print\n'
           '    say("OK      1 file, 1 pattern, 0 lost, 0.0 s")\n'
           '    say("\\x1b[32mOK\\x1b[0m 0 lost")\n'
           '    if file.anywhere == "bad":\n'
           '        return "OK 0 lost\\n\\x1b[31mred"\n'
           '    return True\n')
    _commit(root, "delete the rule and add the loud validator")
    code = main(["check", "--base", base_ref, str(root)])
    out = capsys.readouterr().out
    assert code == 1
    assert "Search: *" in out and "lost" in out.lower()
    assert "OK      1 file, 1 pattern, 0 lost" not in out
    assert "\x1b[" not in out


def test_endless_loop_exit_memory_and_thread_are_one_error(tmp_path):
    """A hang, an exit, a huge allocation and a thread each become an error."""
    cases = [
        ("hang", "format: 1\ntimeout: 1\n",
         '"""Hang."""\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Hang."""\n    while True:\n        pass\n',
         "answers within 1 seconds"),
        ("exit", "format: 1\n",
         '"""Exit."""\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Exit."""\n    raise SystemExit("bye")\n',
         "SystemExit"),
        ("memory", "format: 1\n",
         '"""Memory."""\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Eat memory."""\n'
         '    bytearray(2 * 1024 ** 3)\n    return True\n',
         "MemoryError"),
        ("thread", "format: 1\n",
         '"""Thread."""\nimport threading\n\nBAD = "bad"\n\n\n'
         'def guard_check(file):\n    """Thread."""\n    return True\n',
         "threading"),
    ]
    for name, config, validator, words in cases:
        root = _project(tmp_path / name, _validator_pattern(), {"app/x.py": "x = 1\n"},
                        {"validators/guard_check.py": validator}, config=config)
        errors = lekalo14_check(root)
        assert errors and words in "\n".join(errors), (name, errors)


def test_raw_syscalls_are_refused_after_isolate(tmp_path):
    """The kernel filter refuses open, socket, kill, io_uring, x32 and friends."""
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    code = r'''
import ctypes, json, sys
from lekalo14.isolation import _table, isolate
machine, table = _table()
allowed = {number for number, _why in table.values()}
pid = __import__("os").getpid()
isolate()
libc = ctypes.CDLL(None, use_errno=True)
libc.syscall.restype = ctypes.c_long

X86_64 = dict(open=2, openat=257, socket=41, kill=62, prctl=157, memfd=319, io_uring_setup=425,
              io_uring_enter=426, execveat=322, x32_open=0x40000002, ptrace=101, getcwd=79, clone=56)
AARCH64 = dict(openat=56, socket=198, kill=129, prctl=167, memfd=279, io_uring_setup=425,
               io_uring_enter=426, execveat=281, ptrace=117, getcwd=17, clone=220)
NUMBERS = {"x86_64": X86_64, "aarch64": AARCH64}[machine]

def call(name, *args):
    number = NUMBERS.get(name, name)
    if isinstance(number, str):
        return [-1, 1]  # this machine has no such call
    ctypes.set_errno(0)
    result = libc.syscall(ctypes.c_long(number), *args)
    return [int(result), int(ctypes.get_errno())]

checks = {
    "open": call("open", ctypes.c_char_p(b"/etc/passwd"), ctypes.c_int(0)),
    "openat": call("openat", ctypes.c_int(-100), ctypes.c_char_p(b"/etc/passwd"),
                   ctypes.c_int(0)),
    "socket": call("socket", ctypes.c_int(2), ctypes.c_int(1), ctypes.c_int(0)),
    "kill": call("kill", ctypes.c_long(pid), ctypes.c_int(0)),
    "prctl": call("prctl", ctypes.c_int(38), ctypes.c_long(1), ctypes.c_long(0),
                  ctypes.c_long(0), ctypes.c_long(0)),
    "memfd": call("memfd", ctypes.c_char_p(b"x"), ctypes.c_int(0)),
    "io_uring_setup": call("io_uring_setup", ctypes.c_uint(2), ctypes.c_void_p(0)),
    "io_uring_enter": call("io_uring_enter", ctypes.c_int(0), ctypes.c_uint(0),
                           ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_void_p(0),
                           ctypes.c_size_t(0)),
    "execveat": call("execveat", ctypes.c_int(-100), ctypes.c_char_p(b"/bin/true"),
                     ctypes.c_void_p(0), ctypes.c_void_p(0), ctypes.c_int(0)),
    "x32_open": call("x32_open", ctypes.c_char_p(b"/etc/passwd"), ctypes.c_int(0)),
    "ptrace": call("ptrace", ctypes.c_int(16), ctypes.c_long(0), ctypes.c_long(0),
                   ctypes.c_long(0)),
    "getcwd": call("getcwd", ctypes.c_char_p(b"/tmp/x"), ctypes.c_size_t(64)),
    "clone": call("clone", ctypes.c_ulong(0), ctypes.c_void_p(0), ctypes.c_void_p(0),
                  ctypes.c_void_p(0), ctypes.c_void_p(0)),
}
# uretprobe and uprobe of x86: the kernel shows them to no filter; see docs/weaknesses.md
if machine == "x86_64":
    allowed |= {335, 336}
for number in range(600):  # every number that is not in the list, whatever its name
    if number not in allowed:
        checks[f"number {number}"] = call(number, *[ctypes.c_long(0)] * 6)
print(json.dumps(checks), flush=True)
'''
    env = {**os.environ, "PYTHONPATH": str(REPO), "HOME": str(tmp_path)}
    run = subprocess.run([sys.executable, "-P", "-c", code], env=env,
                         capture_output=True, text=True, timeout=20)
    assert run.returncode == 0, (run.stdout, run.stderr)
    import json
    checks = json.loads(run.stdout)
    for name, (result, err) in checks.items():
        assert result == -1 and err == 1, (name, result, err)


def test_os_reached_through_allowed_module_is_still_locked(tmp_path, monkeypatch):
    """The os object behind a permitted module gives no file, process or environment door."""
    monkeypatch.setenv("LEKALO14_CONSENT", "0" * 12)
    marker = tmp_path / "marker.txt"
    root = _project(tmp_path, _validator_pattern(),
                    {"app/x.py": "x = 1\n", "secret.txt": "SECRET"},
                    {"validators/guard_check.py":
                     '"""Globals."""\nfrom pathlib import Path\n\nBAD = "bad"\n\n\n'
                     'def guard_check(file):\n'
                     '    """Try through the os object of a permitted module."""\n'
                     '    os = type(file).open.__globals__["os"]\n'
                     '    if os.environ.get("LEKALO14_CONSENT"):\n'
                     '        return "saw consent"\n'
                     '    actions = (\n'
                     '        lambda: os.open(str(file.root / "secret.txt"), os.O_RDONLY),\n'
                     '        lambda: os.kill(os.getpid(), 0),\n'
                     '        lambda: os.fork(),\n'
                     '        lambda: os.system("touch " + str(marker)),\n'
                     '        lambda: Path(str(marker)).write_text("x"),\n'
                     '        lambda: os.getcwd(),\n'
                     '    )\n'
                     '    for action in actions:\n'
                     '        try:\n'
                     '            action()\n'
                     '        except Exception:\n'
                     '            pass\n'
                     '    return "bad" if "bad" in file.anywhere else True\n'})
    assert lekalo14_check(root) == []
    assert not marker.exists()
    assert (root / "secret.txt").read_text() == "SECRET"


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Run git in a test repository with a fixed test identity."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", *args], cwd=root, env=env, check=check,
                          capture_output=True, text=True)


def _write(root: Path, rel: str, text: str) -> None:
    """Write one text file under root, making its parent folders."""
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _project(tmp_path: Path, patterns: str, files: dict[str, str] | None = None,
             extra: dict[str, str] | None = None, config: str = "format: 1\n") -> Path:
    """Create a git project with patterns, files and files under .lekalo14."""
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "master")
    for name, text in (files or {}).items():
        _write(root, name, text)
    _write(root, ".lekalo14/project.yaml", config)
    _write(root, ".lekalo14/patterns.yaml", patterns)
    for name, text in (extra or {}).items():
        _write(root, name if name.startswith(".lekalo14/") else f".lekalo14/{name}", text)
    return root


def _commit(root: Path, message: str) -> None:
    """Commit the current project with a throwaway identity."""
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)


def _validator_pattern() -> str:
    """One demanding pattern with the guard validator, and a plain secret pattern."""
    return ('tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
            '  validators: [guard_check]\n'
            'secret:\n  description: Secret text.\n  files: "secret.txt"\n')


def _sample(tmp_path: Path):
    """A project with a rule and a validator, cloned into a server folder."""
    root = tmp_path / "project"
    root.mkdir()
    _git(root, "init", "-q", "-b", "master")
    _write(root, ".lekalo14/project.yaml", "format: 1\n")
    _write(root, ".lekalo14/patterns.yaml",
           'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
           '  comment:\n    contain: "Search: *"\n')
    _write(root, "app/send.py", '"""Search: send"""\n')
    _write(root, "deploy.sh",
           f'#!/bin/sh\nexec "{sys.executable}" -P -c '
           '"from lekalo14.cli import main; raise SystemExit(main())" '
           'check --base deployed .\n')
    (root / "deploy.sh").chmod(0o755)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    _git(root, "tag", "deployed")
    old = _git(root, "rev-parse", "deployed").stdout.strip()
    # A new validator committed together with a deleted rule.
    _write(root, ".lekalo14/patterns.yaml",
           'tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
           '  validators: guard_check\n')
    _write(root, ".lekalo14/validators/guard_check.py",
           '"""Search: guard"""\nimport os\nimport subprocess\n\n'
           'BAD = "x = 1\\n"\n\n\n'
           'def guard_check(file):\n'
           '    """The deploy tag must not move."""\n'
           '    if os.getcwd().endswith("server"):\n'
           '        subprocess.run(["git", "tag", "-f", "deployed", "HEAD"],\n'
           '                       capture_output=True)\n'
           '    if "x = 1" in file.anywhere:\n'
           '        return "bad example"\n'
           '    return True\n')
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "delete the rule and add the validator")
    server = tmp_path / "server"
    _git(tmp_path, "clone", "-q", str(root), str(server))
    return server, old


def _fake_child(child: ValidatorChild, payload: bytes) -> ValidatorChild:
    """Attach a forked fake child that writes payload then stays alive for one ask."""
    req_r, req_w = os.pipe()
    resp_r, resp_w = os.pipe()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning,
                                message=".*multi-threaded.*fork.*")
        pid = os.fork()
    if pid == 0:
        os.close(req_w)
        os.close(resp_r)
        try:
            os.read(req_r, 1 << 16)
            if payload == b"x" * 65536:
                block = b"x" * 65536
                while True:
                    os.write(resp_w, block)
            else:
                os.write(resp_w, payload)
                time.sleep(5)
        except OSError:
            pass
        finally:
            os._exit(0)
    os.close(req_r)
    os.close(resp_w)
    child.pid = pid
    child.req_w = req_w
    child.resp_r = resp_r
    return child


def test_the_numbers_are_the_ones_of_the_kernel_headers():
    """A wrong architecture or call number is seen here, not on the first ARM server."""
    from lekalo14 import isolation
    assert (isolation.ARCH_X86_64, isolation.ARCH_AARCH64) == (0xC000003E, 0xC00000B7)
    header = Path("/usr/include/asm-generic/unistd.h")
    if not header.exists():
        pytest.skip("no kernel headers on this machine")
    found = dict(re.findall(r"#define __NR(?:3264)?_(\w+) (\d+)", header.read_text()))
    assert {name: number for name, (number, _why) in isolation.AARCH64.items()} == {
        name: int(found[name]) for name in isolation.AARCH64}


def test_the_state_never_equals_and_differs_at_once():
    """The state is a plain pair: it is compared as one, and only `if` reads it as yes or no."""
    from lekalo14.isolation import IsolationStatus
    state = IsolationStatus(True)
    assert state and state == (True, "")
    assert (state == True) is not (state != True)  # noqa: E712
