"""Run project validators in child processes: the main process never runs project Python."""
from __future__ import annotations

import hashlib
import json
import os
import re
import select
import shutil
import signal
import sys
import tempfile
import time
import traceback
from pathlib import Path

from .modules import _fresh_module, load_module
from .read import Fault
from .scanner import CannotTakeApart
from .view import Cache, FileView, ViewError, cache_text


class ValidatorChild:
    """One validator in one child process, answering one file at a time."""

    def __init__(self, root: Path, name: str, timeout: int):
        """Remember what the child needs before it is started."""
        self.root = Path(root).resolve()
        self.name = name
        self.timeout = timeout
        self.pid: int | None = None
        self.req_w: int | None = None
        self.resp_r: int | None = None
        self.counter = 0
        self.broken: dict | None = None

    def start(self) -> "ValidatorChild":
        """Fork one child and keep the two protocol pipe ends."""
        req_r, req_w = os.pipe()
        resp_r, resp_w = os.pipe()
        pid = os.fork()
        if pid == 0:
            # Keep only this child's pipes: a sibling's request pipe must not
            # stay open here, or its owner never sees the end of the input.
            import resource
            limit = min(resource.getrlimit(resource.RLIMIT_NOFILE)[0], 65536)
            start = 3
            for fd in sorted((req_r, resp_w)):
                if fd > start:
                    os.closerange(start, fd)
                start = fd + 1
            os.closerange(start, limit)
            _child_main(self.root, self.name, req_r, resp_w)
            os._exit(0)
        os.close(req_r)
        os.close(resp_w)
        self.pid = pid
        self.req_w = req_w
        self.resp_r = resp_r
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
        try:
            os.write(self.req_w, (json.dumps(request) + "\n").encode("utf-8"))
        except OSError:
            self._kill()
            self.broken = _broken("a validator that stays alive")
            return {"error": self.broken}
        status, payload = _read_response(self.resp_r, self.timeout)
        if status == "timeout":
            self._kill()
            self.broken = _broken(f"a validator that answers within {self.timeout} seconds")
            return {"error": self.broken}
        if status == "eof":
            self._kill()
            self.broken = _broken("a validator that finishes its answer")
            return {"error": self.broken}
        if not isinstance(payload, dict) or payload.get("id") != self.counter:
            self._kill()
            self.broken = _broken("a validator that answers the request it was asked")
            return {"error": self.broken}
        if "error" in payload:
            error = payload.get("error")
            if isinstance(error, dict):
                return {"error": error}
            self._kill()
            self.broken = _broken("a validator that returns True or the text of the error")
            return {"error": self.broken}
        if "answer" not in payload:
            self._kill()
            self.broken = _broken("a validator that returns True or the text of the error")
            return {"error": self.broken}
        answer = payload["answer"]
        if answer is True:
            return {"answer": True}
        if type(answer) is str:
            return {"answer": answer}
        self._kill()
        self.broken = _broken("a validator that returns True or the text of the error")
        return {"error": self.broken}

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
            os.write(self.req_w, (json.dumps(request) + "\n").encode("utf-8"))
        except OSError:
            self._kill()
            self.broken = _broken("a validator that stays alive")
            return [{"error": self.broken} for _ in items]
        status, payload = _read_response(self.resp_r, self.timeout)
        if status != "ok" or not isinstance(payload, dict) or payload.get("id") != self.counter \
                or not isinstance(payload.get("answers"), list) \
                or len(payload["answers"]) != len(items):
            self._kill()
            self.broken = _broken("a validator that answers within "
                                  f"{self.timeout} seconds" if status == "timeout"
                                  else "a validator that answers every file")
            return [{"error": self.broken} for _ in items]
        return [self._shape(answer) for answer in payload["answers"]]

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

    def _kill(self) -> None:
        """Stop the child and reap it so no process is left behind."""
        if self.pid is not None:
            try:
                os.kill(self.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.close()


def _broken(expected: str) -> dict:
    """One child failure in the same shape as a validator error."""
    return {"kind": "child", "expected": expected, "fix": "fix the validator", "line": 1}


def _read_response(fd: int, timeout: int) -> tuple[str, object]:
    """Read one JSON line from the child, with a time limit."""
    poller = select.poll()
    poller.register(fd, select.POLLIN)
    if not poller.poll(timeout * 1000):
        return "timeout", None
    parts = []
    size = 0
    while not parts or not parts[-1].endswith(b"\n"):
        chunk = os.read(fd, 1 << 20)
        if not chunk:
            return "eof", None
        parts.append(chunk)
        size += len(chunk)
        if size > 4_000_000:
            return "eof", None
    data = b"".join(parts)
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "eof", None
    return "ok", payload


def _child_main(root: Path, name: str, req_fd: int, resp_fd: int) -> None:
    """Child loop: load the validator once and answer only its requests."""
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    os.close(devnull)
    cache = Cache()
    sys.dont_write_bytecode = True
    module = None
    load_error = None
    temp_root = tempfile.mkdtemp(prefix="lekalo14-bad-")
    try:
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
                    module = load_module(cache, root, "validators", name)
                except BaseException as exc:  # noqa: BLE001
                    load_error = _load_info(exc, root)
            if load_error is not None:
                payload = {"id": ident, "error": load_error}
            elif "batch" in request:
                answers = []
                for item in request["batch"]:
                    call_module = _fresh_module(cache, root, "validators", name) \
                        if item.get("fresh") else module
                    answers.append(_answer_one(call_module, name, item,
                                               request.get("files", []),
                                               root, temp_root, cache))
                payload = {"id": ident, "answers": answers}
            else:
                payload = _answer_one(module, name, request, request.get("files", []),
                                      root, temp_root, cache)
                payload["id"] = ident
            cache.texts.clear()  # one round trip's texts only; the next reads fresh
            cache.places.clear()
            try:
                os.write(resp_fd, (json.dumps(payload) + "\n").encode("utf-8"))
            except OSError:
                break
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
        os._exit(0)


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
                temp_root: str, cache: Cache) -> dict:
    """Call the validator once and shape exactly True or a plain string."""
    try:
        bare = name.removeprefix("internal.")
        func = getattr(module, bare)
        if not callable(func):
            raise TypeError(f"{bare} is not callable")
        sample = item.get("sample")
        if sample is not None:
            view = _sample_view(sample, temp_root)
        else:
            rel = item.get("file", "")
            if item.get("text") is not None:
                from .view import _key
                key = _key(root, rel)
                cache.texts[key] = (item["text"], None)
                data = item["text"].encode("utf-8")
                cache.hashes[key] = hashlib.sha1(
                    b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
                cache.places.pop(key, None)
            else:
                cache_text(cache, root, rel)
            view = FileView(root, rel, cache, files)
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


def _sample_view(sample: list[list[str]], temp_root: str) -> FileView:
    """Write one BAD sample into the child's own temporary folder and view its first file."""
    root = Path(temp_root)
    for child in root.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    for item in sample:
        rel, text = item[0], item[1]
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    folder = root / ".lekalo14"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n", encoding="utf-8")
    names = [item[0] for item in sample] + [".lekalo14/project.yaml"]
    return FileView(root, sample[0][0], Cache(), names)


def _load_info(exc: BaseException, source_root: Path) -> dict:
    """Turn a validator load exception into the parent's load error shape."""
    if isinstance(exc, (ViewError, CannotTakeApart)):
        return {"kind": "view", "line": exc.line, "expected": exc.expected, "fix": exc.fix}
    return {"kind": "load", "line": _project_line(exc, source_root),
            "type": type(exc).__name__, "message": str(exc)}


def _error_info(exc: BaseException, source_root: Path) -> dict:
    """Turn an exception into a line, an expectation and a fix for the parent."""
    if isinstance(exc, (ViewError, CannotTakeApart)):
        return {"kind": "view", "line": exc.line, "expected": exc.expected, "fix": exc.fix}
    line = _project_line(exc, source_root)
    return {"kind": "exception", "line": line, "type": type(exc).__name__,
            "message": str(exc)}


def _project_line(exc: BaseException, source_root: Path) -> int:
    """The last traceback line inside a validator or helper, never view.py."""
    line = 1
    trace = exc.__traceback__
    while trace is not None:
        filename = trace.tb_frame.f_code.co_filename
        try:
            path = Path(filename).resolve()
            path.relative_to(source_root)
        except (OSError, ValueError):
            trace = trace.tb_next
            continue
        parts = path.parts
        if ".lekalo14" in parts and ("validators" in parts or "helpers" in parts):
            line = trace.tb_lineno
        trace = trace.tb_next
    return max(1, line)


def _probe_old_samples(root: Path, name: str,
                      samples: list[tuple[dict, list[tuple[str, str]]]],
                      timeout: int) -> list[Fault]:
    """Ask the new validator text about every BAD sample of the old one."""
    child = ValidatorChild(root, name, timeout).start()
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
                    rel: str, timeout: int) -> list[Fault]:
    """Run one validator on every BAD sample in its own child."""
    child = ValidatorChild(root, name, timeout).start()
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
        return [Fault(rel, 1, name,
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


def _ask_work(name: str, child: ValidatorChild, work: list, files: list[str],
             samples: list[tuple[dict, list[tuple[str, str]]]],
             bad_paths: list[str]) -> tuple[list[tuple[object, list]], list[Fault]]:
    """Ask one child its files and its BAD-at-path checks in shared batches."""
    single = [(index, settings, pairs[0][0], pairs[0][1])
              for index, (settings, pairs) in enumerate(samples, start=1)
              if len(pairs) == 1]
    if not single or name.startswith("internal."):
        return ([(key, _ask_per_ask(name, child, asks, files, settings))
                 for key, asks, settings in work], [])
    allowed = set(bad_paths)
    texts = {rel: text for _key, asks, _settings in work for rel, text in asks}
    seen: set[str] = set()
    faulted: set[str] = set()
    normal: list[tuple[object, list]] = []
    bad_faults: list[Fault] = []
    reverse: list[tuple[str, str, str, dict]] = []
    reverse_seen: set[tuple[str, int]] = set()
    for key, asks, settings in work:
        per_ask: list[list[Fault]] = []
        for start in range(0, len(asks), 40):
            chunk = asks[start:start + 40]
            specs: list[tuple[str, str, str, dict, str, int, str]] = []
            for rel, text in chunk:
                specs.append(("normal", rel, text, settings, rel, 0, ""))
                if rel in allowed and rel not in seen:
                    for index, bad_settings, sample_path, bad_text in single:
                        specs.append(("bad", rel, bad_text, bad_settings, rel,
                                      index, sample_path))
            for offset in range(0, len(specs), 100):
                part = specs[offset:offset + 100]
                items = [{"file": rel, "text": text, "settings": item_settings,
                          **({"fresh": True} if kind == "bad" else {})}
                         for kind, rel, text, item_settings, _path, _index, _sample in part]
                responses = child.ask_many(items, files)
                for (kind, rel, _text, item_settings, path, index, sample_path), response in zip(part, responses):
                    if kind == "normal":
                        per_ask.append(_answer_faults(name, rel, response))
                    elif response.get("answer") is True:
                        actual = texts.get(rel)
                        if actual is not None and (rel, index) not in reverse_seen:
                            reverse_seen.add((rel, index))
                            reverse.append((rel, sample_path, actual, item_settings))
            for rel, _text in chunk:
                if rel in allowed:
                    seen.add(rel)
        normal.append((key, per_ask))
    left = [path for path in bad_paths if path not in seen]
    for start in range(0, len(left), max(1, 100 // max(1, len(single)))):
        chunk = left[start:start + max(1, 100 // max(1, len(single)))]
        specs = [("bad", path, bad_text, bad_settings, path, index, sample_path)
                 for path in chunk
                 for index, bad_settings, sample_path, bad_text in single]
        for offset in range(0, len(specs), 100):
            part = specs[offset:offset + 100]
            items = [{"file": rel, "text": text, "settings": item_settings,
                      **({"fresh": True} if kind == "bad" else {})}
                     for kind, rel, text, item_settings, _path, _index, _sample in part]
            responses = child.ask_many(items, files)
            for (_kind, rel, _text, item_settings, path, index, sample_path), response in zip(part, responses):
                if response.get("answer") is True:
                    actual = texts.get(path)
                    if actual is not None and (path, index) not in reverse_seen:
                        reverse_seen.add((path, index))
                        reverse.append((path, sample_path, actual, item_settings))
        for path in chunk:
            seen.add(path)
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
            # A blank file may be a valid clean example; use a non-empty one so a path
            # validator that skips blank files is not blamed for a text allowlist.
            items = [{"file": rel, "sample": [[sample_path, "x = 1\n"]],
                      "settings": item_settings}
                     for rel, sample_path, _blank, item_settings in retry]
            responses = child.ask_many(items, files)
            for (rel, _sample_path, _blank, _item_settings), response in zip(retry, responses):
                if response.get("answer") is True and rel not in faulted:
                    faulted.add(rel)
                    bad_faults.append(_bad_path_fault(name, rel))
    return normal, bad_faults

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
            faults.append(Fault(rel, 1, name,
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


def judge_validator(root: Path, name: str, asks: list[tuple[str, str]],
                    files: list[str], timeout: int,
                    samples: list[tuple[dict, list[tuple[str, str]]]] | None = None,
                    timings: list[tuple[str, float]] | None = None) -> list[Fault]:
    """Ask one validator child about every file that needs it, in one process."""
    start = time.perf_counter()
    child = ValidatorChild(root, name, timeout).start()
    try:
        if samples:
            probe = _probe_faults(child, name, samples,
                                  f".lekalo14/validators/{name}.py")
            if probe:
                return probe
        faults = ask_child(name, child, asks, files)
    finally:
        child.close()
        if timings is not None:
            timings.append((name, (time.perf_counter() - start) * 1000.0))
    return faults
