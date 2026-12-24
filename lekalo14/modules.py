"""Load .lekalo14 as a private package so validators and helpers import cleanly."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import itertools
import sys
import types
from pathlib import Path

from .view import Cache

SYSTEM_VALIDATORS = Path(__file__).resolve().parent / ".lekalo14" / "validators"

_PACKAGES = itertools.count()


def _ensure_package(cache: Cache, root: Path) -> str:
    if cache.package is not None:
        return cache.package
    folder = Path(root).resolve() / ".lekalo14"
    tag = hashlib.sha256(f"{folder}|{id(cache)}|{next(_PACKAGES)}".encode()).hexdigest()[:16]
    package = f"_lekalo14_project_{tag}"
    for name, path in ((package, folder), (package + ".helpers", folder / "helpers"),
                       (package + ".validators", folder / "validators")):
        module = types.ModuleType(name)
        module.__path__ = [str(path)]
        module.__package__ = name
        sys.modules[name] = module
    cache.package = package
    return package


def _preload_helpers(cache: Cache, root: Path) -> None:
    """Load every existing helper before a validator so one helper has one module per check."""
    folder = root / ".lekalo14" / "helpers"
    if not folder.is_dir():
        return
    for path in sorted(folder.glob("*.py")):
        try:
            load_module(cache, root, "helpers", path.stem)
        except Exception:  # noqa: BLE001
            continue


def _ensure_system_package(cache: Cache) -> str:
    """The private package the built-in validators load under, once per cache."""
    if getattr(cache, "system_package", None):
        return cache.system_package
    folder = Path(__file__).resolve().parent / ".lekalo14"
    tag = hashlib.sha256(f"{folder}|{id(cache)}|{next(_PACKAGES)}".encode()).hexdigest()[:16]
    package = f"_lekalo14_system_{tag}"
    for name, path in ((package, folder), (package + ".validators", folder / "validators")):
        module = types.ModuleType(name)
        module.__path__ = [str(path)]
        module.__package__ = name
        sys.modules[name] = module
    cache.system_package = package
    return package


def _execute(cache: Cache, root: Path, kind: str, name: str, path: Path,
             fullname: str) -> object:
    """Execute one file once from its source and remember that exact source."""
    source = path.read_text(encoding="utf-8")
    module = types.ModuleType(fullname)
    module.__file__ = str(path)
    module.__package__ = fullname.rpartition(".")[0]
    sys.modules[fullname] = module
    keep = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        exec(compile(source, str(path), "exec"), module.__dict__)
    except Exception:
        sys.modules.pop(fullname, None)
        raise
    finally:
        sys.dont_write_bytecode = keep
    cache.sources[(str(Path(root).resolve()), kind, name)] = source
    return module


def load_module(cache: Cache, root: Path, kind: str, name: str):
    """Load one validator or helper once in a check, as a module of the private package."""
    root = Path(root).resolve()
    if name.startswith("internal."):
        bare = name[len("internal."):]
        key = (str(root), kind, name)
        if key in cache.modules:
            return cache.modules[key]
        path = SYSTEM_VALIDATORS / f"{bare}.py"
        if not path.is_file():
            raise FileNotFoundError(f"internal.{bare} is missing from the package")
        package = _ensure_system_package(cache)
        fullname = f"{package}.{kind}.{bare}"
        module = _execute(cache, root, kind, name, path, fullname)
        cache.modules[key] = module
        return module
    if kind == "validators":
        _preload_helpers(cache, root)
    key = (str(root), kind, name)
    if key in cache.modules:
        return cache.modules[key]
    path = root / ".lekalo14" / kind / f"{name}.py"
    if not path.is_file():
        raise FileNotFoundError(f".lekalo14/{kind}/{name}.py is missing")
    package = _ensure_package(cache, root)
    fullname = f"{package}.{kind}.{name}"
    existing = sys.modules.get(fullname)
    if existing is not None and getattr(existing, "__file__", None) \
            and Path(existing.__file__).resolve() == path.resolve():
        cache.modules[key] = existing
        return existing
    module = _execute(cache, root, kind, name, path, fullname)
    cache.modules[key] = module
    return module


def _fresh_module(cache: Cache, root: Path, kind: str, name: str):
    """A fresh validator module made from already-read sources, never extra file opens."""
    root = Path(root).resolve()
    key = (str(root), kind, name)
    if key not in cache.sources:
        load_module(cache, root, kind, name)
    sources = {k[2]: text for k, text in cache.sources.items()
               if k[0] == str(root) and k[1] == "helpers"}
    package = f"_lekalo14_fresh_{next(_PACKAGES)}"
    keep = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        pkg = types.ModuleType(package)
        pkg.__path__ = [str(root / ".lekalo14")]
        pkg.__package__ = package
        sys.modules[package] = pkg
        helper_pkg = types.ModuleType(package + ".helpers")
        helper_pkg.__path__ = [str(root / ".lekalo14" / "helpers")]
        helper_pkg.__package__ = package + ".helpers"
        sys.modules[package + ".helpers"] = helper_pkg
        validator_pkg = types.ModuleType(package + ".validators")
        validator_pkg.__path__ = [str(root / ".lekalo14" / "validators")]
        validator_pkg.__package__ = package + ".validators"
        sys.modules[package + ".validators"] = validator_pkg
        modules = {}
        for helper, source in sources.items():
            fullname = f"{package}.helpers.{helper}"
            module = types.ModuleType(fullname)
            module.__file__ = str(root / ".lekalo14" / "helpers" / f"{helper}.py")
            module.__package__ = package + ".helpers"
            sys.modules[fullname] = module
            modules[helper] = (module, source)
        for helper, (module, source) in modules.items():
            try:
                exec(compile(source, module.__file__, "exec"), module.__dict__)
            except Exception:
                sys.modules.pop(module.__name__, None)
                raise
        if name.startswith("internal."):
            source = cache.sources[key]
            fullname = f"{package}.validators.{name.removeprefix('internal.')}"
            path = str(SYSTEM_VALIDATORS / f"{name.removeprefix('internal.')}.py")
        else:
            source = cache.sources[key]
            fullname = f"{package}.validators.{name}"
            path = str(root / ".lekalo14" / "validators" / f"{name}.py")
        module = types.ModuleType(fullname)
        module.__file__ = path
        module.__package__ = package + ".validators"
        sys.modules[fullname] = module
        exec(compile(source, path, "exec"), module.__dict__)
        return module
    finally:
        sys.dont_write_bytecode = keep


def validator_uses(root: Path, validator: str, helper: str) -> bool:
    """Whether a validator file imports one helper, read from its syntax."""
    path = Path(root) / ".lekalo14" / "validators" / f"{validator}.py"
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            if len(parts) >= 2 and parts[0] == "helpers" and parts[1] == helper:
                return True
            if len(parts) == 1 and parts[0] == "helpers":
                if any(alias.name == helper for alias in node.names):
                    return True
        if isinstance(node, ast.Import):
            if any(alias.name == f"lekalo14.helpers.{helper}" for alias in node.names):
                return True
    return False


def helper_users(root: Path, helper: str, validators: list[str]) -> list[str]:
    """Which validators import one helper."""
    return sorted(name for name in validators if validator_uses(root, name, helper))
