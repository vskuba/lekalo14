"""Load .lekalo14 as a private package so validators and helpers import cleanly."""
from __future__ import annotations

import ast
import sys
import types
from pathlib import Path

from .view import code_files, internal_parts

SYSTEM_VALIDATORS = Path(__file__).resolve().parent / ".lekalo14" / "validators"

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
        self.internal, self.bare = internal_parts(name)
        self.validator_source: str | None = None
        self.helpers: list[tuple[str, Path, str | None, BaseException | None]] = []
        self.validator_path = SYSTEM_VALIDATORS / f"{self.bare}.py" if self.internal \
            else self.root / ".lekalo14" / "validators" / f"{name}.py"
        try:
            self.validator_source = self.validator_path.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass  # load() says in the answer that the file is missing
        if self.internal:
            return
        folder = self.root / ".lekalo14" / "helpers"
        try:
            paths = code_files(folder)
        except OSError:
            paths = []
        for path in paths:
            helper_id = path.relative_to(folder).with_suffix("").as_posix()
            try:
                source = path.read_text(encoding="utf-8")
                self.helpers.append((helper_id, path, source, None))
            except BaseException as exc:  # noqa: BLE001
                self.helpers.append((helper_id, path, None, exc))


class ChildModules:
    """One child's private package: helpers and the validator, executed only under the lock."""

    def __init__(self, sources: ChildSources):
        """Create the module shells; no project line runs yet."""
        self.sources = sources
        self.package = "_lekalo14_system_child" if sources.internal else "_lekalo14_project_child"
        self._new_package(self.package)
        self.helper_states: dict[str, dict] = {}
        self.validator_module = None
        self.fresh_count = 0
        self.package_names = [self.package]
        self._build_helpers()

    def install_guard(self) -> None:
        """Install the import guard before the first line of project Python runs."""
        import builtins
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
            # A caller that is neither project Python nor a known library is
            # treated as a validator: do not let a spoofed globals dict open
            # the standard library.
            package = (namespace or {}).get("__package__") or ""
            return modules._guard_project(_resolve(name, package, level), name, fromlist,
                                          lambda: real_import(name, globals, locals, fromlist, level))
        builtins.__import__ = guard

    def load(self):
        """Execute every helper and the validator, then return the validator module."""
        if self.validator_module is not None:
            return self.validator_module
        if self.sources.validator_source is None:
            raise FileNotFoundError(
                f"internal.{self.sources.bare} is missing from the package" if self.sources.internal
                else f".lekalo14/validators/{self.sources.name}.py is missing")
        self._preload_helpers()
        self.validator_module = self._execute_validator(self.package)
        return self.validator_module

    def fresh(self):
        """A fresh validator module, sharing the helpers already executed in this child."""
        self.load()
        package = f"_lekalo14_fresh_{len(self.package_names)}"
        self.package_names.append(package)
        self._new_package(package)
        for fullname, state in self.helper_states.items():
            if state["done"]:
                self._place(f"{package}.helpers.{fullname.split('.helpers.', 1)[1]}", state["module"])
        return self._execute_validator(package)

    def _new_package(self, package: str) -> None:
        """Create the package shells of one child package, with a folder for each helper folder."""
        internal = self.sources.internal
        folder = SYSTEM_VALIDATORS.parent if internal else self.sources.root / ".lekalo14"
        names = ["", ".validators"] if internal else ["", ".helpers", ".validators"]
        for helper_id, *_rest in self.sources.helpers:
            parts = helper_id.split("/")[:-1]
            names += [".helpers." + ".".join(parts[:depth + 1]) for depth in range(len(parts))]
        for name in dict.fromkeys(names):
            module = types.ModuleType(package + name)
            module.__path__ = [str(folder) + name.replace(".", "/")]
            module.__package__ = package + name
            if name.count(".") > 1:
                self._place(package + name, module)
            else:
                sys.modules[package + name] = module

    @staticmethod
    def _place(fullname: str, module) -> None:
        """Make a module importable by its name and as an attribute of its package."""
        parent, _dot, last = fullname.rpartition(".")
        sys.modules[fullname] = module
        setattr(sys.modules[parent], last, module)

    def _build_helpers(self) -> None:
        """Make module shells for every helper read before the lock; execute none yet."""
        for helper_id, path, source, error in self.sources.helpers:
            fullname = f"{self.package}.helpers.{helper_id.replace('/', '.')}"
            module = types.ModuleType(fullname)
            module.__file__ = str(path)
            module.__package__ = fullname.rpartition(".")[0]
            self._place(fullname, module)
            self.helper_states[fullname] = {
                "module": module, "source": source, "path": path,
                "done": False, "executing": False, "error": error,
            }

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

    def _execute_validator(self, package: str):
        """Compile and execute the validator source in a fresh module object."""
        path = str(self.sources.validator_path)
        fullname = f"{package}.validators.{self.sources.bare.replace('/', '.')}"
        module = types.ModuleType(fullname)
        module.__file__ = path
        module.__package__ = f"{package}.validators"
        sys.modules[fullname] = module
        try:
            exec(compile(self.sources.validator_source, path, "exec"), module.__dict__)
        except BaseException:
            sys.modules.pop(fullname, None)
            raise
        return module

    def _guard_project(self, absolute: str, original: str, fromlist, real_import):
        """The import policy for project Python: helpers and the fixed module list."""
        if any(absolute.startswith(f"{name}.helpers.") for name in self.package_names):
            if absolute in self.helper_states:
                self._execute_helper(absolute)
            elif absolute not in sys.modules:
                raise ImportError(
                    f"module {original!r} is not available to a validator: "
                    "there is no such helper")
            return real_import()
        top = absolute.split(".", 1)[0]
        parts = {"lekalo14": ("view", "gaps"), "urllib": ("parse",)}.get(top)
        if parts is None:
            fine = absolute == "_strptime" or top in _ALLOWED_TOPS
        elif absolute == top:
            fine = bool(fromlist or top == "lekalo14") and all(item in parts for item in fromlist or ())
        else:
            fine = absolute.split(".")[1] in parts
        if not fine:
            self._refuse_import(absolute)
        return real_import()

    def _refuse_import(self, name: str) -> None:
        """One import refusal that names the module and everything available."""
        raise ImportError(
            f"module {name.split('.', 1)[0]!r} is not available to a validator; "
            "a validator only judges text; read another file of the project with "
            "file.open(path). Available standard modules: "
            f"{', '.join(ALLOWED_MODULES)}; helpers and lekalo14.view, lekalo14.gaps")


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
