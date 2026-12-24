"""Judge files against their patterns: four places first, then validators."""
from __future__ import annotations

import copy
import os
import pickle
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import Config, Error, bad_literal
from .files import FileInfo
from .gaps import GAP, GapError, gaps_bind, gaps_path
from .scanner import CannotTakeApart, take_apart
from .view import Cache, ViewError, cache_places, cache_text, fixed_segment, internal_parts


def _place_workers(infos: list[FileInfo]) -> int:
    """One process per processor, only when the files to judge pay for the fork."""
    active = [info for info in infos
              if info.matches and info.text is not None and not info.symlink_out]
    total = sum(len(info.text or "") for info in active)
    if len(active) < 40 or total < 200_000:
        return 1
    return max(1, min(os.cpu_count() or 1, len(active)))


def _place_chunk(root: Path, chunk: list[FileInfo], config: Config, cache: Cache):
    """Judge the place requirements of one chunk: errors, hit counts and pending paths."""
    errors, hits, pending = _place_checks(root, chunk, config, cache)
    return errors, hits, [info.path for info in pending]


def _parallel_place_checks(root: Path, infos: list[FileInfo], config: Config,
                           cache: Cache):
    """Run the place checks in several forked processes when there are enough files."""
    workers = _place_workers(infos)
    if workers <= 1:
        return _place_checks(root, infos, config, cache)
    chunks = [infos[index::workers] for index in range(workers)]
    running = []
    for chunk in chunks:
        if not chunk:
            continue
        read_fd, write_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(read_fd)
            try:
                data = pickle.dumps(_place_chunk(root, chunk, config, cache))
            except BaseException:  # noqa: BLE001
                data = pickle.dumps(None)
            with os.fdopen(write_fd, "wb") as stream:
                stream.write(data)
            os._exit(0)
        os.close(write_fd)
        running.append((pid, read_fd))
    errors: list[Error] = []
    hits: dict[tuple[str, str], int] = {}
    failed: set[str] = set()
    lost = False
    for pid, read_fd in running:
        with os.fdopen(read_fd, "rb") as stream:
            raw = stream.read()
        try:
            status = os.waitpid(pid, 0)[1]
        except ChildProcessError:
            status = 0
        try:
            data = pickle.loads(raw) if raw else None
        except (pickle.UnpicklingError, EOFError, AttributeError, ImportError):
            data = None
        if data is None or status != 0:
            lost = True
            continue
        one_errors, one_hits, one_pending = data
        errors.extend(one_errors)
        for key, count in one_hits.items():
            hits[key] = hits.get(key, 0) + count
        failed.update(one_pending)
    if lost:
        errors.append(Error(".lekalo14", 1, "check",
                            "a place check worker that finishes",
                            "fix lekalo14: it lost place answers"))
    pending = [info for info in infos if info.path in failed]
    return errors, hits, pending


def judge_requirements(root: Path, infos: list[FileInfo], config: Config,
                       cache: Cache | None = None):
    """Judge every owned file: every matching pattern, places first, then validators."""
    cache = cache or Cache()
    errors, hits, pending = _parallel_place_checks(root, infos, config, cache)
    cache.places.clear()  # parsed trees are only needed while places are judged
    asks, order, sources = _collect_asks(pending, config)
    if not order:
        return errors, hits, []
    by_name: dict[str, list] = {}
    for key in order:
        by_name.setdefault(key[0], []).append((key, asks[key], dict(key[1])))
    files = sorted(info.path for info in infos)
    ambiguous = {info.path for info in infos if _ambiguous(info, config)}
    _judge_queue(root, config, cache, by_name, files, errors, sources, ambiguous)
    return errors, hits, sorted({key[0] for key in order})


