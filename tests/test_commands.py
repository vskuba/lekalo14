"""The commands: one file per command, the list in help order, no command imports another."""
import ast
from pathlib import Path

import pytest

from lekalo14.cli import _parser, main
from lekalo14.commands import COMMANDS
from lekalo14.commands.base import Command

ROOT = Path(__file__).resolve().parent.parent


def test_every_command_stands_in_commands():
    """COMMANDS holds exactly the command files, each with its contract."""
    files = sorted(path.stem for path in (ROOT / "lekalo14" / "commands").glob("*.py")
                   if path.stem not in ("__init__", "base", "check_report"))
    assert sorted(command.name for command in COMMANDS) == files
    for command in COMMANDS:
        assert isinstance(command, Command)
        assert callable(command.options) and callable(command.run)


def test_command_names_are_unique():
    """Two commands never share a name."""
    names = [command.name for command in COMMANDS]
    assert len(names) == len(set(names))


def test_help_names_every_command():
    """--help names every command in COMMANDS, in the same order."""
    help_text = _parser().format_help()
    for name in ("check", "init", "map"):
        assert name in help_text
    positions = [help_text.index(name) for name in (command.name for command in COMMANDS)]
    assert positions == sorted(positions)


def test_no_command_imports_another():
    """A command file names its siblings nowhere in its imports."""
    names = [command.name for command in COMMANDS]
    for command in COMMANDS:
        tree = ast.parse((ROOT / "lekalo14" / "commands" / f"{command.name}.py").read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                assert node.module not in names, (command.name, node.module)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in names, (command.name, alias.name)


def test_a_command_file_ends_with_its_instance():
    """Each command file ends with `COMMAND = ...` naming its own class."""
    for command in COMMANDS:
        text = (ROOT / "lekalo14" / "commands" / f"{command.name}.py").read_text()
        assert text.rstrip().splitlines()[-1] == f"COMMAND = {type(command).__name__}()"
        with pytest.raises(SystemExit):
            _parser().parse_args([command.name, "--help"])


def test_no_command_shows_the_help(capsys):
    """`lekalo14` alone names the commands and stops with 2, without a traceback."""
    assert main([]) == 2
    err = capsys.readouterr().err
    assert err.startswith("usage: lekalo14") and "{check,init,map}" in err
