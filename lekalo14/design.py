"""Design patterns: which files stand together and how many of each."""
from __future__ import annotations

import difflib
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .colour import _one_line
from .gaps import GAP
from .kinds import CUSTOM, PURPOSE, kind_roles
from .read import Error, YList, YMap

DESIGN_FILE = ".lekalo14/design_patterns.yaml"
_NAME = re.compile(r"[a-z][a-z0-9_]*")
_ROLE = re.compile(r"([a-z][a-z0-9_]*)([+?*]?)")


@dataclass
class Role:
    """One item of the list: the names, how many files, and what they are in the known pattern."""

    names: tuple[str, ...]
    mark: str
    title: str = field(default="", compare=False)


@dataclass
class Design:
    """One design pattern; `key` holds the gaps all its roles share, one copy per value."""

    name: str
    description: str
    file: str = field(compare=False)
    line: int = field(compare=False)
    kind: str = field(default="", compare=False)
    kind_line: int = field(default=0, compare=False)
    roles: list[Role] = field(default_factory=list)
    key: tuple[str, ...] = ()


def read_designs(entries, patterns: dict[str, dict], errors: list[Error]) -> dict[str, Design]:
    """The design patterns of the YAML entries (name, body, file, line)."""
    designs: dict[str, Design] = {}
    lines: list[tuple[Design, int, tuple[str, ...]]] = []
    for name, body, file, line in entries:
        def wrong(text: str, at: int = line, file=file, name=name) -> None:
            errors.append(Error(file, at, name, text, "", raw=True))
        if not _NAME.fullmatch(name) or name in patterns or name in designs:
            wrong(f"'{name}' cannot name a design pattern: take letters a-z, digits, _ "
                  "and a name that no pattern and no other design pattern has")
            continue
        if not isinstance(body, YMap) or set(body) - {"kind"} != {"description", "patterns"} \
                or not str(body["description"] or "").strip() \
                or not isinstance(body["patterns"], YList) or not body["patterns"]:
            wrong(f"{name} needs a description, a kind and a list of patterns, and nothing else")
            continue
        design = designs[name] = Design(name, str(body["description"]), file, line)
        if "kind" in body:
            design.kind, design.kind_line = str(body["kind"] or "").strip(), body.key_lines.get("kind", line)
        for item in body["patterns"]:
            at = getattr(item, "line", line)
            title = ""
            if isinstance(item, YMap) and len(item) == 1:
                (item, title), = item.items()
                title = str(title or "").strip()
                if not _role_fits(design.kind, title):
                    wrong(_role_words(design.kind, title, item), at)
            parts = [_ROLE.fullmatch(part.strip()) for part in str(item).split("|")]
            if None in parts or len(parts) > 1 and any(part[2] for part in parts):
                wrong(f"'{item}' cannot stand in the list: write name, name+, name?, name* or name | name", at)
                continue
            role = Role(tuple(part[1] for part in parts), "|" if len(parts) > 1 else parts[0][2], title)
            design.roles.append(role)
            lines.append((design, at, role.names))
        written = [one for role in design.roles for one in role.names]
        if len(written) != len(set(written)):
            wrong(f"{name} names a pattern twice: keep one of them")
    for design, at, names in lines:
        for one in names:
            if one not in designs and (one not in patterns or patterns[one].get("builtin")):
                errors.append(Error(design.file, at, design.name,
                                    f"{one} is no pattern of patterns.yaml and no design pattern: "
                                    "add it or correct the name", "", raw=True))
    if not errors:
        for design in designs.values():
            if _inside(design.name, designs, set()):
                errors.append(Error(design.file, design.line, design.name,
                                    f"{design.name} contains itself: take one of the names out", "", raw=True))
    if not errors:
        for design in designs.values():
            shared = [set.intersection(*(set(gap.names) for gap in patterns[leaf]["files"]))
                      for leaf in _leaves(design.name, designs)]
            design.key = tuple(sorted(set.intersection(*shared)))
    return designs


