"""The code behind the patterns: validators and helpers, checked as files."""
from __future__ import annotations

import ast
import hashlib
import re
from pathlib import Path

from ..gaps import GAP
from ..read import Error
from ..view import Cache, cache_text, code_files, internal_parts, walk_lekalo14
from .bad import _bad_from_tree
from .base import SYSTEM_DIR, _link_on_way, _rel


def _code_hash(kind: str, text: str) -> str:
    """Hash code text, ignoring which helper folder its imports name."""
    if kind == "validators":
        text = re.sub(r"(from\s+\.+helpers)(?:\.[A-Za-z0-9_]+)*(\s+import\s+)",
                      r"\1\2", text)
        text = re.sub(r"helpers(?:\.[A-Za-z0-9_]+)+",
                      lambda match: "helpers." + match.group(0).rsplit(".", 1)[-1], text)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_validators(config: Config, root: Path, errors: list[Error], cache: Cache,
                      origin: str = "project"):
    folder = config.folder / "validators"
    for name, pattern in config.patterns.items():
        if pattern.get("builtin"):
            continue
        for ask in pattern.get("validators", []):
            validator = ask["name"]
            if internal_parts(validator)[0]:
                _check_settings(pattern, ask, root, errors, cache)
                continue
            if _link_on_way(folder, f"{validator}.py"):
                errors.append(Error(pattern["file"], ask["line"], name,
                                    "a validator file that is not a symbolic link",
                                    "replace the link with the validator file"))
                continue
            path = folder / f"{validator}.py"
            if not path.is_file():
                found = _nested_code(folder, validator)
                if found:
                    listed = ", ".join(found)
                    errors.append(Error(pattern["file"], ask["line"], name,
                                        f"a validator .lekalo14/validators/{found[0]}.py",
                                        f"write the full path in validators: [{listed}]"))
                else:
                    errors.append(Error(pattern["file"], pattern["line"], name,
                                        f"a validator .lekalo14/validators/{validator}.py",
                                        "write it, or remove the name from validators"))
                continue
            _check_settings(pattern, ask, root, errors, cache)
    _check_code_files(config, "validators", root, errors, cache, probe=origin == "system")


def _check_code_files(config: Config, kind: str, root: Path, errors: list[Error], cache: Cache,
                      probe: bool = False) -> None:
    """Every file in validators/ or helpers/ is one named function; its hash is remembered."""
    folder = config.folder / kind
    for path, is_symlink in walk_lekalo14(folder):
        if is_symlink or path.is_dir():
            continue
        rel = _rel(root, path)
        rel_id = path.relative_to(folder).with_suffix("").as_posix()
        if path.name == "__init__.py":
            errors.append(Error(rel, 1, kind, f"no __init__.py in {kind}",
                                f"remove it: {kind} are loaded one file at a time"))
        elif path.suffix != ".py":
            errors.append(Error(rel, 1, kind, "copies named <name>.py", "remove it or rename it"))
        else:
            _check_code_file(kind, rel, rel_id, errors, root, cache, probe, config.timeout)
            text, _error = cache_text(cache, root, rel)
            if text is not None:
                config.code_hashes[f"{kind}/{rel_id}.py"] = _code_hash(kind, text)



def _validator_name_ok(word: str) -> bool:
    """A validator name is one or more lowercase names separated by single slashes."""
    parts = word.split("/")
    return bool(parts) and all(re.fullmatch(r"[a-z][a-z0-9_]*", part) for part in parts)


def _validator_name_error(word: str, file: str, name: str, line: int,
                          errors: list[Error]) -> None:
    """One wrong validator path says what shape is allowed and how to repair it."""
    if word.endswith(".py"):
        errors.append(Error(file, line, name, "a validator name without .py",
                            f"write {word[:-3]!r} without the suffix"))
    elif word.startswith("/") or "\\" in word:
        errors.append(Error(file, line, name,
                            f"a validator path inside .lekalo14/validators, not {word!r}",
                            "write a relative path from .lekalo14/validators"))
    elif any(part in ("", ".", "..") for part in word.split("/")):
        errors.append(Error(file, line, name,
                            f"a validator path inside .lekalo14/validators, not {word!r}",
                            "write a relative path without .. or an empty folder"))
    elif any(char in word for char in "*{}?"):
        errors.append(Error(file, line, name,
                            f"a validator path without a gap or star: {word!r}",
                            "write one validator file, without * or {}"))
    else:
        errors.append(Error(file, line, name,
                            "a validator name: letters a-z, digits, _, and folders with /",
                            "write the name of a file in .lekalo14/validators"))


def _nested_code(folder: Path, word: str) -> list[str]:
    """Relative code names in subfolders whose last part is word."""
    if "/" in word or not folder.is_dir():
        return []
    found = []
    for path in code_files(folder):
        rel = path.relative_to(folder).with_suffix("").as_posix()
        if "/" in rel and rel.rsplit("/", 1)[1] == word:
            found.append(rel)
    return found


