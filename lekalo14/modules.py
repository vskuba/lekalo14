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


# The standard modules a validator may import inside the kernel lock. They are
# loaded once in the parent before the fork, so a child pays nothing and never
# opens a library file after isolation.
ALLOWED_MODULES = (
    "re", "ast", "json", "functools", "pathlib", "hashlib", "tomllib",
    "shlex", "urllib.parse", "io", "tokenize", "collections", "itertools",
    "string", "textwrap", "dataclasses", "typing", "enum", "math",
    "datetime", "configparser", "csv", "html", "fnmatch", "difflib",
    "unicodedata", "bisect", "operator", "copy", "contextlib", "time",
)

_ALLOWED_TOPS = frozenset(name.split(".", 1)[0] for name in ALLOWED_MODULES)

# What those modules load lazily when a function is first used. Only the
# standard library is named here; os, subprocess, socket and ctypes stay out.
LAZY_MODULES = (
    "_ast_unparse", "_strptime", "calendar", "locale", "time", "warnings", "inspect",
    "weakref", "annotationlib", "heapq", "ntpath", "dis",
    "linecache", "token", "pathlib._abc", "pathlib._os",
    "html.entities", "html.parser", "json.decoder", "json.encoder",
    "json.scanner", "tomllib._parser", "tomllib._re", "tomllib._types",
    "re._compiler", "re._parser", "re._constants",
)

_LOADED = False
_PROJECT_PREFIXES = ("_lekalo14_project_", "_lekalo14_system_", "_lekalo14_fresh_")


def load_allowed() -> None:
    """Load the allowed standard modules once in the parent, before any fork."""
    global _LOADED
    if _LOADED:
        return
    import importlib
    for name in ALLOWED_MODULES:
        importlib.import_module(name)
    for name in LAZY_MODULES:
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001
            continue
    _LOADED = True


class ChildSources:
    """The validator and helper sources read in a child before the kernel lock."""

    def __init__(self, root: Path, name: str):
        """Read the validator and every helper text without running project Python."""
        self.root = Path(root)
        self.name = name
        self.internal = name.startswith("internal.")
        self.validator_path: Path
        self.validator_source: str | None = None
        self.validator_error: BaseException | None = None
        self.helpers: list[tuple[str, Path, str | None, BaseException | None]] = []
        if self.internal:
            bare = name[len("internal."):]
            self.validator_path = SYSTEM_VALIDATORS / f"{bare}.py"
            self._read_validator(self.validator_path)
            return
        self.validator_path = self.root / ".lekalo14" / "validators" / f"{name}.py"
        self._read_validator(self.validator_path)
        folder = self.root / ".lekalo14" / "helpers"
        try:
            paths = sorted(folder.rglob("*.py"))
        except OSError:
            paths = []
        for path in paths:
            if path.is_symlink() or not path.is_file():
                continue
            helper_id = path.relative_to(folder).with_suffix("").as_posix()
            try:
                source = path.read_text(encoding="utf-8")
                self.helpers.append((helper_id, path, source, None))
            except BaseException as exc:  # noqa: BLE001
                self.helpers.append((helper_id, path, None, exc))

    def _read_validator(self, path: Path) -> None:
        """Read one validator source, keeping the read failure for the child answer."""
        try:
            self.validator_source = path.read_text(encoding="utf-8")
        except BaseException as exc:  # noqa: BLE001
            self.validator_error = exc


