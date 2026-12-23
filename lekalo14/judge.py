"""Judge files against their patterns: requirements in text, docstring and code zones."""
from __future__ import annotations

import ast
import io
import tokenize
from pathlib import Path

from .config import Config, Fault
from .files import FileInfo
from .gaps import gaps_long_lines


def _zone_text(info: FileInfo, zone: str, root: Path) -> tuple[str | None, Fault | None]:
    """The text a zone judges, with a fault when it cannot be read."""
    if zone == "text":
        return info.text, info.read_fault
    if info.text is None:
        return None, info.read_fault
    if zone == "docstring":
        try:
            tree = ast.parse(info.text)
        except SyntaxError as exc:
            return None, Fault(info.path, exc.lineno or 1, info.owner or "python",
                               "valid Python", "fix the syntax")
        for node in tree.body:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str):
                return node.value.value, None
        return "", None
    if zone == "code":
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(info.text).readline))
        except (tokenize.TokenError, IndentationError, SyntaxError) as exc:
            line = getattr(exc, "lineno", 1) or 1
            return None, Fault(info.path, line, info.owner or "python",
                               "valid Python", "fix the syntax")
        return _mask(info.text, tokens), None
    return info.text, info.read_fault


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


def judge_requirements(root: Path, infos: list[FileInfo], config: Config):
    """Step 4, requirements: every owned file against its pattern's lines.

    Returns (faults, hits) where hits counts, per (pattern, line), how many files
    had the line, so a line that met no file can be named dead in step 5.
    """
    faults: list[Fault] = []
    hits: dict[tuple[str, str], int] = {}
    for info in infos:
        if info.owner is None or info.text is None or info.symlink_out:
            continue
        pattern = config.patterns.get(info.owner, {})
        if pattern.get("empty") and info.text.strip():
            faults.append(Fault(info.path, 1, "empty", "an empty file", "remove the content"))
        for req in pattern.get("requirements", []):
            one, hit = _judge_one(root, info, pattern, req)
            faults.extend(one)
            if hit:
                hits[(info.owner, req["gap"].raw)] = hits.get((info.owner, req["gap"].raw), 0) + 1
        if pattern.get("check"):
            faults.extend(_judge_check(root, info, pattern))
    return faults, hits


def _judge_one(root: Path, info: FileInfo, pattern: dict, req: dict) -> tuple[list[Fault], bool]:
    zone, gap = req["zone"], req["gap"]
    if zone == "docstring" and not info.path.endswith(".py"):
        return [Fault(info.path, 1, pattern["name"], "a Python file for docstring",
                      "use text instead, or restrict the pattern to .py")], False
    if zone == "code" and not info.path.endswith(".py"):
        return [Fault(info.path, 1, pattern["name"], "a Python file for code",
                      "use text instead, or restrict the pattern to .py")], False
    zone_text, zone_fault = _zone_text(info, zone, root)
    if zone_fault is not None:
        return [zone_fault], False
    if zone_text is None:
        return [], False
    if zone == "docstring":
        hits = _docstring_hits(info, gap, zone_text)
    else:
        hits = [(number, names) for number, names in gap.lines(zone_text)]
    if req["never"]:
        out = [Fault(info.path, number, gap.raw, f"no line matching {gap.raw!r}",
                     "remove the line", detail=zone_text.splitlines()[number - 1].strip() if number - 1 < len(zone_text.splitlines()) else gap.raw)
               for number, _n in hits]
        out.extend(Fault(info.path, number, gap.raw, "no line longer than 2000 characters",
                         "shorten the line") for number in gaps_long_lines(zone_text))
        return out, bool(hits)
    if not hits:
        return [Fault(info.path, 1, gap.raw, f"a line matching {gap.raw!r}",
                      "add the line", soft=req["advice"], detail=gap.raw)], False
    return [], True


def _docstring_hits(info: FileInfo, gap, docstring: str) -> list[tuple[int, dict]]:
    """Matching lines of the module docstring, numbered as in the file."""
    try:
        tree = ast.parse(info.text or "")
    except SyntaxError:
        return []
    start = 1
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            start = node.lineno
            break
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


def judge_uses(root: Path, infos: list[FileInfo], config: Config) -> list[Fault]:
    """Step 4, uses: a code file imports only its own pattern and the listed ones."""
    by_module: dict[str, FileInfo] = {}
    for info in infos:
        if info.path.endswith(".py"):
            by_module[_module_of(info.path)] = info
    faults: list[Fault] = []
    for info in infos:
        if info.owner is None or info.text is None or not info.path.endswith(".py"):
            continue
        pattern = config.patterns.get(info.owner, {})
        if pattern.get("type") != "code" or not isinstance(pattern.get("uses"), list):
            continue
        allowed = set(pattern["uses"]) | {info.owner}
        for line, module in _imports(info):
            target = _resolve_module(info, module, by_module)
            if target is None or target.owner in allowed:
                continue
            faults.append(Fault(info.path, line, info.owner,
                                f"imports {target.path} ({target.owner})",
                                f"remove the import or add {target.owner} to uses", detail=target.path))
    return faults


def _module_of(path: str) -> str:
    if path.endswith("/__init__.py"):
        return path[:-len("/__init__.py")].replace("/", ".")
    return path[:-3].replace("/", ".")


def _resolve_module(info: FileInfo, module: str, by_module: dict) -> FileInfo | None:
    if module in by_module:
        return by_module[module]
    if module + ".__init__" in by_module:
        return by_module[module + ".__init__"]
    return None


def _imports(info: FileInfo) -> list[tuple[int, str]]:
    """Every imported module, absolute and relative, inside functions too."""
    try:
        tree = ast.parse(info.text or "")
    except SyntaxError:
        return []
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                out.append((node.lineno, name.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = _package_of(info.path, node.level)
                if base is not None and node.module:
                    joined = node.module if not base else f"{base}.{node.module}"
                    out.append((node.lineno, joined))
                    for alias in node.names:
                        out.append((node.lineno, f"{joined}.{alias.name}"))
                elif base is not None:
                    out.append((node.lineno, base))
            elif node.module:
                out.append((node.lineno, node.module))
                for alias in node.names:
                    out.append((node.lineno, f"{node.module}.{alias.name}"))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "import_module" and isinstance(node.func.value, ast.Name) \
                and node.func.value.id == "importlib" and node.args \
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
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
