"""Judge files against their patterns: four places first, then validators."""
from __future__ import annotations

import os
import pickle
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import Config, Fault, bad_literal
from .files import FileInfo
from .gaps import GAP, gaps_bind
from .scanner import CannotTakeApart, take_apart
from .view import Cache, ViewError, cache_places, cache_text, fixed_segment


def _workers(count: int) -> int:
    """At most one child per processor, never more children than validators."""
    return max(1, min(count, os.cpu_count() or 1))


def _validator_names(infos: list[FileInfo], config: Config) -> list[str]:
    """Every validator any owned file may need, in first-seen order."""
    names: list[str] = []
    for info in infos:
        if info.owner is None or info.text is None or info.symlink_out:
            continue
        for name, _captures in info.matches:
            for ask in config.patterns.get(name, {}).get("validators", []):
                if ask["name"] not in names:
                    names.append(ask["name"])
    return names


def _start_probes(root: Path, infos: list[FileInfo], config: Config, cache: Cache):
    """Start every validator child at once and probe them while places are judged."""
    names = _validator_names(infos, config)
    if not names:
        return ()
    from .runner import ValidatorChild
    samples = {name: _validator_samples(root, name, cache) for name in names}
    # Fork every child in this thread first: a fork inside a worker thread
    # can inherit a lock the child then waits on forever.
    children = {name: ValidatorChild(root, name, config.timeout).start()
                for name in names}
    pool = ThreadPoolExecutor(max_workers=_workers(len(names)))
    started = time.perf_counter()
    futures = {name: pool.submit(_probe_run, children[name], name, samples[name])
               for name in names}
    return pool, children, futures, started


def _probe_run(child, name: str, samples):
    """Run the BAD probes and return their faults."""
    from .runner import probe_started
    return probe_started(child, name, samples)


def _place_workers(infos: list[FileInfo]) -> int:
    """One process per processor, only when the files to judge pay for the fork."""
    active = [info for info in infos
              if info.owner is not None and info.text is not None and not info.symlink_out]
    total = sum(len(info.text or "") for info in active)
    if len(active) < 40 or total < 200_000:
        return 1
    return max(1, min(os.cpu_count() or 1, len(active)))


def _place_chunk(root: Path, chunk: list[FileInfo], config: Config, cache: Cache):
    """Judge the place requirements of one chunk: faults, hit counts and pending paths."""
    faults, hits, pending = _place_checks(root, chunk, config, cache)
    return faults, hits, [info.path for info in pending]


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
    faults: list[Fault] = []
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
        one_faults, one_hits, one_pending = data
        faults.extend(one_faults)
        for key, count in one_hits.items():
            hits[key] = hits.get(key, 0) + count
        failed.update(one_pending)
    if lost:
        faults.append(Fault(".lekalo14", 1, "check",
                            "a place check worker that finishes",
                            "fix lekalo14: it lost place answers"))
    pending = [info for info in infos if info.path in failed]
    return faults, hits, pending


