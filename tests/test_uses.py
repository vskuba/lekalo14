"""uses: imports by ast, absolute, relative, inside functions, import_module."""
import subprocess

from lekalo14 import lekalo14_check


def project(tmp_path, patterns, files):
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir(exist_ok=True)
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    return root


PATTERNS = """tool:
  type: code
  why: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  except: "tools/*/*_test.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
web:
  type: code
  why: Web pages.
  files: "app/web/{name}.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""


def test_import_of_unlisted_pattern_is_an_error(tmp_path):
    """An import of a project file whose pattern is not in uses fails."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": "import app.web.page\n",
        "app/web/page.py": "x = 1\n",
    })
    assert any("imports app/web/page.py (web)" in e for e in lekalo14_check(root))


def test_own_pattern_and_outside_packages_are_fine(tmp_path):
    """Own pattern imports and outside packages are not our matter."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": "import tools.db_.db_other\nimport os\n",
        "tools/db_/db_other.py": "x = 1\n",
        "app/web/page.py": "x = 1\n",
    })
    assert lekalo14_check(root) == []


def test_relative_and_inside_function_and_import_module(tmp_path):
    """Relative imports, imports inside functions and import_module count too."""
    root = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": "def go():\n    import app.web.page\n",
        "app/web/page.py": "x = 1\n",
    })
    assert any("imports app/web/page.py (web)" in e for e in lekalo14_check(root))
    root.joinpath("tools/db_/db_read.py").write_text(
        "import importlib\nimportlib.import_module('app.web.page')\n")
    assert any("imports app/web/page.py (web)" in e for e in lekalo14_check(root))
    root.joinpath("tools/db_/db_read.py").write_text("from ...app.web import page\n")
    assert any("imports app/web/page.py (web)" in e for e in lekalo14_check(root))
    root.joinpath("tools/db_/db_read.py").write_text("from . import db_other\n")
    assert lekalo14_check(root) == []
