"""Links between patterns, and the Markdown links every .md page carries."""
from __future__ import annotations

import ast
import hashlib
import re
from pathlib import Path
from urllib.parse import unquote

from .config import Fault
from .files import Cache, FileInfo
from .gaps import gaps_bind
from .judge import (_docstring_hits, _imports, _tree, _zone_text,
                    import_roots, resolve_import)


def _occurrences(root: Path, info: FileInfo, pattern: dict,
                 cache: Cache | None = None) -> list[tuple[int, dict]]:
    """Names remembered from the path and from lines of the file, one per hit."""
    cache = cache or Cache()
    hits: list[tuple[int, dict]] = []
    for req in pattern.get("requirements", []):
        zone_text, zone_fault = _zone_text(info, req["zone"], root, cache)
        if zone_fault is not None or zone_text is None:
            continue
        own = gaps_bind(req["gap"], tuple(sorted(info.captures.items())))
        if req["zone"] == "docstring":
            found = _docstring_hits(info, own, zone_text, cache)
        else:
            found = own.lines(zone_text)
        for number, names in found:
            merged = dict(info.captures)
            merged.update(names)
            hits.append((number, merged))
    return hits or [(1, dict(info.captures))]


def judge_links(root: Path, infos: list[FileInfo], config, names: list[str],
                cache: Cache | None = None):
    """Step 4, links: every link from every owned file, both ends."""
    cache = cache or Cache()
    by_path = {info.path: info for info in infos}
    present = set(names)
    faults: list[Fault] = []
    hit_links: set[int] = set()
    targeted: dict[int, set[str]] = {}
    for index, link in enumerate(config.links):
        source = config.patterns.get(link["from"], {})
        for info in infos:
            if info.owner != link["from"] or info.text is None or info.symlink_out:
                continue
            seen: set[str] = set()
            for line, names in _occurrences(root, info, source, cache):
                target = link["path"].fill(names) if link["path"] else None
                if target is None or target in seen:
                    continue
                seen.add(target)
                hit_links.add(index)
                targeted.setdefault(index, set()).add(target)
                label = f"{link['from']} -> {link['to']}"
                if target not in present:
                    faults.append(Fault(info.path, 1, label,
                                        f"the file {target}, there is none",
                                        "write it or correct the line in this file", detail=target))
                    continue
                target_info = by_path.get(target)
                if link["to"] != "doc" and (target_info is None or target_info.owner != link["to"]):
                    faults.append(Fault(info.path, line, label,
                                        f"the file {target} to belong to {link['to']}",
                                        "make it belong to the pattern, or fix the link", detail=target))
                    continue
                if link["to"] == "doc" and target_info is not None and target_info.text is not None:
                    if not _names_file(target_info.text, info.path):
                        faults.append(Fault(info.path, line, label,
                                            f"the page {target} to name {info.path}",
                                            "name the file or its module in the page", detail=target))
                if link["line_gap"] is not None and target_info is not None \
                        and target_info.text is not None:
                    if not link["line_gap"].lines(target_info.text):
                        faults.append(Fault(target, 1, label,
                                            f"the line {link['line_gap'].raw!r} in {target}",
                                            "add the line to the target file"))
        if link["back"]:
            for info in infos:
                if info.owner == link["to"] and info.path not in targeted.get(index, set()):
                    faults.append(Fault(info.path, 1, f"{link['from']} -> {link['to']}",
                                        f"a link from {link['from']}",
                                        f"link it from a file of {link['from']}"))
    faults.extend(_markdown_faults(root, infos, by_path, present))
    return faults, hit_links, targeted


def _names_file(page_text: str, rel: str) -> bool:
    """Does the page name the file: path, dotted module, or stem in code marks?"""
    code = _code_marks(page_text)
    if rel in code:
        return True
    module = rel[:-3].replace("/", ".") if rel.endswith(".py") else rel.replace("/", ".")
    if module in code:
        return True
    stem = rel.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(stem) + r"(?![A-Za-z0-9_])", code) is not None


def _code_marks(text: str) -> str:
    """Inline code spans and fenced code blocks, joined."""
    parts = [line for _number, line in _fenced_lines(text)]
    parts.extend(re.findall(r"`+([^`]+)`+", text))
    return "\n".join(parts)


def _fenced_lines(text: str) -> list[tuple[int, str]]:
    """Lines inside fenced code blocks, numbered as in the file."""
    fenced: list[tuple[int, str]] = []
    in_fence, fence_char, fence_len = False, "", 0
    for number, line in enumerate(text.splitlines(), 1):
        opened = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if opened:
            fence = opened.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, fence[0], len(fence)
                continue
            if fence[0] == fence_char and len(fence) >= fence_len:
                in_fence = False
                continue
        if in_fence:
            fenced.append((number, line))
    return fenced


