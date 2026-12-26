"""Text with gaps: paths, lines and filling."""
import time

import pytest

from lekalo14.gaps import GapError, gaps_bind, gaps_line, gaps_path

TOOL = 'tools/{topic}_/{topic}_{matter?}.py'


@pytest.mark.parametrize('path, names', [
    ('tools/db_/db_read.py', {'topic': 'db', 'matter': 'read'}),
    ('tools/db_/db_.py', {'topic': 'db', 'matter': ''}),
    ('tools/a_b_/a_b_c_d.py', {'topic': 'a_b', 'matter': 'c_d'}),
    ('tools/db_/log_read.py', None),
    ('tools/db_/sub/db_read.py', None),
    ('tools/db_/db_read.py\n', None),
    ('tools/db_/db_Read.py', {'topic': 'db', 'matter': 'Read'}),
    ('tools/db-1_/db-1_Read-2.py', {'topic': 'db-1', 'matter': 'Read-2'}),
    ('tools/db_/db_r\u0435ad.py', None),
])
def test_path_reads_its_names(path, names):
    """A repeated name repeats its text; other letters, folders and line ends do not fit."""
    assert gaps_path(TOOL).match(path) == names


@pytest.mark.parametrize('raw, path, fits', [
    ('**/conftest.py', 'conftest.py', True),
    ('**/conftest.py', 'a/b/conftest.py', True),
    ('**/conftest.py', 'a/myconftest.py', False),
    ('docs/**', 'docs/a/b.md', True),
    ('docs/*.md', 'docs/a/b.md', False),
    ('docs/*.md', 'docs/a-b c.md', True),
])
def test_stars_keep_to_their_folders(raw, path, fits):
    """One star stays inside a folder, two cover any number of them, none included."""
    assert (gaps_path(raw).match(path) is not None) is fits


def test_line_ignores_indentation_and_gives_every_place():
    """Each fitting line is found with its number; a word with nothing after it does not fit."""
    text = 'port("billing.port")\n    port("mail-1.port")  \nport()\n'
    assert gaps_line('port("{key}")').lines(text) == [
        (1, {'key': 'billing.port'}), (2, {'key': 'mail-1.port'})]
    assert gaps_line('Search: *').lines('Search:\nSearch: rows') == [(2, {})]


def test_fill_needs_every_name():
    """A link path is the text with its names; an unknown name gives nothing."""
    path = gaps_path('tools/{topic}_/{topic}_{matter?}_test.py')
    assert path.fill({'topic': 'db', 'matter': ''}) == 'tools/db_/db__test.py'
    assert path.fill({'topic': 'db'}) is None


def test_binding_an_empty_optional_gap_at_the_edge():
    """An empty optional capture at the line edge still binds to a usable line."""
    bound = gaps_bind(gaps_line("Search: {name?}"), (("name", ""),))
    assert bound.raw == "Search:"
    assert bound.match("Search:") == {}


@pytest.mark.parametrize('compile_it, raw', [
    (gaps_path, '**'), (gaps_path, '*/{name}'), (gaps_path, '*.*'), (gaps_path, '/etc/x'),
    (gaps_path, '../x'), (gaps_path, 'a//b'), (gaps_path, 'a**/b'), (gaps_path, 'a/{Name}.py'),
    (gaps_path, 'a/{}.py'), (gaps_line, '*'), (gaps_line, ' Search: *'), (gaps_line, 'a **'),
    (gaps_line, 'a*a*a*a*a*a'), (gaps_line, 'a {x}{y}'), (gaps_line, 'a {x}*'),
])
def test_wrong_text_is_refused(compile_it, raw):
    """What accepts everything, leaves the project or cannot be read is an error at once."""
    with pytest.raises(GapError):
        compile_it(raw)


@pytest.mark.parametrize('raw, text', [
    ('{a}a*a*a*a*!', 'a' * 2000), ('*a*a*a*a!', 'a' * 2000),
    ('{a}-{b}-{c}-{d}!', '-' * 2000), ('* {a}-{b}!', ' a-' * 666),
])
def test_a_crafted_line_does_not_hang(raw, text):
    """The most gaps a line may have, on the longest line that almost fits."""
    start = time.perf_counter()
    assert gaps_line(raw).match(text) is None
    assert time.perf_counter() - start < 2


def test_a_line_of_one_megabyte_is_judged_linearly():
    """A long line is read like any other: several stars, one megabyte, linear time."""
    line = "x" * (1024 * 1024 - 2) + "yz"
    start = time.perf_counter()
    assert gaps_line("*x*y*z*").match(line) is not None
    assert gaps_line("*x*y*z*").lines(line) == [(1, {})]
    assert time.perf_counter() - start < 2
    assert gaps_line("x*").lines("ok\n" + "x" * 2001) == [(2, {})]


@pytest.mark.parametrize('raw, text, fits', [
    ('*a*b', 'xaxbxb', True), ('# * — *', '# A — b — c', True), ('def test_*(*', 'def test_x(a):', True),
    ('a*', 'a', True), ('*.x.x', 'q.x.x.x', True),
])
def test_stars_find_every_way_to_fit(raw, text, fits):
    """Keeping the shortest text loses nothing when only stars are used."""
    assert (gaps_line(raw).match(text) is not None) is fits


def test_folders_are_tried_again():
    """Two stars may take more folders when the first try does not lead to the end."""
    assert gaps_path('**/x/*.md').match('x/x/1.md') == {}
