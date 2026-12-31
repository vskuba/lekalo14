"""The page of `map --html`: it lies beside the patterns and says what the check says."""
import json
import re
import subprocess

import pytest
from pathlib import Path

from lekalo14 import lekalo14_check
from lekalo14.cli import main

PATTERNS = """screen:
  description: The screen
  files: "shop/{feature}/screen.py"
  except: "shop/old/screen.py"
rules:
  description: The decisions
  files: "shop/{feature}/rules.py"
  code:
    not_contain: "import requests"
"""
DESIGN = """feature:
  description: One feature
  kind: custom
  patterns:
    - screen
    - rules
"""


@pytest.fixture()
def shop(tmp_path):
    """A committed project with one missing file, one broken line and one file without a pattern."""
    root = tmp_path / "shop <b>"
    files = {
        ".lekalo14/project.yaml": "format: 1\n",
        ".lekalo14/patterns.yaml": PATTERNS,
        ".lekalo14/design_patterns.yaml": DESIGN,
        "shop/cart/screen.py": "x = 1\n",
        "shop/cart/rules.py": "import requests\n",
        "shop/search/screen.py": "x = '</script>'\n",
        "shop/old/screen.py": "x = 1\ny = 2\n",
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    for words in (["init", "-q", "-b", "master"], ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *words], cwd=root, check=True)
    return root


def page(root):
    """The written page and the data inside it."""
    assert main(["map", "--html", str(root)]) == 0
    text = (root / ".lekalo14/map.html").read_text(encoding="utf-8")
    block = re.search(r'<script id="data" type="application/json">(.*?)</script>', text, re.S)
    return text, json.loads(block[1])


def test_the_page_lies_in_the_folder_and_git_does_not_see_it(shop, capsys):
    """One fixed place, written over, invisible to git and allowed by the check."""
    before = lekalo14_check(shop)
    page(shop)
    assert ".lekalo14/map.html" in capsys.readouterr().out
    (shop / ".lekalo14/map.html").write_text("old")
    assert page(shop)[0] != "old"
    status = subprocess.run(["git", "status", "--short"], cwd=shop, check=True, capture_output=True)
    assert status.stdout == b""
    assert lekalo14_check(shop) == before


def test_the_page_holds_the_errors_of_the_check(shop):
    """The page counts nothing by itself: its errors are those of the check."""
    _text, data = page(shop)
    assert len(data["errors"]) == len(lekalo14_check(shop)) == 3
    assert sorted((row[0], row[1]) for row in data["errors"]) == [
        ("line", "shop/cart/rules.py"), ("missing", "shop/search/rules.py"),
        ("none", "shop/old/screen.py")]
    line = next(row for row in data["errors"] if row[0] == "line")
    assert line[3:] == ["rules", "import requests\nremove the line"]


def test_a_broken_line_names_its_pattern_also_when_a_file_has_several(shop):
    """The check adds the pattern to such an error, the page keeps the line and the name apart."""
    with (shop / ".lekalo14/patterns.yaml").open("a") as stream:
        stream.write("every:\n  description: Every file\n  files: \"shop/**/*.py\"\n")
    rows = page(shop)[1]["errors"]
    assert ["rules", "import requests\nremove the line"] in [row[3:] for row in rows]


def test_the_page_knows_every_file_its_length_and_the_pattern_that_lets_it_go(shop):
    """A file without a pattern stands on the page too, with the `except` that let it go."""
    data = page(shop)[1]
    files = {one["path"]: one for one in data["files"]}
    names = [one["name"] for one in data["patterns"]]
    assert ".lekalo14/map.html" not in files
    old = files["shop/old/screen.py"]
    assert (old["length"], old["judged"], old["cut"]) == (
        2, [], [[names.index("screen"), "shop/old/screen.py"]])
    assert [names[one[0]] for one in files["shop/cart/screen.py"]["judged"]] == ["screen"]
    assert {one["values"]["feature"] for one in data["designs"][0]["copies"]} == {"cart", "search"}


def test_the_page_has_one_header_with_its_project_folder_and_actions(shop):
    """Without the analyzer the page has the same one header and no old bar."""
    text, data = page(shop)
    app = text.split('<div class="app" id="app">', 1)[1].split('<main', 1)[0]
    assert app.count('class="top"') == 1
    assert app.count('class="brand"') == 1
    assert 'id="project"' in app
    assert app.count('class="repo-path"') == 1 and 'id="folder"' in app
    assert Path(data["folder"]).expanduser().resolve() == shop.resolve()
    assert app.count('class="btn png"') == 1 and "Download PNG" in app
    assert app.count('class="btn theme"') == 1
    assert 'class="bar"' not in text and "headBar" not in text
    assert ".top{display:none}" not in text
    assert "b => b.textContent = themeName" not in text and "function themeFace" in text


def test_the_page_names_every_helper_and_the_validators_that_use_it(shop):
    """A helper stands on the page with its words, also when no validator uses it."""
    code = {
        "helpers/words.py": '"""The words of a file."""\n\ndef words(file):\n    """Return the words."""\n    return file.anywhere.split()\n',
        "helpers/idle.py": '"""Nobody asks it."""\n\ndef idle(file):\n    """Return the text."""\n    return file.anywhere\n',
        "validators/short.py": '"""A file has few words."""\nfrom ..helpers.words import words\n\nBAD = "a b c d"\n\n'
                               'def short(file):\n    """At most three words."""\n    return ["too long"] if len(words(file)) > 3 else []\n',
    }
    for name, text in code.items():
        (shop / ".lekalo14" / name).parent.mkdir(exist_ok=True)
        (shop / ".lekalo14" / name).write_text(text)
    data = page(shop)[1]
    assert [(one["name"], one["about"], one["users"]) for one in data["helpers"]] == [
        ("idle", "Nobody asks it.", []), ("words", "The words of a file.", ["short"])]
    assert [one["helpers"] for one in data["validators"] if one["name"] == "short"] == [["words"]]