def _role_fits(kind: str, title: str) -> bool:
    """Whether the known pattern has this role; an unknown kind has an error of its own."""
    return title in kind_roles(kind) if kind in PURPOSE else bool(title)


def _role_words(kind: str, title: str, item: str) -> str:
    """What to write instead of a role the known pattern does not have."""
    if kind == CUSTOM:
        return f"'{title}' is no role: {CUSTOM} follows no known pattern, so nobody named its roles; write - {item}"
    return f"'{title}' is no role of {kind}: write {' or '.join(kind_roles(kind)) or 'a role'}, or only - {item}"


def _inside(name: str, designs: dict[str, Design], above: set[str]) -> bool:
    """Whether a design pattern holds itself through its roles."""
    if name in above:
        return True
    return name in designs and any(_inside(one, designs, above | {name})
                                   for role in designs[name].roles for one in role.names)


def _leaves(name: str, designs: dict[str, Design]) -> set[str]:
    """The file patterns behind one name; a design pattern stands for all of its own."""
    if name not in designs:
        return {name}
    return {leaf for role in designs[name].roles for one in role.names
            for leaf in _leaves(one, designs)}


def design_errors(infos, config) -> list[Error]:
    """Every file that is missing or stands too often in a copy of a design pattern."""
    designs = config.designs
    if not designs:
        return []
    files: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for info in infos:
        for name, captures in info.matches:
            files[name].append((info.path, captures))
    return [error for design in designs.values() for error in _count_errors(design, files, config)]


def kind_errors(config) -> list[Error]:
    """Every design pattern that does not say which known pattern it is."""
    errors = []
    for design in config.designs.values():
        if design.kind in PURPOSE:
            continue
        near = difflib.get_close_matches(design.kind, PURPOSE, 1, 0.75)
        said = f"'{design.kind}' is no known pattern" if design.kind else f"{design.name} has no kind"
        errors.append(Error(design.file, design.kind_line or design.line, "kind",
                            f"{said}: write kind: {near[0] if near else CUSTOM}"
                            + ("" if near else ", or the known pattern it follows") + "; the list: github.com/vskuba/lekalo14/blob/master/docs/design_pattern_kinds.md",
                            "", raw=True))
    return errors


def _copies(design: Design, files, designs) -> set[tuple[str, ...]]:
    """The copies of one design pattern: every value of its key that some file has."""
    return {tuple(captures[one] for one in design.key)
            for leaf in _leaves(design.name, designs) for _path, captures in files.get(leaf, ())}


def _by_copy(name: str, key, files, designs) -> dict[tuple[str, ...], list[str]]:
    """The files of a pattern, or the copies of a design pattern inside, by the copy they stand in."""
    rows = files.get(name, ())
    if name in designs:
        inner = designs[name]
        rows = [(str(values), dict(zip(inner.key, values)))
                for values in sorted(_copies(inner, files, designs))]
    found: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for path, captures in rows:
        found[tuple(captures[one] for one in key)].append(path)
    return found


