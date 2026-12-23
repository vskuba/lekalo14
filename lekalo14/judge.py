"""Judge files against their patterns: requirements in text, docstring and code zones."""
from __future__ import annotations

import ast
import io
import tokenize
from pathlib import Path

from .config import Config, Fault
from .files import Cache, FileInfo
from .gaps import gaps_bind, gaps_long_lines


def _tree(info: FileInfo, cache: Cache) -> tuple[ast.AST | None, Fault | None]:
    """Parse one file once per run; a syntax error is kept beside the tree."""
    if info.path in cache.trees:
        return cache.trees[info.path]
    try:
        result = (ast.parse(info.text or ""), None)
    except SyntaxError as exc:
        result = (None, Fault(info.path, exc.lineno or 1, info.owner or "python",
                              "valid Python", "fix the syntax"))
    cache.trees[info.path] = result
    return result


def _docstring_info(info: FileInfo, cache: Cache) -> tuple[int, str]:
    """The module docstring and the line it starts on, from the cached tree."""
    if info.path in cache.docstrings:
        return cache.docstrings[info.path]
    tree, _fault = _tree(info, cache)
    start, text = 1, ""
    if tree is not None:
        for node in tree.body:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str):
                start, text = node.lineno, node.value.value
                break
    cache.docstrings[info.path] = (start, text)
    return start, text


def _zone_text(info: FileInfo, zone: str, root: Path,
               cache: Cache) -> tuple[str | None, Fault | None]:
    """The text a zone judges, with a fault when it cannot be read."""
    key = (info.path, zone)
    if key in cache.zones:
        return cache.zones[key]
    if zone == "text":
        result = (info.text, info.read_fault)
    elif info.text is None:
        result = (None, info.read_fault)
    elif zone == "docstring":
        _tree_result, fault = _tree(info, cache)
        result = (None, fault) if fault is not None else (_docstring_info(info, cache)[1], None)
    elif zone == "code":
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(info.text).readline))
            result = (_mask(info.text, tokens), None)
        except (tokenize.TokenError, IndentationError, SyntaxError) as exc:
            line = getattr(exc, "lineno", 1) or 1
            result = (None, Fault(info.path, line, info.owner or "python",
                                  "valid Python", "fix the syntax"))
    else:
        result = (info.text, info.read_fault)
    cache.zones[key] = result
    return result


def _mask(text: str, tokens) -> str:
    """Blank comments and strings, keeping every line where it stands."""
    lines = text.splitlines(True)
    for token in tokens:
        if token.type not in (tokenize.COMMENT, tokenize.STRING):
            continue
        for row in range(token.start[0] - 1, token.end[0]):
            if not 0 <= row < len(lines):
                continue
            start = token.start[1] if row == token.start[0] - 1 else 0
            end = token.end[1] if row == token.end[0] - 1 else len(lines[row])
            lines[row] = lines[row][:start] + "".join(
                " " if ch != "\n" else "\n" for ch in lines[row][start:end]) + lines[row][end:]
    return "".join(lines)


def judge_requirements(root: Path, infos: list[FileInfo], config: Config,
                       cache: Cache | None = None):
    """Step 4, requirements: every owned file against its pattern's lines.

    Returns (faults, hits) where hits counts, per (pattern, line), how many files
    had the line, so a line that met no file can be named dead in step 5.
    """
    cache = cache or Cache()
    faults: list[Fault] = []
    hits: dict[tuple[str, str], int] = {}
    for info in infos:
        if info.owner is None or info.text is None or info.symlink_out:
            continue
        pattern = config.patterns.get(info.owner, {})
        if pattern.get("empty") and info.text.strip():
            faults.append(Fault(info.path, 1, "empty", "an empty file", "remove the content"))
        for req in pattern.get("requirements", []):
            one, hit = _judge_one(root, info, pattern, req, cache)
            faults.extend(one)
            if hit:
                hits[(info.owner, req["gap"].raw)] = hits.get((info.owner, req["gap"].raw), 0) + 1
        if pattern.get("check"):
            faults.extend(_judge_check(root, info, pattern))
    return faults, hits