def judge_requirements(root: Path, infos: list[FileInfo], config: Config,
                       cache: Cache | None = None):
    """Judge every owned file: every matching pattern, places first, then validators."""
    cache = cache or Cache()
    faults, hits, pending = _parallel_place_checks(root, infos, config, cache)
    probe_run = _start_probes(root, infos, config, cache)
    asks, order = _collect_asks(pending, config)
    if not order:
        if probe_run:
            pool, children, futures, started = probe_run
            for future in futures.values():
                future.result()
            for child in children.values():
                child.close()
            pool.shutdown(wait=True)
            ended = time.perf_counter()
            cache.timings.extend((name, (ended - started) * 1000.0) for name in children)
        return faults, hits, []
    pool, children, futures, started = probe_run
    probes = {name: future.result() for name, future in futures.items()}
    pool.shutdown(wait=True)
    ends = {name: time.perf_counter() for name in probes}
    by_name: dict[str, list] = {}
    for key in order:
        by_name.setdefault(key[0], []).append((key, asks[key], dict(key[1])))
    files = sorted(info.path for info in infos)
    all_children: dict[str, list] = {}
    try:
        from .runner import ValidatorChild
        # Fork every child in this thread first: a fork while a worker thread
        # runs can inherit a lock the child then waits on forever.
        for name, work in by_name.items():
            if probes[name]:
                continue
            all_children[name] = [children[name]] + [
                ValidatorChild(root, name, config.timeout).start()
                for _ in range(_validator_workers(work) - 1)]
        with ThreadPoolExecutor(max_workers=_workers(len(by_name))) as ask_pool:
            results = {}
            for name, work in by_name.items():
                if probes[name]:
                    results[name] = ask_pool.submit(_ask_probed, probes[name], work)
                else:
                    results[name] = ask_pool.submit(_ask_children, name,
                                                    all_children[name], work, files)
            for name in by_name:
                for key, one in results[name].result():
                    faults.extend(one)
                ends[name] = time.perf_counter()
    finally:
        for child in children.values():
            child.close()
        for group in all_children.values():
            for child in group[1:]:
                child.close()
    ended = time.perf_counter()
    cache.timings.extend((name, (ends.get(name, ended) - started) * 1000.0)
                         for name in children)
    return faults, hits, sorted({key[0] for key in order})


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


def _ask_probed(probe: list, work: list) -> list:
    """A validator whose BAD samples failed answers the same faults to every ask."""
    return [(key, probe) for key, _asks, _settings in work]


def _ask_children(name: str, children: list, work: list, files: list[str]) -> list:
    """Ask one validator in several children and merge the answers in work order."""
    if len(children) == 1:
        child = children[0]
        out = []
        from .runner import ask_child
        for key, asks, settings in work:
            faults = ask_child(child.name, child, asks, files, settings)
            out.append((key, faults))
        return out
    shares = [_split_work(work, index, len(children)) for index in range(len(children))]
    with ThreadPoolExecutor(max_workers=len(children)) as pool:
        results = [pool.submit(_ask_share, name, child, share, files)
                   for child, share in zip(children, shares)]
        answered = [future.result() for future in results]
    out = []
    for key, asks, settings in work:
        out.append((key, _merge_share(name, key, asks, answered)))
    return out


def _split_work(work: list, index: int, count: int) -> list:
    """One child's share of every ask, round-robin, keeping each key's order."""
    return [(key, asks[index::count], settings)
            for key, asks, settings in work]


def _ask_share(name: str, child, share: list, files: list[str]):
    """Ask one child's share and return per-key per-ask faults."""
    from .runner import _ask_per_ask
    per_key = {}
    for key, asks, settings in share:
        per_key[key] = _ask_per_ask(name, child, asks, files, settings)
    return per_key


def _merge_share(name: str, key, asks: list, answered: list) -> list:
    """Rebuild one key's faults in ask order from every child's share."""
    faults: list[Fault] = []
    count = len(answered)
    for index, _ask in enumerate(asks):
        per = answered[index % count][key]
        position = index // count
        if position < len(per):
            faults.extend(per[position])
    total = sum(len(per_key[key]) for per_key in answered)
    if total != len(asks):
        faults.append(Fault(f".lekalo14/validators/{name}.py", 1, name,
                            f"one answer for every file asked (asked {len(asks)}, answered {total})",
                            "fix lekalo14: it lost answers"))
    return faults


def _place_checks(root: Path, infos: list[FileInfo], config: Config, cache: Cache):
    """Run the four-place requirements and return the faults, hits and pending files."""
    faults: list[Fault] = []
    hits: dict[tuple[str, str], int] = {}
    pending: list[FileInfo] = []
    for info in infos:
        if info.owner is None or info.text is None or info.symlink_out:
            continue
        if _judge_matches(root, info, config, cache, hits, faults):
            continue
        pending.append(info)
    return faults, hits, pending


