"""The scanner: one table, four places, and the traps of every language."""
import pytest

from lekalo14.gaps import gaps_line
from lekalo14.scanner import TABLE, CannotTakeApart, take_apart
from lekalo14.view import Cache, FileView

SAMPLES = {
    "x.py": (
        '"""Search: module\nDocumentation: doc\n"""\n'
        '# Search: line\n'
        'API = "http://x"  # test\n'
    ),
    "x.php": (
        'outside http://x\n'
        '<?php\n'
        '// Search: line\n'
        '/* Search: block */\n'
        '$api = "http://x"; # test\n'
        '?>\n'
        'after\n'
    ),
    "x.js": (
        '// Search: line\n'
        '/* Search: block */\n'
        'const api = "http://x"; // test\n'
    ),
    "x.ts": (
        '// Search: line\n'
        'const api = "http://x"; // test\n'
    ),
    "x.css": (
        '/* Search: block */\n'
        '.api { content: "http://x"; } /* test */\n'
    ),
    "x.sh": (
        '#!/bin/sh\n'
        '# Search: line\n'
        'api="http://x" # test\n'
    ),
    "x.sql": (
        '-- Search: line\n'
        '/* Search: block */\n'
        "SELECT 'http://x'; -- test\n"
    ),
    "x.yaml": (
        'key: "http://x # not comment" # Search: line\n'
    ),
    "x.toml": (
        'key = "http://x # not comment" # Search: line\n'
    ),
    "x.ini": (
        '; Search: line\n'
        'key = "http://x # not comment" # test\n'
    ),
    "x.env": (
        '# Search: line\n'
        'API="http://x # not comment" # test\n'
    ),
    "x.service": (
        '# Search: line\n'
        'ExecStart=/bin/echo "http://x" # test\n'
    ),
    "Dockerfile": (
        '# Search: line\n'
        'RUN echo "http://x" # test\n'
    ),
    "x.md": (
        'text "http://x" # not comment\n'
        '<!-- Search: line -->\n'
    ),
    "x.html": (
        '<p>"http://x" # not comment</p>\n'
        '<!-- Search: line -->\n'
    ),
    "x.json": (
        '{"url": "http://x", "text": "Search: line"}\n'
    ),
    "x.unknown": (
        'text "http://x" # Search: line\n'
    ),
}


def test_every_language_takes_apart_without_overlap():
    """Each sample has the four places, and comment and code keep only their own characters."""
    for name, text in SAMPLES.items():
        places = take_apart(name, text)
        assert places.anywhere == text
        assert len(places.text.splitlines()) == len(text.splitlines())
        assert "Search:" in places.comment or "Search:" in places.text or "Search:" in places.code
        assert "http://x" in places.text or name.endswith((".json", ".unknown"))
        assert "//" not in places.comment or "http" in places.anywhere


def test_quotes_protect_a_comment_mark_and_a_comment_hides_a_quote():
    """`//` inside quotes is not a comment, and a quote inside a comment opens nothing."""
    for name in ("x.php", "x.js", "x.ts", "x.css", "x.sh", "x.sql"):
        text = SAMPLES[name]
        places = take_apart(name, text)
        assert "http://x" in places.text
        assert "http://x" not in places.comment
        assert "test" in places.comment
        assert "Search: line" in places.comment or name == "x.css"
    php = take_apart("x.php", '<?php\n// don\'t open\n$x = "http://x";\n?>\n')
    assert "don't open" in php.comment
    assert "http://x" in php.text
    assert '"' not in php.text


def test_code_keeps_quotes_empty_and_text_keeps_words():
    """The code place keeps the quote marks empty; the text place keeps the words."""
    places = take_apart("x.js", 'const api = "http://x"; // test\n')
    assert '"        "' in places.code
    assert "http://x" in places.text
    assert "test" in places.comment


def test_python_docstrings_are_comments_and_ordinary_strings_are_text():
    """Python docstrings belong to comment; ordinary string words belong to text."""
    places = take_apart("x.py", SAMPLES["x.py"])
    assert "Search: module" in places.comment
    assert "Documentation: doc" in places.comment
    assert "Search: line" in places.comment
    assert "http://x" in places.text
    assert "API" in places.code
    assert '"' in places.code


def test_php_outside_tags_and_here_document_are_text():
    """PHP outside `<?php` is text, and a here-document is text."""
    places = take_apart("x.php", "outside\n<?php\n$text = <<<TXT\nSearch: here\nTXT;\n?>\nafter\n")
    assert "outside" in places.text
    assert "after" in places.text
    assert "Search: here" in places.text
    assert "Search: here" not in places.code
    assert "<?php" not in places.text
    assert "<?php" not in places.code


def test_json_and_unknown_are_all_text():
    """JSON and an unknown extension have no code and no comments: the file is text."""
    for name in ("x.json", "x.unknown"):
        places = take_apart(name, SAMPLES[name])
        assert places.code is None
        assert places.comment == ""
        assert places.text == SAMPLES[name]


def test_open_quote_is_one_error_at_its_line():
    """An open quote cannot be taken apart, and the error names its line."""
    with pytest.raises(CannotTakeApart) as caught:
        take_apart("x.js", 'const a = "open\n')
    assert caught.value.line == 1
    with pytest.raises(CannotTakeApart) as caught:
        take_apart("x.py", 'def x(:\n')
    assert caught.value.line == 1


