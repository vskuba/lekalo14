"""README drawings: they are present, plain and shown through the one img fallback."""
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from lekalo14 import lekalo14_check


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
)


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
    """PyPI has no relative pictures; the img fallback itself is absolute."""
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    base = "https://raw.githubusercontent.com/vskuba/lekalo14/master/docs/img/"
    for name in IMAGES:
        assert f"{base}{name}" in readme, name
    assert "<picture>" in readme
    assert "<img " in readme
    assert 'alt="Every file is cut from a pattern.' in readme
    assert "pip install lekalo14\n" in readme
    assert not re.search(r"\]\((?!https://|#)", readme), "PyPI opens no relative link"


def test_readme_pictures_parse_with_src_width_and_alt_only():
    """Every <img> parses with exactly src, width and alt, and every address exists."""
    root = Path(__file__).resolve().parents[1]
    parser = _ImgCollector()
    parser.feed((root / "README.md").read_text(encoding="utf-8"))
    assert parser.imgs, "no <img> in the README"
    for img in parser.imgs:
        assert set(img) - {"align"} == {"src", "width", "alt"}, img
        assert img["alt"].strip(), img
    addresses = [img["src"] for img in parser.imgs] + parser.srcsets
    for address in addresses:
        assert "docs/img/" in address, address
        name = address.rsplit("docs/img/", 1)[1].split()[0]
        assert (root / "docs" / "img" / name).is_file(), name


def test_the_answers_in_the_readme_are_the_real_ones(tmp_path):
    """The examples of check with errors and of map are what lekalo14 says about such a project."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    patterns = re.search(r"```yaml\n(python_file:\n.*?)```", readme, re.S).group(1)
    shown = re.search(r"```yaml\n( *ERRORS.*?)\n *```", readme, re.S).group(1)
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
    asked = re.search(r"```yaml\n\$ lekalo14 map (\S+)\n(.*?)```", readme, re.S)
    told = subprocess.run(
        [sys.executable, "-P", "-c", "from lekalo14.cli import main; raise SystemExit(main())",
         "map", asked.group(1)], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert (told.returncode, told.stdout) == (0, asked.group(2))


def test_the_architecture_of_the_readme_answers_as_shown(tmp_path):
    """The plan, the first file of a new project and the errors of an old one are real."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    part = readme.split("## Give your project an architecture")[1]
    patterns, designs, plan, new, old = re.findall(r"```yaml\n(.*?)```", part, re.S)[:5]
    whole = ["cart/screen", "cart/rules", "cart/rules_test", "cart/api/add_endpoint", "cart/api/add_schema"]
    wrong = ["cart/screen", "cart_rules", "cart/rules_test", "cart/api/add_endpoint", "helpers/add_schema"]
    for name, files, first, shown in (("new", whole, "search/screen", new), ("old", wrong, None, old)):
        root = tmp_path / name
        texts = {".lekalo14/project.yaml": "format: 1\n", ".lekalo14/patterns.yaml": patterns,
                 ".lekalo14/design_patterns.yaml": designs, **{f"shop/{one}.py": "x = 1\n" for one in files}}
        for path, text in texts.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text, encoding="utf-8")
        git = ["git", "-C", str(root), "-c", "user.name=a", "-c", "user.email=a@example.com"]
        for words in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "base"]):
            subprocess.run(git + words, check=True)
        if first:
            (root / "shop/search").mkdir()
            (root / f"shop/{first}.py").write_text("x = 1\n", encoding="utf-8")
        assert _said(root, "map", "feature") == plan
        answer = re.sub(r"[\d.]+ s\b", "0.1 s", _said(root, "check", "."))
        assert re.sub(r"since \w+", "", answer) == re.sub(r"since \w+", "", shown)


def test_the_page_of_design_patterns_answers_as_shown(tmp_path):
    """Its example is run: the plan, a new feature, half an action, a softer rule and an exception."""
    page = (Path(__file__).resolve().parents[1] / "docs/design_patterns.md").read_text(encoding="utf-8")
    patterns, designs, plan, new, half, lost, wait, _several = re.findall(r"```yaml\n(.*?)```", page, re.S)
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