def _judge_one(root: Path, info: FileInfo, pattern: dict, req: dict,
               cache: Cache) -> tuple[list[Fault], bool]:
    zone, gap = req["zone"], req["gap"]
    own = gaps_bind(gap, tuple(sorted(info.captures.items())))
    if zone == "docstring" and not info.path.endswith(".py"):
        return [Fault(info.path, 1, pattern["name"], "a Python file for docstring",
                      "use text instead, or restrict the pattern to .py")], False
    if zone == "code" and not info.path.endswith(".py"):
        return [Fault(info.path, 1, pattern["name"], "a Python file for code",
                      "use text instead, or restrict the pattern to .py")], False
    zone_text, zone_fault = _zone_text(info, zone, root, cache)
    if zone_fault is not None:
        return [zone_fault], False
    if zone_text is None:
        return [], False
    if zone == "docstring":
        hits = _docstring_hits(info, own, zone_text, cache)
    else:
        hits = [(number, names) for number, names in own.lines(zone_text)]
    if req["never"]:
        out = [Fault(info.path, number, gap.raw, f"no line matching {own.raw!r}",
                     "remove the line", detail=zone_text.splitlines()[number - 1].strip() if number - 1 < len(zone_text.splitlines()) else gap.raw)
               for number, _n in hits]
        out.extend(Fault(info.path, number, gap.raw, "no line longer than 2000 characters",
                         "shorten the line") for number in gaps_long_lines(zone_text))
        return out, bool(hits)
    if not hits:
        return [Fault(info.path, 1, gap.raw, f"a line matching {own.raw!r}",
                      "add the line", soft=req["advice"], detail=gap.raw)], False
    return [], True


def _docstring_hits(info: FileInfo, gap, docstring: str,
                    cache: Cache | None = None) -> list[tuple[int, dict]]:
    """Matching lines of the module docstring, numbered as in the file."""
    cache = cache or Cache()
    start, _text = _docstring_info(info, cache)
    return [(start + number - 1, names) for number, names in gap.lines(docstring)]