def _judge_queue(root: Path, config: Config, cache: Cache,
                 by_name: dict[str, list], files: list[str],
                 errors: list[Error], sources: dict | None = None,
                 ambiguous: set[str] | None = None) -> None:
    """Judge every validator from one queue, at most the shared budget alive.

    The longest work goes first (bytes of the files asked about). A heavy
    validator is split into shares, each with its own child, so no slow
    validator holds a slot alone. A child is forked in this thread the
    moment a slot frees, so the next share starts at once.
    """
    from .runner import ValidatorChild
    from concurrent.futures import FIRST_COMPLETED, wait
    budget = _judge_budget()
    order = sorted(by_name, key=lambda name: _work_bytes(by_name[name]), reverse=True)
    samples = {name: _validator_samples(root, name, cache) for name in order}
    items: list[tuple[str, list, int, list[str]]] = []
    for name in order:
        work = by_name[name]
        count = _validator_workers(work)
        paths = _work_paths(work)
        if count <= 1:
            items.append((name, work, 0, paths))
        else:
            items.extend((name, _split_work(work, index, count), index,
                          paths[index::count]) for index in range(count))
    ignored = [raw for entry in config.ignore for raw in entry.get("files", [])]
    snapshot = _read_snapshot(root, files, ignored, cache) if len(files) >= 16 else None
    answered: dict[str, list] = {}
    bad_answered: dict[str, dict[int, list]] = {}
    started_at: dict[str, float] = {}
    pending = iter(items)
    live: dict = {}
    with ThreadPoolExecutor(max_workers=budget) as pool:
        while True:
            while len(live) < budget:
                try:
                    name, share, index, bad_paths = next(pending)
                except StopIteration:
                    break
                started_at.setdefault(name, time.perf_counter())
                try:
                    child = ValidatorChild(root, name, config.timeout,
                                           isolation=cache.isolation,
                                           ignored=ignored,
                                           snapshot=snapshot,
                                           cache=cache).start()
                except Exception as exc:  # noqa: BLE001
                    per_key, bad_errors = _judge_failed(name, share, exc)
                    answered.setdefault(name, []).append(
                        (index, {key: one for key, one in per_key}))
                    bad_answered.setdefault(name, {})[index] = bad_errors
                    continue
                live[pool.submit(_judge_one_validator, child, name, samples[name],
                                 share, files, bad_paths)] = (name, share, child, index)
            if not live:
                break
            done, _rest = wait(live, return_when=FIRST_COMPLETED)
            for future in done:
                name, share, child, index = live.pop(future)
                try:
                    per_key, bad_errors = future.result()
                except Exception as exc:  # noqa: BLE001
                    per_key, bad_errors = _judge_failed(name, share, exc)
                answered.setdefault(name, []).append(
                    (index, {key: one for key, one in per_key}))
                bad_answered.setdefault(name, {})[index] = bad_errors
                child.close()
    for name in order:
        shares = [per_key for _index, per_key in sorted(answered[name])]
        for key, asks, _settings in by_name[name]:
            for error in _merge_share(name, key, asks, shares):
                errors.extend(_validator_errors(error, key, sources or {},
                                               ambiguous or set()))
        for index in sorted(bad_answered.get(name, {})):
            errors.extend(bad_answered[name][index])
        cache.timings.append((name, (time.perf_counter() - started_at[name]) * 1000.0))


def _read_snapshot(root: Path, files: list[str], ignored: list[str],
                   cache) -> tuple[dict, dict]:
    """The check's already-read texts for file.open, without ignored or foreign files."""
    from .view import _key, read_data
    matchers = []
    for raw in ignored:
        try:
            matchers.append(gaps_path(raw))
        except GapError:
            pass
    root = Path(root)
    root_resolved = root.resolve()
    texts: dict = {}
    hashes: dict = {}
    for rel in files:
        if any(matcher.match(rel) is not None for matcher in matchers):
            continue
        if rel == ".git" or rel.startswith(".git/"):
            continue
        key = _key(root, rel)
        if key not in cache.texts:
            target = root / rel
            if target.is_symlink() or not target.is_file():
                continue
            try:
                resolved = target.resolve()
                inside = resolved.relative_to(root_resolved).as_posix()
            except (OSError, RuntimeError, ValueError):
                continue
            if inside != rel:
                continue
            text, error, digest = read_data(root, rel)
            cache.texts[key] = (text, error)
            cache.hashes[key] = digest
        if key in cache.texts:
            texts[key] = cache.texts[key]
        if key in cache.hashes:
            hashes[key] = cache.hashes[key]
    return texts, hashes