def _judge_matches(root: Path, info: FileInfo, config: Config, cache: Cache,
                   hits: dict[tuple[str, str], int], faults: list[Fault]) -> bool:
    """Judge every matching pattern's requirements for one file; True when one failed."""
    failed = False
    for name, captures in info.matches:
        pattern = config.patterns.get(name, {})
        fatal = False
        pattern_failed = False
        for req in pattern.get("requirements", []):
            if fatal and req["place"] != "anywhere":
                continue
            one, hit, stop = _judge_one(root, info, pattern, req, cache, captures)
            for fault in one:
                fault.system = bool(pattern.get("builtin"))
                fault.category = "structure"
            faults.extend(one)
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
    order: list[tuple[str, tuple[tuple[str, str], ...]]] = []
    for info in infos:
        asked: set[tuple[str, tuple[tuple[str, str], ...]]] = set()
        for name, captures in info.matches:
            pattern = config.patterns.get(name, {})
            for ask in pattern.get("validators", []):
                bound = _bind_settings(ask["settings"], captures or info.captures)
                key = (ask["name"], tuple(sorted(bound.items())))
                if key in asked:
                    continue
                asked.add(key)
                if key not in asks:
                    asks[key] = []
                    order.append(key)
                asks[key].append((info.path, info.text))
    return asks, order


def _validator_samples(root: Path, validator: str, cache: Cache):
    """The BAD samples of one validator, read from the text already in the cache."""
    if validator.startswith("internal."):
        try:
            text = (Path(__file__).resolve().parent / ".lekalo14" / "validators"
                    / f"{validator[len('internal.'):]}.py").read_text(encoding="utf-8")
        except OSError:
            return []
    else:
        text, _fault = cache_text(cache, root, f".lekalo14/validators/{validator}.py")
        if text is None:
            return []
    samples, error, _line = bad_literal(text)
    return samples if error is None and samples is not None else []

def _has_code(info: FileInfo) -> bool:
    """Whether the file's kind has a code place at all."""
    from .scanner import language_of
    return bool(language_of(info.path, info.text or "").code)


def _judge_one(root: Path, info: FileInfo, pattern: dict, req: dict,
               cache: Cache, captures: dict | None = None) -> tuple[list[Fault], bool, bool]:
    place, gap = req["place"], req["gap"]
    own = gaps_bind(gap, tuple(sorted((captures if captures is not None else info.captures).items())))
    segment = fixed_segment(own.raw)
    if segment is not None and segment not in (info.text or "") \
            and not (place == "code" and not _has_code(info)):
        # No place can hold a text whose fixed part is nowhere in the file:
        # the answer is known without taking the file apart.
        if req["never"]:
            return [], False, False
        return [Fault(info.path, 1, gap.raw, f"a line matching {own.raw!r}",
                      "add the line", detail=gap.raw, line_rule=True)], False, False
    try:
        if place == "anywhere":
            place_text = info.text
        else:
            places = cache_places(cache, root, info.path)
            place_text = getattr(places, place)
            if place == "code" and place_text is None:
                return [Fault(info.path, 1, pattern["name"], "a file with code for code",
                              "use text in place of code for this file")], False, True
    except CannotTakeApart as exc:
        return [Fault(info.path, exc.line, pattern["name"], exc.expected, exc.fix)], False, True
    except ViewError as exc:
        return [Fault(info.path, exc.line, pattern["name"], exc.expected, exc.fix)], False, True
    if place_text is None:
        return [], False, False
    hits = own.lines(place_text)
    if req["never"]:
        rows = (info.text or place_text).splitlines()
        out = [Fault(info.path, number, gap.raw, f"no line matching {own.raw!r}",
                     "remove the line", line_rule=True,
                     detail=rows[number - 1].strip() if number - 1 < len(rows) else gap.raw)
               for number, _n in hits]
        return out, bool(hits), False
    if not hits:
        return [Fault(info.path, 1, gap.raw, f"a line matching {own.raw!r}",
                      "add the line", detail=gap.raw, line_rule=True)], False, False
    return [], True, False
