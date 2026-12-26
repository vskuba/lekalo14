"""Mechanical facts of a Java, C# or Rust project: types, functions, links. Reads only.

    scan_tree.py java|cs|rust ROOT OUT DIR [DIR ...]

The tree comes from the grammar of the language (tree-sitter); a file whose tree has a hole is named, never hidden.
"""
import json, os, sys


from .languages.csharp import CSharp
from .languages.java import Java
from .languages.rust import Rust

sys.setrecursionlimit(20000)
LANGUAGES = {'java': Java, 'cs': CSharp, 'rust': Rust}


def scan(lang, root, dirs):
    language = LANGUAGES[lang](root)
    language.read(dirs)
    language.declare()
    return language.facts(), language.files, language.bad


def main(lang, root, out, *dirs):
    rows, files, bad = scan(lang, root, dirs)
    with open(out, 'w', encoding='utf8') as f:
        json.dump(rows, f, ensure_ascii=False)
    print(f'{files} files, {len(rows)} records, bad {len(bad)}')
    print(*bad, sep='\n' if bad else '')


if __name__ == '__main__':
    if len(sys.argv) < 5 or sys.argv[1] not in LANGUAGES:
        sys.exit(__doc__)
    main(*sys.argv[1:])