def _work_bytes(work: list) -> int:
    """Bytes of every file asked about, the size a validator's work is paid in."""
    return sum(len(text) for _key, asks, _settings in work for _path, text in asks)


def _judge_one_validator(child, name: str, samples, work: list,
                         files: list[str], bad_paths: list[str]):
    """Probe one validator in its child, then ask its share and BAD-at-path checks."""
    from .runner import _ask_work, probe_started
    probe = probe_started(child, name, samples)
    if probe:
        return [(key, ([probe] + [[] for _ in asks[1:]] if asks else []))
                for key, asks, _settings in work], []
    return _ask_work(name, child, work, files, samples, bad_paths)


def _judge_failed(name: str, work: list, exc: BaseException):
    """One parent failure while working with a child, as one error for its validator."""
    from .runner import _unexpected_error
    expected = _unexpected_error(exc)
    answered = []
    for index, (key, asks, _settings) in enumerate(work):
        if index == 0:
            per = ([Error(f".lekalo14/validators/{name}.py", 1, name, expected,
                          "fix lekalo14: the check failed while working with the validator")]
                   + [[] for _ in asks[1:]]) if asks else []
        else:
            per = [[] for _ in asks]
        answered.append((key, per))
    return answered, []


def _work_paths(work: list) -> list[str]:
    """Every file one validator's work asks about, once, in first-seen order."""
    return list(dict.fromkeys(path for _key, asks, _settings in work
                              for path, _text in asks))


def _judge_budget() -> int:
    """The shared child budget: at most one per processor."""
    return max(1, min(16, os.cpu_count() or 1))


def _total_asks(work: list) -> int:
    """Every file one validator is asked about, over all its settings."""
    return sum(len(asks) for _key, asks, _settings in work)


def _validator_workers(work: list) -> int:
    """Several children only when the asks pay for the fork; never more than processors."""
    if _total_asks(work) < 40:
        return 1
    size = sum(len(text) for _key, asks, _settings in work for _path, text in asks)
    if size < 200_000:
        return 1
    return max(1, min(8, os.cpu_count() or 1, _total_asks(work)))


def _split_work(work: list, index: int, count: int) -> list:
    """One child's share of every ask, round-robin, keeping each key's order."""
    return [(key, asks[index::count], settings)
            for key, asks, settings in work]


def _merge_share(name: str, key, asks: list, answered: list) -> list:
    """Rebuild one key's errors in ask order from every child's share."""
    errors: list[Error] = []
    count = len(answered)
    for index, _ask in enumerate(asks):
        per = answered[index % count][key]
        position = index // count
        if position < len(per):
            errors.extend(per[position])
    total = sum(len(per_key[key]) for per_key in answered)
    if total != len(asks):
        errors.append(Error(f".lekalo14/validators/{name}.py", 1, name,
                            f"one answer for every file asked (asked {len(asks)}, answered {total})",
                            "fix lekalo14: it lost answers"))
    return errors


