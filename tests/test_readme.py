"""README drawings: they are present, plain and shown through one img, the dark one."""
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from lekalo14 import lekalo14_check
from lekalo14.config import config_read


class _ImgCollector(HTMLParser):
    """Every <img> and <source> address in the README, with their attributes."""

    def __init__(self):
        super().__init__()
        self.imgs = []
        self.srcsets = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.imgs.append(dict(attrs))
        elif tag == "source" and "srcset" in dict(attrs):
            self.srcsets.append(dict(attrs)["srcset"])

IMAGES = (
    "architecture-dark.svg",
    "architecture-light.svg",
    "architecture-phone-dark.svg",
    "architecture-phone-light.svg",
    "lock-dark.svg",
    "lock-light.svg",
    "lock-phone-dark.svg",
    "lock-phone-light.svg",
    "card-dark.svg",
    "card-light.svg",
    "card-phone-dark.svg",
    "card-phone-light.svg",
    "challenge-dark.svg",
    "challenge-light.svg",
    "challenge-phone-dark.svg",
    "challenge-phone-light.svg",
    "stopped-file-dark.svg",
    "stopped-file-light.svg",
    "stopped-file-phone-dark.svg",
    "stopped-file-phone-light.svg",
    "stopped-rule-dark.svg",
    "stopped-rule-light.svg",
    "stopped-rule-phone-dark.svg",
    "stopped-rule-phone-light.svg",
    "design-files-dark.svg",
    "design-files-light.svg",
    "design-files-phone-dark.svg",
    "design-files-phone-light.svg",
    "design-kind-dark.svg",
    "design-kind-light.svg",
    "design-kind-phone-dark.svg",
    "design-kind-phone-light.svg",
    "design-nested-dark.svg",
    "design-nested-light.svg",
    "design-nested-phone-dark.svg",
    "design-nested-phone-light.svg",
    "analyzer-dark.svg",
    "analyzer-light.svg",
    "analyzer-phone-dark.svg",
    "analyzer-phone-light.svg",
)


def _without_code(text):
    """The prose of a Markdown page, with fenced and inline code removed."""
    lines = []
    fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            fence = not fence
            lines.append("")
        elif fence:
            lines.append("")
        else:
            lines.append(re.sub(r"`[^`]*`", "", line))
    return "\n".join(lines)


def _slug(heading):
    """The anchor GitHub gives a heading: lower case, words joined by minus signs."""
    text = re.sub(r"<[^>]+>", "", heading).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def _headings(text):
    """Every heading anchor of a Markdown page, duplicates counted as GitHub does."""
    found, seen = set(), {}
    for line in _without_code(text).splitlines():
        match = re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if not match:
            continue
        slug = _slug(match.group(1))
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        found.add(slug if not count else f"{slug}-{count}")
    return found


def _markdown_targets(text):
    """Every inline Markdown link and image in the prose."""
    return re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", _without_code(text))


def _html_addresses(text):
    """Every address of an img or a source in the page."""
    return re.findall(r'<(?:img|source)\b[^>]*?\b(?:src|srcset)="([^"]+)"', text)


def _check_link(root, page, target):
    """One link names an existing file, and an anchor names an existing heading."""
    target = target.strip()
    if target.startswith(("http://", "https://")):
        raw = "https://raw.githubusercontent.com/vskuba/lekalo14/master/"
        blob = "https://github.com/vskuba/lekalo14/blob/master/"
        if target.startswith(raw):
            path, anchor = root / target[len(raw):], None
        elif target.startswith(blob):
            rest = target[len(blob):]
            name, _mark, anchor = rest.partition("#")
            path = root / name
        elif target.startswith("https://github.com/vskuba/lekalo14#"):
            path, anchor = root / "README.md", target.split("#", 1)[1]
        elif target in ("https://github.com/vskuba/lekalo14", "https://github.com/vskuba/lekalo14/"):
            path, anchor = root / "README.md", None
        else:
            raise AssertionError(f"a link outside the repository in {page.name}: {target}")
    else:
        name, _mark, anchor = target.partition("#")
        path = (page.parent / name).resolve() if name else page
    assert path.is_file(), (page.name, target, path)
    if anchor:
        assert anchor in _headings(path.read_text(encoding="utf-8")), (page.name, target, anchor)


