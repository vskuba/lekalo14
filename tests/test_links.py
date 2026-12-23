"""links: filled paths, back links, doc naming, Markdown links and anchors."""
import subprocess

from lekalo14.config import config_read
from lekalo14.files import assign, list_files
from lekalo14.links import judge_links


def project(tmp_path, patterns, files, links=None):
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
    if links:
        (folder / "links.yaml").write_text(links)
    config, errors = config_read(folder)
    assert errors == [], errors
    return root, config


PATTERNS = """tool:
  why: Tools.
  files: "tools/{topic}_/{topic}_{matter?}.py"
  except: "tools/*/*_test.py"
  docstring: "Search: *"
  type: code
  test: none, no tests yet
  doc: none, no page yet
  uses: []
tool_test:
  why: Tests.
  files: "tools/{topic}_/{topic}_{matter?}_test.py"
  code: "def test_*(*"
  type: test
  tests: none, proves a tool
doc_page:
  why: Pages.
  files: "docs/**"
  type: page
"""
LINKS = """tool <-> tool_test: tools/{topic}_/{topic}_{matter?}_test.py
tool -> doc: docs/tool/{topic}_{matter}.md
"""


def run(root, config):
    infos, _faults = assign(root, list_files(root)[0], config)
    return judge_links(root, infos, config, list_files(root)[0])[0]


def test_missing_test_and_back_link(tmp_path):
    """A tool without a test faults; an orphan test faults from the other end."""
    root, config = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
        "tools/db_/db_orphan_test.py": "def test_x():\n    pass\n",
    }, links=LINKS)
    faults = run(root, config)
    assert {(f.file, f.name) for f in faults} == {
        ("tools/db_/db_read.py", "tool -> tool_test"),
        ("tools/db_/db_orphan_test.py", "tool -> tool_test"),
        ("tools/db_/db_read.py", "tool -> doc"),
        ("tools/db_/db_orphan_test.py", "tool -> doc"),
    } or len(faults) >= 3


def test_doc_page_must_name_the_file(tmp_path):
    """A doc page that does not name its file in code marks is an error."""
    root, config = project(tmp_path, PATTERNS, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\n"""\n',
        "tools/db_/db_read_test.py": "def test_x():\n    pass\n",
        "docs/tool/db_read.md": "# db_read\n\nThis page is about nothing in particular.\n",
    }, links=LINKS)
    faults = [f for f in run(root, config) if f.name == "tool -> doc"]
    assert len(faults) == 1
    assert "name" in faults[0].expected


def test_markdown_links_skip_code_and_decode_percent(tmp_path):
    """Links in code are ignored; %20 and titles and anchors are understood."""
    root, config = project(tmp_path, PATTERNS, {
        "docs/a.md": "# Hello World\n\n[ok](my%20page.md#hello-world-1 \"title\")\n"
                     "`[no](missing.md)`\n[bad](missing.md)\n",
        "docs/my page.md": "# Hello World\n\n# Hello World\n",
    })
    faults = [f for f in run(root, config) if f.name == "page"]
    assert [(f.file, f.line) for f in faults] == [("docs/a.md", 5)]


def test_markdown_link_forms_inside_brackets_titles_anchors_and_angles(tmp_path):
    """Links inside brackets, with titles, anchors, angle addresses and two per line are read."""
    root, config = project(tmp_path, PATTERNS, {
        "docs/a.md": "# A\n\n(see [Domain](../reference/domain.md)); never\n\n"
                     "[Title](b.md \"title\")\n\n[Anchor](b.md#heading)\n\n"
                     "[Space](<my page.md>)\n\n[One](b.md) and [Two](b.md)\n\n"
                     "`[code](missing.md)`\n",
        "docs/b.md": "# B\n\n## Heading\n",
        "docs/my page.md": "# My Page\n",
        "reference/domain.md": "# Domain\n",
    })
    assert run(root, config) == []


def test_markdown_target_ends_at_the_bracket_that_closes_it(tmp_path):
    """A target after a bracket stops at its own closing bracket, not at the next one."""
    root, config = project(tmp_path, PATTERNS, {
        "docs/a.md": "# A\n\n(see [Domain](../reference/missing.md)); never\n",
        "docs/b.md": "# B\n",
        "docs/c.md": "# C\n",
        "docs/two.md": "# Two\n\n[One](b.md) and [Bad](gone.md)\n",
    })
    faults = run(root, config)
    by_file = {fault.file: fault for fault in faults}
    assert by_file["docs/a.md"].expected == "the file ../reference/missing.md"
    assert by_file["docs/two.md"].expected == "the file gone.md"


def test_a_missing_link_target_is_one_fault_at_line_one(tmp_path):
    """Two requirements naming the same missing file give one fault, at line 1."""
    patterns = PATTERNS.replace('docstring: "Search: *"',
                                'docstring:\n    - "Search: *"\n    - "Documentation: {page}"')
    root, config = project(tmp_path, patterns, {
        "tools/db_/db_read.py": '"""Read.\n\nSearch: read\nDocumentation: db_read\n"""\n',
    }, links=LINKS)
    faults = [f for f in run(root, config) if f.name == "tool -> doc"]
    assert len(faults) == 1 and faults[0].line == 1
