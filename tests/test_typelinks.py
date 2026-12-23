"""Type links: test, doc, tests and read_by, looked up in the git listing."""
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


CODE = """tool:
  type: code
  why: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  except: "tools/*/*_test.py"
  docstring: "Search: *"
  test: "tools/{topic}_/{topic}_{matter?}_test.py"
  doc: "docs/tool/{topic}_{matter}.md"
  uses: []
tool_test:
  type: test
  why: Tests.
  files: "tools/{topic}_/{topic}_{matter?}_test.py"
  code: "def test_*(*"
  tests: "tools/{topic}_/{topic}_{matter?}.py"
doc_page:
  type: page
  why: Pages.
  files: "docs/**"
"""


def test_type_links_check_both_ends(tmp_path):
    """A tool without a test and a test without a tool both fail."""
    root = project(tmp_path, CODE, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
        "tools/db_/db_orphan_test.py": "def test_x():\n    pass\n",
    })
    errors = lekalo14_check(root)
    assert any("db_read.py" in e and "-> test" in e for e in errors)
    assert any("db_orphan_test.py" in e and "-> tests" in e for e in errors)


def test_doc_target_must_be_read(tmp_path):
    """A page that has not been read since the file changed is a fault."""
    root = project(tmp_path, CODE, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
        "tools/db_/db_read_test.py": "import tools.db_.db_read\n\ndef test_x():\n    pass\n",
    })
    (root / "docs/tool").mkdir(parents=True, exist_ok=True)
    (root / "docs/tool/db_read.md").write_text("# db_read\n\nSee `tools/db_/db_read.py`.\n")
    errors = lekalo14_check(root)
    assert any("-> doc" in e for e in errors)


def test_read_by_needs_a_naming_file(tmp_path):
    """A config file fails until some file of read_by names it."""
    patterns = """settings:
  type: config
  why: Settings.
  files: "app/settings.py"
  read_by: app_code
app_code:
  type: code
  why: App code.
  files: "app/{name}.py"
  except: "app/settings.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
"""
    root = project(tmp_path, patterns, {
        "app/settings.py": "KEY = 1\n",
        "app/main.py": "import os\n",
    })
    assert any("read_by" in e for e in lekalo14_check(root))
    root.joinpath("app/main.py").write_text("# settings is read here\n")
    assert lekalo14_check(root) == []


def test_check_read_records_the_fingerprint(tmp_path):
    """`check --read <page>` records the fingerprint; the doc fault goes away."""
    from lekalo14.cli import main
    root = project(tmp_path, CODE, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
        "tools/db_/db_read_test.py": "import tools.db_.db_read\n\ndef test_x():\n    pass\n",
        "docs/tool/db_read.md": "# db_read\n\nSee `tools/db_/db_read.py`.\n",
    })
    assert any("-> doc" in e for e in lekalo14_check(root))
    assert main(["check", "--read", "docs/tool/db_read.md", str(root)]) == 0
    assert (root / ".lekalo14" / "read.yaml").exists()
    assert not any("the page read" in e for e in lekalo14_check(root))


def test_check_read_accepts_several_pages(tmp_path):
    """One --read call records several pages, whether repeated or after one flag."""
    from lekalo14.cli import main
    root = project(tmp_path, CODE, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
        "tools/db_/db_write.py": '"""Write.\n\nSearch: write\n"""\n',
        "tools/db_/db_read_test.py": "import tools.db_.db_read\n\ndef test_x():\n    pass\n",
        "tools/db_/db_write_test.py": "import tools.db_.db_write\n\ndef test_y():\n    pass\n",
        "docs/tool/db_read.md": "# db_read\n\nSee `tools/db_/db_read.py`.\n",
        "docs/tool/db_write.md": "# db_write\n\nSee `tools/db_/db_write.py`.\n",
    })
    pages = ["docs/tool/db_read.md", "docs/tool/db_write.md"]
    assert main(["check", "--read", *pages, str(root)]) == 0
    text = (root / ".lekalo14" / "read.yaml").read_text()
    assert pages[0] in text and pages[1] in text
    (root / ".lekalo14" / "read.yaml").unlink()
    assert main(["check", "--read", pages[0], "--read", pages[1], str(root)]) == 0
    text = (root / ".lekalo14" / "read.yaml").read_text()
    assert pages[0] in text and pages[1] in text


