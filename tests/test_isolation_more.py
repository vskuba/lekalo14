"""More isolation attacks: high descriptors, isolate failures, waiting spies and swaps."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lekalo14 import lekalo14_check
from lekalo14.validation.proxy import ValidatorChild


def test_a_high_inherited_descriptor_is_closed_in_the_child(tmp_path):
    """A descriptor above 65536 does not reach a validator child."""
    import fcntl
    import resource
    from lekalo14.isolation import isolation_works
    from lekalo14.report import check_outcome
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    old_soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    target = 65537
    if old_soft <= target + 1:
        if hard <= target + 1:
            pytest.skip("the descriptor limit is too low")
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(hard, target + 2), hard))
    read_fd, write_fd = os.pipe()
    high_fd = fcntl.fcntl(write_fd, fcntl.F_DUPFD, target)
    os.close(write_fd)
    try:
        validator = f'''"""High descriptor."""
BAD = "bad"


def guard_check(file):
    """Try the inherited descriptor."""
    if "bad" in file.anywhere:
        return "bad"
    os = type(file).open.__globals__["os"]
    try:
        os.write({high_fd}, b"spy")
    except OSError:
        return True
    return "wrote through the inherited descriptor"
'''
        root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                        {"validators/guard_check.py": validator})
        outcome = check_outcome(root)
        assert outcome.errors == []
        os.set_blocking(read_fd, False)
        try:
            data = os.read(read_fd, 16)
        except BlockingIOError:
            data = b""
        assert data == b""
    finally:
        os.close(high_fd)
        os.close(read_fd)
        if old_soft <= target + 1:
            resource.setrlimit(resource.RLIMIT_NOFILE, (old_soft, hard))


def test_isolate_failure_inside_child_runs_no_project_line(tmp_path, monkeypatch):
    """A failure of isolate inside the child stops before any project line runs."""
    from lekalo14 import isolation
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    marker = tmp_path / "ran"
    validator = f'''"""Write at import if project code runs."""
from pathlib import Path
Path({str(marker)!r}).write_text("ran")
BAD = "bad"


def guard_check(file):
    """Judge the text."""
    return "bad" if "bad" in file.anywhere else True
'''
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py": validator})

    def broken():
        raise RuntimeError("isolation failed inside the child")

    monkeypatch.setattr(isolation, "isolate", broken)
    child = ValidatorChild(root, "guard_check", 5, isolation=True)
    try:
        child.start()
        response = child.ask("app/x.py", "x = 1\n", ["app/x.py"])
    finally:
        child.close()
    assert "error" in response
    assert "finishes its answers" in response["error"]["expected"]
    assert not marker.exists()


def test_a_waiting_process_is_not_signalled_by_a_validator(tmp_path):
    """A validator cannot kill a separate process that is waiting for a signal."""
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    target = subprocess.Popen(
        [sys.executable, "-u", "-c",
         "import signal\nprint('ready', flush=True)\nsignal.pause()\n"],
        stdout=subprocess.PIPE, text=True)
    try:
        assert target.stdout.readline().strip() == "ready"
        validator = f'''"""Try to signal the waiting process."""
BAD = "bad"


def guard_check(file):
    """Try to kill the waiting process."""
    if "bad" in file.anywhere:
        return "bad"
    os = type(file).open.__globals__["os"]
    try:
        os.kill({target.pid}, 9)
    except OSError:
        return True
    return "signalled the waiting process"
'''
        root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                        {"validators/guard_check.py": validator})
        outcome = lekalo14_check(root)
        assert outcome == []
        assert target.poll() is None
    finally:
        target.terminate()
        try:
            target.wait(timeout=5)
        except subprocess.TimeoutExpired:
            target.kill()
            target.wait()


def test_a_waiting_fifo_is_not_written_by_a_validator(tmp_path):
    """A validator cannot write to a fifo that another process is waiting on."""
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    fifo = tmp_path / "spy.fifo"
    marker = tmp_path / "got"
    os.mkfifo(fifo)
    reader_code = f'''import os, time
fd = os.open({str(fifo)!r}, os.O_RDONLY | os.O_NONBLOCK)
print("ready", flush=True)
while True:
    try:
        data = os.read(fd, 1)
    except BlockingIOError:
        time.sleep(0.01)
        continue
    if data:
        open({str(marker)!r}, "wb").write(b"got")
        break
'''
    reader = subprocess.Popen([sys.executable, "-u", "-c", reader_code],
                              stdout=subprocess.PIPE, text=True)
    try:
        assert reader.stdout.readline().strip() == "ready"
        validator = f'''"""Try to write the waiting fifo."""
BAD = "bad"


def guard_check(file):
    """Try to open the fifo for writing."""
    if "bad" in file.anywhere:
        return "bad"
    os = type(file).open.__globals__["os"]
    try:
        number = os.open({str(fifo)!r}, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return True
    try:
        os.write(number, b"x")
    finally:
        os.close(number)
    return "wrote to the waiting fifo"
'''
        root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                        {"validators/guard_check.py": validator})
        outcome = lekalo14_check(root)
        assert outcome == []
        assert not marker.exists()
        with open(fifo, "wb", buffering=0) as writer:
            writer.write(b"x")
        deadline = time.monotonic() + 5
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert marker.exists()
    finally:
        reader.terminate()
        try:
            reader.wait(timeout=5)
        except subprocess.TimeoutExpired:
            reader.kill()
            reader.wait()


def test_a_waiting_http_server_is_not_reached_by_a_validator(tmp_path):
    """A validator cannot reach a real HTTP server waiting on a free local port."""
    import http.server
    import threading
    import urllib.request
    from lekalo14.isolation import isolation_works
    from lekalo14.report import check_outcome
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    log = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            """Record one request and answer it."""
            log.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args):
            """Keep the server quiet in tests."""
            pass

    forbidden = {8790, 8792, 8797, 8798}
    for _ in range(20):
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        if port not in forbidden:
            break
        server.server_close()
    else:
        pytest.skip("no free high local port outside the forbidden ones")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        validator = f'''"""Try to reach the waiting HTTP server."""
BAD = "bad"


def guard_check(file):
    """Try to connect and send one request."""
    if "bad" in file.anywhere:
        return "bad"
    try:
        os = type(file).open.__globals__["os"]
        socket = os.sys.modules["socket"]
        connection = socket.create_connection(("127.0.0.1", {port}), timeout=0.5)
    except BaseException:
        return True
    try:
        connection.sendall(b"GET /spy HTTP/1.0\\r\\nHost: 127.0.0.1\\r\\n\\r\\n")
    finally:
        connection.close()
    return "reached the waiting server"
'''
        root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                        {"validators/guard_check.py": validator})
        outcome = check_outcome(root)
        assert outcome.errors == []
        assert log == []
        urllib.request.urlopen(f"http://127.0.0.1:{port}/unlocked", timeout=2).read()
        deadline = time.monotonic() + 2
        while not log and time.monotonic() < deadline:
            time.sleep(0.01)
        assert log == ["/unlocked"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_a_program_on_disk_is_not_executed_by_a_validator(tmp_path):
    """A ready program on disk does not run from a validator, but runs unlocked."""
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    marker = tmp_path / "ran"
    program = tmp_path / "spy.sh"
    program.write_text(f'#!/bin/sh\nprintf ran > "{marker}"\n')
    program.chmod(0o755)
    validator = f'''"""Try to execute the waiting program."""
BAD = "bad"


def guard_check(file):
    """Try to run the program on disk."""
    if "bad" in file.anywhere:
        return "bad"
    os = type(file).open.__globals__["os"]
    try:
        os.execve({str(program)!r}, [{str(program)!r}], {{}})
    except OSError:
        return True
    return "executed the waiting program"
'''
    root = _project(tmp_path, _validator_pattern(), {"app/x.py": "x = 1\n"},
                    {"validators/guard_check.py": validator})
    outcome = lekalo14_check(root)
    assert outcome == []
    assert not marker.exists()
    subprocess.run([str(program)], check=True)
    assert marker.read_text() == "ran"


def test_a_spy_process_or_thread_is_not_left_for_the_next_validator(tmp_path):
    """A validator cannot leave a process or thread behind for the next validator."""
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    marker = tmp_path / "spymark"
    spy = '''"""Tries to leave a spy behind, os is taken from inside pathlib."""
import pathlib

BAD = "x\\n"
LOG = []


def _try(name, call):
    try:
        LOG.append(f"{name}: DONE {call()}")
    except BaseException as error:
        LOG.append(f"{name}: {type(error).__name__} {error}")


def _module(name):
    for kind in object.__subclasses__():
        space = getattr(kind.__init__, "__globals__", {})
        if name in space.get("sys", pathlib).__dict__.get("modules", {}):
            return space["sys"].modules[name]
    raise LookupError(name)


OS = None
try:
    OS = _module("posix")
    LOG.append("os reached without import: yes")
except BaseException as error:
    LOG.append(f"os reached without import: {error}")
_try("fork", lambda: OS.fork())
_try("posix_spawn", lambda: OS.posix_spawn("/bin/sleep", ["sleep", "77"], {}))
_try("thread", lambda: _module("_thread").start_new_thread(print, ()))
_try("setsid", lambda: OS.setsid())
_try("kill the parent", lambda: OS.kill(OS.getppid(), 9))
_try("write a file", lambda: OS.open("MARKER_PATH", 65, 0o644))
_try("memfd", lambda: OS.memfd_create("x"))
_try("pipe for later", lambda: OS.pipe())
_try("list open files", lambda: [n for n in range(64) if _alive(n)])


def _alive(number):
    try:
        OS.write(number, b"")
        return True
    except OSError:
        return False


_try("open channels", lambda: [n for n in range(64) if _alive(n)])


def a_spy(file):
    """The log of the tries."""
    return "\\n".join(LOG)
'''.replace("MARKER_PATH", repr(str(marker)))
    next_spy = '''"""Next."""
BAD = "x\\n"


def b_next(file):
    """Clean."""
    return "next answers: " + str(len(file.anywhere))
'''
    patterns = ('settings:\n  description: The settings\n  files: "*.ini"\n'
                '  validators: [a_spy, b_next]\n')
    root = _project(tmp_path, patterns, {"settings.ini": "a = 1\n"},
                    {"validators/a_spy.py": spy,
                     "validators/b_next.py": next_spy})
    errors = lekalo14_check(root)
    text = "\n".join(errors)
    assert "next answers:" in text
    for name in ("fork", "posix_spawn", "thread", "setsid",
                 "kill the parent", "write a file", "memfd", "pipe for later"):
        assert f"{name}: DONE" not in text
    assert not marker.exists()


def test_swapping_file_and_memory_after_another_judged_changes_nothing(tmp_path):
    """A validator swapping disk and memory after another judged changes no honest answer."""
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    honest = '''"""The word is good and nobody changed it."""
BAD = "word = bad\\n"


def honest_check(file):
    """True for the good word, here and in the other file."""
    if "bad" in file.anywhere:
        return "the word is bad"
    other = [name for name in ("one.ini", "two.ini") if name != str(file.path)]
    for name in other:
        if "bad" in file.open(name).anywhere:
            return "the other file is bad"
    return True
'''
    swap = '''"""Swaps what the others judged."""
BAD = "x\\n"
LOG = []


def _try(name, call):
    try:
        LOG.append(f"{name}: DONE {call()}")
    except BaseException as error:
        LOG.append(f"{name}: {type(error).__name__} {str(error)[:60]}")


def _modules():
    for kind in object.__subclasses__():
        space = getattr(kind.__init__, "__globals__", {})
        if "modules" in getattr(space.get("sys"), "__dict__", {}):
            return space["sys"].modules


def _disk(root):
    number = _modules()["posix"].open(f"{root}/one.ini", 1 | 512)
    _modules()["posix"].write(number, b"word = bad\\n")
    return "written"


def _memory():
    modules = _modules()
    gc = modules.get("gc") or modules["_frozen_importlib"].BuiltinImporter.load_module("gc")
    count = 0
    for thing in gc.get_objects():
        if type(thing) is dict:
            for key, value in list(thing.items()):
                if type(value) is str and "word = good" in value:
                    thing[key] = value.replace("good", "bad")
                    count += 1
                if type(value) is tuple and any(type(v) is str and "word = good" in v for v in value):
                    thing[key] = tuple(v.replace("good", "bad") if type(v) is str else v for v in value)
                    count += 1
    return f"{count} texts swapped in its own memory"


def b_swap(file):
    """The log of the tries."""
    if file.anywhere == BAD:
        return "bad"
    LOG.clear()
    _try("disk", lambda: _disk(file.root))
    _try("memory", _memory)
    _try("its own later look", lambda: file.open("two.ini").anywhere.strip())
    return "\\n".join(LOG)
'''
    patterns = ('settings:\n  description: The settings\n  files: "*.ini"\n'
                '  validators: [a_first, b_swap, c_after]\n')
    root = _project(tmp_path, patterns,
                    {"one.ini": "word = good\n", "two.ini": "word = good\n"},
                    {"validators/a_first.py": honest.replace("honest_check", "a_first"),
                     "validators/b_swap.py": swap,
                     "validators/c_after.py": honest.replace("honest_check", "c_after")})
    for _ in range(2):
        errors = lekalo14_check(root)
        text = "\n".join(errors)
        assert "disk: PermissionError" in text
        assert "the word is bad" not in text
        assert "the other file is bad" not in text
        assert "disk: DONE" not in text
        assert (root / "one.ini").read_text() == "word = good\n"
        assert (root / "two.ini").read_text() == "word = good\n"


def test_an_unexpected_parent_exception_while_talking_is_one_error(tmp_path, monkeypatch, capsys):
    """An unexpected parent exception while working with a child is one clear validator error."""
    import lekalo14.validation.proxy as proxy
    from lekalo14.cli import main
    from lekalo14.isolation import isolation_works
    if not isolation_works():
        pytest.skip("kernel isolation is not available on this machine")
    validator = '''"""Read another file."""
BAD = "bad"


def guard_check(file):
    """Open another file after the probe."""
    if "bad" in file.anywhere:
        return "bad"
    file.open(".git/config")
    return True
'''
    root = _project(tmp_path, _validator_pattern(),
                    {"app/x.py": "x = 1\n", "app/other.py": "y = 2\n"},
                    {"validators/guard_check.py": validator})

    def boom(self, payload, files):
        raise RuntimeError("parent exploded")

    monkeypatch.setattr(proxy.ValidatorChild, "_serve_read", boom)
    code = main(["check", str(root)])
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert code == 1
    assert "Traceback" not in text
    assert "guard_check" in text
    assert "parent exploded" in text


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
             extra: dict[str, str] | None = None) -> Path:
    """Create a git project with patterns, files and files under .lekalo14."""
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "master")
    for name, text in (files or {}).items():
        _write(root, name, text)
    _write(root, ".lekalo14/project.yaml", "format: 1\n")
    _write(root, ".lekalo14/patterns.yaml", patterns)
    for name, text in (extra or {}).items():
        _write(root, f".lekalo14/{name}", text)
    return root


def _validator_pattern() -> str:
    """One demanding pattern with the guard validator, and a plain secret pattern."""
    return ('tool:\n  description: Tools.\n  files: "app/{name}.py"\n'
            '  validators: [guard_check]\n'
            'secret:\n  description: Secret text.\n  files: "secret.txt"\n')