def _place_checks(root: Path, infos: list[FileInfo], config: Config, cache: Cache):
    """Run the four-place requirements and return the errors, hits and pending files."""
    errors: list[Error] = []
    hits: dict[tuple[str, str], int] = {}
    pending: list[FileInfo] = []
    contradictions: dict[tuple[str, str, str], set[str]] = {}
    for info in infos:
        _find_contradictions(info, config, contradictions)
        if not info.matches or info.text is None or info.symlink_out:
            continue
        if _judge_matches(root, info, config, cache, hits, errors):
            continue
        pending.append(info)
    for (place, raw, names), _files in sorted(contradictions.items()):
        pair = ", ".join(sorted(names))
        first = config.patterns[sorted(names)[0]]
        errors.append(Error(
            first.get("file", ".lekalo14/patterns.yaml"), first.get("line", 1),
            "patterns",
            f"patterns {pair} contradict: {place} contain and not_contain {raw!r}",
            "remove the contradiction from one pattern and make the rule exact",
            category="patterns", system=True))
    return errors, hits, pending


def _find_contradictions(info: FileInfo, config: Config,
                         found: dict[tuple[str, str, str], set[str]]) -> None:
    """Collect exact contain/not_contain pairs of two patterns on one file."""
    contains: dict[tuple[str, str], set[str]] = {}
    forbids: dict[tuple[str, str], set[str]] = {}
    for name, _captures in info.matches:
        pattern = config.patterns.get(name, {})
        for req in pattern.get("requirements", []):
            key = (req["place"], req["gap"].raw)
            target = forbids if req["never"] else contains
            target.setdefault(key, set()).add(name)
    for key in contains.keys() & forbids.keys():
        for a in contains[key]:
            for b in forbids[key]:
                if a != b:
                    found.setdefault((key[0], key[1], tuple(sorted((a, b)))),
                                     set()).add(info.path)


def _judge_matches(root: Path, info: FileInfo, config: Config, cache: Cache,
                   hits: dict[tuple[str, str], int], errors: list[Error]) -> bool:
    """Judge every matching pattern's requirements for one file; True when one failed."""
    failed = False
    multi = _ambiguous(info, config)
    for name, captures in info.matches:
        pattern = config.patterns.get(name, {})
        fatal = False
        pattern_failed = False
        for req in pattern.get("requirements", []):
            if fatal and req["place"] != "anywhere":
                continue
            one, hit, stop = _judge_one(root, info, pattern, req, cache, captures)
            for error in one:
                if multi and error.name != pattern["name"]:
                    error.name = f"{error.name} (pattern {name})"
                error.system = bool(pattern.get("builtin"))
                if error.category != "patterns":
                    error.category = "structure"
            errors.extend(one)
            if hit:
                key = (name, req["gap"].raw)
                hits[key] = hits.get(key, 0) + 1
            if one:
                pattern_failed = True
                failed = True
            if stop:
                fatal = True
        if pattern_failed or fatal:
            continue
    return failed


def _bind_settings(settings: dict, captures: dict) -> dict:
    """The settings of one file: its gaps in place, {value} left for the validator."""
    bound = {}
    for key, value in settings.items():
        def replace(match, captures=captures):
            word = (match.group(1) or "").rstrip("?")
            if match.group(1) and word != "value" and word in captures:
                return captures[word]
            return match.group(0)
        bound[key] = GAP.sub(replace, value)
    return bound


def _collect_asks(infos: list[FileInfo], config: Config):
    """Group asks to the files that need them, in first-seen order."""
    asks: dict[tuple[str, tuple[tuple[str, str], ...]], list[tuple[str, str]]] = {}
    sources: dict[tuple[str, tuple[tuple[str, str], ...]], dict[str, list[str]]] = {}
    order: list[tuple[str, tuple[tuple[str, str], ...]]] = []
    for info in infos:
        asked: set[tuple[str, tuple[tuple[str, str], ...]]] = set()
        for name, captures in info.matches:
            pattern = config.patterns.get(name, {})
            for ask in pattern.get("validators", []):
                bound = _bind_settings(ask["settings"], captures)
                key = (ask["name"], tuple(sorted(bound.items())))
                if key not in asks:
                    asks[key] = []
                    sources[key] = {}
                    order.append(key)
                names = sources[key].setdefault(info.path, [])
                if name not in names:
                    names.append(name)
                if key in asked:
                    continue
                asked.add(key)
                asks[key].append((info.path, info.text))
    return asks, order, sources


