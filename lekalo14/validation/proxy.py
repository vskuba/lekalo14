"""The proxy: one validator in one child process, answering one file at a time."""
from __future__ import annotations

import json
import os
import select
import signal
import threading
import time
from pathlib import Path

from .. import isolation as _isolation
from ..gaps import GapError, gaps_path
from ..modules import load_allowed
from ..view import Cache, _key, read_data
from .base import MAX_LINE, MAX_READS, _BadChild, _RemoteError, _Timeout, ValidatorSubject
from .messages import _broken, _check_child_message, _file_missing, _item_lines, _view_error
from .real import _child_start

_PARENT_READ_LOCK = threading.Lock()


class ValidatorChild(ValidatorSubject):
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
        self._source_limit: int | None = None

    def start(self) -> "ValidatorChild":
        """Fork one child and keep the two protocol pipe ends."""
        load_allowed()
        if self.isolation is None:
            self.isolation = _isolation.isolation_works()
        self.isolation_ok = _isolation_ok(self.isolation)
        req_r, req_w = os.pipe()
        resp_r, resp_w = os.pipe()
        pid = _isolation._fork()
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
        try:
            status, payload = self._request(request, self.timeout)
            if status != "ok":
                expected = {"timeout": f"a validator that answers within {self.timeout} seconds",
                            "eof": "a validator that finishes its answers"}.get(status, str(payload))
                failed = self._failed(expected)
                return [{"error": failed} for _ in items]
            checked = _check_child_message(
                payload, self.counter,
                text_lines=[_item_lines(item) for item in items],
                source_lines=self._source_line_limit())
            return checked["answers"]
        except Exception as exc:  # noqa: BLE001
            failed = self._failed(str(exc) if isinstance(exc, _BadChild) else _unexpected_error(exc))
            return [{"error": failed} for _ in items]

    def close(self) -> None:
        """Close the pipes, stop the child and reap it without an unbounded wait."""
        if self.pid is None:
            return
        for name in ("req_w", "resp_r"):
            fd = getattr(self, name)
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
                setattr(self, name, None)
        try:
            os.kill(self.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            pass
        try:
            os.waitpid(self.pid, 0)
        except ChildProcessError:
            pass
        except OSError:
            pass
        self.pid = None

    def _source_line_limit(self) -> int:
        """The number of lines in the longest validator or helper source."""
        if self._source_limit is not None:
            return self._source_limit
        limit = 1
        root_text = str(self.root).rstrip("/") + "/"
        for key, (text, _error) in self.cache.texts.items():
            if text is None or not key.startswith(root_text):
                continue
            rel = key[len(root_text):]
            if (rel.startswith(".lekalo14/validators/") or rel.startswith(".lekalo14/helpers/")) \
                    and rel.endswith(".py"):
                limit = max(limit, text.count("\n") + 1)
        self._source_limit = limit
        return limit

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
            if "read" in payload:
                try:
                    payload = _check_child_message(payload, self.counter)
                except _BadChild as exc:
                    return "bad", str(exc)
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
        self._refuse(rel, canonical, files)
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
        self._refuse(rel, resolved_rel, files)
        if not target.is_file():
            raise _RemoteError(_file_missing(f"{rel}: no such file in the project"))
        with _PARENT_READ_LOCK:
            key = _key(self.root, canonical)
            if key in self.cache.texts:
                text, error = self.cache.texts[key]
                if error is not None:
                    raise _RemoteError(_view_error(error.line, error.expected, error.fix))
                if text is not None:
                    return text, canonical
            text, error, digest = read_data(self.root, canonical)
            self.cache.texts[key] = (text, error)
            self.cache.hashes[key] = digest
            self.cache.places.pop(key, None)
            if error is not None:
                raise _RemoteError(_view_error(error.line, error.expected, error.fix))
            if text is None:
                raise _RemoteError(_file_missing(f"{rel}: no such file in the project"))
            return text, canonical

    def _refuse(self, rel: str, name: str, files: list[str]) -> None:
        """Refuse a path of .git, an ignored one and one that is not in this check."""
        if name == ".git" or name.startswith(".git/"):
            expected = f"a file of the project, not {rel!r}: .git is not served"
        elif any(gap.match(name) is not None for gap in self.ignored):
            expected = f"a file of this check, not the ignored file {rel!r}"
        elif name not in files:
            expected = f"a file of this check, not {rel!r}"
        else:
            return
        raise _RemoteError(_view_error(
            1, expected, "read another file of the project with file.open(path)"))

    def _kill(self) -> None:
        """Stop the child and reap it so no process is left behind."""
        self.close()


def _isolation_ok(state) -> bool:
    """Read an isolation state from a bool, a tuple or IsolationStatus."""
    if isinstance(state, tuple):
        return bool(state[0])
    return bool(state)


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
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, MemoryError):
        return "bad", "a validator that sends one JSON line per answer"


def _unexpected_error(exc: BaseException) -> str:
    """One short sentence for an exception the parent did not expect from a child."""
    return f"a validator that runs ({type(exc).__name__}: {str(exc)[:200]})"
