"""The commands of the terminal: one file per command, the list in help order.

A new command is a new file here with `COMMAND`, and one word in the import
below and in `COMMANDS`; the parser asks every command for its options.
"""
from __future__ import annotations

from . import (check, init, map)

COMMANDS = (check.COMMAND, init.COMMAND, map.COMMAND)