def test_tests_link_needs_an_import_of_the_linked_module(tmp_path):
    """A test with tests: by path imports the module absolute, relative or via importlib."""
    patterns = """tool:
  type: code
  why: Tools.
  files: "tools/{name}.py"
  except: "tools/test_*.py"
  test: "tools/test_{name}.py"
  doc: none, no page yet
  uses: []
test:
  type: test
  why: Tests.
  files: "tools/test_{name}.py"
  tests: "tools/{name}.py"
  code: "def test_*(*"
"""
    cases = {
        "absolute": "import tools.tool\n\ndef test_tool():\n    pass\n",
        "relative": "from . import tool\n\ndef test_tool():\n    pass\n",
        "importlib": "import importlib\n\ndef test_tool():\n    importlib.import_module('tools.tool')\n",
    }
    for label, text in cases.items():
        (tmp_path / label).mkdir()
        root = project(tmp_path / label, patterns, {
            "tools/tool.py": "x = 1\n",
            "tools/test_tool.py": text,
        })
        errors = [error for error in lekalo14_check(root) if "-> tests" in error]
        assert errors == [], (label, errors)


def test_tests_link_needs_a_named_non_python_target(tmp_path):
    """A test with tests: to a data file names that file."""
    patterns = """data:
  type: free
  why: Data.
  files: "data/{name}.json"
test:
  type: test
  why: Tests.
  files: "tests/test_{name}.py"
  tests: "data/{name}.json"
  code: "def test_*(*"
"""
    (tmp_path / "bad").mkdir()
    root = project(tmp_path / "bad", patterns, {
        "data/a.json": "{}\n",
        "tests/test_a.py": "def test_a():\n    assert True\n",
    })
    assert any("-> tests" in error and "names" in error for error in lekalo14_check(root))
    (tmp_path / "good").mkdir()
    root = project(tmp_path / "good", patterns, {
        "data/a.json": "{}\n",
        "tests/test_a.py": "def test_a():\n    assert 'data/a.json'\n",
    })
    assert not any("-> tests" in error for error in lekalo14_check(root))


def test_tests_link_accepts_imports_through_another_root(tmp_path):
    """A test importing its target through a project root is not faulty."""
    patterns = """brand:
  type: code
  why: Brand.
  files: ".agents/tools/shop_/{name}.py"
  except: ".agents/tools/shop_/*_test.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
shop_test:
  type: test
  why: Tests.
  files: ".agents/tools/shop_/{name}_test.py"
  tests: ".agents/tools/shop_/{name}.py"
  code: "def test_*(*"
"""
    cases = {
        "from": "from shop_ import shop_api\n\ndef test_shop_api():\n    pass\n",
        "dotted": "import shop_.shop_api as mod\n\ndef test_shop_api():\n    pass\n",
    }
    for label, text in cases.items():
        (tmp_path / label).mkdir()
        root = project(tmp_path / label, patterns, {
            ".agents/tools/shop_/shop_api.py": "x = 1\n",
            ".agents/tools/shop_/shop_api_test.py": text,
        })
        errors = [error for error in lekalo14_check(root) if "-> tests" in error]
        assert errors == [], (label, errors)


def test_tests_link_accepts_a_package_init_target(tmp_path):
    """A test that imports a package fits the package __init__.py target."""
    patterns = """brand:
  type: code
  why: Brand.
  files: ".agents/tools/shop_/__init__.py"
  test: none, no tests yet
  doc: none, no page yet
  uses: []
shop_test:
  type: test
  why: Tests.
  files: ".agents/tools/test_{name}.py"
  tests: ".agents/tools/shop_/__init__.py"
  code: "def test_*(*"
"""
    root = project(tmp_path, patterns, {
        ".agents/tools/shop_/__init__.py": "x = 1\n",
        ".agents/tools/test_brand.py": "import shop_\n\ndef test_brand():\n    pass\n",
    })
    errors = [error for error in lekalo14_check(root) if "-> tests" in error]
    assert errors == []


def test_a_missing_test_is_one_fault_at_line_one(tmp_path):
    """Two docstring requirements make one missing-test fault, at line 1."""
    patterns = CODE.replace('docstring: "Search: *"', 'docstring:\n    - "Search: *"\n    - "Documentation: {page}"')
    root = project(tmp_path, patterns, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\nDocumentation: db_read\n"""\n',
    })
    errors = [error for error in lekalo14_check(root) if "-> test" in error]
    assert len(errors) == 1 and errors[0].startswith("tools/db_/db_read.py:1 ")
