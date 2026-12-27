"""`map --html` calls the analyzer when it is installed at the same version, and only then."""
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from lekalo14.cli import main
from lekalo14.commands.map import _engine_version

PATTERNS = """screen:
  description: The screen
  files: "shop/{feature}/screen.py"
"""
DESIGN = """feature:
  description: One feature
  kind: custom
  patterns:
    - screen
"""


@pytest.fixture()
def shop(tmp_path):
    """A committed project with a page to write."""
    root = tmp_path / "shop"
    files = {
        ".lekalo14/project.yaml": "format: 1\n",
        ".lekalo14/patterns.yaml": PATTERNS,
        ".lekalo14/design_patterns.yaml": DESIGN,
        "shop/cart/screen.py": "x = 1\n",
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    for words in (["init", "-q", "-b", "master"], ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *words], cwd=root, check=True)
    return root


@pytest.fixture()
def stand_in(tmp_path, monkeypatch):
    """A fake lekalo14_analyzer on the path, at a version the test chooses."""
    def make(version):
        folder = tmp_path / "stand_in"
        package = folder / "lekalo14_analyzer"
        package.mkdir(parents=True, exist_ok=True)
        (package / "__init__.py").write_text(f'__version__ = "{version}"\n')
        (package / "page.py").write_text(
            "CALLED = []\n\n"
            "def page_add(page, root, language=None):\n"
            "    CALLED.append((str(page), str(root)))\n"
            "    return ['analyzer: fake']\n")
        monkeypatch.syspath_prepend(str(folder))
        for name in ("lekalo14_analyzer", "lekalo14_analyzer.page"):
            monkeypatch.delitem(sys.modules, name, raising=False)
        return folder
    return make


def test_map_html_without_the_analyzer_says_only_where_the_page_is(shop, capsys, monkeypatch):
    """No analyzer: the output is exactly the page line of today."""
    monkeypatch.setitem(sys.modules, "lekalo14_analyzer", None)
    assert main(["map", "--html", str(shop)]) == 0
    assert capsys.readouterr().out == f"{shop / '.lekalo14' / 'map.html'}  open it in a browser\n"


def test_map_html_with_a_different_version_names_what_to_install(shop, capsys, stand_in):
    """A different version: one line names the version to install, the page stays plain."""
    stand_in("0.0.0")
    assert main(["map", "--html", str(shop)]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[1] == f"the analyzer is version 0.0.0, install lekalo14-analyzer=={_engine_version()}"


def test_map_html_with_the_same_version_calls_page_add(shop, capsys, stand_in, tmp_path):
    """The same version: page_add runs on the written page and its lines are printed."""
    stand_in(_engine_version())
    assert main(["map", "--html", str(shop)]) == 0
    assert "analyzer: fake" in capsys.readouterr().out
    import lekalo14_analyzer.page as fake_page
    assert fake_page.CALLED == [(str(shop / ".lekalo14" / "map.html"), str(shop))]


def test_check_never_imports_the_analyzer(shop, stand_in):
    """`check` passes beside an analyzer that cannot be imported at all."""
    folder = stand_in(_engine_version())
    (folder / "lekalo14_analyzer" / "__init__.py").write_text("raise SystemExit('the check imported the analyzer')\n")
    assert main(["check", str(shop)]) == 0
    with pytest.raises(SystemExit):
        main(["map", "--html", str(shop)])


def test_the_extra_pins_the_analyzer_at_the_engine_version():
    """The root pyproject extra names lekalo14-analyzer at the engine's own version."""
    with open(Path(__file__).resolve().parents[1] / "pyproject.toml", "rb") as fh:
        project = tomllib.load(fh)["project"]
    assert project["optional-dependencies"]["analyzer"] == [f"lekalo14-analyzer=={project['version']}"]


@pytest.mark.parametrize("version, reason", [
    (_engine_version(), "analyzer: fake"), ("0.0.0", "the analyzer is version 0.0.0, install")])
def test_the_page_says_why_the_installed_analyzer_read_nothing(shop, stand_in, version, reason):
    """A missing reader or another version: the page tells the reason, not that nothing is installed."""
    stand_in(version)
    assert main(["map", "--html", str(shop)]) == 0
    page = (shop / ".lekalo14" / "map.html").read_text(encoding="utf-8")
    assert f'const REASON = "{reason}' in page