def test_comment_marks_are_removed_before_comparison():
    """The same `Search: *` line is written without the marks of each language."""
    for name, text in (
        ("x.py", '# Search: same\n'),
        ("x.js", '// Search: same\n'),
        ("x.sql", '-- Search: same\n'),
        ("x.html", '<!-- Search: same -->\n'),
        ("x.yaml", '# Search: same\n'),
    ):
        places = take_apart(name, text)
        assert "Search: same" in places.comment
        assert "# Search" not in places.comment
        assert "// Search" not in places.comment
        assert "-- Search" not in places.comment
        assert "<!-- Search" not in places.comment


def test_every_python_docstring_is_a_comment():
    """Module, class, function and async function docstrings all belong to comment."""
    text = ('"""moduledoc"""\n\nclass C:\n    """classdoc"""\n\n'
            'def f():\n    """functiondoc"""\n\nasync def g():\n    """asyncdoc"""\n')
    places = take_apart("x.py", text)
    for word in ("moduledoc", "classdoc", "functiondoc", "asyncdoc"):
        assert word in places.comment
        assert word not in places.code
        assert word not in places.text


def test_php_close_tag_inside_a_string_does_not_end_php():
    """A `?>` inside a PHP string is text, not the close of the PHP block."""
    places = take_apart("x.php", '<?php\n$x = "?>"; // real\n?>\nafter\n')
    assert "after" in places.text
    assert "real" in places.comment
    assert "?>" in places.text


def test_shell_here_document_is_text():
    """A shell here-document body is text, even when it starts with a comment mark."""
    places = take_apart("x.sh", 'cat <<EOF\nSearch: here\n# not comment\nEOF\n# real\n')
    assert "Search: here" in places.text
    assert "# not comment" in places.text
    assert "real" in places.comment
    assert "Search: here" not in places.code


def test_block_comment_leading_stars_are_removed():
    """A leading star in a block comment is a mark, not part of the required line."""
    for name in ("x.js", "x.css", "x.sql"):
        places = take_apart(name, '/*\n * Search: same\n */\n')
        assert "Search: same" in places.comment
        assert "* Search" not in places.comment


def test_comment_and_code_never_overlap():
    """Every character belongs to one place or none, and comment and code do not overlap."""
    for name, text in SAMPLES.items():
        places = take_apart(name, text)
        for index in range(len(text)):
            comment = places.comment[index] if index < len(places.comment) else " "
            code = places.code[index] if places.code is not None and index < len(places.code) else " "
            if comment not in " \r\n":
                assert code in " \r\n"


def test_python_line_ends_only_at_a_new_line():
    """A form feed and U+2028 inside a comment do not start a tokenize line."""
    for mark in ("\x0c", "\u2028"):
        text = f"x = 1\n# a{mark}b\n# Search: line\n"
        places = take_apart("x.py", text)
        assert "Search: line" in places.comment
        assert "Search: line" not in places.code
        assert "Search: line" not in places.text
        assert "a" + mark + "b" in places.comment


def test_python_f_string_words_are_text_and_expression_is_code():
    """An f-string keeps its quotes in code, its literal words in text, its expression in code."""
    places = take_apart("x.py", 'x = f"hello {name} http://x"\n')
    assert "http://x" in places.text
    assert "name" in places.code
    assert "hello" not in places.code
    assert 'f"' in places.code


FIND_SAMPLES = {
    "python": ("x.py", '"""Documentation: docs/a.md"""\n'),
    "php": ("x.php", "<?php\n// Documentation: docs/a.md\n"),
    "javascript": ("x.js", "// Documentation: docs/a.md\n"),
    "css": ("x.css", "/* Documentation: docs/a.md */\n"),
    "shell": ("x.sh", "# Documentation: docs/a.md\n"),
    "sql": ("x.sql", "-- Documentation: docs/a.md\n"),
    "yaml": ("x.yaml", "# Documentation: docs/a.md\n"),
    "toml": ("x.toml", "# Documentation: docs/a.md\n"),
    "ini": ("x.ini", "; Documentation: docs/a.md\n"),
    "env": (".env", "# Documentation: docs/a.md\n"),
    "systemd": ("x.service", "# Documentation: docs/a.md\n"),
    "dockerfile": ("Dockerfile", "# Documentation: docs/a.md\n"),
    "markdown": ("x.md", "<!-- Documentation: docs/a.md -->\n"),
    "html": ("x.html", "<!-- Documentation: docs/a.md -->\n"),
    "json": ("x.json", "Documentation: docs/a.md\n"),
}


@pytest.mark.parametrize("language", TABLE, ids=lambda lang: lang.name)
def test_find_returns_what_contain_accepts_in_every_language(language, tmp_path):
    """Every table row: what contain accepts, find returns without its closing mark."""
    name, text = FIND_SAMPLES[language.name]
    (tmp_path / name).write_text(text)
    places = take_apart(name, text)
    gap = gaps_line("Documentation: *")
    accepted = [getattr(places, place) for place in ("comment", "text")
                if getattr(places, place) is not None and gap.lines(getattr(places, place))]
    assert accepted
    view = FileView(tmp_path, name, Cache(), [name])
    assert view.find("Documentation: *") == ["docs/a.md"]


def test_find_counts_one_line_found_in_a_place_and_raw_once(tmp_path):
    """A line found both with its mark off and raw counts once, in file order."""
    (tmp_path / "x.py").write_text("# Documentation: docs/a.md\n# Documentation: docs/b.md\n")
    view = FileView(tmp_path, "x.py", Cache(), ["x.py"])
    assert view.find("*Documentation: *") == [("", "docs/a.md"), ("", "docs/b.md")]
