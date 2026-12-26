"""What runs inside the child: the validator itself, locked and fed by the parent."""
from __future__ import annotations

import errno
import json
import os
import pathlib
import resource
from pathlib import Path

from .. import isolation as _isolation
from ..modules import ChildModules, ChildSources
from ..scanner import CannotTakeApart
from ..view import Cache, FileView, ViewError, _key, cache_put
from .base import MEMORY_LIMIT, ValidatorSubject

_CHILD_ROOT = ""
_CHILD_NAMES: list[str] = []
_CHILD_DIRS: set[str] | None = None
_CHILD_DIRS_KEY = None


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
        modules = ChildModules(sources)
        if isolated:
            os.environ.clear()
            _limit_memory()
            _isolation.isolate()
            modules.install_guard()
            _install_virtual_is_dir()
        _child_loop(root, name, req_fd, resp_fd, cache, modules)
    finally:
        os._exit(0)


def _close_other_fds(req_fd: int, resp_fd: int) -> None:
    """Close every inherited descriptor except the two protocol pipes and stdio."""
    keep = {0, 1, 2, req_fd, resp_fd}
    try:
        names = os.listdir("/proc/self/fd")
    except OSError:
        names = None
    if names is not None:
        for name in names:
            if not name.isdigit():
                continue
            fd = int(name)
            if fd >= 3 and fd not in keep:
                try:
                    os.close(fd)
                except OSError:
                    pass
        return
    try:
        limit = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
        if limit == resource.RLIM_INFINITY or limit > 1_048_576:
            limit = 1_048_576
    except Exception:  # noqa: BLE001
        limit = 1_048_576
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
    pathlib.Path.is_dir = _virtual_is_dir


class RealValidator(ValidatorSubject):
    """The real validator inside the child: load once, answer one batch at a time."""

    def __init__(self, root: Path, name: str, cache: Cache,
                 child_modules: ChildModules, req_fd: int, resp_fd: int):
        """Remember the child, its two pipes and its load state before the first request."""
        self.root = root
        self.name = name
        self.cache = cache
        self.child_modules = child_modules
        self.module = None
        self.load_error = None
        self.fresh_module = None
        self.fresh_error = None
        self.req_fd = req_fd
        self.resp_fd = resp_fd
        self.ident = 0

    def ask_many(self, items: list[dict], files: list[str]) -> list[dict]:
        """Answer one batch, in the order the child loop always answered it."""
        if self.module is None and self.load_error is None:
            try:
                self.module = self.child_modules.load()
            except BaseException as exc:  # noqa: BLE001
                self.load_error = _error_info(exc, self.root, "load")
        if self.load_error is not None:
            return [{"error": self.load_error} for _ in items]
        else:
            answers = []
            for item in items:
                call_module = self.module
                kept = []
                if item.get("fresh"):
                    if self.fresh_module is None and self.fresh_error is None:
                        try:
                            self.fresh_module = self.child_modules.fresh()
                        except BaseException as exc:  # noqa: BLE001
                            self.fresh_error = _error_info(exc, self.root, "load")
                    if self.fresh_error is not None:
                        answers.append({"error": self.fresh_error})
                        continue
                    call_module = self.fresh_module
                    if item.get("text") is not None:
                        key = _key(self.root, item.get("file", ""))
                        kept = [(store, {key: store[key]} if key in store else {})
                                for store in (self.cache.texts, self.cache.hashes, self.cache.places)]
                try:
                    answer = _answer_one(call_module, self.name, item,
                                         files, self.root, self.cache,
                                         self.ident, self.req_fd, self.resp_fd)
                finally:
                    for store, old in kept:
                        store.pop(key, None)
                        store.update(old)
                answers.append(answer)
            return answers


def _child_loop(root: Path, name: str, req_fd: int, resp_fd: int,
                cache: Cache, child_modules: ChildModules) -> None:
    """Child loop: load once under the lock and answer only its requests."""
    validator = RealValidator(root, name, cache, child_modules, req_fd, resp_fd)
    while True:
        line = _read_fd_line(req_fd)
        if not line:
            break
        try:
            request = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            break
        validator.ident = request.get("id")
        answers = validator.ask_many(request["batch"], request.get("files", []))
        try:
            os.write(resp_fd, (json.dumps({"id": validator.ident, "answers": answers}) + "\n").encode("utf-8"))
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
        function = bare.rsplit("/", 1)[-1]
        func = getattr(module, function)
        if not callable(func):
            raise TypeError(f"{function} is not callable")
        sample = item.get("sample")
        if sample is not None:
            view = _sample_view(sample)
        else:
            rel = item.get("file", "")
            if item.get("text") is not None:
                cache_put(cache, root, rel, item["text"])
            elif _key(root, rel) not in cache.texts:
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
                    text, error = cache.texts[key]
                    if error is not None:
                        raise ViewError(error.line, error.expected, error.fix)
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
        cache_put(cache, root, canonical, text)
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
    texts = {path: text for path, text in sample}
    texts[".lekalo14/project.yaml"] = "format: 1\n"
    names = [item[0] for item in sample] + [".lekalo14/project.yaml"]
    for rel, text in texts.items():
        cache_put(cache, root, rel, text)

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


def _error_info(exc: BaseException, source_root: Path, kind: str = "exception") -> dict:
    """Turn an exception into a line, an expectation and a fix for the parent."""
    if isinstance(exc, (ViewError, CannotTakeApart)):
        return {"kind": "view", "line": exc.line, "expected": exc.expected, "fix": exc.fix}
    return {"kind": kind, "line": _project_line(exc, source_root), "type": type(exc).__name__,
            "message": _denied_message(exc) or str(exc)}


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