def test_readme_drawings_are_present_and_plain():
    """Every drawing is there, has no script and loads nothing from outside."""
    root = Path(__file__).resolve().parents[1]
    for name in IMAGES:
        path = root / "docs" / "img" / name
        assert path.is_file(), name
        text = path.read_text(encoding="utf-8")
        assert "<script" not in text, name
        assert "href=" not in text, name
        assert "<foreignObject" not in text, name
        assert "@import" not in text, name


def test_readme_shows_absolute_picture_addresses():
    """PyPI has no relative pictures; the README shows the dark web picture only."""
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    analyzer = (root / "lekalo14-analyzer/README.md").read_text(encoding="utf-8")
    base = "https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/"
    for name in IMAGES:
        # the drawing of a nested pattern stands in docs/design_patterns.md, here is the real map
        shown = name.endswith("-dark.svg") and "-phone-" not in name and "nested" not in name
        page = analyzer if name.startswith("analyzer") else readme  # each package shows its own pictures
        assert (f"{base}{name}" in page) is shown, name
    assert f"{base}map-whole-project.png" in readme
    for name in ("map-whole-project.png", "analyzer-proposed.svg", "analyzer-described.svg",
                 "analyzer-circle.png", "analyzer-score.png"):
        assert f"{base}{name}" in analyzer, name
    assert "img/design-nested-dark.svg" in (root / "docs/design_patterns.md").read_text(encoding="utf-8")
    assert "<picture>" not in readme
    assert "<img " in readme
    assert 'alt="Every file is cut from a pattern.' in readme
    assert "pip install lekalo14\n" in readme
    for page in (readme, analyzer):
        assert not re.search(r"\]\((?!https://|#)", page), "PyPI opens no relative link"


def test_readme_pictures_parse_with_src_width_and_alt_only():
    """Every <img> parses with exactly src, width and alt, and every address exists."""
    root = Path(__file__).resolve().parents[1]
    parser = _ImgCollector()
    for page in ("README.md", "lekalo14-analyzer/README.md"):
        parser.feed((root / page).read_text(encoding="utf-8"))
    assert parser.imgs, "no <img> in the README"
    for img in parser.imgs:
        assert set(img) - {"align"} == {"src", "width", "alt"}, img
        assert img["alt"].strip(), img
    addresses = [img["src"] for img in parser.imgs] + parser.srcsets
    for address in addresses:
        assert "docs/img/" in address, address
        name = address.rsplit("docs/img/", 1)[1].split()[0]
        assert (root / "docs" / "img" / name).is_file(), name


