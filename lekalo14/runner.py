"""Run project validators in child processes: the main process never runs project Python."""
from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import select
import signal
import sys
import threading
import time
from pathlib import Path

from .gaps import GapError, gaps_path
from . import isolation as _isolation

isolate = _isolation.isolate
isolation_works = _isolation.isolation_works
_ORIGINAL_ISOLATION_FUNCTIONS = {"isolate": isolate,
                                  "isolation_works": isolation_works}
from .modules import ChildModules, ChildSources, load_allowed
from .read import Fault
from .scanner import CannotTakeApart
from .view import Cache, FileView, ViewError, _key, read_data

MAX_LINE = 4_000_000
MAX_READS = 1000
MEMORY_LIMIT = 1024 ** 3
_CHILD_ROOT = ""
_CHILD_NAMES: list[str] = []
_CHILD_DIRS: set[str] | None = None
_CHILD_DIRS_KEY = None
_PARENT_READ_LOCK = threading.Lock()


class _Timeout(Exception):
    """The parent's answer write passed its time limit."""


class _RemoteError(Exception):
    """One error the parent answers for a refused file.open."""

    def __init__(self, payload: dict):
        super().__init__(str(payload))
        self.payload = payload


class ValidatorChild:
    """One validator in one child process, answering one file at a time."""

    def __init__(self, root: Path, name: str, timeout: int,
                 isolation=None, ignored: list[str] | None = None,
                 snapshot: tuple[dict, dict] | None = None, cache: Cache | None = None):
        """Remember what the child needs before it is started."""
        self.root = Path(root).resolve()
        self.name = name
        self.timeout = timeout
        self.isolation = isolation
        self.snapshot = snapshot
        self.cache = cache if cache is not None else Cache()
        self.isolation_ok = True
        self.ignored = []
        for raw in ignored or ():
            if hasattr(raw, "match") and hasattr(raw, "raw"):
                self.ignored.append(raw)
            else:
                try:
                    self.ignored.append(gaps_path(raw))
                except GapError:
                    pass
        self.pid: int | None = None
        self.req_w: int | None = None
        self.resp_r: int | None = None
        self.counter = 0
        self.broken: dict | None = None

    def start(self) -> "ValidatorChild":
        """Fork one child and keep the two protocol pipe ends."""
        load_allowed()
        if self.isolation is None:
            self.isolation = _isolation_call("isolation_works")()
        self.isolation_ok = _isolation_ok(self.isolation)
        req_r, req_w = os.pipe()
        resp_r, resp_w = os.pipe()
        import warnings
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=DeprecationWarning,
                                    message=".*multi-threaded.*fork.*")
            pid = os.fork()
        if pid == 0:
            try:
                if req_r < 3 or resp_w < 3:
                    import fcntl
                    if req_r < 3:
                        new_fd = fcntl.fcntl(req_r, fcntl.F_DUPFD, 3)
                        os.close(req_r)
                        req_r = new_fd
                    if resp_w < 3:
                        new_fd = fcntl.fcntl(resp_w, fcntl.F_DUPFD, 3)
                        os.close(resp_w)
                        resp_w = new_fd
                _child_start(self.root, self.name, req_r, resp_w,
                             self.isolation_ok, self.timeout, self.snapshot)
            finally:
                os._exit(0)
        os.close(req_r)
        os.close(resp_w)
        self.pid = pid
        self.req_w = req_w
        self.resp_r = resp_r
        try:
            os.set_blocking(req_w, False)
        except OSError:
            pass
        return self

    def ask(self, rel: str, text: str, files: list[str],
            sample: list[list[str]] | None = None, settings: dict | None = None) -> dict:
        """Ask about one file or one BAD sample and read one checked answer."""
        if self.broken is not None:
            return {"error": self.broken}
        self.counter += 1
        request = {"id": self.counter, "root": str(self.root), "file": rel,
                   "text": text, "files": files, "sample": sample,
                   "settings": settings or {}}
        status, payload = self._request(request, self.timeout)
        if status == "timeout":
            return {"error": self._failed(f"a validator that answers within {self.timeout} seconds")}
        if status == "eof":
            return {"error": self._failed("a validator that finishes its answer")}
        if status == "bad":
            return {"error": self._failed(str(payload))}
        if not isinstance(payload, dict) or payload.get("id") != self.counter:
            return {"error": self._failed("a validator that answers the request it was asked")}
        if "error" in payload:
            error = payload.get("error")
            if isinstance(error, dict):
                return {"error": error}
            return {"error": self._failed("a validator that returns True or the text of the error")}
        if "answer" not in payload:
            return {"error": self._failed("a validator that returns True or the text of the error")}
        answer = payload["answer"]
        if answer is True:
            return {"answer": True}
        if type(answer) is str:
            return {"answer": answer}
        return {"error": self._failed("a validator that returns True or the text of the error")}

    def ask_many(self, items: list[dict], files: list[str]) -> list[dict]:
        """Ask about many files in one round trip and read one checked answer per file."""
        if self.broken is not None:
            return [{"error": self.broken} for _ in items]
        self.counter += 1
        request = {"id": self.counter,
                   "batch": [{"file": item.get("file", ""),
                              **({"text": item["text"]}
                                 if item.get("text") is not None else {}),
                              **({"sample": item["sample"]}
                                 if item.get("sample") is not None else {}),
                              **({"fresh": True} if item.get("fresh") else {}),
                              "settings": item.get("settings") or {}}
                             for item in items],
                   "files": files}
        status, payload = self._request(request, self.timeout)
        if status != "ok" or not isinstance(payload, dict) or payload.get("id") != self.counter \
                or not isinstance(payload.get("answers"), list) \
                or len(payload["answers"]) != len(items):
            expected = f"a validator that answers within {self.timeout} seconds" \
                if status == "timeout" else (
                    str(payload) if status == "bad" else "a validator that answers every file")
            failed = self._failed(expected)
            return [{"error": failed} for _ in items]
        return [self._shape(answer) for answer in payload["answers"]]

    def close(self) -> None:
        """Close the request pipe and wait for the child to leave."""
        if self.pid is None:
            return
        if self.req_w is not None:
            try:
                os.close(self.req_w)
            except OSError:
                pass
            self.req_w = None
        if self.resp_r is not None:
            try:
                os.close(self.resp_r)
            except OSError:
                pass
            self.resp_r = None
        try:
            os.waitpid(self.pid, 0)
        except ChildProcessError:
            pass
        self.pid = None

    def _shape(self, payload) -> dict:
        """One answer in the same shape as `ask` returns."""
        if not isinstance(payload, dict):
            return {"error": _broken("a validator that returns True or the text of the error")}
        if "error" in payload:
            return {"error": payload["error"]} if isinstance(payload["error"], dict) \
                else {"error": _broken("a validator that returns True or the text of the error")}
        if "answer" in payload:
            answer = payload["answer"]
            if answer is True or type(answer) is str:
                return {"answer": answer}
        return {"error": _broken("a validator that returns True or the text of the error")}

    def _failed(self, expected: str) -> dict:
        """Kill the child and remember one failure in the validator-error shape."""
        self._kill()
        self.broken = _broken(expected)
        return self.broken

    def _request(self, request: dict, timeout: int) -> tuple[str, object]:
        """Send one request and read its final answer, serving file.open reads meanwhile."""
        deadline = time.monotonic() + timeout
        data = (json.dumps(request) + "\n").encode("utf-8")
        try:
            self._write_all(data, deadline)
        except _Timeout:
            return "timeout", None
        except OSError:
            return "eof", None
        reads = 0
        while True:
            status, payload = _read_line(self.resp_r, deadline, MAX_LINE)
            if status != "ok":
                return status, payload
            if not isinstance(payload, dict):
                return "bad", "a validator that sends one JSON object per answer"
            if "read" in payload and "answer" not in payload and "answers" not in payload \
                    and "error" not in payload:
                if payload.get("id") != self.counter:
                    return "bad", "a validator that answers the request it was asked"
                reads += 1
                if reads > MAX_READS:
                    return "bad", "a validator that reads a sensible number of project files"
                reply = self._serve_read(payload, request.get("files", []))
                try:
                    self._write_all((json.dumps(reply) + "\n").encode("utf-8"), deadline)
                except _Timeout:
                    return "timeout", None
                except OSError:
                    return "eof", None
                continue
            return "ok", payload

    def _write_all(self, data: bytes, deadline: float) -> None:
        """Write one line to the child with the request's time limit."""
        view = memoryview(data)
        while view:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise _Timeout()
            try:
                _readable, writable, _other = select.select([], [self.req_w], [], remaining)
            except OSError:
                raise
            if not writable:
                raise _Timeout()
            try:
                written = os.write(self.req_w, view[:1 << 16])
            except BlockingIOError:
                continue
            if written <= 0:
                raise OSError("the request pipe closed")
            view = view[written:]

    def _serve_read(self, payload: dict, files: list[str]) -> dict:
        """Answer one file.open request from the parent side, never from outside the list."""
        rel = payload.get("read")
        reply = {"id": self.counter, "read": rel}
        try:
            text, canonical = self._read_project_file(rel, files)
        except _RemoteError as exc:
            reply["error"] = exc.payload
            return reply
        reply["path"] = canonical
        reply["text"] = text
        return reply

    def _read_project_file(self, rel, files: list[str]) -> tuple[str, str]:
        """Read one project file of this check, or refuse it in words."""
        if not isinstance(rel, str) or not rel or "\x00" in rel:
            raise _RemoteError(_view_error(
                1, f"a path inside the project, not {rel!r}", "write a path from the project root"))
        raw = Path(rel)
        if raw.is_absolute() or ".." in raw.parts:
            raise _RemoteError(_view_error(
                1, f"a path inside the project, not {rel!r}", "write a path from the project root"))
        canonical = raw.as_posix()
        if canonical == ".git" or canonical.startswith(".git/"):
            raise _RemoteError(_view_error(
                1, f"a file of the project, not {rel!r}: .git is not served",
                "read another file of the project with file.open(path)"))
        for gap in self.ignored:
            if gap.match(canonical) is not None:
                raise _RemoteError(_view_error(
                    1, f"a file of this check, not the ignored file {rel!r}",
                    "read another file of the project with file.open(path)"))
        if canonical not in {name for name in files if isinstance(name, str)}:
            raise _RemoteError(_view_error(
                1, f"a file of this check, not {rel!r}",
                "read another file of the project with file.open(path)"))
        target = self.root / canonical
        try:
            resolved = target.resolve()
        except (OSError, RuntimeError) as exc:
            raise _RemoteError(_file_missing(f"{rel}: no such file in the project")) from exc
        try:
            resolved_rel = resolved.relative_to(self.root).as_posix()
        except ValueError:
            raise _RemoteError(_view_error(
                1, f"a path inside the project, not {rel!r}: the link leads outside the project",
                "write a path from the project root")) from None
        if resolved_rel == ".git" or resolved_rel.startswith(".git/"):
            raise _RemoteError(_view_error(
                1, f"a file of the project, not {rel!r}: .git is not served",
                "read another file of the project with file.open(path)"))
        for gap in self.ignored:
            if gap.match(resolved_rel) is not None:
                raise _RemoteError(_view_error(
                    1, f"a file of this check, not the ignored file {rel!r}",
                    "read another file of the project with file.open(path)"))
        if resolved_rel not in {name for name in files if isinstance(name, str)}:
            raise _RemoteError(_view_error(
                1, f"a file of this check, not {rel!r}",
                "read another file of the project with file.open(path)"))
        if not target.is_file():
            raise _RemoteError(_file_missing(f"{rel}: no such file in the project"))
        with _PARENT_READ_LOCK:
            key = _key(self.root, canonical)
            if key in self.cache.texts:
                text, fault = self.cache.texts[key]
                if fault is not None:
                    raise _RemoteError(_view_error(fault.line, fault.expected, fault.fix))
                if text is not None:
                    return text, canonical
            text, fault, digest = read_data(self.root, canonical)
            self.cache.texts[key] = (text, fault)
            self.cache.hashes[key] = digest
            self.cache.places.pop(key, None)
            if fault is not None:
                raise _RemoteError(_view_error(fault.line, fault.expected, fault.fix))
            if text is None:
                raise _RemoteError(_file_missing(f"{rel}: no such file in the project"))
            return text, canonical

    def _kill(self) -> None:
        """Stop the child and reap it so no process is left behind."""
        if self.pid is not None:
            try:
                os.kill(self.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.close()


def _isolation_call(name: str):
    """Call the isolation function a test may have patched here or in isolation.py."""
    original = _ORIGINAL_ISOLATION_FUNCTIONS.get(name)
    local = globals().get(name)
    if local is not None and local is not original:
        return local
    return getattr(_isolation, name)


def _isolation_ok(state) -> bool:
    """Read an isolation state from a bool, a tuple or IsolationStatus."""
    if isinstance(state, tuple):
        return bool(state[0])
    return bool(state)


def _broken(expected: str) -> dict:
    """One child failure in the same shape as a validator error."""
    return {"kind": "child", "expected": expected, "fix": "fix the validator", "line": 1}


def _view_error(line: int, expected: str, fix: str) -> dict:
    """One ViewError as the parent sends it over the pipe."""
    return {"type": "ViewError", "line": line, "expected": expected, "fix": fix}


def _file_missing(message: str) -> dict:
    """One FileNotFoundError as the parent sends it over the pipe."""
    return {"type": "FileNotFoundError", "message": message}


def _read_line(fd: int, deadline: float, limit: int) -> tuple[str, object]:
    """Read one JSON line from the child, with a time limit and a size limit."""
    poller = select.poll()
    poller.register(fd, select.POLLIN)
    parts: list[bytes] = []
    size = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "timeout", None
        try:
            events = poller.poll(max(1, int(remaining * 1000)))
        except OSError:
            return "eof", None
        if not events:
            continue
        try:
            chunk = os.read(fd, 1 << 20)
        except BlockingIOError:
            continue
        except OSError:
            return "eof", None
        if not chunk:
            return "eof", None
        parts.append(chunk)
        size += len(chunk)
        if size > limit:
            return "bad", "a validator that sends one short line per answer"
        if b"\n" in chunk:
            break
    data = b"".join(parts)
    try:
        return "ok", json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "bad", "a validator that sends one JSON line per answer"


def _child_start(root: Path, name: str, req_fd: int, resp_fd: int,
                 isolated: bool, timeout: int,
                 snapshot: tuple[dict, dict] | None = None) -> None:
    """Prepare the child without project code, lock it, then run the request loop."""
    try:
        _close_other_fds(req_fd, resp_fd)
        _null_stdio()
        cache = Cache()
        cache.root_text = str(root)
        if snapshot is not None:
            cache.texts, cache.hashes = snapshot
        sources = ChildSources(root, name)
        modules = ChildModules(sources, cache)
        if isolated:
            os.environ.clear()
            _limit_memory()
            _isolation_call("isolate")()
            modules.install_guard()
            _install_virtual_is_dir()
        _child_loop(root, name, req_fd, resp_fd, cache, modules)
    finally:
        os._exit(0)


def _close_other_fds(req_fd: int, resp_fd: int) -> None:
    """Close every inherited descriptor except the two protocol pipes and stdio."""
    try:
        import resource
        limit = min(resource.getrlimit(resource.RLIMIT_NOFILE)[0], 65536)
    except Exception:  # noqa: BLE001
        limit = 65536
    start = 3
    for fd in sorted({req_fd, resp_fd}):
        if fd >= start:
            os.closerange(start, fd)
            start = fd + 1
    if start < limit:
        os.closerange(start, limit)


def _null_stdio() -> None:
    """Put descriptors 0, 1 and 2 on /dev/null, so a false OK never reaches a person."""
    devnull = os.open(os.devnull, os.O_RDWR)
    os.dup2(devnull, 0)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    if devnull > 2:
        os.close(devnull)


def _limit_memory() -> None:
    """Cap what the child can allocate, on top of the mappings it inherited."""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        target = _address_space_bytes() + MEMORY_LIMIT
        if hard != resource.RLIM_INFINITY:
            target = min(target, hard)
        if soft == resource.RLIM_INFINITY or soft > target:
            resource.setrlimit(resource.RLIMIT_AS, (target, hard))
    except Exception:  # noqa: BLE001
        pass


def _address_space_bytes() -> int:
    """The child's inherited virtual address space, before the kernel lock."""
    try:
        with open("/proc/self/status", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("VmSize:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return 0


def _set_child_dirs(root: Path, names: list[str], key=None) -> None:
    """Remember the project folders the check's file list proves without touching disk."""
    global _CHILD_ROOT, _CHILD_NAMES, _CHILD_DIRS, _CHILD_DIRS_KEY
    if key is not None and key == _CHILD_DIRS_KEY:
        return
    root_text = os.path.normpath(str(root))
    _CHILD_ROOT = root_text
    _CHILD_NAMES = names
    _CHILD_DIRS = None
    _CHILD_DIRS_KEY = key


def _child_dirs() -> set[str]:
    """Build the folder set once, only when a validator asks for a folder."""
    global _CHILD_DIRS
    if _CHILD_DIRS is not None:
        return _CHILD_DIRS
    root = _CHILD_ROOT
    folders = {root} if root else set()
    for rel in _CHILD_NAMES:
        if not isinstance(rel, str) or not rel or rel.startswith("/"):
            continue
        cut = rel.rfind("/")
        while cut > 0:
            folders.add(os.path.normpath(root.rstrip("/") + "/" + rel[:cut]))
            cut = rel.rfind("/", 0, cut)
    _CHILD_DIRS = folders
    return folders


def _virtual_is_dir(self) -> bool:
    """Answer Path.is_dir from the check's own file list, never from the disk."""
    try:
        raw = os.fspath(self)
    except TypeError:
        return False
    text = os.path.normpath(raw)
    if not os.path.isabs(text):
        text = os.path.normpath(os.path.join(_CHILD_ROOT, text))
    if text == _CHILD_ROOT or text.startswith(_CHILD_ROOT.rstrip(os.sep) + os.sep):
        return text in _child_dirs()
    raise PermissionError("a validator only judges text; read another file of the project "
                          "with file.open(path)")


def _install_virtual_is_dir() -> None:
    """Replace Path.is_dir with the check's file-list answer before project code runs."""
    import pathlib
    pathlib.Path.is_dir = _virtual_is_dir


def _child_loop(root: Path, name: str, req_fd: int, resp_fd: int,
                cache: Cache, child_modules: ChildModules) -> None:
    """Child loop: load once under the lock and answer only its requests."""
    module = None
    fresh_module = None
    load_error = None
    fresh_error = None
    while True:
        line = _read_fd_line(req_fd)
        if not line:
            break
        try:
            request = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            break
        ident = request.get("id")
        if module is None and load_error is None:
            try:
                module = child_modules.load()
            except BaseException as exc:  # noqa: BLE001
                load_error = _load_info(exc, root)
        if load_error is not None:
            payload = {"id": ident, "error": load_error}
        elif "batch" in request:
            answers = []
            for item in request["batch"]:
                call_module = module
                restore = None
                if item.get("fresh"):
                    if fresh_module is None and fresh_error is None:
                        try:
                            fresh_module = child_modules.fresh()
                        except BaseException as exc:  # noqa: BLE001
                            fresh_error = _load_info(exc, root)
                    if fresh_error is not None:
                        answers.append({"error": fresh_error})
                        continue
                    call_module = fresh_module
                    if item.get("text") is not None:
                        key = _key(root, item.get("file", ""))
                        restore = (key, key in cache.texts, cache.texts.get(key),
                                   key in cache.hashes, cache.hashes.get(key),
                                   key in cache.places, cache.places.get(key))
                try:
                    answer = _answer_one(call_module, name, item,
                                         request.get("files", []), root, cache,
                                         ident, req_fd, resp_fd)
                finally:
                    if restore is not None:
                        key, had_text, old_text, had_hash, old_hash, had_place, old_place = restore
                        if had_text:
                            cache.texts[key] = old_text
                        else:
                            cache.texts.pop(key, None)
                        if had_hash:
                            cache.hashes[key] = old_hash
                        else:
                            cache.hashes.pop(key, None)
                        if had_place:
                            cache.places[key] = old_place
                        else:
                            cache.places.pop(key, None)
                answers.append(answer)
            payload = {"id": ident, "answers": answers}
        else:
            payload = _answer_one(module, name, request, request.get("files", []),
                                  root, cache, ident, req_fd, resp_fd)
            payload["id"] = ident
        try:
            os.write(resp_fd, (json.dumps(payload) + "\n").encode("utf-8"))
        except (OSError, TypeError, ValueError):
            break


def _read_fd_line(fd: int) -> bytes:
    """Read one line from a pipe without buffering another request."""
    parts = []
    while not parts or not parts[-1].endswith(b"\n"):
        chunk = os.read(fd, 1 << 20)
        if not chunk:
            break
        parts.append(chunk)
    return b"".join(parts)


def _answer_one(module, name: str, item: dict, files: list[str], root: Path,
                cache: Cache, current_id, req_fd: int, resp_fd: int) -> dict:
    """Call the validator once and shape exactly True or a plain string."""
    try:
        bare = name.removeprefix("internal.")
        func = getattr(module, bare)
        if not callable(func):
            raise TypeError(f"{bare} is not callable")
        sample = item.get("sample")
        if sample is not None:
            view = _sample_view(sample)
        else:
            rel = item.get("file", "")
            if item.get("text") is not None:
                key = _key(root, rel)
                text = item["text"]
                if cache.texts.get(key) != (text, None) or key not in cache.hashes:
                    cache.texts[key] = (text, None)
                    data = text.encode("utf-8")
                    cache.hashes[key] = hashlib.sha1(
                        b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
                    cache.places.pop(key, None)
            else:
                key = _key(root, rel)
                if key not in cache.texts:
                    raise RuntimeError(f"no text was sent for {rel}")
            cache.open_file = _opener(cache, current_id, req_fd, resp_fd, root, files)
            view = FileView(root, rel, cache, files)
        names = ([item[0] for item in sample] + [".lekalo14/project.yaml"]
                 if sample is not None else files)
        _set_child_dirs(Path(view.root), names,
                        key=("files",) if sample is None else None)
        result = func(view, **(item.get("settings") or {}))
    except BaseException as exc:  # noqa: BLE001
        return {"error": _error_info(exc, root)}
    if result is True:
        return {"answer": True}
    if type(result) is str and result.strip():
        return {"answer": result}
    return {"error": {"kind": "answer", "line": 1,
                      "expected": "return True or the text of the error",
                      "fix": "return True when the file is in order, or the text of the error"}}


def _opener(cache: Cache, current_id, req_fd: int, resp_fd: int,
            root: Path, files: list[str]):
    """Make the file.open callback that asks the parent across the protocol pipes."""
    def open_file(view, rel):
        """Return another file of this check, cached or read by the parent."""
        if isinstance(rel, str) and rel:
            raw = Path(rel)
            if not raw.is_absolute() and ".." not in raw.parts:
                canonical = raw.as_posix()
                key = _key(root, canonical)
                if key in cache.texts:
                    text, fault = cache.texts[key]
                    if fault is not None:
                        raise ViewError(fault.line, fault.expected, fault.fix)
                    if text is not None:
                        return FileView(root, canonical, cache, files)
        request = {"id": current_id, "read": rel}
        try:
            os.write(resp_fd, (json.dumps(request) + "\n").encode("utf-8"))
        except OSError as exc:
            raise BrokenPipeError("the parent is gone") from exc
        line = _read_fd_line(req_fd)
        if not line:
            raise BrokenPipeError("the parent is gone")
        try:
            reply = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("the parent sent rubbish") from exc
        if not isinstance(reply, dict) or reply.get("id") != current_id \
                or reply.get("read") != rel:
            raise RuntimeError("the parent answered another read")
        if "error" in reply:
            _raise_remote(reply["error"])
        text = reply.get("text")
        canonical = reply.get("path") if isinstance(reply.get("path"), str) else rel
        if type(text) is not str or not isinstance(canonical, str):
            raise RuntimeError("the parent sent no text")
        key = _key(root, canonical)
        cache.texts[key] = (text, None)
        data = text.encode("utf-8")
        cache.hashes[key] = hashlib.sha1(
            b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        cache.places.pop(key, None)
        return FileView(root, canonical, cache, files)
    return open_file


def _raise_remote(error) -> None:
    """Raise the exception shape the parent sent for a refused or missing file."""
    if not isinstance(error, dict):
        raise RuntimeError("the parent sent a bad error")
    kind = error.get("type")
    if kind == "ViewError":
        raise ViewError(error.get("line", 1), error.get("expected", "a file of this check"),
                        error.get("fix", "read another file of the project with file.open(path)"))
    if kind == "FileNotFoundError":
        raise FileNotFoundError(error.get("message", "no such file in the project"))
    if kind == "PermissionError":
        raise PermissionError(error.get("message", "permission denied"))
    raise RuntimeError(str(error.get("message") or "the parent refused the read"))


def _sample_view(sample: list[list[str]]) -> FileView:
    """View one BAD sample entirely in memory: no folder, no write, no disk read."""
    root = Path("/lekalo14-sample")
    cache = Cache()
    cache.root_text = str(root)
    texts: dict[str, str] = {}
    for item in sample:
        texts[item[0]] = item[1]
    texts[".lekalo14/project.yaml"] = "format: 1\n"
    names = [item[0] for item in sample] + [".lekalo14/project.yaml"]
    for rel, text in texts.items():
        key = _key(root, rel)
        cache.texts[key] = (text, None)
        data = text.encode("utf-8")
        cache.hashes[key] = hashlib.sha1(
            b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

    def open_sample(view, rel):
        """Open one sample file from memory with the same refusal words."""
        if not isinstance(rel, str) or not rel:
            raise ViewError(1, f"a path inside the project, not {rel!r}",
                            "write a path from the project root")
        raw = Path(rel)
        if raw.is_absolute() or ".." in raw.parts:
            raise ViewError(1, f"a path inside the project, not {rel!r}",
                            "write a path from the project root")
        canonical = raw.as_posix()
        if canonical not in texts:
            raise FileNotFoundError(f"{rel}: no such file in the project")
        return FileView(root, canonical, cache, names)
    cache.open_file = open_sample
    return FileView(root, sample[0][0], cache, names)


def _load_info(exc: BaseException, source_root: Path) -> dict:
    """Turn a validator load exception into the parent's load error shape."""
    if isinstance(exc, (ViewError, CannotTakeApart)):
        return {"kind": "view", "line": exc.line, "expected": exc.expected, "fix": exc.fix}
    line = _project_line(exc, source_root)
    message = _denied_message(exc) or str(exc)
    return {"kind": "load", "line": line,
            "type": type(exc).__name__, "message": message}


def _error_info(exc: BaseException, source_root: Path) -> dict:
    """Turn an exception into a line, an expectation and a fix for the parent."""
    if isinstance(exc, (ViewError, CannotTakeApart)):
        return {"kind": "view", "line": exc.line, "expected": exc.expected, "fix": exc.fix}
    line = _project_line(exc, source_root)
    message = _denied_message(exc) or str(exc)
    return {"kind": "exception", "line": line, "type": type(exc).__name__,
            "message": message}


def _denied_message(exc: BaseException) -> str | None:
    """The one sentence for a syscall the kernel refused to a validator."""
    if isinstance(exc, OSError) and exc.errno == errno.EPERM:
        return ("a validator only judges text; read another file of the project "
                "with file.open(path)")
    return None


def _project_line(exc: BaseException, source_root: Path) -> int:
    """The last traceback line inside a validator or helper, never view.py."""
    line = 1
    root_text = str(source_root).rstrip("/")
    trace = exc.__traceback__
    while trace is not None:
        filename = trace.tb_frame.f_code.co_filename
        relative = None
        if filename.startswith(root_text + "/"):
            relative = filename[len(root_text) + 1:]
        else:
            normalized = os.path.normpath(filename)
            if normalized.startswith(root_text + "/"):
                relative = normalized[len(root_text) + 1:]
        if relative is not None:
            parts = relative.split("/")
            if ".lekalo14" in parts and ("validators" in parts or "helpers" in parts):
                line = trace.tb_lineno
        trace = trace.tb_next
    return max(1, line)


def _probe_old_samples(root: Path, name: str,
                      samples: list[tuple[dict, list[tuple[str, str]]]],
                      timeout: int, isolation=None) -> list[Fault]:
    """Ask the new validator text about every BAD sample of the old one."""
    child = ValidatorChild(root, name, timeout, isolation=isolation).start()
    faults: list[Fault] = []
    rel = f".lekalo14/validators/{name}.py"
    try:
        for index, (settings, sample) in enumerate(samples, start=1):
            response = child.ask("", "", [], sample=[[path, text] for path, text in sample],
                                 settings=settings)
            if response.get("answer") is True:
                faults.append(Fault(
                    rel, 1, name, "",
                    f"the new version is weaker. It no longer catches the old bad example {index}."
                    " Fix: make the new validator catch the old bad example, or put the old validator back",
                    line_rule=True))
    finally:
        child.close()
    return faults


def probe_validator(root: Path, name: str,
                    samples: list[tuple[dict, list[tuple[str, str]]]],
                    rel: str, timeout: int, isolation=None) -> list[Fault]:
    """Run one validator on every BAD sample in its own child."""
    child = ValidatorChild(root, name, timeout, isolation=isolation).start()
    try:
        return _probe_faults(child, name, samples, rel)
    finally:
        child.close()


def probe_started(child: ValidatorChild, name: str,
                  samples: list[tuple[dict, list[tuple[str, str]]]]) -> list[Fault]:
    """Run the BAD probes on an already started validator child, keeping it open."""
    return _probe_faults(child, name, samples,
                         f".lekalo14/validators/{name}.py")


def _answer_faults(name: str, rel: str, response: dict) -> list[Fault]:
    """The faults of one validator answer: True passes, a text is one fault per line."""
    if "answer" in response:
        answer = response["answer"]
        if answer is True:
            return []
        lines = [line for line in answer.splitlines() if line.strip()]
        return [_answer_line(name, rel, line) for line in lines]
    error = response.get("error", {})
    kind = error.get("kind")
    if kind == "load":
        return [Fault(rel, error.get("line", 1), name,
                      f"a validator file that loads ({error.get('type')}: {error.get('message')})",
                      "fix it so the module loads")]
    if kind == "view":
        return [Fault(rel, error.get("line", 1), name,
                      error.get("expected", "a validator that runs"),
                      error.get("fix", "fix the validator"))]
    if kind == "exception":
        return [Fault(rel, error.get("line", 1), name,
                      f"a validator that returns True or the text of the error "
                      f"({error.get('type')}: {error.get('message')})",
                      "fix the validator or the file it reads")]
    if kind == "answer":
        return [Fault(rel, 1, name, "return True or the text of the error",
                      "return True when the file is in order, or the text of the error")]
    return [Fault(rel, 1, name, error.get("expected", "a validator that answers"),
                  error.get("fix", "fix the validator"))]


def _answer_line(name: str, rel: str, line: str) -> Fault:
    """One answer line as a fault; a leading `line N: ` gives the line number."""
    match = re.match(r"line (\d+): (.*)", line)
    if match:
        return Fault(rel, int(match.group(1)), name, match.group(2), "", raw=True)
    return Fault(rel, 1, name, line, "", raw=True)


def ask_child(name: str, child: ValidatorChild,
              asks: list[tuple[str, str]], files: list[str], settings: dict | None = None) -> list[Fault]:
    """Ask one already running validator child about every file that needs it."""
    per = _ask_per_ask(name, child, asks, files, settings)
    faults = [fault for one in per for fault in one]
    if len(per) != len(asks):
        faults.append(Fault(f".lekalo14/validators/{name}.py", 1, name,
                            f"one answer for every file asked (asked {len(asks)}, answered {len(per)})",
                            "fix lekalo14: it lost answers"))
    return faults


def _ask_per_ask(name: str, child: ValidatorChild,
                 asks: list[tuple[str, str]], files: list[str],
                 settings: dict | None = None) -> list[list[Fault]]:
    """One faults list per ask, in ask order, from one child."""
    out: list[list[Fault]] = []
    for start in range(0, len(asks), 100):
        batch = [{"file": rel, "text": text, "settings": settings or {}}
                 for rel, text in asks[start:start + 100]]
        responses = child.ask_many(batch, files)
        for item, response in zip(batch, responses):
            out.append(_answer_faults(name, item["file"], response))
    return out


def _bad_path_fault(name: str, path: str) -> Fault:
    """One validator that lets its own BAD text through at a real project path."""
    return Fault(f".lekalo14/validators/{name}.py", 1, name,
                 "",
                 f"has a back door. It lets its own bad example through for {path}."
                 " Fix: remove the condition that treats this file differently.",
                 line_rule=True)


def _ask_bad(name: str, child: ValidatorChild, work: list, files: list[str],
             single: list, paths: list[str]) -> list[Fault]:
    """Ask one child every BAD-at-path probe and the reverse probes it needs."""
    texts = {rel: text for _key, asks, _settings in work for rel, text in asks}
    bad_faults: list[Fault] = []
    faulted: set[str] = set()
    reverse: list[tuple[str, str, str, dict]] = []
    reverse_seen: set[tuple[str, int]] = set()
    specs = [("bad", path, bad_text, bad_settings, path, index, sample_path)
             for path in paths
             for index, bad_settings, sample_path, bad_text in single]
    offset = 0
    while offset < len(specs):
        end = offset
        size = 0
        while end < len(specs) and end - offset < 1000:
            text_size = len(specs[end][2])
            if end > offset and size + text_size > 2_000_000:
                break
            size += text_size
            end += 1
        part = specs[offset:end]
        offset = end
        items = [{"file": rel, "text": text, "settings": item_settings, "fresh": True}
                 for _kind, rel, text, item_settings, _path, _index, _sample in part]
        responses = child.ask_many(items, files)
        for (_kind, rel, _text, item_settings, path, index, sample_path), response in zip(part, responses):
            if response.get("answer") is True:
                actual = texts.get(path)
                if actual is not None and (path, index) not in reverse_seen:
                    reverse_seen.add((path, index))
                    reverse.append((path, sample_path, actual, item_settings))
    for start in range(0, len(reverse), 100):
        part = reverse[start:start + 100]
        items = [{"file": rel, "sample": [[sample_path, actual]],
                  "settings": item_settings}
                 for rel, sample_path, actual, item_settings in part]
        responses = child.ask_many(items, files)
        retry = []
        for (rel, sample_path, _actual, item_settings), response in zip(part, responses):
            if response.get("answer") is True:
                if rel not in faulted:
                    faulted.add(rel)
                    bad_faults.append(_bad_path_fault(name, rel))
            else:
                retry.append((rel, sample_path, "", item_settings))
        if retry:
            items = [{"file": rel, "sample": [[sample_path, "x = 1\n"]],
                      "settings": item_settings}
                     for rel, sample_path, _blank, item_settings in retry]
            responses = child.ask_many(items, files)
            for (rel, _sample_path, _blank, _item_settings), response in zip(retry, responses):
                if response.get("answer") is True and rel not in faulted:
                    faulted.add(rel)
                    bad_faults.append(_bad_path_fault(name, rel))
    return bad_faults


def _ask_work(name: str, child: ValidatorChild, work: list, files: list[str],
             samples: list[tuple[dict, list[tuple[str, str]]]],
             bad_paths: list[str]) -> tuple[list[tuple[object, list]], list[Fault]]:
    """Ask one child its files first, then all its BAD-at-path checks cheaply."""
    single = [(index, settings, pairs[0][0], pairs[0][1])
              for index, (settings, pairs) in enumerate(samples, start=1)
              if len(pairs) == 1]
    if not single or name.startswith("internal."):
        return ([(key, _ask_per_ask(name, child, asks, files, settings))
                 for key, asks, settings in work], [])
    paths = list(dict.fromkeys(bad_paths))
    if len(paths) <= 2:
        bad_child = ValidatorChild(child.root, name, child.timeout,
                                   isolation=child.isolation,
                                   ignored=list(child.ignored),
                                   snapshot=child.snapshot).start()
        result: list[Fault] = []
        errors: list[BaseException] = []
        def run_bad() -> None:
            """Ask the BAD probes in the second child and keep its errors."""
            try:
                result.extend(_ask_bad(name, bad_child, work, files, single, paths))
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                bad_child.close()
        thread = threading.Thread(target=run_bad)
        thread.start()
        try:
            normal = [(key, _ask_per_ask(name, child, asks, files, settings))
                      for key, asks, settings in work]
        finally:
            thread.join()
            bad_child.close()
        if errors:
            raise errors[0]
        return normal, result
    normal = [(key, _ask_per_ask(name, child, asks, files, settings))
              for key, asks, settings in work]
    return normal, _ask_bad(name, child, work, files, single, paths)


def _probe_faults(child: ValidatorChild, name: str,
                  samples: list[tuple[dict, list[tuple[str, str]]]], rel: str) -> list[Fault]:
    """The BAD sample verdicts in one already running validator child."""
    faults: list[Fault] = []
    for index, (settings, files) in enumerate(samples, start=1):
        first_path, first_sample = files[0]
        first = first_sample.splitlines()[0] if first_sample.splitlines() else ""
        response = child.ask("", "", [], sample=[[path, text] for path, text in files],
                             settings=settings)
        if "answer" in response:
            answer = response["answer"]
            if answer is True:
                faults.append(Fault(rel, 1, name,
                                    f"an error for BAD sample {index}: {first!r}",
                                    "make the function catch the BAD text"))
            continue
        error = response.get("error", {})
        kind = error.get("kind")
        if kind == "load":
            faults.append(Fault(rel, error.get("line", 1), name,
                                f"a validator file that loads ({error.get('type')}: {error.get('message')})",
                                "fix it so the module loads"))
            return faults
        if kind == "view":
            faults.append(Fault(rel, error.get("line", 1), name,
                                error.get("expected", "a validator that runs"),
                                error.get("fix", "fix the validator")))
            return faults
        if kind == "exception":
            faults.append(Fault(rel, error.get("line", 1), name, "a validator that runs",
                                f"fix it ({error.get('type')}: {error.get('message')})"))
            return faults
        if kind == "answer":
            faults.append(Fault(rel, 1, name,
                                f"a BAD error text for sample {index}: {first!r}",
                                "return the text of the error for the BAD text"))
            return faults
        faults.append(Fault(rel, 1, name, "a validator that runs",
                            f"fix it ({error.get('expected', 'the child failed')})"))
        return faults
    return faults
