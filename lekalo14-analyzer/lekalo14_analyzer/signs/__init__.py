"""The signs of design patterns: a folder for a pattern, inside it a file for a language.

signs/adapter/php.php tells how Adapter looks in PHP. The folders say which patterns are known, the files in one
say for which languages. `_*.py` in a folder is shared by the languages whose signs are written in Python.
"""
import importlib
from pathlib import Path

SIGNS_DIR = Path(__file__).resolve().parent


def signs_of(language):
    """A new sign of every pattern that has a file `<language>.py`, in the order of the folders."""
    return [importlib.import_module(f'{__name__}.{path.parent.name}.{language}').SIGN()
            for path in sorted(SIGNS_DIR.glob(f'*/{language}.py'))]