def test_the_name_of_the_project_and_its_text_stay_text(shop):
    """A name or a line of a file never becomes a tag of the page."""
    text, data = page(shop)
    assert data["project"] == "shop <b>"
    assert "<title>shop &lt;b> " in text
    assert "shop <b>" not in text


def test_a_project_named_like_the_data_marker_still_writes(tmp_path):
    """A folder name equal to the template marker does not split the template twice."""
    root = tmp_path / "__DATA__"
    root.mkdir()
    files = {
        ".lekalo14/project.yaml": "format: 1\n",
        ".lekalo14/patterns.yaml": 'screen:\n  description: A screen\n  files: "*.py"\n',
        "screen.py": "x = 1\n",
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    for words in (["init", "-q", "-b", "master"], ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *words], cwd=root, check=True)
    assert main(["map", "--html", str(root)]) == 0
    assert "<title>__DATA__ · lekalo14 map</title>" in (root / ".lekalo14/map.html").read_text()


def test_the_page_asks_nothing_from_the_network(shop):
    """The names of the two XML languages, and one link that only a click opens."""
    text = page(shop)[0]
    search = "https://www.google.com/search"
    assert set(re.findall(r"https?://[\w./-]+", text)) == {
        "http://www.w3.org/1999/xhtml", "http://www.w3.org/2000/svg", search}
    assert text.count(search) == text.count('h("a.known", { href: `' + search + "?q=${words}`") == 1


def test_a_link_in_place_of_the_page_is_refused(shop, tmp_path, capsys):
    """The command never writes through a link out of the project."""
    target = tmp_path / "outside.html"
    target.write_text("mine")
    (shop / ".lekalo14/map.html").symlink_to(target)
    assert main(["map", "--html", str(shop)]) == 1
    assert target.read_text() == "mine"
    capsys.readouterr()


def test_html_with_a_file_or_a_pattern_is_refused(shop, capsys, monkeypatch):
    """The page is of the whole project, so one path is a mistake and not a half answer."""
    monkeypatch.chdir(shop)
    assert main(["map", "--html", "feature"]) == 2
    assert "whole project" in capsys.readouterr().err


def test_a_broken_description_writes_no_page(shop, capsys):
    """Patterns that cannot be read stop the command with their errors."""
    (shop / ".lekalo14/patterns.yaml").write_text("screen: [\n")
    assert main(["map", "--html", str(shop)]) == 1
    assert "patterns.yaml" in capsys.readouterr().out
    assert not (shop / ".lekalo14/map.html").exists()


def test_the_analyzer_keeps_its_place_when_it_is_not_installed():
    """The menu names it on every map, and its page says how to install it."""
    text = (Path(__file__).parents[1] / "lekalo14/page.html").read_text(encoding="utf-8")
    assert text.count("analyzerItem(item), ") == 1
    assert "analyzer: viewAnalyzer" in text
    assert """command('pip install "lekalo14[analyzer]"')""" in text


def test_what_init_guessed_is_a_draft_on_the_page(tmp_path):
    """`init` leaves TODO in every description, and by this word the page puts a pattern into Drafts."""
    for name in ("a", "b", "c", "d"):
        (tmp_path / "shop" / name).mkdir(parents=True)
        (tmp_path / "shop" / name / "screen.py").write_text("x = 1\n")
    for words in (["init", "-q", "-b", "master"], ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *words], cwd=tmp_path, check=True)
    main(["init", str(tmp_path)])
    text, data = page(tmp_path)
    guessed = [one for one in data["patterns"] if not one["system"]]
    assert guessed and {one["description"] for one in guessed} == {"TODO"}
    assert 'const isDraft = p => !p.system && p.description.trim() === "TODO";' in text


def test_the_page_names_what_is_not_read_and_why(shop):
    """A rule, a line of .gitignore and a repository inside; a folder with one read file is not hidden whole."""
    (shop / ".lekalo14/project.yaml").write_text(
        'format: 1\nignore:\n  - files: "legacy/**"\n    description: nobody runs it\n'
        '  - files: "shop/old/*.txt"\n    description: notes\n')
    (shop / ".gitignore").write_text("# tools\n.venv/\n__pycache__/\n")
    for name in ("legacy/a/one.py", "legacy/two.py", "shop/old/note.txt", "lib/.venv/deep/x.py", "shop/__pycache__/x.pyc"):
        (shop / name).parent.mkdir(parents=True, exist_ok=True)
        (shop / name).write_text("x = 1\n")
    subprocess.run(["git", "init", "-q", str(shop / "vendored")], check=True)
    (shop / "vendored/x.py").write_text("x = 1\n")
    data = page(shop)[1]
    assert data["ignored"] == [
        ["legacy/", "nobody runs it", 1],
        ["lib/.venv/", ".venv/ in .gitignore:2", 0],
        ["shop/old/note.txt", "notes", 1],
        ["vendored/", "a git repository of its own", 0],
    ]
    assert data["ignored_file"] == "project.yaml"
    assert not [one for one in data["files"] if "legacy" in str(one)]