def _markdown_faults(root: Path, infos, by_path, present) -> list[Fault]:
    faults: list[Fault] = []
    for info in infos:
        if not info.path.endswith(".md") or info.text is None:
            continue
        faults.extend(_md_links(root, info, by_path, present))
    return faults


def _md_links(root: Path, info: FileInfo, by_path, present) -> list[Fault]:
    visible = _visible_lines(info.text)
    definitions: dict[str, str] = {}
    for _number, line in visible:
        match = re.match(r"^ {0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))(?:\s+.*)?$", line)
        if match:
            definitions[_label(match.group(1))] = match.group(2) or match.group(3)
    faults: list[Fault] = []
    for number, line in visible:
        if re.match(r"^ {0,3}\[[^\]]+\]:", line):
            continue
        clean = _strip_inline_code(line)
        for target in _link_targets(clean, definitions):
            fault = _check_md_target(root, info, by_path, present, target, number)
            if fault is not None:
                faults.append(fault)
    return faults


def _label(text: str) -> str:
    return " ".join(text.split()).casefold()


def _strip_inline_code(line: str) -> str:
    """Remove inline code spans of any backtick length."""
    out, index = [], 0
    while index < len(line):
        if line[index] != "`":
            out.append(line[index])
            index += 1
            continue
        width = 1
        while index + width < len(line) and line[index + width] == "`":
            width += 1
        end = line.find("`" * width, index + width)
        if end == -1:
            out.append(line[index:index + width])
            index += width
        else:
            out.append(" ")
            index = end + width
    return "".join(out)


def _label_end(line: str, start: int) -> int | None:
    """The bracket that closes a link label, nested brackets included."""
    depth, index = 0, start
    while index < len(line):
        if line[index] == "\\":
            index += 2
            continue
        if line[index] == "[":
            depth += 1
        elif line[index] == "]":
            if depth == 0:
                return index
            depth -= 1
        index += 1
    return None


def _inline_destination(line: str, start: int) -> tuple[str, int] | None:
    """The destination and the position after the closing bracket that ends the link."""
    index, size = start, len(line)
    while index < size and line[index] in " \t":
        index += 1
    if index >= size:
        return None
    if line[index] == "<":
        end = line.find(">", index + 1)
        if end == -1:
            return None
        target, index = line[index + 1:end], end + 1
    else:
        begin, depth = index, 0
        while index < size:
            char = line[index]
            if char == "\\" and index + 1 < size:
                index += 2
                continue
            if char == "(":
                depth += 1
            elif char == ")":
                if depth == 0:
                    break
                depth -= 1
            elif char.isspace():
                break
            index += 1
        target = line[begin:index]
    while index < size and line[index] in " \t":
        index += 1
    if index < size and (line[index] in "\"'" or line[index] == "("):
        if line[index] == "(":
            depth, index = 1, index + 1
            while index < size and depth:
                if line[index] == "\\":
                    index += 2
                    continue
                if line[index] == "(":
                    depth += 1
                elif line[index] == ")":
                    depth -= 1
                index += 1
        else:
            quote, index = line[index], index + 1
            while index < size and line[index] != quote:
                index += 2 if line[index] == "\\" else 1
            if index < size:
                index += 1
        while index < size and line[index] in " \t":
            index += 1
    if index >= size or line[index] != ")":
        return None
    return target, index + 1


def _link_targets(line: str, definitions: dict[str, str]) -> list[str]:
    """Inline and reference links, each target ending at its own closing bracket."""
    out: list[str] = []
    index = 0
    while index < len(line):
        start = index + 1 if line[index] == "!" else index
        if start >= len(line) or line[start] != "[":
            index += 1
            continue
        close = _label_end(line, start + 1)
        if close is None:
            index += 1
            continue
        after = close + 1
        if after < len(line) and line[after] == "(":
            parsed = _inline_destination(line, after + 1)
            if parsed is not None:
                out.append(parsed[0])
                index = parsed[1]
                continue
            index = close + 1
            continue
        if after < len(line) and line[after] == "[":
            end = line.find("]", after + 1)
            if end != -1:
                key = _label(line[after + 1:end] or line[start + 1:close])
                if key in definitions:
                    out.append(definitions[key])
                index = end + 1
                continue
        key = _label(line[start + 1:close])
        if key in definitions:
            out.append(definitions[key])
        index = close + 1
    return out