def _count_errors(design: Design, files, config) -> list[Error]:
    """The roles that are missing or stand too often in the copies of one design pattern."""
    designs, errors = config.designs, []

    found = {name: _by_copy(name, design.key, files, designs)
             for role in design.roles for name in role.names}

    def missing(owner: str, role: Role, name: str, copy: dict) -> None:
        if name in designs:
            for inner in designs[name].roles:
                if inner.mark in ("", "+", "|"):
                    missing(name, inner, inner.names[0], copy)
            return
        rows = [(GAP.sub(lambda gap: copy.get(gap[1] or "", gap[0]), config.patterns[leaf]["files"][0].raw),
                 " ".join(config.patterns[leaf]["description"].split()))
                for leaf in role.names if leaf not in designs]
        path, words = rows[0]
        what, this = name, "this file"
        if len(role.names) > 1:
            what, this = f"one of {' | '.join(role.names)}", "this file or another of them"
        errors.append(Error(path, 1, f"needs {' | '.join(role.names)}",
                            f"{owner} needs {what}: create {this} ({words})", "", raw=True,
                            group=(_whose(name, copy, designs), "create", rows)))

    for values in sorted(_copies(design, files, designs)):
        copy = dict(zip(design.key, values))
        for role in design.roles:
            there = {name: found[name].get(values, []) for name in role.names}
            if role.mark in ("", "+", "|") and not any(there.values()):
                missing(design.name, role, role.names[0], copy)
            for name, paths in there.items():
                if role.mark not in ("+", "*") and len(paths) > 1:
                    at = paths[1] if name not in designs else design.file
                    group = () if name in designs else (_whose(name, copy, designs), "fix",
                        [(f"{at}:1", f"{name} is already {paths[0]}: remove one")])
                    errors.append(Error(at, 1, f"one {name}",
                                        f"{design.name} has one {name}, and {paths[0]} is there: "
                                        "remove one", "", raw=True, group=group))
    return errors


def _whose(name: str, captures: dict, designs) -> str:
    """The widest design pattern of a role and the copy it stands in: `integration NewPay`."""
    wide = max((one for one in designs.values() if name in _leaves(one.name, designs)),
               key=lambda one: len(_leaves(one.name, designs)))
    return " ".join([wide.name, *(captures[one] for one in wide.key if one in captures)])


def grouped(errors: list[Error], text=str) -> list[str]:
    """The lines of all errors; those of one copy stand together, their folder said once."""
    lines = [text(error) for error in errors if not error.group]
    groups: dict[tuple[str, str], list] = defaultdict(list)
    for error in errors:
        if error.group:
            groups[error.group[:2]].append(error.group[2])
    for (whose, what), rows in sorted(groups.items()):
        folder = os.path.commonpath([PurePosixPath(path).parent for row in rows for path, _text in row])
        folder = "" if folder == "." else folder
        many = "this file" if len(rows) == 1 else "these files"
        shown = [("or " if place else "", path[len(folder) + 1:] if folder else path, words)
                 for row in rows for place, (path, words) in enumerate(row)]
        width = min(60, max(len(before + path) for before, path, _words in shown))
        lines += [""] * bool(lines) + [_one_line(f"{whose}, {what} {many}{f' in {folder}/' if folder else ''}:")]
        gaps = Counter(one for _before, path, _words in shown
                       for one in dict.fromkeys(gap[0] for gap in GAP.finditer(path) if gap[1]))
        for gap, times in gaps.items():
            same = {1: "", 2: ", the same in both files"}.get(times, f", the same in all {times} files")
            lines.append(_one_line(f"    {gap} is a name you choose{same}"))
        lines += [""] * bool(gaps)
        lines += [_one_line(f"    {before + path:<{width}}  {words}") for before, path, words in shown]
    return lines


def design_rules(designs: dict[str, Design]) -> dict[str, set[tuple]]:
    """Every demand of the design patterns as one plain fact, under the name of its pattern."""
    rules: dict[str, set[tuple]] = {}
    for design in designs.values():
        facts = rules[design.name] = {("copy", design.key)}
        facts |= {("role", leaf) for leaf in _leaves(design.name, designs)}
        _role_facts(design, designs, design.key, facts)
    return rules


def design_facts(designs: dict[str, Design]) -> list[str]:
    """The same facts as text: what a permission code is made of."""
    return [f"{name}: {fact[0]} {[sorted(one) if isinstance(one, frozenset) else one for one in fact[1:]]}"
            for name, facts in design_rules(designs).items() for fact in facts]


