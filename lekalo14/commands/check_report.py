"""The lines of the check's report: statistics, errors, the lock and the LOST block."""
from __future__ import annotations

from ..colour import _one_line, say
from ..config import Error
from ..design import grouped
from ..files import Cache
from ..ratchet import PUT_BACK, _count, _short_ref
from ..report import Lock, Stats


def _finish_check(errors: list[Error], soft: list[Error], config, lock,
                  args, stats: Stats, start: float, end: float, cache: Cache,
                  phase1_start: float, phase1_end: float) -> int:
    """Print statistics, errors and the lock, and return the check exit code."""
    lost = lock is not None and not lock.permitted and (lock.result.losses or lock.unreadable)
    deploy = args.base is not None
    if lost:
        head = _lost_head(lock, errors, stats, start, end)
    elif deploy and errors:
        head = (f"{'STOPPED':<9}the deploy will not pass: {_errors_in(errors)}\n"
                f"{'files':<9}{_counts(stats, start, end)}")
    else:
        head = _first_line(errors, stats, start, end)
        if lock is not None:
            head += "\n" + _lock_line(lock, args.base is not None)
    if args.time:
        head += "\n" + "\n".join(_time_lines(cache, phase1_start, phase1_end, end))
    parts = [head]
    if errors or soft:
        lines = _to_fix(errors, config, lock, bool(lost)) if deploy and errors \
            else grouped(errors)
        lines += [f"warning: {error}" for error in soft]
        parts.append("\n".join(lines))
    block = _lock_block(lock) if lock is not None else ""
    if block:
        parts.append(block)
    notes = _notes(lock, 9 if lost or deploy and errors else 8, errors) if lock is not None else []
    if notes:
        parts.append("\n".join(notes))
    say("\n\n".join(parts))
    if lost and lock.stopped:
        return 1
    return 1 if errors else 0


def _lost_lines(details: list[str]) -> list[str]:
    """One line for each lost rule; the rules of one design pattern stand under its name."""
    lines, last = [], ""
    for detail in details:
        head, colon, text = detail.partition(": ")
        if not colon or not head.startswith("design pattern "):
            lines.append(f"{'LOST':<9}{detail}")
            continue
        if head != last:
            lines.append(f"{'LOST':<9}{head}:")
        lines.append(f"{'':<13}{text}")
        last = head
    return lines


def _to_fix(errors: list[Error], config, lock: Lock | None, lost: bool) -> list[str]:
    """What stops a deploy in the files, and what to do in each of them."""
    from ..change import rule_lines
    from ..ratchet import broken_patterns, repair
    many = len({error.file for error in errors}) > 1
    lines = [f"         Fix the {'files' if many else 'file'}:", "",
             *(f"         {line}".rstrip() for line in grouped(errors, lambda one: repair(one, config)))]
    lines += [f"         {line}".rstrip()
              for line in rule_lines(config.root, broken_patterns(errors, config))]
    if lock is not None and lock.provided and not lost:
        lines += ["", f"         The code {lock.provided} does not help here: a code is for the rules, "
                      "a file has to fit them."]
    return lines


def _lost_head(lock: Lock, errors: list[Error], stats: Stats, start: float, end: float) -> str:
    """What happens to the deploy comes first, the statistics of the files second."""
    count = len(lock.result.losses)
    if lock.unreadable:
        why = "the earlier description cannot be read"
    else:
        why = "1 rule is lost" if count == 1 else f"{count} rules are lost"
        if lock.result.change:
            why = f"the rules were changed, {why}"
    word = "STOPPED" if lock.stopped else "WARNING"
    counts = _counts(stats, start, end)
    files = f"{_errors_in(errors)}; {counts}" if errors else f"{counts}: OK"
    return f"{word:<9}the deploy will not pass: {why}\n{'files':<9}{files}"


def _notes(lock: Lock, width: int, errors: list[Error]) -> list[str]:
    """What is worth knowing and stops nothing: the last lines of the output."""
    notes = list(lock.result.notes)
    for name, count, empty in lock.result.new_patterns:
        tail = ", demands nothing" if empty else ""
        notes.append(f"new pattern {name}: {_count(count, 'file')}{tail}")
    if lock.provided and not lock.result.losses and not lock.unreadable and not errors:
        notes.append(f"{lock.provided} has no loss to consent to")
    return [f"{'note':<{width}}{_one_line(note)}" for note in notes]


