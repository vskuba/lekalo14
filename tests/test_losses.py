"""Every part of the format has a rule of the lock, so nothing can be weakened in silence."""
from dataclasses import fields
from pathlib import Path

from lekalo14 import losses
from lekalo14.config import FIELDS, Config

# These words change nothing a file must pass.
HARMLESS = {"pattern.description", "ignore.description", "project.timeout",
            # the check does not follow the `ignore` of one machine, see test_ignored.py
            "project_local.import", "project_local.timeout", "project_local.ignore", "local_ignore"}
# How the reader works, not what the description says.
READER = {"root", "folder", "timeout", "system_only", "pattern_list", "todo_errors"}


def test_every_part_of_the_format_is_guarded():
    """A new field of the format is an error here until a rule names it."""
    asked = {f"{context}.{one.name}" for context, many in FIELDS.items() for one in many}
    asked |= {one.name for one in fields(Config)} - READER
    # The words of project.yaml are fields of Config as well.
    asked -= {f"project.{one.name}" for one in fields(Config)}
    guarded = {name for rule in losses.RULES for name in rule.GUARDS}
    assert asked - HARMLESS == guarded


def test_every_rule_file_is_asked():
    """A rule nobody calls would guard nothing."""
    folder = Path(losses.__file__).parent
    files = {path.stem for path in folder.glob("*.py")} - {"__init__", "base"}
    assert files == {rule.__name__.rsplit(".", 1)[1] for rule in losses.RULES}
