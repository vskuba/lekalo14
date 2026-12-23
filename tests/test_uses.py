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


def test_import_through_another_root_is_seen(tmp_path):
    """Dotted imports fit the end of a path under an import root, for uses too."""
    patterns = """brand:
  type: code
  why: Brand.
  files: ".clacoto/tools/brand_/{name}.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
other:
  type: code
  why: Others.
  files: ".clacoto/tools/other_/{name}.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""
    root = project(tmp_path, patterns, {
        ".clacoto/tools/brand_/brand_api.py": "x = 1\n",
        ".clacoto/tools/other_/from_use.py": "from brand_ import brand_api\n",
        ".clacoto/tools/other_/dotted_use.py": "import brand_.brand_api as mod\n",
    })
    errors = lekalo14_check(root)
    for path in (".clacoto/tools/other_/from_use.py",
                 ".clacoto/tools/other_/dotted_use.py"):
        assert any(error.startswith(path + ":")
                   and "imports .clacoto/tools/brand_/brand_api.py (brand)" in error
                   for error in errors), (path, errors)


def _code(name, path, uses="[]"):
    """One exact-file code pattern for import resolution tests."""
    return f"""{name}:
  type: code
  why: Code.
  files: "{path}"
  test: none, no tests yet
  doc: none, no page yet
  uses: {uses}
"""


def test_bare_import_fits_same_folder_and_repository_root(tmp_path):
    """A single bare import fits a file in the same folder or in the repository root."""
    for label, target, importer in (
            ("same", "tools/folder/api.py", "tools/folder/use.py"),
            ("root", "api.py", "tools/folder/use.py")):
        (tmp_path / label).mkdir()
        root = project(tmp_path / label,
                       _code("target", target) + _code("use", importer),
                       {target: "x = 1\n", importer: "import api\n"})
        errors = lekalo14_check(root)
        assert any(f"imports {target} (target)" in error for error in errors), (label, errors)


def test_bare_import_fits_a_proven_root_but_not_an_unproven_folder(tmp_path):
    """A bare import reaches a proven import root, not an arbitrary folder."""
    patterns = (_code("proven_target", ".clacoto/tools/api.py")
                + _code("proven_use", ".clacoto/tools/other_/use.py")
                + _code("brand", ".clacoto/tools/brand_/{name}.py"))
    (tmp_path / "proven").mkdir()
    root = project(tmp_path / "proven", patterns, {
        ".clacoto/tools/api.py": "x = 1\n",
        ".clacoto/tools/other_/use.py": "import api\n",
        ".clacoto/tools/brand_/helper.py": "x = 1\n",
        ".clacoto/tools/brand_/proof.py": "import brand_.helper\n",
    })
    errors = lekalo14_check(root)
    assert any("imports .clacoto/tools/api.py (proven_target)" in error for error in errors), errors
    (tmp_path / "unproven").mkdir()
    root = project(tmp_path / "unproven",
                   _code("other_target", "tools/folder/api.py")
                   + _code("other_use", "tools/other/use.py"),
                   {"tools/folder/api.py": "x = 1\n", "tools/other/use.py": "import api\n"})
    assert lekalo14_check(root) == []


def test_a_name_taken_from_a_package_fits_its_init(tmp_path):
    """from brand_ import brand_api sees the name taken from brand_/__init__.py."""
    patterns = """brand:
  type: code
  why: Brand.
  files: ".clacoto/tools/brand_/__init__.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
use:
  type: code
  why: Use.
  files: ".clacoto/tools/other_/use.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""
    root = project(tmp_path, patterns, {
        ".clacoto/tools/brand_/__init__.py": "brand_api = 1\n",
        ".clacoto/tools/other_/use.py": "from brand_ import brand_api\n",
    })
    errors = lekalo14_check(root)
    assert any("imports .clacoto/tools/brand_/__init__.py (brand)" in error
               for error in errors), errors
