"""One file per scanned language: the list, the common files, no repeats."""
import ast
import importlib
import re
from pathlib import Path

from lekalo14.languages import LANGUAGES, UNKNOWN
from lekalo14.scanner import TABLE

FOLDER = Path(__file__).resolve().parent.parent / "lekalo14" / "languages"
COMMON = {"__init__", "base", "parts"}
ALL = [*LANGUAGES, UNKNOWN]


def test_every_language_file_is_in_the_list_or_is_unknown():
    """Every file of the folder is one of the list or the unknown one."""
    files = {path.stem for path in FOLDER.glob("*.py")} - COMMON
    assert files == {lang.name for lang in LANGUAGES} | {"unknown"}


def test_each_file_holds_the_language_of_its_name():
    """A file `languages/<name>.py` holds the language of that name."""
    for lang in ALL:
        module = importlib.import_module(f"lekalo14.languages.{lang.name}")
        assert module.LANGUAGE is lang
        assert module.LANGUAGE.name == lang.name


def test_no_language_name_stands_in_the_common_files():
    """The common files know the ways, not the languages."""
    for name in ("parts", "base", "scanner"):
        path = FOLDER / f"{name}.py" if name != "scanner" else FOLDER.parent / "scanner.py"
        text = path.read_text(encoding="utf-8")
        for lang in ALL:
            assert re.search(rf"\b{re.escape(lang.name)}\b", text) is None, f"{lang.name} in {name}.py"


def test_extensions_names_and_shebangs_do_not_repeat():
    """One extension, file name or shebang belongs to one language only."""
    for field in ("extensions", "names", "shebangs"):
        seen = set()
        for lang in ALL:
            values = set(getattr(lang, field))
            assert not values & seen, f"{field} of {lang.name} repeats"
            seen |= values


def test_no_language_file_imports_another_language():
    """A language file imports the base and the parts, never a sibling or the caller."""
    for path in FOLDER.glob("*.py"):
        if path.stem in COMMON:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.level <= 1, f"{path.name} imports {node.module} from above"
                if node.level == 1:
                    assert node.module in ("base", "parts"), f"{path.name} imports {node.module}"
            if isinstance(node, ast.Import):
                assert all(alias.name in {"re", "ast", "io", "tokenize"} for alias in node.names), \
                    f"{path.name} imports {node.names}"


def test_table_is_the_languages_list():
    """The scanner's table is the languages list, in the same order."""
    assert TABLE == LANGUAGES
