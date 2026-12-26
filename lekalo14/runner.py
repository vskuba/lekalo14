"""Run project validators in child processes: the main process never runs project Python."""
from __future__ import annotations

import re
import threading
from pathlib import Path

from .read import Error
from .validation.proxy import ValidatorChild, _unexpected_error


def _child_error(name: str, rel: str, exc: BaseException) -> Error:
    """One parent failure while working with a child, as a validator error."""
    return Error(rel, 1, name, _unexpected_error(exc),
                 "fix lekalo14: the check failed while working with the validator")


def _probe_old_samples(root: Path, name: str,
                      samples: list[tuple[dict, list[tuple[str, str]]]],
                      timeout: int, isolation=None) -> list[Error]:
    """Ask the new validator text about every BAD sample of the old one."""
    rel = f".lekalo14/validators/{name}.py"

    def weaker(child: ValidatorChild) -> list[Error]:
        """One error for each old sample the new validator lets through."""
        return [Error(rel, 1, name, "",
                      f"the new version is weaker. It no longer catches the old bad example {index}."
                      " Fix: make the new validator catch the old bad example, or put the old validator back",
                      line_rule=True)
                for index, (settings, sample) in enumerate(samples, start=1)
                if child.ask("", "", [], sample=[[path, text] for path, text in sample],
                             settings=settings).get("answer") is True]
    return _in_child(root, name, rel, timeout, isolation, weaker)


def probe_validator(root: Path, name: str,
                    samples: list[tuple[dict, list[tuple[str, str]]]],
                    rel: str, timeout: int, isolation=None) -> list[Error]:
    """Run one validator on every BAD sample in its own child."""
    return _in_child(root, name, rel, timeout, isolation,
                     lambda child: _probe_errors(child, name, samples, rel))


def _in_child(root: Path, name: str, rel: str, timeout: int, isolation, work) -> list[Error]:
    """The errors `work` finds with one validator child; a child that fails is an error too."""
    child = ValidatorChild(root, name, timeout, isolation=isolation)
    try:
        return work(child.start())
    except Exception as exc:  # noqa: BLE001
        return [_child_error(name, rel, exc)]
    finally:
        child.close()


def probe_started(child: ValidatorChild, name: str,
                  samples: list[tuple[dict, list[tuple[str, str]]]]) -> list[Error]:
    """Run the BAD probes on an already started validator child, keeping it open."""
    rel = f".lekalo14/validators/{name}.py"
    try:
        return _probe_errors(child, name, samples, rel)
    except Exception as exc:  # noqa: BLE001
        return [_child_error(name, rel, exc)]


def _load_view_error(name: str, rel: str, error: dict) -> Error | None:
    """The error for a validator that fails to load or a file view that fails."""
    if error.get("kind") == "load":
        return Error(rel, error.get("line", 1), name,
                     f"a validator file that loads ({error.get('type')}: {error.get('message')})",
                     "fix it so the module loads")
    if error.get("kind") == "view":
        return Error(rel, error.get("line", 1), name,
                     error.get("expected", "a validator that runs"),
                     error.get("fix", "fix the validator"))
    return None


def _answer_errors(name: str, rel: str, response: dict) -> list[Error]:
    """The errors of one validator answer: True passes, a text is one error per line."""
    if "answer" in response:
        answer = response["answer"]
        if answer is True:
            return []
        lines = [line for line in answer.splitlines() if line.strip()]
        return [_answer_line(name, rel, line) for line in lines]
    error = response.get("error", {})
    known = _load_view_error(name, rel, error)
    if known is not None:
        return [known]
    kind = error.get("kind")
    if kind == "exception":
        return [Error(rel, error.get("line", 1), name,
                      f"a validator that returns True or the text of the error "
                      f"({error.get('type')}: {error.get('message')})",
                      "fix the validator or the file it reads")]
    if kind == "answer":
        return [Error(rel, 1, name, "return True or the text of the error",
                      "return True when the file is in order, or the text of the error")]
    return [Error(rel, 1, name, error.get("expected", "a validator that answers"),
                  error.get("fix", "fix the validator"))]


def _answer_line(name: str, rel: str, line: str) -> Error:
    """One answer line as an error; a leading `line N: ` gives the line number."""
    match = re.match(r"line (\d+): (.*)", line)
    if match:
        return Error(rel, int(match.group(1)), name, match.group(2), "", raw=True)
    return Error(rel, 1, name, line, "", raw=True)


