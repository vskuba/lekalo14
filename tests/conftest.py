"""Run the tests with bytecode writing on, so a write into a project is visible."""

import os
import sys

os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
sys.dont_write_bytecode = False