def _judge_check(root: Path, info: FileInfo, pattern: dict) -> list[Fault]:
    func_name = pattern["check"]
    path = config_path = config_folder(root) / "checks.py"
    if not path.is_file():
        return [Fault(info.path, 1, func_name, "a .lekalo14/checks.py file",
                      "add the check function there")]
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("lekalo14_checks", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001
        return [Fault(info.path, 1, func_name, "a checks.py that loads",
                      f"fix it ({type(exc).__name__})")]
    func = getattr(module, func_name, None)
    if not callable(func):
        return [Fault(info.path, 1, func_name, "a function of this name", "add it to checks.py")]
    try:
        found = func(root / info.path)
    except Exception as exc:  # noqa: BLE001
        return [Fault(info.path, 1, func_name, "a check that runs", f"fix it ({type(exc).__name__})")]
    out: list[Fault] = []
    for row in found or []:
        if not (isinstance(row, tuple) and len(row) == 3):
            out.append(Fault(info.path, 1, func_name, "(line, expected, fix) for each fault",
                             "return one tuple per fault"))
            continue
        line, expected, fix = row
        out.append(Fault(info.path, max(1, int(line)), func_name, str(expected), str(fix),
                         detail=str(expected)))
    return out


def config_folder(root: Path) -> Path:
    """The .lekalo14 folder of a project root."""
    return root / ".lekalo14"


def judge_uses(root: Path, infos: list[FileInfo], config: Config,
               cache: Cache | None = None) -> list[Fault]:
    """Step 4, uses: a code file imports only its own pattern and the listed ones."""
    cache = cache or Cache()
    python = sorted(info.path for info in infos if info.path.endswith(".py"))
    roots = import_roots(infos, cache)
    by_path = {info.path: info for info in infos}
    faults: list[Fault] = []
    for info in infos:
        if info.owner is None or info.text is None or not info.path.endswith(".py"):
            continue
        pattern = config.patterns.get(info.owner, {})
        if pattern.get("type") != "code" or not isinstance(pattern.get("uses"), list):
            continue
        allowed = set(pattern["uses"]) | {info.owner}
        seen: set[tuple[int, str]] = set()
        for line, module in _imports(info, cache):
            for target_path in resolve_import(module, info.path, python, roots):
                target = by_path.get(target_path)
                if target is None or target.owner in allowed \
                        or config.patterns.get(target.owner or "", {}).get("builtin"):
                    continue
                if (line, target.path) in seen:
                    continue
                seen.add((line, target.path))
                faults.append(Fault(info.path, line, info.owner,
                                    f"imports {target.path} ({target.owner})",
                                    f"remove the import or add {target.owner} to uses", detail=target.path))
    return faults


def _is_init(path: str) -> bool:
    """Whether a path is a package __init__.py file."""
    return path == "__init__.py" or path.endswith("/__init__.py")


def _base_parts(path: str) -> tuple[str, ...]:
    """The path parts before the file name, with __init__ left out."""
    if _is_init(path):
        base = path[:-len("/__init__.py")] if "/" in path else ""
    elif path.endswith(".py"):
        base = path[:-3]
    else:
        return ()
    return tuple(part for part in base.split("/") if part)


def _module_parts(module: str) -> tuple[str, ...]:
    """The dotted parts of an imported module, without empty relative prefixes."""
    return tuple(part for part in module.split(".") if part)


def _matches_suffix(base: tuple[str, ...], parts: tuple[str, ...]) -> bool:
    """Whether the module parts are the end of the file's path."""
    if not parts or len(parts) > len(base):
        return False
    tail = tuple(part.lstrip(".") for part in base[-len(parts):])
    return tail == parts


def import_roots(infos: list[FileInfo], cache: Cache | None = None) -> set[str]:
    """Folders the project's dotted imports prove to be import roots."""
    cache = cache or Cache()
    paths = sorted(info.path for info in infos if info.path.endswith(".py"))
    bases = [(path, _base_parts(path)) for path in paths]
    roots: set[str] = set()
    for info in infos:
        if not info.path.endswith(".py") or info.text is None:
            continue
        for _line, module in _imports(info, cache):
            parts = _module_parts(module)
            if len(parts) < 2:
                continue
            for _path, base in bases:
                if _matches_suffix(base, parts):
                    roots.add("/".join(base[:-len(parts)]))
    return roots


def resolve_import(module: str, importer: str, paths: list[str],
                   roots: set[str]) -> list[str]:
    """The project files one import fits: dotted by path end, bare only at a root."""
    parts = _module_parts(module)
    if not parts:
        return []
    if len(parts) > 1:
        full = sorted({path for path in paths
                       if _matches_suffix(_base_parts(path), parts)})
        if full:
            return full
        return sorted({path for path in paths if _is_init(path)
                       and _matches_suffix(_base_parts(path), parts[:-1])})
    name = parts[0]
    folder = importer.rsplit("/", 1)[0] if "/" in importer else ""
    candidates = {""} | roots | {folder}
    existing = set(paths)
    found: set[str] = set()
    for root in candidates:
        prefix = root + "/" if root else ""
        for target in (prefix + name + ".py", prefix + name + "/__init__.py"):
            if target in existing:
                found.add(target)
    return sorted(found)


def _imports(info: FileInfo, cache: Cache | None = None) -> list[tuple[int, str]]:
    """Every imported module, absolute and relative, inside functions too."""
    cache = cache or Cache()
    tree, _fault = _tree(info, cache)
    if tree is None:
        return []
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                out.append((node.lineno, name.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = _package_of(info.path, node.level)
                if base is not None:
                    if node.module:
                        joined = node.module if not base else f"{base}.{node.module}"
                        out.append((node.lineno, joined))
                        for alias in node.names:
                            out.append((node.lineno, f"{joined}.{alias.name}"))
                    else:
                        out.append((node.lineno, base))
                        for alias in node.names:
                            joined = f"{base}.{alias.name}" if base else alias.name
                            out.append((node.lineno, joined))
            elif node.module:
                out.append((node.lineno, node.module))
                for alias in node.names:
                    out.append((node.lineno, f"{node.module}.{alias.name}"))
        elif isinstance(node, ast.Call) and node.args \
                and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str):
            called = False
            if isinstance(node.func, ast.Attribute) and node.func.attr == "import_module" \
                    and isinstance(node.func.value, ast.Name) \
                    and node.func.value.id == "importlib":
                called = True
            elif isinstance(node.func, ast.Name) and node.func.id == "import_module":
                called = True
            if called:
                out.append((node.lineno, node.args[0].value))
    return out


def _package_of(path: str, level: int) -> str | None:
    """The package a relative import stands in, level 1 = the file's own package."""
    parts = path[:-3].replace("/", ".").split(".") if path.endswith(".py") else []
    if path.endswith("/__init__.py"):
        parts = path[:-len("/__init__.py")].replace("/", ".").split(".") if "/" in path else []
    package = parts if path.endswith("/__init__.py") else parts[:-1]
    if level - 1 > len(package):
        return None
    return ".".join(package[:len(package) - (level - 1)]) if level > 1 else ".".join(package)