def test_the_menu_anchors_of_the_readme_exist():
    """Every anchor the menu and the text use names a heading of the README."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    headings = _headings(readme)
    anchors = set()
    for target in _markdown_targets(readme):
        if target.startswith("#"):
            anchors.add(target[1:])
        elif target.startswith("https://github.com/vskuba/lekalo14#"):
            anchors.add(target.split("#", 1)[1])
    assert anchors, "no anchors in the README"
    assert anchors <= headings, sorted(anchors - headings)


def test_every_readme_and_docs_link_opens_a_file_or_heading():
    """A relative or absolute link of the README and the docs is not broken."""
    root = Path(__file__).resolve().parents[1]
    pages = [root / "README.md", root / "lekalo14-analyzer/README.md", *sorted((root / "docs").glob("*.md"))]
    for page in pages:
        text = page.read_text(encoding="utf-8")
        targets = _markdown_targets(text) + _html_addresses(text)
        for target in targets:
            _check_link(root, page, target)


def test_the_answers_in_the_readme_are_the_real_ones(tmp_path):
    """The check output moved to the guide and the map output it shows are real."""
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    guide = (root / "docs/guide.md").read_text(encoding="utf-8")
    patterns = re.search(r"```yaml\n(python_file:\n.*?)```", readme, re.S).group(1)
    shown = re.search(r"```yaml\n( *ERRORS.*?)\n *```", guide, re.S).group(1)
    files = {
        ".lekalo14/project.yaml": "format: 1\n",
        ".lekalo14/patterns.yaml": patterns,
        ".lekalo14/validators/max_300_lines.py": (
            '"""At most 300 lines."""\n\nBAD = "x\\n" * 301\n\n\n'
            'def max_300_lines(file):\n    """True, or what is wrong."""\n'
            '    count = len(file.anywhere.splitlines())\n'
            '    return count <= 300 or f"{count} lines, at most 300"\n'),
        "app/mail_/send.py": "x = 1\n" * 318,
        "app/payment_/pay.py": "# writes_log\nx = 1\n",
        "app/payment_/refund.py": "x = 1\n",
        "app/notes.txt": "a note\n",
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git = ["git", "-C", str(tmp_path), "-c", "user.name=a", "-c", "user.email=a@example.com"]
    for words in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
        subprocess.run(git + words, check=True)
    done = subprocess.run(
        [sys.executable, "-P", "-c", "from lekalo14.cli import main; raise SystemExit(main())",
         "check", str(tmp_path)], capture_output=True, text=True, check=False)
    assert done.returncode == 1
    answer = re.sub(r"[\d.]+ s\b", "0.2 s", done.stdout.strip())
    answer = re.sub(r"since [0-9a-f]{12}", "since 199b32fbcb89", answer)
    assert [line.strip() for line in shown.splitlines()] == [
        line.strip() for line in answer.splitlines()], done.stdout
    asked = re.search(r"```text\nlekalo14 map (\S+)\n\n(.*?)```", guide, re.S)
    told = subprocess.run(
        [sys.executable, "-P", "-c", "from lekalo14.cli import main; raise SystemExit(main())",
         "map", asked.group(1)], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert (told.returncode, told.stdout) == (0, asked.group(2))


def test_the_architecture_of_the_readme_answers_as_shown(tmp_path):
    """The plan shown in the README is what map feature says for the page examples."""
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    page = (root / "docs/design_patterns.md").read_text(encoding="utf-8")
    plan = re.search(r"## Give your project an architecture\n.*?```yaml\n(.*?)```", readme, re.S).group(1)
    patterns, designs = re.findall(r"```yaml\n(.*?)```", page, re.S)[:2]
    for path, text in {".lekalo14/project.yaml": "format: 1\n", ".lekalo14/patterns.yaml": patterns,
                       ".lekalo14/design_patterns.yaml": designs}.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    assert _said(tmp_path, "map", "feature") == plan


def test_the_page_of_design_patterns_shows_roles_the_check_takes(tmp_path):
    """The example with roles is read without an error; a role of another pattern in it is one."""
    page = (Path(__file__).resolve().parents[1] / "docs/design_patterns.md").read_text(encoding="utf-8")
    roles = next(one for one in re.findall(r"```yaml\n(.*?)```", page, re.S) if ": RealSubject" in one)
    folder = tmp_path / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n", encoding="utf-8")
    (folder / "patterns.yaml").write_text("".join(
        f"{one}:\n  description: A file of the example\n  files: pay/{one}.py\n" for one in re.findall(r"- (\w+)", roles)), encoding="utf-8")
    for text, wrong in ((roles, 0), (roles.replace(": RealSubject", ": Observer"), 1)):
        (folder / "design_patterns.yaml").write_text(text, encoding="utf-8")
        assert len(config_read(tmp_path)[1]) == wrong


def test_the_page_of_design_patterns_answers_as_shown(tmp_path):
    """Its example is run: the plan, new and old projects, half an action, a softer rule and an exception."""
    page = (Path(__file__).resolve().parents[1] / "docs/design_patterns.md").read_text(encoding="utf-8")
    patterns, designs, roles, plan, new, half, old, lost, wait, _several = re.findall(
        r"```yaml\n(.*?)```", page, re.S)
    texts = {".lekalo14/project.yaml": "format: 1\n", ".lekalo14/patterns.yaml": patterns,
             ".lekalo14/design_patterns.yaml": designs,
             **{f"shop/cart/{one}.py": "x = 1\n" for one in
                ("screen", "rules", "rules_test", "api/add_endpoint", "api/add_schema")}}
    for path, text in texts.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    git = ["git", "-C", str(tmp_path), "-c", "user.name=a", "-c", "user.email=a@example.com"]
    for words in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
        subprocess.run(git + words, check=True)
    assert _said(tmp_path, "map", "feature") == plan
    for path, shown in (("shop/search/screen.py", new), ("shop/cart/api/remove_endpoint.py", half)):
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text("x = 1\n", encoding="utf-8")
        answer = re.sub(r"[\d.]+ s\b", "0.1 s", _said(tmp_path, "check", "."))
        assert re.sub(r"since \w+", "", answer) == re.sub(r"since \w+", "", shown)
        if path != "shop/cart/api/remove_endpoint.py":
            (tmp_path / path).unlink()
    (tmp_path / ".lekalo14/exceptions.yaml").write_text(wait, encoding="utf-8")
    assert "create" not in _said(tmp_path, "check", ".")
    (tmp_path / ".lekalo14/design_patterns.yaml").write_text(
        designs.replace("- feature_test", "- feature_test?"), encoding="utf-8")
    assert lost in _said(tmp_path, "check", ".")
    wrong_root = tmp_path / "old"
    wrong = ["cart/screen", "cart_rules", "cart/rules_test", "cart/api/add_endpoint", "helpers/add_schema"]
    texts = {".lekalo14/project.yaml": "format: 1\n", ".lekalo14/patterns.yaml": patterns,
             ".lekalo14/design_patterns.yaml": designs,
             **{f"shop/{one}.py": "x = 1\n" for one in wrong}}
    for path, text in texts.items():
        (wrong_root / path).parent.mkdir(parents=True, exist_ok=True)
        (wrong_root / path).write_text(text, encoding="utf-8")
    git = ["git", "-C", str(wrong_root), "-c", "user.name=a", "-c", "user.email=a@example.com"]
    for words in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
        subprocess.run(git + words, check=True)
    answer = re.sub(r"[\d.]+ s\b", "0.1 s", _said(wrong_root, "check", "."))
    assert re.sub(r"since \w+", "", answer) == re.sub(r"since \w+", "", old)


def _said(root, *words):
    """The output of one lekalo14 command in a project."""
    return subprocess.run(
        [sys.executable, "-P", "-c", "from lekalo14.cli import main; raise SystemExit(main())", *words],
        cwd=root, capture_output=True, text=True, check=False).stdout


def test_the_pattern_of_why_judges_place_name_and_size(tmp_path):
    """The few lines under the problem do what the text says: the place, the name, the size."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    pattern = re.search(r"## What problem does it solve\?\n.*?```yaml\n(.*?)```", readme, re.S).group(1)
    files = {
        ".lekalo14/project.yaml": "format: 1\n",
        ".lekalo14/patterns.yaml": pattern,
        ".lekalo14/validators/max_300_lines.py": (
            '"""At most 300 lines."""\n\nBAD = "x\\n" * 301\n\n\n'
            'def max_300_lines(file):\n    """True, or what is wrong."""\n'
            '    return len(file.anywhere.splitlines()) <= 300 or "more than 300 lines"\n'),
        "app/mail_/mail_send.py": "x = 1\n",
        "app/mail_/send.py": "x = 1\n",
        "mail_send.py": "x = 1\n",
        "app/mail_/mail_long.py": "x = 1\n" * 301,
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    errors = " ".join(str(error) for error in lekalo14_check(tmp_path))
    for wrong in ("app/mail_/send.py", "mail_send.py:1", "app/mail_/mail_long.py"):
        assert wrong in errors, errors
    assert "app/mail_/mail_send.py" not in errors