class ChildModules:
    """One child's private package: helpers and the validator, executed only under the lock."""

    def __init__(self, sources: ChildSources, cache: Cache):
        """Create the module shells; no project line runs yet."""
        self.sources = sources
        self.cache = cache
        self.package = self._new_package(sources.internal)
        self.helper_states: dict[str, dict] = {}
        self.validator_module = None
        self.loaded = False
        self.fresh_count = 0
        self.package_names = [self.package]
        self._build_helpers()

    def install_guard(self) -> None:
        """Install the import guard before the first line of project Python runs."""
        import builtins
        import sys
        real_import = builtins.__import__
        project_prefixes = _PROJECT_PREFIXES
        trusted: set[int] = set()
        for module in list(sys.modules.values()):
            name = getattr(module, "__name__", "")
            if name.startswith(project_prefixes):
                continue
            namespace = getattr(module, "__dict__", None)
            if isinstance(namespace, dict):
                trusted.add(id(namespace))
        allowed = set(ALLOWED_MODULES)
        helper_prefixes = self._helper_prefixes
        states = self.helper_states
        modules = self

        def _resolve(name: str, package: str, level: int) -> str:
            if not level:
                return name
            if not package:
                raise ImportError("attempted relative import with no known parent package")
            bits = package.rsplit(".", level - 1)
            if len(bits) == 0:
                raise ImportError("attempted relative import beyond top-level package")
            base = bits[0]
            return f"{base}.{name}" if name else base

        def guard(name, globals=None, locals=None, fromlist=(), level=0):
            namespace = globals if isinstance(globals, dict) else None
            module_name = (namespace or {}).get("__name__", "")
            project_caller = module_name.startswith(project_prefixes)
            if not project_caller:
                try:
                    caller = sys._getframe(1).f_globals.get("__name__", "")
                except (AttributeError, ValueError):
                    caller = ""
                if caller.startswith(project_prefixes):
                    project_caller = True
            if not project_caller and namespace is not None and id(namespace) in trusted:
                return real_import(name, globals, locals, fromlist, level)
            package = (namespace or {}).get("__package__") or ""
            absolute = _resolve(name, package, level)
            if project_caller:
                return modules._guard_project(
                    absolute, name, fromlist, globals, locals, level,
                    real_import, allowed, helper_prefixes, states)
            # A caller that is neither project Python nor a known library is
            # treated as a validator: do not let a spoofed globals dict open
            # the standard library.
            return modules._guard_project(
                absolute, name, fromlist, globals, locals, level,
                real_import, allowed, helper_prefixes, states)
        builtins.__import__ = guard

    def load(self):
        """Execute every helper and the validator, then return the validator module."""
        if self.validator_module is not None:
            return self.validator_module
        if self.sources.validator_error is not None:
            if self.sources.internal:
                bare = self.sources.name[len("internal."):]
                raise FileNotFoundError(f"internal.{bare} is missing from the package")
            raise FileNotFoundError(
                f".lekalo14/validators/{self.sources.name}.py is missing")
        if not self.sources.internal:
            self._preload_helpers()
        module = self._execute_validator(self.package, self.sources.validator_path,
                                         self.sources.validator_source, internal=self.sources.internal)
        self.validator_module = module
        self.loaded = True
        return module

    def fresh(self):
        """A fresh validator module, sharing the helpers already executed in this child."""
        if not self.loaded:
            self.load()
        self.fresh_count += 1
        package = f"_lekalo14_fresh_{self.fresh_count}"
        self.package_names.append(package)
        folder = self.sources.root / ".lekalo14"
        for suffix in ("", ".helpers", ".validators"):
            module = types.ModuleType(package + suffix)
            module.__path__ = [str(folder) + suffix.replace(".", "/")]
            module.__package__ = package + suffix
            sys.modules[package + suffix] = module
        self._helper_packages(package)
        for fullname, state in self.helper_states.items():
            if not state["done"]:
                continue
            tail = fullname.split(".helpers.", 1)[1]
            fresh_name = f"{package}.helpers.{tail}"
            sys.modules[fresh_name] = state["module"]
            parent = sys.modules[fresh_name.rpartition(".")[0]]
            setattr(parent, tail.rsplit(".", 1)[-1], state["module"])
        if self.sources.internal:
            bare = self.sources.name[len("internal."):]
            fullname = f"{package}.validators.{bare}"
        else:
            fullname = f"{package}.validators.{self.sources.name.replace('/', '.')}"
        module = types.ModuleType(fullname)
        module.__file__ = str(self.sources.validator_path)
        module.__package__ = package + ".validators"
        sys.modules[fullname] = module
        code = compile(self.sources.validator_source, str(self.sources.validator_path), "exec")
        try:
            exec(code, module.__dict__)
        except BaseException:
            sys.modules.pop(fullname, None)
            raise
        return module

    def _new_package(self, internal: bool) -> str:
        """Create the private package shells for one child."""
        if internal:
            package = "_lekalo14_system_child"
            for suffix in ("", ".validators"):
                module = types.ModuleType(package + suffix)
                module.__path__ = [str(SYSTEM_VALIDATORS.parent) + suffix.replace(".", "/")]
                module.__package__ = package + suffix
                sys.modules[package + suffix] = module
            return package
        package = "_lekalo14_project_child"
        folder = self.sources.root / ".lekalo14"
        for suffix in ("", ".helpers", ".validators"):
            module = types.ModuleType(package + suffix)
            module.__path__ = [str(folder) + suffix.replace(".", "/")]
            module.__package__ = package + suffix
            sys.modules[package + suffix] = module
        return package

    def _build_helpers(self) -> None:
        """Make module shells for every helper read before the lock; execute none yet."""
        if self.sources.internal:
            return
        package = self.package
        self._helper_packages(package)
        for helper_id, path, source, error in self.sources.helpers:
            tail = helper_id.replace("/", ".")
            fullname = f"{package}.helpers.{tail}"
            module = types.ModuleType(fullname)
            module.__file__ = str(path)
            module.__package__ = fullname.rpartition(".")[0]
            sys.modules[fullname] = module
            parent = sys.modules[module.__package__]
            setattr(parent, tail.rsplit(".", 1)[-1], module)
            self.helper_states[fullname] = {
                "module": module, "source": source, "path": path,
                "done": False, "executing": False, "error": error,
            }

    def _helper_packages(self, package: str) -> None:
        """Create package shells for every helper folder under one child package."""
        folder = self.sources.root / ".lekalo14" / "helpers"
        for helper_id, _path, _source, _error in self.sources.helpers:
            parts = helper_id.split("/")[:-1]
            for depth in range(1, len(parts) + 1):
                name = f"{package}.helpers." + ".".join(parts[:depth])
                if name in sys.modules:
                    continue
                module = types.ModuleType(name)
                module.__path__ = [str(folder.joinpath(*parts[:depth]))]
                module.__package__ = name
                sys.modules[name] = module
                parent = sys.modules[name.rpartition(".")[0]]
                setattr(parent, parts[depth - 1], module)

    def _preload_helpers(self) -> None:
        """Execute every helper once; a helper that fails is retried only if imported."""
        for fullname in sorted(self.helper_states):
            try:
                self._execute_helper(fullname)
            except Exception:  # noqa: BLE001
                continue

    def _execute_helper(self, fullname: str) -> None:
        """Execute one helper module if it has not run yet."""
        state = self.helper_states.get(fullname)
        if state is None or state["done"] or state["executing"]:
            return
        if state["error"] is not None:
            sys.modules.pop(fullname, None)
            raise state["error"]
        if state["source"] is None:
            raise FileNotFoundError(f"{state['path']} is missing")
        state["executing"] = True
        sys.modules[fullname] = state["module"]
        try:
            code = compile(state["source"], str(state["path"]), "exec")
            exec(code, state["module"].__dict__)
            state["done"] = True
        except BaseException:
            sys.modules.pop(fullname, None)
            raise
        finally:
            state["executing"] = False

    def _execute_validator(self, package: str, path: Path, source: str | None,
                           internal: bool):
        """Compile and execute one validator source in a fresh module object."""
        if source is None:
            if internal:
                bare = self.sources.name[len("internal."):]
                raise FileNotFoundError(f"internal.{bare} is missing from the package")
            raise FileNotFoundError(f".lekalo14/validators/{self.sources.name}.py is missing")
        bare = self.sources.name[len("internal."):] if internal else self.sources.name.replace("/", ".")
        fullname = f"{package}.validators.{bare}"
        module = types.ModuleType(fullname)
        module.__file__ = str(path)
        module.__package__ = f"{package}.validators"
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
        self.cache.sources[(str(self.sources.root), "validators", self.sources.name)] = source
        return module

    def _helper_prefixes(self) -> tuple[str, ...]:
        """The helper package prefixes of this child, fresh packages included."""
        return tuple(f"{name}.helpers." for name in self.package_names)

    def _guard_project(self, absolute: str, original: str, fromlist, globals, locals,
                       level: int, real_import, allowed: set[str],
                       helper_prefixes, states):
        """The import policy for project Python: helpers and the fixed module list."""
        top = absolute.split(".", 1)[0]
        state = states.get(absolute)
        if state is not None and not state["done"]:
            self._execute_helper(absolute)
        if any(absolute.startswith(prefix) for prefix in self._helper_prefixes()):
            stem = absolute
            if stem in states:
                self._execute_helper(stem)
            elif stem not in sys.modules:
                raise ImportError(
                    f"module {original!r} is not available to a validator: "
                    "there is no such helper")
            return real_import(original, globals, locals, fromlist, level)
        if actual_helper := self._fresh_helper(absolute):
            return real_import(original, globals, locals, fromlist, level)
        if top == "lekalo14":
            if absolute in ("lekalo14.view", "lekalo14.gaps") or                     absolute.startswith(("lekalo14.view.", "lekalo14.gaps.")):
                return real_import(original, globals, locals, fromlist, level)
            if absolute == "lekalo14" and all(
                    item in ("view", "gaps") for item in (fromlist or ())):
                return real_import(original, globals, locals, fromlist, level)
            self._refuse_import(absolute)
        if top == "urllib":
            if absolute in ("urllib.parse",) or absolute.startswith("urllib.parse."):
                return real_import(original, globals, locals, fromlist, level)
            if absolute == "urllib" and fromlist and all(item == "parse" for item in fromlist):
                return real_import(original, globals, locals, fromlist, level)
            self._refuse_import(absolute)
        if absolute == "_strptime":
            return real_import(original, globals, locals, fromlist, level)
        if top in _ALLOWED_TOPS:
            return real_import(original, globals, locals, fromlist, level)
        self._refuse_import(absolute)

    def _fresh_helper(self, absolute: str) -> bool:
        """Whether an absolute name is a helper already copied into a fresh package."""
        for package in self.package_names[1:]:
            if absolute.startswith(package + ".helpers."):
                return True
        return False

    def _refuse_import(self, name: str) -> None:
        """One import refusal that names the module and everything available."""
        raise ImportError(
            f"module {name.split('.', 1)[0]!r} is not available to a validator; "
            "a validator only judges text; read another file of the project with "
            "file.open(path). Available standard modules: "
            f"{', '.join(ALLOWED_MODULES)}; helpers and lekalo14.view, lekalo14.gaps")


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
    for path in sorted(folder.rglob("*.py")):
        if path.is_symlink() or not path.is_file():
            continue
        name = path.relative_to(folder).with_suffix("").as_posix()
        try:
            load_module(cache, root, "helpers", name)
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
             fullname: str, package_name: str | None = None) -> object:
    """Execute one file once from its source and remember that exact source."""
    source = path.read_text(encoding="utf-8")
    module = types.ModuleType(fullname)
    module.__file__ = str(path)
    module.__package__ = package_name or fullname.rpartition(".")[0]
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
    fullname = f"{package}.{kind}.{name.replace('/', '.')}"
    if kind == "helpers":
        _helper_packages(package, root, name)
    existing = sys.modules.get(fullname)
    if existing is not None and getattr(existing, "__file__", None) \
            and Path(existing.__file__).resolve() == path.resolve():
        cache.modules[key] = existing
        return existing
    package_name = f"{package}.{kind}" if kind == "validators" else fullname.rpartition(".")[0]
    module = _execute(cache, root, kind, name, path, fullname, package_name)
    cache.modules[key] = module
    return module