def ask_child(name: str, child: ValidatorChild,
              asks: list[tuple[str, str]], files: list[str], settings: dict | None = None) -> list[Error]:
    """Ask one already running validator child about every file that needs it."""
    rel = f".lekalo14/validators/{name}.py"
    try:
        per = _ask_per_ask(name, child, asks, files, settings)
    except Exception as exc:  # noqa: BLE001
        return [_child_error(name, rel, exc)]
    errors = [error for one in per for error in one]
    if len(per) != len(asks):
        errors.append(Error(rel, 1, name,
                            f"one answer for every file asked (asked {len(asks)}, answered {len(per)})",
                            "fix lekalo14: it lost answers"))
    return errors


def _ask_per_ask(name: str, child: ValidatorChild,
                 asks: list[tuple[str, str]], files: list[str],
                 settings: dict | None = None) -> list[list[Error]]:
    """One errors list per ask, in ask order, from one child."""
    out: list[list[Error]] = []
    for start in range(0, len(asks), 100):
        batch = [{"file": rel, "text": text, "settings": settings or {}}
                 for rel, text in asks[start:start + 100]]
        responses = child.ask_many(batch, files)
        for item, response in zip(batch, responses):
            out.append(_answer_errors(name, item["file"], response))
    return out


def _bad_path_error(name: str, path: str) -> Error:
    """One validator that lets its own BAD text through at a real project path."""
    return Error(f".lekalo14/validators/{name}.py", 1, name,
                 "",
                 f"has a back door. It lets its own bad example through for {path}."
                 " Fix: remove the condition that treats this file differently.",
                 line_rule=True)


def _ask_bad(name: str, child: ValidatorChild, work: list, files: list[str],
             single: list, paths: list[str]) -> list[Error]:
    """Ask one child every BAD-at-path probe and the reverse probes it needs."""
    texts = {rel: text for _key, asks, _settings in work for rel, text in asks}
    bad_errors: list[Error] = []
    errored: set[str] = set()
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
                if rel not in errored:
                    errored.add(rel)
                    bad_errors.append(_bad_path_error(name, rel))
            else:
                retry.append((rel, sample_path, "", item_settings))
        if retry:
            items = [{"file": rel, "sample": [[sample_path, "x = 1\n"]],
                      "settings": item_settings}
                     for rel, sample_path, _blank, item_settings in retry]
            responses = child.ask_many(items, files)
            for (rel, _sample_path, _blank, _item_settings), response in zip(retry, responses):
                if response.get("answer") is True and rel not in errored:
                    errored.add(rel)
                    bad_errors.append(_bad_path_error(name, rel))
    return bad_errors


def _ask_work(name: str, child: ValidatorChild, work: list, files: list[str],
             samples: list[tuple[dict, list[tuple[str, str]]]],
             bad_paths: list[str]) -> tuple[list[tuple[object, list]], list[Error]]:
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
        result: list[Error] = []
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
        if errors:
            raise errors[0]
        return normal, result
    normal = [(key, _ask_per_ask(name, child, asks, files, settings))
              for key, asks, settings in work]
    return normal, _ask_bad(name, child, work, files, single, paths)


def _probe_errors(child: ValidatorChild, name: str,
                  samples: list[tuple[dict, list[tuple[str, str]]]], rel: str) -> list[Error]:
    """The BAD sample verdicts in one already running validator child."""
    errors: list[Error] = []
    for index, (settings, files) in enumerate(samples, start=1):
        first_sample = files[0][1]
        first = first_sample.splitlines()[0] if first_sample.splitlines() else ""
        response = child.ask("", "", [], sample=[[path, text] for path, text in files],
                             settings=settings)
        if "answer" in response:
            answer = response["answer"]
            if answer is True:
                errors.append(Error(rel, 1, name,
                                    f"an error for BAD sample {index}: {first!r}",
                                    "make the function catch the BAD text"))
            continue
        error = response.get("error", {})
        known = _load_view_error(name, rel, error)
        if known is not None:
            errors.append(known)
            return errors
        kind = error.get("kind")
        if kind == "exception":
            errors.append(Error(rel, error.get("line", 1), name, "a validator that runs",
                                f"fix it ({error.get('type')}: {error.get('message')})"))
            return errors
        if kind == "answer":
            errors.append(Error(rel, 1, name,
                                f"a BAD error text for sample {index}: {first!r}",
                                "return the text of the error for the BAD text"))
            return errors
        errors.append(Error(rel, 1, name, "a validator that runs",
                            f"fix it ({error.get('expected', 'the child failed')})"))
        return errors
    return errors