def _counts(stats: Stats, start: float, end: float) -> str:
    """What was judged and how long it took."""
    return (f"{_count(stats.files, 'file')}, {_count(stats.patterns, 'pattern')}, "
            f"{_count(stats.validators, 'validator')}, {end - start:.1f} s")


def _errors_in(errors: list[Error]) -> str:
    """How many errors stand in how many files."""
    return f"{_count(len(errors), 'error')} in {_count(len({error.file for error in errors}), 'file')}"


def _first_line(errors: list[Error], stats: Stats, start: float, end: float) -> str:
    """The first output line: OK or ERRORS, what was judged and how long it took."""
    counts = _counts(stats, start, end)
    if not errors:
        return f"{'OK':<8}{counts}"
    return f"{'ERRORS':<8}{len(errors)} in {_count(len({error.file for error in errors}), 'file')}; {counts}"


def _not_checked(errors: list[Error], place: str, cache: Cache, phase1_start: float,
                 phase1_end: float, time_on: bool, deploy: bool = False) -> None:
    """The files were not checked: one line, the time, then the errors."""
    if deploy:
        head = (f"{'STOPPED':<9}the deploy will not pass: {len(errors)} in {place}; "
                "the files were not checked")
    else:
        head = f"ERRORS  {len(errors)} in {place}; the files were not checked"
    if time_on:
        head += "\n" + "\n".join(_time_lines(cache, phase1_start, phase1_end, phase1_end))
    say("\n\n".join([head, "\n".join(str(error) for error in errors)]))


def _time_lines(cache: Cache, phase1_start: float, phase1_end: float,
                end: float) -> list[str]:
    """Phase times and the three slowest validator children, when --time is asked."""
    lines = [f"time: phase 1 {(phase1_end - phase1_start) * 1000:.1f} ms",
             f"time: phase 2 {(end - phase1_end) * 1000:.1f} ms"]
    for name, ms in sorted(cache.timings, key=lambda item: item[1], reverse=True)[:3]:
        lines.append(f"time: validator {_one_line(str(name))} {ms:.1f} ms")
    return lines


def _lock_line(lock: Lock, explicit: bool) -> str:
    """The second line: the rules, what is lost, what it was compared with."""
    result = lock.result
    rules = _count(result.after, "rule")
    if result.status in ("no-history", "first"):
        return f"{'lock':<8}{rules}, no earlier rules: nothing to compare with"
    permitted = (len(result.losses) or int(lock.unreadable)) if lock.permitted else 0
    middle = f"0 lost, {permitted} permitted" if permitted else "0 lost"
    return _one_line(f"{'lock':<8}{rules}, {middle}, {result.added} added "
                     f"{_since(result, explicit)}")


def _since(result, explicit: bool) -> str:
    """What the lock compared with, as one short phrase."""
    if explicit:
        return f"since the last deploy ({_short_ref(result.ref)})"
    return f"since {_short_ref(result.ref)}"


def _lock_block(lock: Lock) -> str:
    """The last part: the LOST or permitted block, or nothing when the lock is fine."""
    result = lock.result
    unread = f"the earlier description at {_short_ref(result.ref)} cannot be read"
    if not result.losses and not lock.unreadable:
        return ""
    if lock.permitted:
        lines = [f"permitted  {detail}" for detail in [loss.detail for loss in result.losses] or [unread]]
        lines.append(f"{'':>11}with the permission code {result.code}")
    elif result.losses:
        lines = _lost_lines([loss.detail for loss in result.losses])
        lines.extend(_lock_ways(lock, PUT_BACK))
    else:
        reason = result.errors[0].expected if result.errors else "the description is missing"
        lines = [f"{'LOST':<9}{unread}: {reason}"]
        lines.extend(_lock_ways(lock, "Fix the earlier description on the base branch."))
    return "\n".join(_one_line(line) for line in lines)


def _lock_ways(lock: Lock, first_way: str) -> list[str]:
    """The given code and the two ways out of the LOST block."""
    from ..ratchet import _keep_first, ways
    first = _keep_first(lock.result) if first_way == PUT_BACK else first_way
    lines = [""]
    if lock.provided:
        lines += [f"         You gave {lock.provided}; this change needs {lock.result.code}.", ""]
    lines += [f"         {line}".rstrip() for line in ways(first, lock.result.code, lock.command,
                                                         lock.result.change, lock.result.broken)]
    if not lock.stopped:
        lines += ["", f"         This check compared with {_short_ref(lock.result.ref)}; "
                      "the deploy decides by its own base."]
    return lines
