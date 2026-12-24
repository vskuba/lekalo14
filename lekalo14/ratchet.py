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
from .config import Config, _code_hash, bad_literal, bad_rest, config_read
from .design import design_errors, design_facts, design_losses, grouped
from .files import (_contentless_paths, files_file_write, git_env, git_run,
                    list_files, matching_patterns)
from .modules import helper_users
from .read import Error, _text_of_bytes
from .view import Cache, cache_hash, cache_text, code_files, internal_parts


@dataclass
class Loss:
    """One check that became softer, with the words and the Fix a person reads."""

    file: str
    line: int
    detail: str
    fix: str
    kind: str = ""

    def error(self) -> Error:
        return Error(self.file, self.line, "ratchet", self.detail, self.fix,
                     detail=self.detail, category="patterns")


@dataclass
class Snapshot:
    """One side of the comparison: description, names, hashes, checks and demands."""

    config: Config
    names: list[str]
    hashes: dict[str, str]
    checks: set[tuple[str, str, str]]
    demands: dict[str, frozenset[str]] = field(default_factory=dict)
    rule_demands: dict[str, frozenset[str]] = field(default_factory=dict)
    owners: dict[str, tuple[str, ...]] = field(default_factory=dict)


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
        _compare(root, ref, base_root, base_names, tree, result, base is not None,
                 config=config, names=names, cache=cache,
                 base_contentless=base_contentless)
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
        if _pattern_file(rel) and rel != ".lekalo14/patterns.yaml":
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
                    line = lines[id(req)] = _req_string(req)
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
                    rule = _ask_string(ask)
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


def _pattern_file(rel: str) -> bool:
    """Whether a path is a pattern file rather than a checked project file."""
    return (rel.startswith(".lekalo14/") and rel.endswith(".yaml")
            and rel not in {".lekalo14/project.yaml", ".lekalo14/exceptions.yaml",
                            ".lekalo14/debt.yaml"})


def _req_string(req: dict) -> str:
    """One demanded or forbidden line as its kind, place and text."""
    return f"{'not_contain' if req['never'] else 'contain'} {req['place']}:{req['gap'].raw}"


def _ask_string(ask: dict) -> str:
    """One validator demand as its name and sorted arguments."""
    parts = [f"validator {ask['name']}"]
    for setting, value in sorted(ask["settings"].items()):
        parts.append(f"{setting}={value}")
    return " ".join(parts)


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
    """One cat-file of the base tree: names, blob hashes, links and .lekalo14 bytes."""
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
        _walk_tree(reader, f"{first[0]}^{{tree}}", "", names, tree, modes, links, configs)
        contentless = _base_contentless(reader, tree, modes)
        return first[0], sorted(names), tree, sorted(links), configs, contentless
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    finally:
        reader.close()


def _walk_tree(reader: _CatFile, tree_sha: str, prefix: str,
               names: list[str], tree: dict[str, str], modes: dict[str, str],
               links: list[str], configs: dict[str, bytes]) -> None:
    """Walk one tree object, collecting names, modes, blob hashes and .lekalo14 bytes."""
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
            _walk_tree(reader, sha, rel + "/", names, tree, modes, links, configs)
        else:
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
    """The base paths whose content cannot be read: links without a file and submodules."""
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


