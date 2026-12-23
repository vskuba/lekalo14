"""Text with gaps: the one language of paths, required lines and links."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

GAP = re.compile(r'\{([^{}]*)\}|(\*\*/)|(\*\*)|(\*)')
NAME = re.compile(r'[a-z][a-z0-9_]*')
STARS = 4
LONG = 2000


class GapError(ValueError):
    """The text with gaps is written wrongly."""


@dataclass(frozen=True)
class Gaps:
    """One compiled text: `match` reads the names out of a path or a line, `fill` puts them in."""

    raw: str
    names: tuple[str, ...]
    regex: re.Pattern[str]

    def match(self, text: str) -> dict[str, str] | None:
        """The remembered names when the whole text fits, otherwise None."""
        found = self.regex.fullmatch(text)
        return found.groupdict() if found else None

    def lines(self, text: str) -> list[tuple[int, dict[str, str]]]:
        """Every fitting line as (number, names); indentation and trailing spaces do not matter.

        A line longer than LONG is not read: `gaps_long_lines` names it for the caller.
        """
        rows = ((number, self.match(line.strip()))
                for number, line in enumerate(text.splitlines(), 1) if len(line) <= LONG)
        return [(number, names) for number, names in rows if names is not None]

    def fill(self, names: dict[str, str]) -> str | None:
        """The text with the names in place of the gaps; None when a name is unknown."""
        if '*' in self.raw or any(name not in names for name in self.names):
            return None
        return GAP.sub(lambda gap: names[gap[1].rstrip('?')], self.raw)


def gaps_path(raw: str) -> Gaps:
    """Compile a path: names are `a-z 0-9 _`, `*` stays inside a folder, `**` is any folders."""
    parts = raw.split('/')
    if any(part in ('', '.', '..') for part in parts) or '\\' in raw:
        raise GapError(f'{raw!r}: write a path from the project root, with single slashes')
    if any('**' in part and part != '**' for part in parts):
        raise GapError(f'{raw!r}: `**` stands alone between slashes')
    return _gaps_compile(raw, name='[a-z0-9_]', star='[^/]*')


def gaps_line(raw: str) -> Gaps:
    """Compile a line: names may also hold `A-Z . -`, `*` is anything on the line."""
    if raw != raw.strip() or '\n' in raw:
        raise GapError(f'{raw!r}: write one line without spaces around it')
    if '**' in raw:
        raise GapError(f'{raw!r}: `**` belongs to paths')
    if raw.count('*') > STARS:
        raise GapError(f'{raw!r}: at most {STARS} `*` in a line')
    return _gaps_compile(raw, name='[A-Za-z0-9_.-]', star='.*')


@lru_cache(maxsize=65536)
def gaps_bind(gap: Gaps, names: tuple[tuple[str, str], ...]) -> Gaps:
    """The line with the names its file already has: the same name is the same text."""
    known = dict(names)
    raw = GAP.sub(lambda one: known.get((one[1] or '').rstrip('?'), one[0]), gap.raw)
    return gap if raw == gap.raw else gaps_line(raw)


def gaps_long_lines(text: str) -> list[int]:
    """Numbers of the lines too long to judge: a forbidden line could hide in one."""
    return [number for number, line in enumerate(text.splitlines(), 1) if len(line) > LONG]


def _gaps_compile(raw: str, name: str, star: str) -> Gaps:
    """Turn the text into one regular expression that never tries a choice twice.

    A gap takes the shortest text up to what follows it and keeps it (an atomic group), so the
    time grows with the length of the line and not with the number of ways to split it.
    """
    found = list(GAP.finditer(raw))
    ends = [gap.start() for gap in found[1:]] + [len(raw)]
    after = [raw[gap.end():end] for gap, end in zip(found, ends)]
    head = raw[:found[0].start()] if found else raw
    if not re.search(r'\w|[^\s\w/.]', head + ''.join(after)):
        raise GapError(f'{raw!r}: needs some fixed text besides the gaps')
    names: list[str] = []
    out, opened = re.escape(head), 0
    for index, (gap, text) in enumerate(zip(found, after)):
        last = index == len(found) - 1
        if not text and not last and not gap[2]:
            raise GapError(f'{raw!r}: two gaps touch, nothing tells where one ends')
        tail = re.escape(text) + (r'\Z' if last else '')
        if gap[1] is not None:
            word = gap[1].removesuffix('?')
            if not NAME.fullmatch(word):
                raise GapError(f'{raw!r}: a gap is {{name}} or {{name?}}, letters a-z, digits, _')
            if word in names:
                out += f'(?P={word}){tail}'
                continue
            names.append(word)
            out += f'(?>(?P<{word}>{name}{"*" if gap[1].endswith("?") else "+"}?){tail})'
        elif gap[4]:
            out += ')' * opened + f'(?>{star}?{tail}'
            opened = 1
        else:
            out += ')' * opened + ('(?:[^/]+/)*' if gap[2] else '.*') + tail
            opened = 0
    return Gaps(raw, tuple(names), re.compile(out + ')' * opened))