def _check_md_target(root: Path, info: FileInfo, by_path, present, target: str, line: int):
    path_part, _, anchor = target.partition("#")
    path_part = unquote(path_part)
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", path_part) or path_part.startswith("//"):
        return None
    if not path_part:
        resolved = info.path
    else:
        base = str(Path(info.path).parent) if str(Path(info.path).parent) != "." else ""
        joined = f"{base}/{path_part}" if base else path_part
        parts: list[str] = []
        for piece in joined.split("/"):
            if piece in ("", "."):
                continue
            if piece == "..":
                if parts:
                    parts.pop()
                else:
                    return Fault(info.path, line, "page", f"a link inside the project",
                                 "keep the link inside the project", detail=target)
            else:
                parts.append(piece)
        resolved = "/".join(parts)
        if resolved not in present or not (root / resolved).is_file():
            return Fault(info.path, line, "page", f"the file {unquote(target).split('#')[0]}",
                         "write the file or fix the link", detail=target)
    if anchor:
        target_info = by_path.get(resolved)
        text = target_info.text if target_info else None
        if text is None:
            return None
        if unquote(anchor) not in _headings(text):
            return Fault(info.path, line, "page", f"the heading #{unquote(anchor)}",
                         "fix the anchor or add the heading", detail=target)
    return None


def _headings(text: str) -> set[str]:
    """GitHub-style anchor slugs, repeated headings getting -1, -2."""
    slugs: set[str] = set()
    counts: dict[str, int] = {}
    in_fence, fence_char, fence_len = False, "", 0
    for line in text.splitlines():
        opened = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if opened:
            fence = opened.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, fence[0], len(fence)
                continue
            if fence[0] == fence_char and len(fence) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if not match:
            continue
        slug = _slug(match.group(1))
        if slug in counts:
            counts[slug] += 1
            slug = f"{slug}-{counts[slug]}"
        else:
            counts[slug] = 0
        slugs.add(slug)
    return slugs


def _slug(text: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.replace("`", "").replace("*", "").replace("_", "_")
    kept = "".join(ch for ch in text.lower() if ch.isalnum() or ch in " -_")
    return re.sub(r"\s+", "-", kept.strip()).strip("-")


_UNPARSED = object()


def fingerprint(text: str, path: str, cache: Cache | None = None,
                tree=_UNPARSED) -> str:
    """The fingerprint of a file: its syntax for Python, its bytes otherwise."""
    if cache is not None and path in cache.fingerprints:
        return cache.fingerprints[path]
    if path.endswith(".py"):
        if tree is _UNPARSED:
            try:
                tree = ast.parse(text)
            except SyntaxError:
                tree = None
        if tree is not None:
            value = hashlib.sha256(ast.dump(tree).encode()).hexdigest()[:16]
            if cache is not None:
                cache.fingerprints[path] = value
            return value
    value = hashlib.sha256(text.encode()).hexdigest()[:16]
    if cache is not None:
        cache.fingerprints[path] = value
    return value


def page_fingerprints(root: Path, infos: list[FileInfo], config, cache: Cache,
                      pages: set[str] | None = None) -> dict[str, tuple[str, list[str]]]:
    """Each page read against every file that names it as its doc, and those files."""
    found: dict[str, dict[str, str]] = {}
    for info in infos:
        if info.owner is None or info.text is None or info.symlink_out:
            continue
        pattern = config.patterns.get(info.owner, {})
        field = pattern.get("type_fields", {}).get("doc")
        if not field or field.get("path") is None:
            continue
        for _line, names in _occurrences(root, info, pattern, cache):
            target = field["path"].fill(names)
            if target is None or (pages is not None and target not in pages):
                continue
            tree, _fault = _tree(info, cache)
            found.setdefault(target, {})[info.path] = fingerprint(
                info.text, info.path, cache, tree)
    out: dict[str, tuple[str, list[str]]] = {}
    for target, entries in found.items():
        ordered = sorted(entries.items())
        if len(ordered) == 1:
            value = ordered[0][1]
        else:
            value = hashlib.sha256(
                "\n".join(f"{path}:{one}" for path, one in ordered).encode()).hexdigest()[:16]
        out[target] = (value, [path for path, _one in ordered])
    return out


def judge_type_links(root: Path, infos: list[FileInfo], config, names: list[str],
                     cache: Cache | None = None) -> list[Fault]:
    """Step 4, type fields: test, doc, tests and read_by, both ends in the listing."""
    cache = cache or Cache()
    by_path = {info.path: info for info in infos}
    present = set(names)
    reads = page_fingerprints(root, infos, config, cache)
    python = sorted(info.path for info in infos if info.path.endswith(".py"))
    roots = import_roots(infos, cache)
    faults: list[Fault] = []
    for info in infos:
        if info.owner is None or info.text is None or info.symlink_out:
            continue
        pattern = config.patterns.get(info.owner, {})
        for field_name, field in pattern.get("type_fields", {}).items():
            if field_name == "read_by":
                faults.extend(_read_by_faults(info, field, infos, config))
                continue
            if field.get("path") is None:
                continue
            seen: set[str] = set()
            for line, names in _occurrences(root, info, pattern, cache):
                target = field["path"].fill(names)
                if target is None or target in seen:
                    continue
                seen.add(target)
                label = f"{info.owner} -> {field_name}"
                if target not in present:
                    faults.append(Fault(info.path, 1, label,
                                        f"the file {target}, there is none",
                                        "write it or correct the line in this file", detail=target))
                    continue
                target_info = by_path.get(target)
                if field_name == "test":
                    owner_type = config.patterns.get(target_info.owner, {}).get("type") \
                        if target_info is not None else None
                    if owner_type != "test":
                        faults.append(Fault(info.path, line, label,
                                            f"the file {target} to belong to a test pattern",
                                            "make it belong to a test pattern, or fix the link"))
                if field_name == "doc" and target_info is not None and target_info.text is not None:
                    if not _names_file(target_info.text, info.path):
                        faults.append(Fault(info.path, line, label,
                                            f"the page {target} to name {info.path}",
                                            "name the file or its module in the page", detail=target))
                    expected, _paths = reads.get(target, ("", []))
                    if config.read_fingerprints.get(target) != expected:
                        faults.append(Fault(info.path, line, label,
                                            "the page read since the file changed",
                                            f"run lekalo14 check --read {target}"))
                if field_name == "tests" and target_info is not None and target_info.text is not None:
                    if target.endswith(".py"):
                        if not _imports_target(info, target, python, roots, cache):
                            faults.append(Fault(info.path, line, label,
                                                f"the test {info.path} imports {target}",
                                                "import the module, absolute, relative, or "
                                                "with importlib.import_module", detail=target))
                    elif not _names_target(info.text, target):
                        faults.append(Fault(info.path, line, label,
                                            f"the test {info.path} names {target}",
                                            "name the file in the test", detail=target))
    faults.extend(_type_file_faults(infos, config, cache))
    return faults


def _imports_target(info: FileInfo, target: str, paths: list[str],
                    roots: set[str], cache: Cache) -> bool:
    """Whether the test imports the linked Python module by any accepted form."""
    return any(target in resolve_import(module, info.path, paths, roots)
               for _line, module in _imports(info, cache))


def _names_target(text: str, target: str) -> bool:
    """Whether the test names a non-Python target by path, file name or stem."""
    if target in text:
        return True
    name = target.rsplit("/", 1)[-1]
    if name in text:
        return True
    stem = name.rsplit(".", 1)[0]
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(stem) + r"(?![A-Za-z0-9_])", text) is not None