def _role_facts(design: Design, designs, key, facts: set[tuple], whole: bool = True) -> None:
    """What stands and how often, also inside the design patterns with the same copies."""
    for role in design.roles:
        inner = designs.get(role.names[0]) if len(role.names) == 1 else None
        must = whole and role.mark in ("", "+", "|")
        if inner is not None and inner.key == key:
            _role_facts(inner, designs, key, facts, must)
        elif must:
            facts.add(("need", frozenset(role.names)))
        if role.mark not in ("+", "*"):
            facts |= {("one", name) for name in role.names if name not in designs}


def design_losses(old: dict[str, Design], now: dict[str, Design]) -> list[tuple[str, int, str]]:
    """The demands that are gone, by design pattern, each said once: (file, line, text)."""
    before, after = design_rules(old), design_rules(now)
    lost: set[tuple[str, str]] = set()
    for name, facts in before.items():
        if name not in after:
            if all(_gone(facts, other) for other in after.values()):
                lost.add((name, ""))
            continue
        gone = _gone(facts, after[name])
        without = {fact[1] for fact in gone if fact[0] == "role"}
        mixed = any(fact[0] == "copy" for fact in gone)
        lost |= {(name, _words(fact)) for fact in gone if fact[0] in ("role", "copy")
                 or not mixed and fact[1] not in without and not (fact[0] == "need" and fact[1] <= without)}
    lost = {(name, text) for name, text in lost
            if not text or not any((inner, text) in lost for inner in _under(name, old))}
    return [((now.get(name) or old[name]).file, (now.get(name) or old[name]).line,
             f"design pattern {name}{': ' if text else ' is gone'}{text}") for name, text in sorted(lost)]


def _under(name: str, designs: dict[str, Design]) -> set[str]:
    """The design patterns inside one, at any depth."""
    inner = {one for role in designs[name].roles for one in role.names if one in designs}
    return inner.union(*(_under(one, designs) for one in inner))


def _gone(facts: set[tuple], now: set[tuple]) -> set[tuple]:
    """The facts that no longer hold; a need holds when a stricter one stands."""
    needs = [fact[1] for fact in now if fact[0] == "need"]
    return {fact for fact in facts - now
            if fact[0] != "need" or not any(need <= fact[1] for need in needs)}


def _words(fact: tuple) -> str:
    if fact[0] == "need":
        return f"{' | '.join(sorted(fact[1]))} is no longer needed"
    if fact[0] == "one":
        return f"{fact[1]} may stand more than once"
    if fact[0] == "role":
        return f"{fact[1]} is no longer in the list"
    return f"its copies are no longer told apart by {', '.join(fact[1]) or 'nothing'}"


def design_lines(name: str, designs: dict[str, Design]) -> list[str]:
    """What map says of one pattern: the design patterns it is a part of."""
    owners = [design.name for design in designs.values() if name in _leaves(design.name, designs)]
    return [f"  part of: {', '.join(owners)}"] if owners else []


def design_tree(name: str, config) -> list[str]:
    """What map says of a design pattern: everything inside it, with the path of each file."""
    rows: list[tuple[str, str]] = []

    def add(owner: Design, mark: str, deep: int, before: str = "") -> None:
        rows.append((f"{'  ' * deep}{before}{owner.name}{mark}: {_one_line(owner.description)}", ""))
        if owner.kind in PURPOSE and owner.kind != CUSTOM:
            rows.append((f"{'  ' * (deep + 1)}{owner.kind}, a known pattern: {PURPOSE[owner.kind]}", ""))
        for role in owner.roles:
            for at, one in enumerate(role.names):
                before = "or " if at else ""
                mark = "" if role.mark == "|" else role.mark
                if one in config.designs:
                    add(config.designs[one], mark, deep + 1, before)
                else:
                    files = " or ".join(path.raw for path in config.patterns[one]["files"])
                    rows.append((f"{'  ' * (deep + 1)}{before}{one}{mark}", _one_line(files)))

    add(config.designs[name], "", 0)
    width = max(len(left) for left, path in rows if path)
    return [f"{left:<{width}}  {path}" if path else left for left, path in rows]