def _compare(root: Path, ref: str, base_root: Path, base_names: list[str],
             tree: dict[str, str], result: RatchetResult, explicit: bool,
             config: Config | None = None, names: list[str] | None = None,
             cache=None, base_contentless: Iterable[str] = ()) -> None:
    """Read both descriptions, compare their checks and fill the result."""
    old, old_errors = config_read(base_root)
    if old_errors or old is None:
        _base_unreadable(result, ref, old_errors, explicit, base_root, root,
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
    base_empty = set(base_contentless)
    if present == base_names and present_empty == base_empty \
            and _same_description(old, now):
        present_state = base_state = _list_state(now, present, without_content=present_empty)
    else:
        base_state = _list_state(old, base_names, without_content=base_empty)
        present_state = _list_state(now, present, without_content=present_empty)
    base = Snapshot(old, base_names, tree, *base_state)
    hashes = {name: cache_hash(cache, root, name) for name in present if name not in present_empty}
    now_snapshot = Snapshot(now, present, hashes, *present_state)
    code_moves = {kind: _code_moves(base.config.folder / kind,
                                    now.root / ".lekalo14" / kind)
                  for kind in ("validators", "helpers")}
    base = _with_code_moves(base, code_moves)
    base = _with_validator_moves(base, code_moves["validators"])
    losses, affected, weak = _losses(base, now_snapshot, code_moves, cache)
    _fill_result(result, base, now_snapshot, losses, root, affected, weak)
    if losses:
        touched = {file for file, _owner, _line in base_state[0] - present_state[0]}
        touched |= set(present) - set(base_names)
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
        result.resolved = _git_stdout(root, "rev-parse", "--verify", f"{result.ref or ""}^{{commit}}")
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
    old_files = _code_under(old_dir)
    new_files = _code_under(new_dir)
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


def _code_under(folder: Path) -> dict[str, Path]:
    """Every .py file under a code folder, by its relative name without .py."""
    found: dict[str, Path] = {}
    for path in code_files(folder):
        found[path.relative_to(folder).with_suffix("").as_posix()] = path
    return found


def _moved_paths(code_moves: dict[str, dict[str, str]]) -> dict[str, str]:
    """The old and the new path of every validator and helper that moved."""
    return {f".lekalo14/{kind}/{old}.py": f".lekalo14/{kind}/{new}.py"
            for kind, moves in code_moves.items() for old, new in moves.items()}


def _with_code_moves(base: Snapshot,
                     code_moves: dict[str, dict[str, str]]) -> Snapshot:
    """The base snapshot with moved validator and helper file paths renamed."""
    path_map = _moved_paths(code_moves)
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


def _helper_import_text(text: str, moves: dict[str, str]) -> str:
    """Validator text with helper import paths rewritten to the moved helper names."""
    for old, new in sorted(moves.items(), key=lambda pair: -len(pair[0])):
        old_dot = old.replace("/", ".")
        new_dot = new.replace("/", ".")
        text = text.replace(f"helpers.{old_dot}", f"helpers.{new_dot}")
        if "/" not in old and "/" in new:
            folder = new.rsplit("/", 1)[0].replace("/", ".")
            text = text.replace(f"from ..helpers import {old}",
                                f"from ..helpers.{folder} import {old}")
    return text


def _losses(base: Snapshot, now: Snapshot,
            code_moves: dict[str, dict[str, str]], cache=None):
    """Every demand a file had at the base and no longer has, plus moved files."""
    affected: set[str] = set()
    losses: list[Loss] = []
    weak: list[Error] = []
    targets: dict[str, str] = {}
    if not (base.names == now.names
            and base.rule_demands == now.rule_demands
            and base.demands == now.demands
            and base.owners == now.owners):
        targets = _content_targets(base, now) | _moved_paths(code_moves)
        now_names = set(now.names)
        lost: list[tuple[str, str, str]] = []
        owner_lost: dict[str, list[str]] = {}
        moves: list[tuple[str, str, str, bool]] = []
        for file in sorted(base.names):
            if _pattern_file(file):
                continue
            base_rules = base.rule_demands.get(file, frozenset())
            base_full = base.demands.get(file, frozenset())
            base_owners = base.owners.get(file, ())
            target = file if file in now_names else targets.get(file)
            if target is None:
                for req in sorted(base_rules):
                    lost.append((file, _req_owner(file, req, base.config), req))
                if not base_rules:
                    for old in base_owners:
                        owner_lost.setdefault(old, []).append(file)
                continue
            now_rules = now.rule_demands.get(target, frozenset())
            now_full = now.demands.get(target, frozenset())
            now_owners = now.owners.get(target, ())
            missing = [old for old in base_owners if old not in now_owners]
            added = [new for new in now_owners if new not in base_owners]
            moved = bool(missing and (added or now_owners))
            lost_here = sorted(base_rules - now_rules)
            for req in lost_here:
                owner = "" if moved else _req_owner(file, req, base.config)
                lost.append((target, owner, req))
            if moved:
                new_names = added or [new for new in now_owners if new not in missing]
                moves.append((target, ", ".join(missing), ", ".join(new_names),
                              not lost_here))
            elif missing:
                for old in missing:
                    owner_lost.setdefault(old, []).append(target)
            if moved or (base_full - now_full):
                affected.add(target)
        losses = _group_losses(lost, now)
        losses.extend(_move_losses(moves, now))
        for pattern, files in sorted(owner_lost.items()):
            losses.append(_check_loss_group(pattern, "owner", sorted(files), now))
    losses.extend(_pattern_losses(base, now, targets))
    extra, weak = _extra_losses(base.config, now.config, code_moves, cache)
    losses.extend(extra)
    _mark_extra_affected(extra, now, affected)
    return losses, affected, weak


def _content_targets(base: Snapshot, now: Snapshot) -> dict[str, str]:
    """A new path with the same content for each base path that is no longer there."""
    targets: dict[str, str] = {}
    claimed: set[str] = set()
    now_names = set(now.names)
    by_hash: dict[str, list[str]] = {}
    for candidate in sorted(now.names):
        if candidate in base.hashes or _pattern_file(candidate):
            continue
        blob = now.hashes.get(candidate)
        if blob:
            by_hash.setdefault(blob, []).append(candidate)
    for file in sorted(base.names):
        if file in now_names or _pattern_file(file):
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


def _req_owner(file: str, requirement: str, config: Config) -> str:
    """The pattern that asked one requirement of a base file."""
    for owner, pattern, _captures in matching_patterns(file, config):
        for req in pattern.get("requirements", []):
            if _req_string(req) == requirement:
                return owner
        for ask in pattern.get("validators", []):
            if _ask_string(ask) == requirement:
                return owner
    return "?"


def _ask_name(requirement: str) -> str:
    """The validator name inside one validator demand string."""
    parts = requirement.split()
    return parts[1] if len(parts) > 1 else ""


def _move_losses(entries: list[tuple[str, str, str, bool]], now: Snapshot) -> list[Loss]:
    """One line per owner change, grouped over files that changed the same way."""
    groups: dict[tuple[str, str, bool], list[str]] = {}
    for file, old, new, kept in entries:
        groups.setdefault((old, new, kept), []).append(file)
    return [_move_loss(old, new, sorted(files), kept, now)
            for (old, new, kept), files in sorted(groups.items())]


def _move_loss(old: str, new: str, files: list[str], kept: bool, now: Snapshot) -> Loss:
    """The line for files whose owner changed while the demands stayed or shrank."""
    return Loss(files[0], 1, f"{_which(files, now)[0]}: moved from pattern {old} to {new}"
                             f"{', every demand kept' if kept else ''}",
                "put the rule back, or ask a person to consent")


def _mark_extra_affected(extra: list[Loss], now: Snapshot,
                         affected: set[str]) -> None:
    """Files touched by a changed validator, helper, exception or debt."""
    for loss in extra:
        if loss.kind == "validator":
            name = loss.file
            prefix = ".lekalo14/validators/"
            if name.startswith(prefix) and name.endswith(".py"):
                name = name[len(prefix):-3]
            for rel, reqs in now.rule_demands.items():
                if any(_ask_name(req) == name for req in reqs):
                    affected.add(rel)
        elif loss.kind == "helper":
            for rel, reqs in now.rule_demands.items():
                if any(req.startswith("validator ") for req in reqs):
                    affected.add(rel)
        elif not loss.file.startswith(".lekalo14/") and loss.file in now.demands:
            affected.add(loss.file)


def _group_losses(lost: list[tuple[str, str, str]], now: Snapshot) -> list[Loss]:
    """Group one lost demand over many files into one junior-readable line."""
    groups: dict[tuple[str, str], list[str]] = {}
    for file, pattern, requirement in lost:
        groups.setdefault((pattern, requirement), []).append(file)
    return [_check_loss_group(pattern, requirement, sorted(files), now)
            for (pattern, requirement), files in sorted(groups.items())]


def _check_loss_group(pattern: str, requirement: str, files: list[str],
                      now: Snapshot) -> Loss:
    """One human line for one requirement lost on one or many files."""
    if requirement == "owner":
        detail = _owner_loss(pattern, files, now)
    else:
        detail = _rule_loss(pattern, requirement, files, now)
    return Loss(files[0], 1, detail,
                "put the rule back, or ask a person to consent")


def _which(files: list[str], now: Snapshot) -> tuple[str, bool]:
    """How a loss names its files, and whether all of them are deleted."""
    gone = all(file not in now.names for file in files)
    if len(files) == 1:
        return files[0] + " is deleted" * gone, gone
    return f"{len(files)} files ({', '.join(files[:3])})" + " are deleted" * gone, gone


def _owner_loss(pattern: str, files: list[str], now: Snapshot) -> str:
    """The line for files that are no longer owned by a pattern."""
    it = "it" if len(files) == 1 else "them"
    return f"{_which(files, now)[0]}: owner pattern {pattern} no longer checks {it}"


def _rule_loss(pattern: str, requirement: str, files: list[str], now: Snapshot) -> str:
    """The line for a contain, not_contain or validator lost on files."""
    kind, _sep, rest = requirement.partition(" ")
    if kind == "validator":
        what, where = f"validator {rest} is no longer run", ""
    else:
        place, _colon, raw = rest.partition(":")
        where = {"comment": " in its comments", "code": " in its code", "text": " in its text",
                 "anywhere": " anywhere in the file"}[place]
        what = f'"{raw}" is no longer {"forbidden" if kind == "not_contain" else "checked"}'
    which, gone = _which(files, now)
    if gone:
        return f"{which}: {what}"
    return f"{which}: {what}{where}" + (f" (pattern {pattern})" if pattern else "")


def _rename_exact(raw: str, pattern: str, base: Snapshot, now: Snapshot,
                  targets: dict[str, str]) -> bool:
    """A literal files path changed only because the same file got a new name."""
    if any(ch in raw for ch in "*{") or raw in now.names:
        return False
    target = targets.get(raw)
    if target is None:
        return False
    checks = [item for item in base.checks if item[0] == raw and item[1] == pattern]
    if not checks:
        return False
    return all((target, pattern, requirement) in now.checks
               for _file, _pattern, requirement in checks)


def _pattern_losses(base: Snapshot, now: Snapshot,
                    targets: dict[str, str]) -> list[Loss]:
    """Losses that belong to a pattern itself, not to one file check."""
    losses: list[Loss] = []
    for name, pattern in sorted(base.config.patterns.items()):
        if pattern.get("builtin"):
            continue
        later = now.config.patterns.get(name)
        if later is None:
            losses.append(Loss(pattern["file"], pattern["line"],
                               f"pattern {name} is gone",
                               "put the pattern back, or ask a person to consent"))
            continue
        losses.extend(_files_losses(name, pattern, later, base, now, targets))
        losses.extend(_except_losses(name, pattern, later))
        losses.extend(_requirement_losses(name, pattern, later, base))
        losses.extend(_validator_losses(name, pattern, later, base))
    return losses


def _files_losses(name: str, pattern: dict, later: dict, base: Snapshot,
                  now: Snapshot, targets: dict[str, str]) -> list[Loss]:
    """Files paths that disappeared or became narrower."""
    losses: list[Loss] = []
    before = {gap.raw for gap in pattern.get("files", [])}
    after = {gap.raw for gap in later.get("files", [])}
    for raw in sorted(before - after):
        if _rename_exact(raw, name, base, now, targets):
            continue
        if _raw_covered(raw, later):
            continue
        losses.append(Loss(later["file"], later["line"],
                           f"pattern {name}: files {raw} is gone",
                           f"put {raw!r} back under files, or ask a person to consent"))
    return losses


def _except_losses(name: str, pattern: dict, later: dict) -> list[Loss]:
    """New except paths take files out of the pattern."""
    losses: list[Loss] = []
    before = {gap.raw for gap in pattern.get("except", [])}
    after = {gap.raw for gap in later.get("except", [])}
    for raw in sorted(after - before):
        losses.append(Loss(later["file"], later["line"],
                           f"pattern {name}: except {raw} is wider",
                           f"remove {raw!r} from except, or ask a person to consent"))
    return losses


def _requirement_losses(name: str, pattern: dict, later: dict, base: Snapshot) -> list[Loss]:
    """A contain or not_contain line lost from a pattern with no files left."""
    kept = {_req_string(req) for req in later.get("requirements", [])}
    lost = {_req_string(req): req for req in pattern.get("requirements", [])}
    return [Loss(later["file"], later["line"], f"pattern {name}: lost {line}",
                 f"put {req['gap'].raw!r} back under {req['place']}: {line.split()[0]}, "
                 "or ask a person to consent")
            for line, req in lost.items()
            if line not in kept and not any(check[1:] == (name, line) for check in base.checks)]


def _validator_losses(name: str, pattern: dict, later: dict, base: Snapshot) -> list[Loss]:
    """A validator removed from a pattern with no files left."""
    losses: list[Loss] = []
    for ask in pattern.get("validators", []):
        if ask in later.get("validators", []):
            continue
        if any(check[1:] == (name, f"validator {ask['name']}") for check in base.checks):
            continue
        losses.append(Loss(later["file"], later["line"],
                           f"pattern {name}: validator {ask['name']} is no longer run",
                           f"put {ask['name']!r} back in validators, or ask a person to consent"))
    return losses


def _raw_covered(raw: str, later: dict) -> bool:
    """Whether the new files paths of a pattern cover every path the old raw allowed."""
    new = later.get("files", [])
    return bool(new) and all(any(gap.match(sample) is not None for gap in new)
                             for sample in _path_samples(raw))


def _path_samples(raw: str) -> list[str]:
    """A few concrete paths a path pattern allows, enough to tell widening from narrowing."""
    found = [""]
    for segment in raw.split("/"):
        if segment == "**":
            choices = [[], ["x"], ["a", "b"]]
        else:
            variants = [segment]
            if "*" in segment or "{" in segment:
                made = []
                for value in ("x", "y"):
                    one = segment.replace("*", value)
                    one = one.replace("{name?}", value).replace("{name}", value)
                    if "{" not in one and one not in made:
                        made.append(one)
                variants = made or variants
            choices = [[one] for one in variants]
        next_found = []
        for head in found:
            for choice in choices:
                piece = "/".join(choice)
                if not piece:
                    next_found.append(head)
                elif not head:
                    next_found.append(piece)
                else:
                    next_found.append(head + "/" + piece)
        found = next_found[:64]
    return [item for item in found if item]


def _extra_losses(old: Config, now: Config,
                  code_moves: dict[str, dict[str, str]], cache=None):
    """Losses in validators, helpers, exceptions, debt, ignore, format and profile."""
    losses, weak = [], []
    for kind, label in (("validators", "validator"), ("helpers", "helper")):
        one_losses, one_weak = _code_file_losses(old.folder, now.root, kind, label, cache,
                                                 now.timeout, code_moves)
        losses.extend(one_losses)
        weak.extend(one_weak)
    weak = list({(error.file, error.line, error.name, error.expected): error for error in weak}.values())
    losses.extend(_exception_losses(old, now))
    losses.extend(_debt_losses(old, now))
    losses.extend(_ignore_losses(old, now))
    losses.extend(_setting_losses(old, now))
    losses.extend(_design_losses(old, now))
    return losses, weak


def _code_file_losses(old_folder: Path, now_root: Path, kind: str,
                      label: str, cache, timeout: int,
                      code_moves: dict[str, dict[str, str]]):
    """Validators and helpers use one block: gone or changed text is a loss."""
    losses: list[Loss] = []
    weak: list[Error] = []
    old_dir = old_folder / kind
    new_dir = now_root / ".lekalo14" / kind
    old_files = _code_under(old_dir)
    new_files = _code_under(new_dir)
    moves = code_moves[kind]
    for old_id, path in sorted(old_files.items()):
        old_text = path.read_text(encoding="utf-8")
        new_id = old_id if old_id in new_files else moves.get(old_id)
        if new_id is None:
            losses.append(Loss(f".lekalo14/{kind}/{old_id}.py", 1,
                               f"{label} {old_id} is gone (old {_fingerprint(old_text)})",
                               f"put the old {label} back, or ask a person to consent",
                               kind=label))
            continue
        new_text = cache_text(cache, now_root, f".lekalo14/{kind}/{new_id}.py")[0] or ""
        if old_text == new_text or kind == "validators" \
                and _helper_import_text(old_text, code_moves["helpers"]) == new_text:
            continue
        users = [old_id] if kind == "validators" else helper_users(
            old_folder.parent, old_id, sorted(_code_under(old_folder / "validators")))
        tested, weak_here = _probe_users(users, old_folder, now_root, timeout, cache,
                                         code_moves["validators"])
        weak.extend(weak_here)
        if kind == "validators" and old_id == new_id \
                and _samples_added_only(old_text, new_text) and not weak_here:
            continue
        shown = old_id if old_id == new_id else f"{old_id} -> {new_id}"
        detail = (f"{label} {shown} text changed "
                  f"(old {_fingerprint(old_text)}, new {_fingerprint(new_text)})")
        if tested and not weak_here:
            detail += "; every old bad example is still caught"
        losses.append(Loss(f".lekalo14/{kind}/{new_id}.py", 1, detail,
                           f"put the old {label} back, or ask a person to consent",
                           kind=label))
    return losses, weak


def _probe_users(users: list[str], old_folder: Path, now_root: Path, timeout: int, cache,
                 moves: dict[str, str]) -> tuple[int, list[Error]]:
    """Ask the present validators about their old bad examples: how many had some, and the errors."""
    from .runner import _probe_old_samples
    tested, weak = 0, []
    for user in users:
        new_user = moves.get(user, user)
        old_file = old_folder / "validators" / f"{user}.py"
        if not old_file.is_file() \
                or not (now_root / ".lekalo14" / "validators" / f"{new_user}.py").is_file():
            continue
        samples, _error, _line = bad_literal(old_file.read_text(encoding="utf-8"))
        if samples:
            tested += 1
            weak.extend(_probe_old_samples(now_root, new_user, samples, timeout,
                                           isolation=cache.isolation))
    return tested, weak


def _samples_added_only(old_text: str, new_text: str) -> bool:
    """True when only BAD gained samples and the rest of the validator is unchanged."""
    old_samples, old_error, _ = bad_literal(old_text)
    new_samples, new_error, _ = bad_literal(new_text)
    if old_error is not None or new_error is not None:
        return False
    if bad_rest(old_text) != bad_rest(new_text):
        return False
    if len(new_samples) < len(old_samples):
        return False
    position = 0
    for sample in new_samples:
        if position < len(old_samples) and sample == old_samples[position]:
            position += 1
    return position == len(old_samples)


def _exception_losses(old: Config, now: Config) -> list[Loss]:
    """A new exception permits an error that was not permitted before."""
    losses: list[Loss] = []
    for file, entries in now.exceptions.items():
        before = old.exceptions.get(file, {})
        for name, (_why, line) in entries.items():
            if name not in before:
                losses.append(Loss(file, line, f"exception {file}: {name} is new",
                                   "remove the exception, or ask a person to consent"))
    return losses


def _debt_losses(old: Config, now: Config) -> list[Loss]:
    """Debt that grew or changed its value is a new permission."""
    losses: list[Loss] = []
    for file, entries in now.debt.items():
        before = old.debt.get(file, {})
        for name, (value, line) in entries.items():
            if before.get(name, (None,))[0] != value:
                losses.append(Loss(file, line, f"debt {file}: {name}: {value} grew",
                                   "repair the error, or ask a person to consent"))
    return losses


def _ignore_losses(old: Config, now: Config) -> list[Loss]:
    """A new ignore path takes files out of every pattern."""
    losses: list[Loss] = []
    for entry in now.ignore:
        if not any(entry["files"] == old_entry["files"] for old_entry in old.ignore):
            for gap in entry["files"]:
                losses.append(Loss(".lekalo14/project.yaml", entry["line"],
                                   f"ignore {gap.raw} is new",
                                   "remove the ignore, or ask a person to consent"))
    return losses


def _setting_losses(old: Config, now: Config) -> list[Loss]:
    """A lower format or a softer profile is a loss of the description itself."""
    losses: list[Loss] = []
    if now.format < old.format:
        losses.append(Loss(".lekalo14/project.yaml", 1,
                           f"format {old.format} -> {now.format} is lower",
                           "raise format back, or ask a person to consent"))
    if old.profile == "strict" and now.profile == "soft":
        losses.append(Loss(".lekalo14/project.yaml", 1,
                           "profile strict -> soft is softer",
                           "put profile: strict back, or ask a person to consent"))
    return losses


def _design_losses(old: Config, now: Config) -> list[Loss]:
    """A design pattern that demands less than before."""
    return [Loss(file, line, detail,
                 "put the line back, or ask a person to consent")
            for file, line, detail in design_losses(old.designs, now.designs)]


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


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
    if not (root / ".git").exists():
        return None
    for candidate in _remote_defaults(root):
        if _commit_exists(root, candidate):
            return candidate
    if _current_branch(root) not in ("main", "master"):
        for candidate in ("main", "master"):
            if _commit_exists(root, candidate):
                return candidate
    return _previous_description(root)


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