def validator_text(root: Path, name: str, cache: Cache) -> str | None:
    """The source of one validator, the project's own or an internal one.

    Search: validator source, internal validator text
    """
    internal, bare = internal_parts(name)
    if not internal:
        return cache_text(cache, root, f".lekalo14/validators/{name}.py")[0]
    try:
        return (SYSTEM_DIR / "validators" / f"{bare}.py").read_text(encoding="utf-8")
    except OSError:
        return None


def _check_settings(pattern: dict, ask: dict, root: Path, errors: list[Error],
                    cache: Cache) -> None:
    """The settings of one ask fit the validator's function and the pattern's gaps."""
    text = validator_text(root, ask["name"], cache)
    if text is None:
        return
    function = internal_parts(ask["name"])[1].rsplit("/", 1)[-1]
    params, has_kwargs = _function_params(text, function)
    if params is None:
        return
    wanted = {name for name, _has_default in params}
    for name, has_default in params:
        if not has_default and name not in ask["settings"]:
            errors.append(Error(pattern["file"], ask["line"], pattern["name"],
                                f"a setting {name!r} for validator {ask['name']}",
                                "write it in the validator settings"))
    if not has_kwargs:
        for key in ask["settings"]:
            if key not in wanted:
                errors.append(Error(pattern["file"], ask["line"], pattern["name"],
                                    f"a setting the validator takes, not {key!r}",
                                    f"write one of: {', '.join(sorted(wanted)) or 'none'}"))
    gaps = _files_gap_names(pattern)
    for value in ask["settings"].values():
        for match in GAP.finditer(value):
            gap = match.group(1)
            if gap is not None and gap.rstrip("?") not in gaps:
                errors.append(Error(pattern["file"], ask["line"], pattern["name"],
                                    f"a gap from the pattern's files, not {gap!r}",
                                    "use a gap of files, or {value} for the found value"))


def _function_params(text: str, name: str):
    """The parameters of one function from its source, minus `file`, and whether it takes `**settings`."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            params = []
            positional = list(node.args.posonlyargs) + list(node.args.args)
            defaults = [None] * (len(positional) - len(node.args.defaults)) + list(node.args.defaults)
            for index, arg in enumerate(positional):
                if index == 0:
                    continue
                params.append((arg.arg, defaults[index] is not None))
            for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults):
                params.append((arg.arg, default is not None))
            if node.args.kwarg:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name) \
                            and sub.value.id == node.args.kwarg.arg \
                            and isinstance(sub.slice, ast.Constant) \
                            and isinstance(sub.slice.value, str):
                        if (sub.slice.value, False) not in params:
                            params.append((sub.slice.value, False))
            return params, node.args.kwarg is not None
    return None, False


def _files_gap_names(pattern: dict) -> set[str]:
    """The gap names every files path of one pattern remembers, plus {value}."""
    allowed: set[str] | None = None
    for gap in pattern.get("files", []):
        names = set(gap.names)
        allowed = names if allowed is None else allowed & names
    return (allowed or set()) | {"value"}


def _check_code_file(kind: str, rel: str, name: str, errors: list[Error], root: Path,
                     cache: Cache, probe: bool, timeout: int) -> None:
    """One validator or helper: it parses and holds its one named function with a reason."""
    word = f"a {kind[:-1]} file that loads"
    text, error = cache_text(cache, root, rel)
    if text is None:
        errors.append(error or Error(rel, 1, name, word, "make the file readable"))
        return
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        errors.append(Error(rel, 1, name, word, f"fix the syntax ({type(exc).__name__})"))
        return
    function = name.rsplit("/", 1)[-1]
    public = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
              and not node.name.startswith("_")]
    if function not in [node.name for node in public]:
        errors.append(Error(rel, 1, name, f"the function {function} written in {rel}",
                            "write the function here, not an imported name"))
        return
    if len(public) > 1:
        errors.append(Error(rel, 1, name, f"one function {function} in {rel}",
                            "keep only the named function here; prefix private ones with _"))
        return
    if kind == "validators":
        samples, bad_error, bad_line = _bad_from_tree(tree)
        if bad_error is not None:
            errors.append(Error(rel, bad_line, name, bad_error,
                                "write BAD = 'text', BAD = ['one', 'two'] or BAD = {'path': 'text'}"))
            return
    if not (ast.get_docstring(public[0]) or "").strip():
        errors.append(Error(rel, 1, name, "a docstring as the reason",
                            "write the reason as the function docstring"))
    if probe:
        from ..runner import probe_validator
        errors.extend(probe_validator(root, name, samples, rel, timeout, isolation=cache.isolation))
