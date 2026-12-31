"""The map command: what a pattern asks, and the page of the whole project."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..colour import say
from ..design import design_lines, design_tree
from ..files import assign, list_files, matching_patterns
from ..ignored import ignored_config, ignored_write
from ..ratchet import _count
from ..view import code_files
from .base import Command, _out, _refused


class Map(Command):
    """`lekalo14 map`: list the patterns, show one path, or write the page."""

    name = "map"

    def options(self, parser: argparse.ArgumentParser) -> None:
        """Add the map arguments: a path and the html flag."""
        parser.add_argument("path", nargs="?")
        parser.add_argument("--html", action="store_true",
                            help="write the map of the whole project as a page, .lekalo14/map.html")
        parser.add_argument("--ignore", action="append", default=[], metavar="PATH",
                            help="with --html: leave out a file, or a folder with / at its end")
        parser.add_argument("--read", action="append", default=[], metavar="PATH",
                            help="with --html: read again what --ignore left out")

    def run(self, args: argparse.Namespace) -> int:
        """Map the path and return its exit code."""
        if (args.ignore or args.read) and not args.html:
            print("lekalo14 map: --ignore and --read go with --html", file=sys.stderr)
            return 2
        if args.html:
            if args.path and not Path(args.path).is_dir():
                print("lekalo14 map: --html draws the whole project; give a folder or nothing", file=sys.stderr)
                return 2
            root = Path(args.path or ".").resolve()
            if args.ignore or args.read:
                errors = ignored_write(root, args.ignore, args.read)
                if errors:
                    return _refused(errors)
            return _map_html(root)
        if args.path and Path(args.path).is_dir():
            return _map(Path(args.path).resolve(), None)
        return _map(Path(".").resolve(), args.path)


def _fit100(line: str) -> str:
    """One line, at most 100 characters: the description is cut, never wrapped."""
    return line if len(line) <= 100 else line[:99] + "…"


def _place_only(pattern: dict) -> bool:
    """Whether a pattern checks the place only: no lines and no validators."""
    return not pattern.get("requirements") and not pattern.get("validators")


def _map_owners(info, config) -> list[str]:
    """The patterns map counts for one file; single-project files keep the old owner."""
    projects = [name for name, _captures in info.matches
                if not config.patterns.get(name, {}).get("builtin")]
    if len(projects) > 1:
        return projects
    return [info.owner] if info.owner else []


def _map(root: Path, path: str | None) -> int:
    config, errors = ignored_config(root)
    if errors or config is None:
        return _refused(errors)
    names, _expected, _error = list_files(root)
    infos, _own = assign(root, names, config)
    if path in config.designs:
        say("\n".join(design_tree(path, config)))
        return 0
    if path:
        rel = path
        if Path(path).is_absolute():
            try:
                rel = Path(path).resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                pass
        matches = matching_patterns(rel, config)
        if not matches:
            _out(f"no pattern for {path}")
            return 1
        shown = [(name, pattern) for name, pattern, _captures in matches
                 if not (pattern.get("builtin") and _place_only(pattern))]
        shown = shown or [(name, pattern) for name, pattern, _captures in matches]
        total = sum(len(pattern.get("requirements", [])) + len(pattern.get("validators", []))
                    for _name, pattern in shown)
        _out(f"{path}  {_count(len(shown), 'pattern')}, {_count(total, 'demand')}")
        for name, pattern in shown:
            _out("")
            _describe_pattern(name, pattern, rel)
            for line in design_lines(name, config.designs):
                _out(_fit100(line))
        return 0
    for name, pattern in sorted(config.patterns.items()):
        count = sum(1 for info in infos if name in _map_owners(info, config))
        description = " ".join(str(pattern.get("description", "")).split())
        place = " place" if _place_only(pattern) else ""
        _out(_fit100(f"{name}: files={count}{place} description={description}"))
    for name, design in sorted(config.designs.items()):
        roles = ", ".join(one for role in design.roles for one in role.names)
        _out(_fit100(f"{name}: design pattern of {roles}"))
    _map_unused(root, config)
    _out("hint: lekalo14 map <path> says which pattern a path belongs to")
    if config.designs:
        _out(f"hint: lekalo14 map <name> shows a design pattern as a tree: {', '.join(config.designs)}")
    return 0


def _map_html(root: Path) -> int:
    """Write the page of the whole project and say where it lies."""
    config, errors = ignored_config(root)
    if errors or config is None:
        return _refused(errors)
    names, _expected, git_error = list_files(root)
    if git_error is not None:
        return _refused([git_error])
    from ..page import page_write
    try:
        page = page_write(root, config, assign(root, names, config)[0])
    except OSError as exc:
        print(f"lekalo14 map: the page is not written: {exc}", file=sys.stderr)
        return 1
    _out(f"{page}  open it in a browser")
    for line in _analyzer_lines(page, root):
        _out(line)
    return 0


def _analyzer_lines(page: Path, root: Path) -> list[str]:
    """The analyzer lines for the page; an installed analyzer that adds nothing leaves its reason there."""
    from ..page import page_reason
    try:
        from lekalo14_analyzer import __version__ as analyzer_version
        from lekalo14_analyzer.page import page_add
    except ImportError:
        return []
    if analyzer_version != _engine_version():
        lines = [f"the analyzer is version {analyzer_version}, install lekalo14-analyzer=={_engine_version()}"]
    else:
        plain = page.read_bytes()
        lines = page_add(page, root)
        if page.read_bytes() != plain:
            return lines
    page_reason(root, " ".join(lines) or "It found no code in a language it reads.")
    return lines


def _engine_version() -> str:
    """The version of this lekalo14, from its metadata or from its pyproject."""
    try:
        from importlib.metadata import version
        return version("lekalo14")
    except Exception:  # noqa: BLE001
        pass
    try:
        import tomllib
        with open(Path(__file__).resolve().parents[2] / "pyproject.toml", "rb") as fh:
            return tomllib.load(fh)["project"]["version"]
    except Exception:  # noqa: BLE001
        return "unknown"


def _map_unused(root: Path, config) -> None:
    """Show unused validators and helpers, and which validators use each helper."""
    used = set()
    for pattern in config.patterns.values():
        used.update(ask["name"] for ask in pattern.get("validators", []))
    vfolder = root / ".lekalo14" / "validators"
    validators = sorted(path.relative_to(vfolder).with_suffix("").as_posix()
                        for path in code_files(vfolder))
    from ..modules import helper_users
    for name in validators:
        if name not in used:
            _out(f"unused validator: {name}")
    hfolder = root / ".lekalo14" / "helpers"
    for path in code_files(hfolder):
        name = path.relative_to(hfolder).with_suffix("").as_posix()
        users = helper_users(root, name, validators)
        if users:
            _out(f"helper {name}: used by {', '.join(users)}")
        else:
            _out(f"unused helper: {name}")


def _shown_ask(ask: dict) -> str:
    """One validator ask for map: its name, and its settings when it has any."""
    if not ask["settings"]:
        return ask["name"]
    settings = ", ".join(f"{key}={value}" for key, value in sorted(ask["settings"].items()))
    return f"{ask['name']} ({settings})"


def _describe_pattern(name: str, pattern: dict, rel: str) -> None:
    """What one pattern asks of a file, in the shape of patterns.yaml."""
    names = next(found for found in (gap.match(rel) for gap in pattern["files"])
                 if found is not None)
    description = " ".join(str(pattern.get("description", "")).split())
    _out(_fit100(f"{name}: {description}"))
    for requirement in pattern.get("requirements", []):
        kind = "not_contain" if requirement["never"] else "contain"
        raw = requirement["gap"].raw
        try:
            shown = requirement["gap"].fill(names) or raw
        except Exception:  # noqa: BLE001
            shown = raw
        _out(_fit100(f"  {requirement['place']}: {kind}: {shown}"))
    if pattern.get("validators"):
        _out(_fit100(f"  validators: "
                      f"{', '.join(_shown_ask(ask) for ask in pattern['validators'])}"))
    if _place_only(pattern):
        _out("  demands nothing but the place")


COMMAND = Map()
