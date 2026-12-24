"""README drawings: they are present, plain and shown through the one img fallback."""
from html.parser import HTMLParser
from pathlib import Path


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
    assert readme.index("## Install") < readme.index("## How it is built")
    assert "pip install git+https://github.com/vskuba/lekalo14" in readme
    assert readme.index("card-light.svg") < readme.index("## Why")
    assert readme.index("challenge-light.svg") < readme.index("card-light.svg")
    assert "(#can-your-ai-break-the-lock)" in readme
    assert (readme.index("## How it works")
            < readme.index("## Can your AI break the lock?")
            < readme.index("## One full pattern"))


def test_readme_pictures_parse_with_src_width_and_alt_only():
    """Every <img> parses with exactly src, width and alt, and every address exists."""
    root = Path(__file__).resolve().parents[1]
    parser = _ImgCollector()
    parser.feed((root / "README.md").read_text(encoding="utf-8"))
    assert parser.imgs, "no <img> in the README"
    for img in parser.imgs:
        assert set(img) == {"src", "width", "alt"}, img
        assert img["alt"].strip(), img
    addresses = [img["src"] for img in parser.imgs] + parser.srcsets
    for address in addresses:
        assert "docs/img/" in address, address
        name = address.rsplit("docs/img/", 1)[1].split()[0]
        assert (root / "docs" / "img" / name).is_file(), name