def _read_by_faults(info: FileInfo, field: dict, infos, config) -> list[Fault]:
    """Some file of the read_by pattern must name this file."""
    pattern_name = field.get("pattern", "")
    if not pattern_name:
        return []
    stem = info.path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    for other in infos:
        if other.owner != pattern_name or other.text is None:
            continue
        if info.path in other.text or re.search(r"(?<![A-Za-z0-9_])" + re.escape(stem) +
                                                r"(?![A-Za-z0-9_])", other.text):
            return []
    return [Fault(info.path, 1, f"{info.owner} -> read_by",
                  f"a file of {pattern_name} naming it", "name the file in a file of the pattern")]


def _type_file_faults(infos, config, cache: Cache) -> list[Fault]:
    """Type checks in every file: a test has a body, a page has one title."""
    faults: list[Fault] = []
    for info in infos:
        if info.text is None or info.symlink_out:
            continue
        pattern = config.patterns.get(info.owner or "", {})
        if pattern.get("type") == "test" and info.path.endswith(".py"):
            tree, _fault = _tree(info, cache)
            if tree is None:
                continue
            bodies = [node for node in ast.walk(tree)
                      if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and node.name.startswith("test_")]
            if not any(_has_body(node) for node in bodies):
                faults.append(Fault(info.path, 1, info.owner or "test",
                                    "a test function with a body", "give the test something to do"))
        if pattern.get("type") == "page" and info.path.endswith(".md"):
            titles = sum(1 for _n, line in _visible_lines(info.text)
                         if re.match(r"^#\s", line))
            if titles != 1:
                faults.append(Fault(info.path, 1, "page", "one title (# heading)",
                                    "give the page exactly one title"))
    return faults


def _has_body(node) -> bool:
    body = list(node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    return bool(body)


def _visible_lines(text: str) -> list[tuple[int, str]]:
    """Lines outside fenced code blocks, numbered as in the file."""
    fenced = {number for number, _line in _fenced_lines(text)}
    return [(number, line) for number, line in enumerate(text.splitlines(), 1)
            if number not in fenced and not re.match(r"^ {0,3}(`{3,}|~{3,})", line)]
