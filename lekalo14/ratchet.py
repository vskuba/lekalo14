"""The ratchet: the description never becomes softer without a person's consent."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .colour import _one_line
from .config import Config, _code_hash, config_read
from .design import design_errors, design_facts, grouped
from .files import (_contentless_paths, files_file_write, git_env, git_run,
                    list_files, matching_patterns)
from .losses import find_losses
from .losses.base import (Change, Loss, Snapshot, code_under, line_demand, moved_paths, pattern_file, validator_demand)
from .read import Error, _text_of_bytes
from .view import Cache, cache_hash, internal_parts


@dataclass
class RatchetResult:
    """The answer of one comparison with a base description."""

    status: str = "ok"
    ref: str | None = None
    resolved: str | None = None
    before: int = 0
    after: int = 0
    added: int = 0
    losses: list[Loss] = field(default_factory=list)
    errors: list[Error] = field(default_factory=list)
    new_patterns: list[tuple[str, int, bool]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    code: str | None = None
    change: list[str] = field(default_factory=list)
    broken: list[str] = field(default_factory=list)


def list_checks(config: Config, names: Iterable[str],
                without_content: Iterable[str] = ()) -> set[tuple[str, str, str]]:
    """The checks of a description over files, as (file, pattern, requirement).

    A path in without_content had no content read, so it counts no check.
    """
    return _list_state(config, names, without_content)[0]


def consent_code(resolved: str, details: Iterable[str]) -> str:
    """The first 12 hex digits over the resolved base and the sorted losses."""
    body = resolved + "\n" + "\n".join(sorted(details))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def consent_value(provided: str | None) -> str | None:
    """Trim and lower one consent value; an empty value is no consent."""
    value = (provided or "").strip().lower()
    return value or None


def consent_matches(result: RatchetResult, provided: str | None) -> bool:
    """One small consent check: the deploy code equals the code the linter computed."""
    value = consent_value(provided)
    return bool(result.code and value and value == result.code.lower())


def ratchet_result(root: Path, base: str | None = None, config: Config | None = None,
                   names: list[str] | None = None, cache=None) -> RatchetResult:
    """Compare the present description with the base and build the losses and code."""
    root = Path(root).resolve()
    cache = cache or Cache()
    result = RatchetResult()
    ref = base
    if ref is None:
        ref = _base_ref(root)
        if ref is None:
            result.status = "no-history"
            result.errors = [Error(".lekalo14", 1, "ratchet",
                                   "a git history to compare against",
                                   "commit something, then check again", soft=True)]
            return result
    archive = _base_archive(root, ref)
    if archive is None:
        if base is not None:
            result.status = "error"
            result.errors = [Error(".lekalo14", 1, "ratchet",
                                   f"a commit at --base {base!r}",
                                   "fetch it, or pass a commit that exists")]
        else:
            _base_error(result, ref, f"a readable tree at {ref!r}")
        return result
    resolved, base_names, tree, links, configs, base_contentless = archive
    result.ref, result.resolved = ref, resolved
    if links:
        _base_error(result, ref, f"symlink {links[0]} in .lekalo14")
        return result
    if not any(name.startswith(".lekalo14/") for name in base_names):
        result.status = "first"
        return result
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        base_root = Path(tmp) / "base"
        base_root.mkdir()
        for rel, data in sorted(configs.items()):
            files_file_write(base_root, rel, data, replace=True)
        earlier = BaseTree(ref, base_root, base_names, tree, set(base_contentless))
        _compare(root, earlier, result, base is not None, config, names, cache)
    if result.losses:
        from .change import rules_change
        result.change = rules_change(configs, root, [loss.detail for loss in result.losses])
    return result


class _CatFile:
    """One git cat-file --batch process answering object by object."""

    def __init__(self, root: Path) -> None:
        """Start the process with the project's git, replacements off."""
        import subprocess
        root = Path(root).resolve()
        self.proc = subprocess.Popen(
            ["git", "--no-replace-objects", "-C", str(root),
             "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
             "cat-file", "--batch"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            env=git_env(), cwd=str(root))

    def ask(self, oid: str):
        """One object as (sha, type, bytes), or None when it is missing."""
        self.proc.stdin.write(f"{oid}\n".encode("utf-8"))
        self.proc.stdin.flush()
        header = self.proc.stdout.readline().decode("utf-8", "replace").strip().split()
        if len(header) < 3 or header[1] == "missing":
            return None
        size = int(header[2])
        data = self._read_exactly(size)
        self._read_exactly(1)  # the newline after the object
        return header[0], header[1], data

    def _read_exactly(self, size: int) -> bytes:
        """Read exactly size bytes from the pipe, or fail at the end."""
        chunks = []
        while size > 0:
            chunk = self.proc.stdout.read(size)
            if not chunk:
                raise ValueError("the cat-file pipe ended early")
            chunks.append(chunk)
            size -= len(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        """Close the pipes and wait for the process."""
        try:
            self.proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        self.proc.wait()


def _list_state(config: Config, names: Iterable[str],
                 without_content: Iterable[str] = ()):
    """Checks, full demands, rule demands and owners of one description side."""
    checks: set[tuple[str, str, str]] = set()
    demands: dict[str, set[str]] = {}
    rules: dict[str, set[str]] = {}
    owners: dict[str, list[str]] = {}
    hashes: dict[str, str] = {}
    lines: dict[int, str] = {}
    asks: dict[int, tuple[str, str]] = {}
    records = {".lekalo14/debt.yaml", ".lekalo14/exceptions.yaml"}
    empty = set(without_content)
    for rel in names:
        if rel in records or rel in empty:
            continue
        if pattern_file(rel) and rel != ".lekalo14/patterns.yaml":
            continue
        demands.setdefault(rel, set())
        rules.setdefault(rel, set())
        owners.setdefault(rel, [])
        for owner, pattern, _captures in matching_patterns(rel, config):
            checks.add((rel, owner, "owner"))
            owners[rel].append(owner)
            for req in pattern.get("requirements", []):
                line = lines.get(id(req))
                if line is None:
                    line = lines[id(req)] = line_demand(req)
                checks.add((rel, owner, line))
                rules[rel].add(line)
                demands[rel].add(line)
            for ask in pattern.get("validators", []):
                checks.add((rel, owner, f"validator {ask['name']}"))
                for setting, value in sorted(ask["settings"].items()):
                    checks.add((rel, owner,
                                f"validator {ask['name']} {setting}={value}"))
                pair = asks.get(id(ask))
                if pair is None:
                    rule = validator_demand(ask)
                    if ask["name"] not in hashes:
                        hashes[ask["name"]] = _validator_hash(config, ask["name"])
                    pair = (rule, f"{rule} sha256:{hashes[ask['name']]}")
                    asks[id(ask)] = pair
                rules[rel].add(pair[0])
                demands[rel].add(pair[1])
        for name, (value, _line) in config.debt.get(rel, {}).items():
            demands[rel].add(f"debt {name}={value}")
        for name in config.exceptions.get(rel, {}):
            demands[rel].add(f"exception {name}")
    if any(rel.startswith(".lekalo14/patterns/") and rel.endswith(".yaml") for rel in names) \
            and not any(check[0] == ".lekalo14/patterns.yaml" for check in checks):
        for owner, _pattern, _captures in matching_patterns(".lekalo14/patterns.yaml", config):
            checks.add((".lekalo14/patterns.yaml", owner, "owner"))
    return (checks,
            {rel: frozenset(items) for rel, items in demands.items()},
            {rel: frozenset(items) for rel, items in rules.items()},
            {rel: tuple(items) for rel, items in owners.items()})


def _validator_hash(config: Config, name: str) -> str:
    """The sha256 of the validator file a demand asks about."""
    if not (parts := internal_parts(name))[0]:
        digest = config.code_hashes.get(f"validators/{name}.py")
        if digest is not None:
            return digest
        path = config.folder / "validators" / f"{name}.py"
    else:
        path = (Path(__file__).resolve().parent / ".lekalo14" / "validators"
                / f"{parts[1]}.py")
    try:
        return _code_hash("validators", path.read_text(encoding="utf-8"))
    except OSError:
        return "missing"


def _rules_content(config: Config) -> str:
    """The whole rule content in one canonical text, without comments, key order or lines."""
    patterns = []
    for name in sorted(config.patterns):
        pattern = config.patterns[name]
        requirements = sorted(
            (req["place"], bool(req["never"]), req["gap"].raw)
            for req in pattern.get("requirements", []))
        validators = sorted(
            (digest if (digest := _validator_hash(config, ask["name"])) != "missing" else ask["name"],
             sorted((str(key), str(value))
                    for key, value in ask["settings"].items()))
            for ask in pattern.get("validators", []))
        patterns.append({
            "name": pattern["name"],
            "description": str(pattern.get("description", "")),
            "files": [path.raw for path in pattern.get("files", [])],
            "except": [path.raw for path in pattern.get("except", [])],
            "requirements": requirements,
            "validators": validators,
            "builtin": bool(pattern.get("builtin")),
        })
    ignore = sorted(
        ([path.raw for path in entry.get("files", [])],
         str(entry.get("description", "")))
        for entry in config.ignore)
    exceptions = sorted(
        (str(file), str(name), str(value[0]))
        for file, entries in config.exceptions.items()
        for name, value in entries.items())
    debt = sorted(
        (str(file), str(name), str(value[0]))
        for file, entries in config.debt.items()
        for name, value in entries.items())
    code = []
    for folder in ("validators", "helpers"):
        prefix = f"{folder}/"
        code.extend([folder, config.code_hashes[rel]]
                    for rel in sorted(config.code_hashes)
                    if rel.startswith(prefix))
    code.sort()
    body = {
        "format": config.format,
        "profile": config.profile,
        "timeout": config.timeout,
        "patterns": patterns,
        "ignore": ignore,
        "exceptions": exceptions,
        "debt": debt,
        "code": code,
        "designs": sorted(design_facts(config.designs)),
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _rules_detail(config: Config) -> str:
    """The rule content as one detail line of the permission code."""
    return "rules sha256:" + hashlib.sha256(
        _rules_content(config).encode("utf-8")).hexdigest()


def _base_archive(root: Path, ref: str):
    """One cat-file of the base tree: names, blob hashes, links and .lekalo14 bytes.

    Only the subtree of this folder is read, and its names are relative
    to the folder, as they are at the top of a repository.
    """
    try:
        reader = _CatFile(root)
    except OSError:
        return None
    try:
        first = reader.ask(f"{ref}^{{commit}}")
        if first is None or first[1] != "commit":
            return None
        names: list[str] = []
        tree: dict[str, str] = {}
        modes: dict[str, str] = {}
        links: list[str] = []
        configs: dict[str, bytes] = {}
        _walk_tree(reader, f"{first[0]}^{{tree}}", "", names, tree, modes, links, configs,
                   _show_prefix(root))
        contentless = _base_contentless(reader, tree, modes)
        return first[0], sorted(names), tree, sorted(links), configs, contentless
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    finally:
        reader.close()


def _show_prefix(root: Path) -> str:
    """The path of this folder below the repository top: '' at the top, 'alpha/' in a subfolder."""
    return _git_stdout(root, "rev-parse", "--show-prefix")


def _walk_tree(reader: _CatFile, tree_sha: str, prefix: str,
               names: list[str], tree: dict[str, str], modes: dict[str, str],
               links: list[str], configs: dict[str, bytes], target: str = "") -> None:
    """Walk one tree object, collecting names, modes, blob hashes and .lekalo14 bytes.

    With a target, only the subtree under it is walked and its names
    are stripped of the target, so they stand relative to the folder.
    """
    asked = reader.ask(tree_sha)
    if asked is None or asked[1] != "tree":
        return
    data = asked[2]
    index = 0
    while index < len(data):
        space = data.index(b" ", index)
        mode = data[index:space].decode("ascii", "replace")
        end = data.index(b"\0", space)
        name = os.fsdecode(data[space + 1:end])
        sha = data[end + 1:end + 21].hex()
        index = end + 21
        if not name or name in (".", ".."):
            continue
        rel = f"{prefix}{name}"
        if mode == "40000":
            if target and not (rel + "/").startswith(target) and not target.startswith(rel + "/"):
                continue
            _walk_tree(reader, sha, rel + "/", names, tree, modes, links, configs, target)
        else:
            if target and not rel.startswith(target):
                continue
            rel = rel[len(target):] if target else rel
            names.append(rel)
            tree[rel] = sha
            modes[rel] = mode
            if mode == "120000" and (rel == ".lekalo14" or rel.startswith(".lekalo14/")):
                links.append(rel)
            if rel.startswith(".lekalo14/") and mode in ("100644", "100755"):
                blob = reader.ask(sha)
                if blob is not None and blob[1] == "blob":
                    configs[rel] = blob[2]


def _base_contentless(reader: _CatFile, tree: dict[str, str],
                      modes: dict[str, str]) -> list[str]:
    """The base paths whose content cannot be read: links, submodules and non-text files."""
    blobs: dict[str, bytes | None] = {}
    readable: dict[str, bool] = {}

    def blob_of(rel: str) -> bytes | None:
        if rel not in blobs:
            got = reader.ask(tree[rel]) if rel in tree else None
            blobs[rel] = got[2] if got is not None and got[1] == "blob" else None
        return blobs[rel]

    def content_ok(rel: str) -> bool:
        if rel not in readable:
            data = blob_of(rel)
            readable[rel] = data is not None and _text_of_bytes(data)[0] is not None
        return readable[rel]

    def lands_on_file(rel: str) -> bool:
        target = _tree_target(rel, blob_of(rel), tree)
        seen: set[str] = set()
        while target is not None and target not in seen:
            seen.add(target)
            mode = modes.get(target)
            if mode in ("100644", "100755"):
                return content_ok(target)
            if mode == "120000":
                target = _tree_target(target, blob_of(target), tree)
                continue
            return False
        return False

    out: list[str] = []
    for rel, mode in sorted(modes.items()):
        if mode == "160000":
            out.append(rel)
        elif mode == "120000":
            if not lands_on_file(rel):
                out.append(rel)
        elif mode in ("100644", "100755"):
            if not content_ok(rel):
                out.append(rel)
    return out


def _tree_target(rel: str, data: bytes | None,
                 tree: dict[str, str]) -> str | None:
    """The tree path a link blob points at, or None when it leaves the tree."""
    if data is None:
        return None
    target = os.fsdecode(data)
    if not target or target.startswith("/"):
        return None
    parts = list(PurePosixPath(rel).parent.parts)
    for part in target.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(part)
    resolved = "/".join(parts)
    return resolved if resolved in tree else None


def _base_error(result: RatchetResult, ref: str, reason: str) -> None:
    """A base that cannot be read is always an error with --base."""
    result.status = "error"
    result.errors = [_unreadable(ref, reason)]


@dataclass
class BaseTree:
    """The base as git keeps it: its .lekalo14 written out, its files and their hashes."""

    ref: str
    folder: Path
    names: list[str]
    hashes: dict[str, str]
    contentless: set[str]


def _compare(root: Path, earlier: BaseTree, result: RatchetResult, explicit: bool,
             config: Config | None, names: list[str] | None, cache) -> None:
    """Read both descriptions, compare their checks and fill the result."""
    old, old_errors = config_read(earlier.folder)
    if old_errors or old is None:
        _base_unreadable(result, earlier.ref, old_errors, explicit, earlier.folder, root,
                         now=config)
        return
    now = config
    if now is None:
        now, now_errors = config_read(root)
        if now_errors or now is None:
            result.status = "unreadable-now"
            return
    present = names
    if present is None:
        present, _expected, git_error = list_files(root)
        if git_error is not None:
            result.status = "error"
            result.errors = [git_error]
            return
    present_empty = _contentless_paths(root, present, cache)
    if present == earlier.names and present_empty == earlier.contentless \
            and _same_description(old, now):
        present_state = base_state = _list_state(now, present, without_content=present_empty)
    else:
        base_state = _list_state(old, earlier.names, without_content=earlier.contentless)
        present_state = _list_state(now, present, without_content=present_empty)
    base = Snapshot(old, earlier.names, earlier.hashes, *base_state)
    hashes = {name: cache_hash(cache, root, name) for name in present if name not in present_empty}
    now_snapshot = Snapshot(now, present, hashes, *present_state)
    code_moves = {kind: _code_moves(base.config.folder / kind,
                                    now.root / ".lekalo14" / kind)
                  for kind in ("validators", "helpers")}
    base = _with_code_moves(base, code_moves)
    base = _with_validator_moves(base, code_moves["validators"])
    change = Change(base, now_snapshot, code_moves, cache,
                    _content_targets(base, now_snapshot) | moved_paths(code_moves))
    losses = find_losses(change)
    _fill_result(result, base, now_snapshot, losses, root, change.affected, change.weak)
    if losses:
        touched = {file for file, _owner, _line in base_state[0] - present_state[0]}
        touched |= set(present) - set(earlier.names)
        result.broken = _broken_now(root, sorted(touched & set(present)), old, now)


def _broken_now(root: Path, names: list[str], old: Config, now: Config) -> list[str]:
    """The lines that broke only the earlier rules: what to fix when a rule comes back."""
    from .files import assign
    from .judge import _parallel_place_checks
    checks = []
    for config in (old, now):
        infos, errors = assign(root, names, config)
        cache = Cache()
        found = _parallel_place_checks(root, infos, config, cache)[0]
        if old.designs != now.designs:
            infos = assign(root, list_files(root)[0], config, cache)[0]
            found = found + design_errors(infos, config)
        checks.append((found, errors))
    known = {str(error) for error in (*checks[1][0], *checks[1][1])}
    known_debt = {(file, name) for book in (old.debt, old.exceptions)
                  for file, entries in book.items() for name in entries}
    earlier = sorted((*checks[0][0], *checks[0][1]), key=lambda error: (error.file, error.line))
    return grouped([error for error in earlier
                    if str(error) not in known and (error.file, error.name) not in known_debt],
                   lambda error: repair(error, old))


def broken_patterns(errors: list[Error], config: Config) -> list[str]:
    """The names of the patterns whose lines these errors break, each once."""
    names: list[str] = []
    for error in errors:
        for name, pattern, _captures in matching_patterns(error.file, config):
            if name not in names and (error.name == name or _broken_line(error, name, pattern)):
                names.append(name)
    return names


def repair(error: Error, config: Config) -> str:
    """What to do in one file. Its line is not printed: it may hold a secret, and a deploy has a log."""
    for name, pattern, _captures in matching_patterns(error.file, config):
        req = _broken_line(error, name, pattern)
        if req is None:
            continue
        raw = req["gap"].raw
        if req["never"]:
            return f'{error.file}:{error.line}  remove this line: "{raw}" is forbidden (pattern {name})'
        place = {"comment": " to a comment", "code": " to the code",
                 "text": " to the text"}.get(req["place"], "")
        return f"{error.file}  add a line{place}, for example: {raw.replace('*', '...')} (pattern {name})"
    return str(error)


def _broken_line(error: Error, name: str, pattern: dict) -> dict | None:
    """The line of a pattern an error is about; a file of many patterns has the pattern in the name."""
    return next((req for req in pattern.get("requirements", []) if error.line_rule
                 and error.name in (req["gap"].raw, f"{req['gap'].raw} (pattern {name})")), None)


def _same_description(old: Config, now: Config) -> bool:
    """Whether two descriptions demand the same, whatever their roots."""
    return (old.format == now.format and old.profile == now.profile
            and old.timeout == now.timeout and old.patterns == now.patterns
            and old.ignore == now.ignore and old.exceptions == now.exceptions
            and old.debt == now.debt and old.designs == now.designs)


def _base_unreadable(result: RatchetResult, ref: str, errors, explicit: bool,
                     base_root: Path | None = None, root: Path | None = None,
                     now: Config | None = None) -> None:
    """An unreadable earlier description is consensable with --base and a warning without."""
    prefix = str(base_root) + "/" if base_root is not None else ""
    cleaned = []
    for error in errors[:2]:
        file = error.file
        if prefix and file.startswith(prefix):
            file = file[len(prefix):]
        cleaned.append(f"{file}:{error.line}: {error.expected}")
    reason = "; ".join(cleaned)
    error = _unreadable(ref, reason or "the description is missing")
    if not result.resolved:
        result.resolved = _git_stdout(root, "rev-parse", "--verify", f"{ref}^{{commit}}")
    result.status = "unreadable-base"
    if not explicit:
        error.soft = True
    result.errors = [error]
    details = [f"unreadable base: {reason or 'the description is missing'}"]
    if now is None and root is not None:
        now, _ = config_read(root)
    if now is not None:
        details.append(_rules_detail(now))
    result.code = consent_code(result.resolved or ref, details)


def _fill_result(result: RatchetResult, base: Snapshot, now: Snapshot,
                 losses: list[Loss], root: Path,
                 affected: Iterable[str] = (),
                 weak: Iterable[Error] = ()) -> None:
    """Sort the losses, count the checks and compute the permission code."""
    if losses and not result.resolved:
        result.resolved = _git_stdout(root, "rev-parse", "--verify", f"{result.ref}^{{commit}}")
    result.losses = sorted(losses, key=lambda item: (item.file, item.line, item.detail))
    result.before = len(base.checks)
    result.after = len(now.checks)
    result.added = len(now.checks - base.checks)
    result.new_patterns = _new_patterns(base.config, now.config, now.names)
    result.notes = _new_pattern_notes(base, now)
    details = [loss.detail for loss in result.losses]
    for path in sorted(set(affected)):
        present = now.demands.get(path)
        if present is None:
            continue
        details.append(f"demands of {path}: " + " ; ".join(sorted(present)))
    details.append(_rules_detail(now.config))
    result.code = consent_code(result.resolved or result.ref or "", details)
    result.errors = [loss.error() for loss in result.losses]
    result.errors.extend(weak)
    if result.losses:
        result.errors.append(Error(
            ".lekalo14", 1, "permission",
            f"the permission code {result.code} for {_count(len(result.losses), 'lost check')}",
            "ask a person: put LEKALO14_CONSENT=<code> in the deploy settings",
            detail=result.code, category="patterns"))
    result.status = "lost" if result.losses else "ok"


def _code_moves(old_dir: Path, new_dir: Path) -> dict[str, str]:
    """Old code names that moved to a new folder, matched by file name or content."""
    old_files = code_under(old_dir)
    new_files = code_under(new_dir)
    moves: dict[str, str] = {}
    claimed: set[str] = set()
    for old in sorted(old_files):
        if old in new_files:
            continue
        leaf = old.rsplit("/", 1)[-1]
        candidates = [name for name in sorted(new_files)
                      if name not in old_files and name not in claimed
                      and name.rsplit("/", 1)[-1] == leaf]
        if len(candidates) == 1:
            moves[old] = candidates[0]
            claimed.add(candidates[0])
    for old in sorted(old_files):
        if old in new_files or old in moves:
            continue
        try:
            old_data = old_files[old].read_bytes()
        except OSError:
            continue
        candidates = []
        for name in sorted(new_files):
            if name in old_files or name in claimed:
                continue
            try:
                if new_files[name].read_bytes() == old_data:
                    candidates.append(name)
            except OSError:
                continue
        if len(candidates) == 1:
            moves[old] = candidates[0]
            claimed.add(candidates[0])
    return moves


def _with_code_moves(base: Snapshot,
                     code_moves: dict[str, dict[str, str]]) -> Snapshot:
    """The base snapshot with moved validator and helper file paths renamed."""
    path_map = moved_paths(code_moves)
    if not path_map:
        return base

    def move(path: str) -> str:
        return path_map.get(path, path)

    names = sorted(move(name) for name in base.names)
    hashes = {move(path): value for path, value in base.hashes.items()}
    checks = {(move(file), owner, req) for file, owner, req in base.checks}
    demands = {move(rel): items for rel, items in base.demands.items()}
    rules = {move(rel): items for rel, items in base.rule_demands.items()}
    owners = {move(rel): items for rel, items in base.owners.items()}
    return Snapshot(base.config, names, hashes, checks, demands, rules, owners)


def _with_validator_moves(base: Snapshot, moves: dict[str, str]) -> Snapshot:
    """The base snapshot with moved validator names changed to their new names."""
    config = base.config
    patterns = {}
    for name, pattern in config.patterns.items():
        later = dict(pattern)
        if pattern.get("validators"):
            asks = []
            for ask in pattern["validators"]:
                one = dict(ask)
                if one["name"] in moves:
                    one["name"] = moves[one["name"]]
                asks.append(one)
            later["validators"] = asks
        patterns[name] = later
    config = copy.copy(config)
    config.patterns = patterns
    config.pattern_list = [dict(patterns.get(item.get("name"), item))
                           for item in config.pattern_list]

    def rename(text: str) -> str:
        if not text.startswith("validator "):
            return text
        rest = text[len("validator "):]
        name, sep, tail = rest.partition(" ")
        if name in moves:
            return f"validator {moves[name]}" + (sep + tail if sep else "")
        return text

    checks = {(file, owner, rename(req)) for file, owner, req in base.checks}
    demands = {rel: frozenset(rename(item) for item in items)
               for rel, items in base.demands.items()}
    rules = {rel: frozenset(rename(item) for item in items)
             for rel, items in base.rule_demands.items()}
    return Snapshot(config, base.names, base.hashes, checks, demands, rules, base.owners)


def _content_targets(base: Snapshot, now: Snapshot) -> dict[str, str]:
    """A new path with the same content for each base path that is no longer there."""
    targets: dict[str, str] = {}
    claimed: set[str] = set()
    now_names = set(now.names)
    by_hash: dict[str, list[str]] = {}
    for candidate in sorted(now.names):
        if candidate in base.hashes or pattern_file(candidate):
            continue
        blob = now.hashes.get(candidate)
        if blob:
            by_hash.setdefault(blob, []).append(candidate)
    for file in sorted(base.names):
        if file in now_names or pattern_file(file):
            continue
        blob = base.hashes.get(file)
        if not blob:
            continue
        for candidate in by_hash.get(blob, []):
            if candidate in claimed:
                continue
            targets[file] = candidate
            claimed.add(candidate)
            break
    return targets


def _new_patterns(old: Config, now: Config, present: list[str]) -> list[tuple[str, int, bool]]:
    found = []
    for name, pattern in sorted(now.patterns.items()):
        if pattern.get("builtin") or name in old.patterns:
            continue
        count = sum(1 for rel in present
                    if any(owner == name for owner, _pattern, _captures
                           in matching_patterns(rel, now)))
        empty = not pattern.get("requirements") and not pattern.get("validators")
        found.append((name, count, empty))
    return found


def _new_pattern_notes(base: Snapshot, now: Snapshot) -> list[str]:
    """Notes for empty patterns that now give old unowned files a pattern."""
    notes = []
    for name, pattern in sorted(now.config.patterns.items()):
        if pattern.get("builtin"):
            continue
        if pattern.get("requirements") or pattern.get("validators"):
            continue
        covered = []
        for rel in now.names:
            if rel not in base.names or base.owners.get(rel, ()):
                continue
            if name in now.owners.get(rel, ()):
                covered.append(rel)
        if covered:
            notes.append(
                f"pattern {name} now covers files that had no pattern and demands "
                f"nothing: {', '.join(sorted(covered))}")
    return notes


def _unreadable(ref: str, reason: str) -> Error:
    return Error(".lekalo14", 1, "ratchet",
                 f"a readable description on {_short_ref(ref)} ({reason})",
                 "fix the description on the main branch")


PUT_BACK = "Keep the rule: put it back into .lekalo14/ and fix the files that break it."
MOST_SHOWN = 10


def _keep(change: list[str], broken: list[str]) -> tuple[str, list[str]]:
    """The first way with its example: the lines to put back and what to do in the files."""
    gone = [line[2:] for line in change if line.startswith("- ")]
    files = [line[len("BEFORE, "):-1] for line in change if line.startswith("BEFORE, ")]
    if len(files) == 1 and 0 < len(gone) <= MOST_SHOWN:
        end = change.index("") if "" in change else len(change)
        first = f"Keep the rule. Put the lines marked + back into {files[0]}:"
        fix = ["", *(f"   {'+' + line[1:] if line.startswith('- ') else line}"
                     for line in change[1:end]), ""]
    else:
        first, fix = "Keep the rules: put them back as in BEFORE below.", []
    if broken:
        many = sum(bool(line) and not line.endswith(":") for line in broken) > 1
        fix += [f"   Then fix the {'files' if many else 'file'}:", "",
                *(f"   {line}".rstrip() for line in broken), ""]
    return first, fix


def _keep_first(result) -> str:
    """The first way when code changed: name the validator or helper to put back."""
    if result.change:
        return PUT_BACK
    names = list(dict.fromkeys(
        f"{loss.kind} {Path(loss.file).stem}" for loss in result.losses
        if loss.kind in ("validator", "helper")))
    if not names:
        return PUT_BACK
    if len(names) == 1:
        return f"Keep the check: put the old {names[0]} back."
    return "Keep the check: put the old " + ", ".join(names[:-1]) + f" and {names[-1]} back."


def ways(first: str, code: str, command: str | None = None,
         change: list[str] | None = None, broken: list[str] | None = None) -> list[str]:
    """The two ways out of a lost rule; the line with the code can be copied as it is."""
    run = (f"LEKALO14_CONSENT={code} {_one_line(command)}" if command
           else f"export LEKALO14_CONSENT={code}")
    then = "continues the deploy:" if command else "lets the next start of the deploy pass:"
    fix: list[str] = []
    if change:
        if first == PUT_BACK:
            first, fix = _keep(change, broken or [])
        head = "ATTENTION! This deploy changes the rules in the code of the project. There are two ways:"
        second = ["2. Change the rules for good: a person runs the command below on the server.",
                  f"   It accepts the new rules and {then}", "",
                  *(f"   {line}".rstrip() for line in change), "",
                  "   The command that accepts these changes:"]
        after = ["   From then on the rules are as in AFTER, and nobody will be asked about it again."]
    else:
        head = "ATTENTION! This deploy loses a check for good. There are two ways:"
        if first == PUT_BACK:  # the rules are the same: a file is gone or moved
            first = "Keep the check: put back the file that was deleted or moved."
        second = ["2. Agree to lose it: a person runs this command on the server.",
                  f"   It accepts the loss and {then}"]
        after = ["   From then on nobody will be asked about it again."]
    return [_one_line(line) for line in
            [head, "", f"1. {first}", *fix, *second, "", f"   {run}", "", *after,
             "   The code fits only this change; any later change of .lekalo14/ needs a new one."]]


def warning_text(result: RatchetResult, stopped: bool = False,
                 may_differ: bool = False) -> str:
    """The warning or error text a person reads before starting a deploy."""
    first = "the deploy is stopped" if stopped else "the deploy will not pass"
    lines = [f"{first}: the rules became softer than at the last deploy ({_short_ref(result.ref)})."]
    for loss in result.losses:
        lines.append(f"  {loss.detail}")
    for note in result.notes:
        lines.append(f"  {note}")
    lines.extend(f"  {line}".rstrip() for line in ways(_keep_first(result), result.code,
                                          change=result.change, broken=result.broken))
    if may_differ:
        lines.append(f"This check compared with {_short_ref(result.ref)}; the deploy decides by its own base.")
    return "\n".join(_one_line(line) for line in lines)


def unreadable_warning(result: RatchetResult, stopped: bool = False,
                       provided: str | None = None) -> str:
    """The warning when the earlier description cannot be read; with --base it stops."""
    reason = result.errors[0].expected if result.errors else "the description is missing"
    first = "the deploy is stopped" if stopped else "the deploy will not pass"
    lines = [f"{first}: the earlier description at {_short_ref(result.ref)} cannot be read.",
             f"  {reason}"]
    if stopped:
        if provided:
            lines.append(f"  The permission code you gave is {provided}; this change needs {result.code}.")
        lines.extend(f"  {line}".rstrip() for line in
                     ways("Fix the earlier description on the base branch.", result.code))
    else:
        lines.append("Ask a person to fix the earlier description; the deploy decides by its own base.")
    return "\n".join(_one_line(line) for line in lines)


def _base_ref(root: Path) -> str | None:
    """The description before this work, in the order of the contract."""
    if not _inside_work_tree(root) or not _lekalo14_known(root):
        return None
    for candidate in _remote_defaults(root):
        if _commit_exists(root, candidate):
            return candidate
    if _current_branch(root) not in ("main", "master"):
        for candidate in ("main", "master"):
            if _commit_exists(root, candidate):
                return candidate
    return _previous_description(root)


def _inside_work_tree(root: Path) -> bool:
    """Whether git sees this folder inside a work tree, subfolder included."""
    return _git_stdout(root, "rev-parse", "--is-inside-work-tree") == "true"


def _lekalo14_known(root: Path) -> bool:
    """Whether this folder's .lekalo14 is or was known to git: listed now, or in history."""
    return bool(_git_stdout(root, "ls-files", "--cached", "--others",
                            "--exclude-standard", "--", ".lekalo14")
                or _git_stdout(root, "log", "-n", "1", "--format=%H", "--", ".lekalo14"))


def _remote_defaults(root: Path) -> list[str]:
    out = _git_stdout(root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    return ([out] if out else []) + ["origin/main", "origin/master"]


def _current_branch(root: Path) -> str:
    return _git_stdout(root, "symbolic-ref", "-q", "--short", "HEAD")


def _commit_exists(root: Path, ref: str) -> bool:
    return bool(_git_stdout(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"))


def _git_stdout(root: Path, *args: str) -> str:
    try:
        out = git_run(root, *args)
    except OSError:
        return ""
    return out.stdout.decode().strip() if out.returncode == 0 else ""


def _previous_description(root: Path) -> str | None:
    try:
        status = git_run(root, "status", "--porcelain", "--", ".lekalo14")
        if status.returncode == 0 and status.stdout.strip():
            return _git_stdout(root, "rev-parse", "--verify", "HEAD") or None
        log = git_run(root, "log", "-n", "1", "--format=%H", "--", ".lekalo14")
    except OSError:
        return None
    if log.returncode != 0 or not log.stdout.strip():
        return None
    last = log.stdout.decode().strip().splitlines()[0]
    parent = _git_stdout(root, "rev-parse", "--verify", "--quiet", f"{last}^")
    return parent or last


def _count(count: int, noun: str) -> str:
    """A number and its noun: the singular for one, the plural otherwise."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _short_ref(ref: str | None) -> str:
    """A commit shown by its first 12 characters; any other ref stays as it is."""
    if ref and len(ref) == 40 and all(char in "0123456789abcdef" for char in ref):
        return ref[:12]
    return ref or ""
