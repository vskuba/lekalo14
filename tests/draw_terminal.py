"""Draws docs/img/stopped-*.svg, the output of a stopped deploy, and file-*.svg, the orange names.

Run it after the output changed: python tests/draw_terminal.py
"""
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

THEMES = {
    "dark": {"page": "#161b22", "edge": "#3d444d", "": "#e6edf3", "1": "#ffffff", "90": "#9198a1",
             "1;31": "#ff7b72", "32": "#56d364", "1;32": "#56d364", "33": "#e3b341",
             "94": "#6cb6ff", "38;5;141": "#c297ff", "1;38;5;208": "#ffa040"},
    "light": {"page": "#ffffff", "edge": "#c9d1de", "": "#1f2328", "1": "#000000", "90": "#59636e",
              "1;31": "#c4162a", "32": "#116329", "1;32": "#116329", "33": "#7d4e00",
              "94": "#0550ae", "38;5;141": "#7a3ec8", "1;38;5;208": "#b04500"},
}
SIZES = {"": (880, 104, 21), "-phone": (360, 45, 20)}
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono','Liberation Mono',monospace"
_CODE = re.compile(r"\x1b\[([0-9;]*)m")


def draw_terminal(painted: str, theme: str, size: str, label: str) -> str:
    """One terminal window as SVG: the same words and the same colours."""
    colours = THEMES[theme]
    width, columns, step = SIZES[size]
    rows = [part for line in ("$ ./deploy.sh\n" + painted).split("\n")
            for part in _wrap(_letters(line), columns, bool(size))]
    letter = (width - 32) / columns
    height = 44 + step * len(rows) + 14
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
           f'height="{height}" role="img" aria-label="{escape(label, {chr(34): "&quot;"})}">',
           f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="10" '
           f'style="fill:{colours["page"]};stroke:{colours["edge"]};stroke-width:1.5"/>']
    out += [f'<circle cx="{20 + 16 * place}" cy="19" r="5" style="fill:{colours["edge"]}"/>'
            for place in range(3)]
    for number, row in enumerate(rows):
        for start, code, words in _runs(row):
            weight = 700 if code.startswith("1") else 400
            out.append(
                f'<text x="{16 + start * letter:.1f}" y="{54 + number * step}" xml:space="preserve" '
                f'textLength="{len(words) * letter:.1f}" style="font:{weight} {letter / 0.602:.1f}px '
                f'{FONT};fill:{colours[code]}">{escape(words)}</text>')
    return "\n".join([*out, "</svg>", ""])


def draw_name(name: str) -> tuple[str, int, str]:
    """A file name in orange: GitHub and PyPI give text no colour. The picture, its width, its SVG."""
    wide = round(len(name) * 8.2)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide + 12} 22" width="{wide + 12}" '
           f'height="22" role="img" aria-label="{escape(name)}">\n'
           '<rect width="100%" height="100%" rx="6" style="fill:#818b98;fill-opacity:.16"/>\n'
           f'<text x="6" y="15.6" textLength="{wide}" style="font:600 13.6px {FONT};fill:#d9730d">'
           f'{escape(name)}</text>\n</svg>\n')
    return "file-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") + ".svg", wide + 12, svg


def _letters(line: str) -> list[tuple[str, str]]:
    """Every letter of a line with the colour code it is printed in."""
    letters, code, place = [], "", 0
    for match in _CODE.finditer(line):
        letters += [(char, code) for char in line[place:match.start()]]
        code, place = match.group(1).strip("0") if match.group(1) == "0" else match.group(1), match.end()
    return letters + [(char, code) for char in line[place:]]


def _wrap(row: list, columns: int, narrow: bool) -> list[list]:
    """A phone gets the text without the left column, long lines go on below their start."""
    if not narrow:
        assert len(row) <= columns, "".join(char for char, _code in row)
        return [row]
    text = "".join(char for char, _code in row)
    head = re.match(r"(STOPPED|LOST|files) +", text)
    if text.startswith(" " * 9):
        row = row[9:]
    elif head:
        row = row[:len(head.group(1))] + row[head.end() - 1:]
    indent = len(re.match(r" *(?:[12]\. )?", "".join(char for char, _code in row)).group())
    rows = []
    while len(row) > columns:
        words = "".join(char for char, _code in row)
        cut = words.rfind(" ", indent + 1, columns + 1)
        cut = cut if cut > 0 else columns
        rows.append(row[:cut])
        row = [(" ", "")] * indent + row[cut:][1 if words[cut:cut + 1] == " " else 0:]
    return [*rows, row]


def _runs(row: list) -> list[tuple[int, str, str]]:
    """Neighbouring letters of one colour together: the column, the code and the words."""
    runs = []
    for column, (char, code) in enumerate(row):
        if runs and runs[-1][1] == code:
            runs[-1][2].append(char)
        else:
            runs.append((column, code, [char]))
    answer = []
    for column, code, chars in runs:
        words = "".join(chars)
        start = len(words) - len(words.lstrip())
        if words.strip():
            answer.append((column + start, code, words.strip()))
    return answer


if __name__ == "__main__":
    import tempfile
    sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).parent)]
    from test_readme_deploy import pictures
    for name, picture in pictures(Path(tempfile.mkdtemp())).items():
        (Path(__file__).resolve().parents[1] / "docs/img" / name).write_text(picture, encoding="utf-8")