def _ambiguous(info: FileInfo, config: Config) -> bool:
    """Whether more than one demanding project pattern or more than one demand asks this file."""
    project = [name for name, _captures in info.matches
               if not config.patterns.get(name, {}).get("builtin")]
    demanding = [name for name, _captures in info.matches
                 if config.patterns.get(name, {}).get("requirements")
                 or config.patterns.get(name, {}).get("validators")]
    return len(project) > 1 or len(demanding) > 1


def _validator_errors(error: Error, key, sources: dict, ambiguous: set[str]) -> list[Error]:
    """Name the patterns that asked one validator, once per pattern when ambiguous."""
    names = sources.get(key, {}).get(error.file, [])
    if error.file not in ambiguous:
        return [error]
    out = []
    for name in names or ["?"]:
        one = copy.copy(error)
        if not one.name.endswith(f" (pattern {name})"):
            one.name = f"{one.name} (pattern {name})"
        if one.raw:
            one.expected = f"{one.expected} (pattern {name})"
        out.append(one)
    return out


def _validator_samples(root: Path, validator: str, cache: Cache):
    """The BAD samples of one validator, read from the text already in the cache."""
    if (parts := internal_parts(validator))[0]:
        try:
            text = (Path(__file__).resolve().parent / ".lekalo14" / "validators"
                    / f"{parts[1]}.py").read_text(encoding="utf-8")
        except OSError:
            return []
    else:
        text, _error = cache_text(cache, root, f".lekalo14/validators/{validator}.py")
        if text is None:
            return []
    samples, error, _line = bad_literal(text)
    return samples if error is None and samples is not None else []

def _has_code(info: FileInfo) -> bool:
    """Whether the file's kind has a code place at all."""
    from .scanner import language_of
    return bool(language_of(info.path, info.text or "").code)


def _judge_one(root: Path, info: FileInfo, pattern: dict, req: dict,
               cache: Cache, captures: dict | None = None) -> tuple[list[Error], bool, bool]:
    place, gap = req["place"], req["gap"]
    own = gaps_bind(gap, tuple(sorted((captures if captures is not None else info.captures).items())))
    segment = fixed_segment(own.raw)
    if segment is not None and segment not in (info.text or "") \
            and not (place == "code" and not _has_code(info)):
        # No place can hold a text whose fixed part is nowhere in the file:
        # the answer is known without taking the file apart.
        if req["never"]:
            return [], False, False
        return [Error(info.path, 1, gap.raw, f"a line matching {own.raw!r}",
                      "add the line", detail=gap.raw, line_rule=True)], False, False
    try:
        if place == "anywhere":
            place_text = info.text
        else:
            places = cache_places(cache, root, info.path)
            place_text = getattr(places, place)
            if place == "code" and place_text is None:
                return [Error(info.path, 1, pattern["name"], "a file with code for code",
                              "use text in place of code for this file")], False, True
    except CannotTakeApart as exc:
        return [Error(info.path, exc.line, pattern["name"], exc.expected, exc.fix)], False, True
    except ViewError as exc:
        return [Error(info.path, exc.line, pattern["name"], exc.expected, exc.fix)], False, True
    if place_text is None:
        return [], False, False
    hits = own.lines(place_text)
    if req["never"]:
        rows = (info.text or place_text).splitlines()
        out = [Error(info.path, number, gap.raw, f"no line matching {own.raw!r}",
                     "remove the line", line_rule=True,
                     detail=rows[number - 1].strip() if number - 1 < len(rows) else gap.raw)
               for number, _n in hits]
        return out, bool(hits), False
    if not hits:
        return [Error(info.path, 1, gap.raw, f"a line matching {own.raw!r}",
                      "add the line", detail=gap.raw, line_rule=True)], False, False
    return [], True, False