def _helper_packages(package: str, root: Path, name: str) -> None:
    """Create package shells for the folders of one helper name."""
    folder = root / ".lekalo14" / "helpers"
    parts = name.split("/")[:-1]
    for depth in range(1, len(parts) + 1):
        fullname = f"{package}.helpers." + ".".join(parts[:depth])
        if fullname in sys.modules:
            continue
        module = types.ModuleType(fullname)
        module.__path__ = [str(folder.joinpath(*parts[:depth]))]
        module.__package__ = fullname
        sys.modules[fullname] = module
        parent = sys.modules[fullname.rpartition(".")[0]]
        setattr(parent, parts[depth - 1], module)


def _fresh_module(cache: Cache, root: Path, kind: str, name: str):
    """One fresh validator module per child, sharing the already fresh helpers."""
    root = Path(root).resolve()
    key = (str(root), kind, name)
    if key not in cache.sources:
        load_module(cache, root, kind, name)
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
        for (one_root, one_kind, one_name), helper in list(cache.modules.items()):
            if one_root != str(root) or one_kind != "helpers":
                continue
            _helper_packages(package, root, one_name)
            fullname = f"{package}.helpers.{one_name.replace('/', '.')}"
            sys.modules[fullname] = helper
            parent = sys.modules[fullname.rpartition(".")[0]]
            setattr(parent, one_name.rsplit("/", 1)[-1], helper)
        validator_pkg = types.ModuleType(package + ".validators")
        validator_pkg.__path__ = [str(root / ".lekalo14" / "validators")]
        validator_pkg.__package__ = package + ".validators"
        sys.modules[package + ".validators"] = validator_pkg
        if name.startswith("internal."):
            bare = name.removeprefix("internal.")
            source = cache.sources[key]
            fullname = f"{package}.validators.{bare}"
            path = str(SYSTEM_VALIDATORS / f"{bare}.py")
        else:
            source = cache.sources[key]
            fullname = f"{package}.validators.{name.replace('/', '.')}"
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
    wanted = helper.replace("/", ".")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            if parts and parts[0] == "helpers":
                tail = ".".join(parts[1:])
                if tail == wanted or any(
                        f"{tail}.{alias.name}".strip(".") == wanted for alias in node.names):
                    return True
            if parts and parts[0] == "lekalo14" and len(parts) >= 3 \
                    and parts[1] == "helpers" and ".".join(parts[2:]) == wanted:
                return True
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in (f"lekalo14.helpers.{wanted}",
                                  f"helpers.{wanted}"):
                    return True
    return False


def helper_users(root: Path, helper: str, validators: list[str]) -> list[str]:
    """Which validators import one helper."""
    return sorted(name for name in validators if validator_uses(root, name, helper))
