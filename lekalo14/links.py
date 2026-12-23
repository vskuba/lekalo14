"""Links between patterns, and the Markdown links every .md page carries."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

from .config import Fault
from .files import FileInfo
from .judge import _docstring_hits, _zone_text


def _occurrences(root: Path, info: FileInfo, pattern: dict) -> list[tuple[int, dict]]:
    """Names remembered from the path and from lines of the file, one per hit."""
    hits: list[tuple[int, dict]] = []
    for req in pattern.get("requirements", []):
        zone_text, zone_fault = _zone_text(info, req["zone"], root)
        if zone_fault is not None or zone_text is None:
            continue
        if req["zone"] == "docstring":
            found = _docstring_hits(info, req["gap"], zone_text)
        else:
            found = req["gap"].lines(zone_text)
        for number, names in found:
            merged = dict(info.captures)
            merged.update(names)
            hits.append((number, merged))
    return hits or [(1, dict(info.captures))]


def judge_links(root: Path, infos: list[FileInfo], config, names: list[str]):
    """Step 4, links: every link from every owned file, both ends."""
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
            for line, names in _occurrences(root, info, source):
                target = link["path"].fill(names) if link["path"] else None
                if target is None:
                    continue
                hit_links.add(index)
                targeted.setdefault(index, set()).add(target)
                label = f"{link['from']} -> {link['to']}"
                if target not in present:
                    faults.append(Fault(info.path, line, label,
                                        f"the file {target}, there is none",
                                        "write it or correct the line in this file"))
                    continue
                target_info = by_path.get(target)
                if link["to"] != "doc" and (target_info is None or target_info.owner != link["to"]):
                    faults.append(Fault(info.path, line, label,
                                        f"the file {target} to belong to {link['to']}",
                                        "make it belong to the pattern, or fix the link"))
                    continue
                if link["to"] == "doc" and target_info is not None and target_info.text is not None:
                    if not _names_file(target_info.text, info.path):
                        faults.append(Fault(info.path, line, label,
                                            f"the page {target} to name {info.path}",
                                            "name the file or its module in the page"))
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
    parts: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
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
            parts.append(line)
    parts.extend(re.findall(r"`+([^`]+)`+", text))
    return "\n".join(parts)


def _markdown_faults(root: Path, infos, by_path, present) -> list[Fault]:
    faults: list[Fault] = []
    for info in infos:
        if not info.path.endswith(".md") or info.text is None:
            continue
        faults.extend(_md_links(root, info, by_path, present))
    return faults


def _md_links(root: Path, info: FileInfo, by_path, present) -> list[Fault]:
    lines = info.text.splitlines()
    visible: list[tuple[int, str]] = []
    in_fence, fence_char, fence_len = False, "", 0
    for number, line in enumerate(lines, 1):
        opened = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if opened:
            fence = opened.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, fence[0], len(fence)
                continue
            if fence[0] == fence_char and len(fence) >= fence_len:
                in_fence = False
                continue
        if not in_fence:
            visible.append((number, line))
    definitions: dict[str, str] = {}
    for _number, line in visible:
        match = re.match(r"^ {0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))(?:\s+.*)?$", line)
        if match:
            definitions[_label(match.group(1))] = match.group(2) or match.group(3)
    faults: list[Fault] = []
    for number, line in visible:
        if re.match(r"^ {0,3}\[[^\]]+\]:", line):
            continue
        clean = re.sub(r"`+[^`]*`+", "", line)
        for target in _link_targets(clean, definitions):
            fault = _check_md_target(root, info, by_path, present, target, number)
            if fault is not None:
                faults.append(fault)
    return faults


def _label(text: str) -> str:
    return " ".join(text.split()).casefold()


def _link_targets(line: str, definitions: dict[str, str]) -> list[str]:
    out: list[str] = []
    for match in re.finditer(r"!?\[[^\]]*\]\((?:<([^>]+)>|(\S+))(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\)", line):
        out.append(match.group(1) or match.group(2))
    for match in re.finditer(r"!?\[[^\]]+\]\[([^\]]*)\]", line):
        label = match.group(1) or ""
        key = _label(label)
        if key in definitions:
            out.append(definitions[key])
    for match in re.finditer(r"!?\[(?P<label>[^\]]+)\](?![\[(])", line):
        if _label(match.group("label")) in definitions:
            out.append(definitions[_label(match.group("label"))])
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
                                 "keep the link inside the project")
            else:
                parts.append(piece)
        resolved = "/".join(parts)
        if resolved not in present or not (root / resolved).is_file():
            return Fault(info.path, line, "page", f"the file {unquote(target).split('#')[0]}",
                         "write the file or fix the link")
    if anchor:
        target_info = by_path.get(resolved)
        text = target_info.text if target_info else None
        if text is None:
            return None
        if unquote(anchor) not in _headings(text):
            return Fault(info.path, line, "page", f"the heading #{unquote(anchor)}",
                         "fix the anchor or add the heading")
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
