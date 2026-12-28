"""The rules of the score on small facts written by hand."""
import json
import tempfile
from pathlib import Path

from lekalo14_analyzer.steps.own import own_copies
from lekalo14_analyzer.steps.score import MOST_WAYS, score_facts


def rules(records, folder, page=None):
    """The answers by the name of the rule; every file exists and has one line unless its record says more."""
    for one in records:
        (folder / one['file']).write_text(one.get('text', 'x\n'))
    page = page or {'patterns': [], 'errors': [], 'files': []}
    return {one['id']: one for one in score_facts(records, folder, page)}


def record(name, uses=(), crit=None):
    """One class or module with the names it uses."""
    crit = crit or {}
    return {'name': name, 'file': name + '.py', 'uses': {u: 1 for u in uses}, 'kind': 'class', 'ext': [], 'crit': crit, 'span': {}, 'methods': {m: 1 for m in crit}}


def test_a_circle_names_only_its_files(tmp_path):
    """b, c and d use each other; a only looks at them; a dotted name belongs to its module."""
    got = rules([record('a', ['b.run']), record('b', ['c']), record('c', ['d.x.y']), record('d', ['b'])], tmp_path)['circles']
    assert (got['bad'], got['all'], got['share'], got['worst']) == (3, 4, 0.25, [['b.py', '', 3]])


def test_two_circles_and_a_bridge_stay_apart(tmp_path):
    """A one-way link between two circles joins nothing."""
    got = rules([record('a', ['b']), record('b', ['a', 'c']), record('c', ['d']), record('d', ['c'])], tmp_path)['circles']
    assert got['worst'] == [['a.py', '', 2], ['c.py', '', 2]]


def test_ways_begin_after_the_limit(tmp_path):
    """Ten ways are fine, eleven are not; a default value is an action but no way."""
    fine, bad = {'if': MOST_WAYS - 1, 'coalesce': 50}, {'if': MOST_WAYS}
    got = rules([record('a', crit={'fine': fine, 'bad': bad})], tmp_path)['ways']
    assert (got['bad'], got['worst'], got['share']) == (1, [['a.py', 'bad', 11]], round(1 - 10 / 69, 4))


def long_file(middle):
    """A file of 1,200 lines with two long functions; `middle` is the last line of the second one."""
    text = 'LIMIT = 1\nOTHER = 2\ndef one():\n' + '    a = 1\n' * 597 + 'def two():\n' + '    b = 1\n' * 598 + middle + '\n'
    return {**record('a'), 'text': text, 'span': {'one': [3, 600], 'two': [601, 1200]}}


def test_a_long_file_with_one_job_is_fine(tmp_path):
    """The second function calls the first one, so the file does one job however long it is."""
    got = rules([long_file('    one()')], tmp_path)['lines']
    assert (got['bad'], got['share']) == (0, 1)


def test_a_long_file_with_two_jobs_is_not(tmp_path):
    """Nothing ties the two functions together."""
    got = rules([long_file('    c = 1')], tmp_path)['lines']
    assert (got['bad'], got['share'], got['worst']) == (1, 0, [['a.py', '', 2]])



def jobs_of(text, span):
    """How many jobs the rule sees in one file of this text."""
    with tempfile.TemporaryDirectory() as folder:
        worst = rules([{**record('a'), 'text': text, 'span': span}], Path(folder))['lines']['worst']
    return worst[0][2] if worst else 1


def test_the_code_around_the_functions_ties_nothing():
    """`top level` and `fields` reach from the first line to the last one, over every function of the file."""
    text = long_file('    c = 1')['text']
    span = {'one': [3, 600], 'two': [601, 1200]}
    assert jobs_of(text, {**span, 'top level': [1, 1200]}) == 2
    assert jobs_of(text, {**span, 'fields': [1, 1200]}) == 2


def test_functions_belong_together_by_a_field_a_value_or_a_table():
    """`this.x`, a field of a class without `this`, an exported value and a table that names both functions."""
    def text(head, first, second):
        return head + '\nfunction one() {\n' + first + '\n' + '  a();\n' * 597 + '}\nfunction two() {\n' + second + '\n' + '  b();\n' * 597 + '}\n'

    span = {'one': [2, 601], 'two': [602, 1201]}
    assert jobs_of(text('', '', ''), span) == 2
    assert jobs_of(text('', '  this.x = 1;', '  return this.x;'), span) == 1
    assert jobs_of(text('  private final List<Item> rows;', '  rows.add(1);', '  rows.clear();'), span) == 1
    assert jobs_of(text('export const LIMIT = 5;', '  use(LIMIT);', '  use(LIMIT);'), span) == 1
    assert jobs_of(text('const WAYS = { one, two };', '', ''), span) == 1
    assert jobs_of(text('export { one, two };', '', ''), span) == 2, 'a list of exports is no common work'


def test_a_part_is_measured_by_the_whole_file():
    """Two small helpers in a long file of types are details, not two jobs."""
    text = 'type A = 1\n' * 1200 + 'def one():\n    a = 1\ndef two():\n    b = 1\n'
    assert jobs_of(text, {'one': [1201, 1202], 'two': [1203, 1204]}) == 1

def test_too_many_links_begin_after_thirteen(tmp_path):
    """Thirteen used files are fine, fourteen are not; a name outside the project is no link."""
    many = [record(f'x{i}') for i in range(14)]
    names = [one['name'] for one in many]
    got = rules([*many, record('a', names), record('b', [*names[:13], 'json.loads'])], tmp_path)['uses']
    assert (got['bad'], got['worst']) == (1, [['a.py', '', 14]])


def test_own_patterns_count_broken_and_missing_files(tmp_path):
    """A file without a pattern is no broken file, a pattern of a folder asks nothing, a missing part is an error."""
    page = {'patterns': [{'system': False, 'files': ['src/{name}.py']}, {'system': False, 'files': ['old/**']}],
            'errors': [['none', 'x.py', 1, '', ''], ['line', 'src/b.py', 1, '', ''], ['missing', 'src/m.py', 1, '', ''],
                       ['other', '.lekalo14/patterns.yaml', 1, '', '']],
            'files': [{'path': 'src/a.py', 'judged': [[0]]}, {'path': 'src/b.py', 'judged': [[0]]}, {'path': 'old/c.py', 'judged': [[1]]}]}
    got = rules([record('a')], tmp_path, page)['own']
    assert (got['bad'], got['all'], got['worst']) == (2, 3, [['src/b.py', '', 1], ['src/m.py', '', 0]])


def test_a_copy_that_uses_another_copy(tmp_path):
    """The shared file may be used by every copy, a file of another copy may not."""
    records = [record('a', ['b', 'shared']), record('b', ['shared']), record('shared', ['a'])]
    for one in records:
        (tmp_path / one['file']).write_text('x')
    got = {one['id']: one for one in score_facts(records, tmp_path, {'patterns': [], 'errors': [], 'files': []}, {'a.py': 'A', 'b.py': 'B'})}['apart']
    assert (got['bad'], got['all'], got['worst']) == (1, 2, [['a.py', 'B', 1]])


def body(names):
    """Lines of six words each: a name, =, a call and its argument."""
    return ''.join(f'{name} = make({name}1)\n' for name in names)


def test_copied_code_counts_the_second_place_only(tmp_path):
    """Twelve lines of 72 words stand in two files; comments and other names of imports do not hide the copy."""
    same = body('abcdefghijkl')
    first, second = {**record('a'), 'text': 'import one\n' + same}, {**record('b'), 'text': 'import two\n# note\n' + same + body('xyz')}
    got = rules([first, second], tmp_path)['copied']
    assert (got['bad'], got['worst'], got['share']) == (1, [['b.py', 'a.py', 12]], round(1 - 72 / 162, 4))


def test_a_shorter_piece_is_no_copy(tmp_path):
    """Eleven lines hold 66 words, less than the limit."""
    same = body('abcdefghijk')
    assert rules([{**record('a'), 'text': same}, {**record('b'), 'text': same}], tmp_path)['copied']['bad'] == 0


def test_a_long_row_of_alike_lines_is_no_copy_of_itself(tmp_path):
    """Fifteen equal lines overlap themselves; only what lies a whole piece further is a copy."""
    assert rules([{**record('a'), 'text': 'add(1, 2)\n' * 15}], tmp_path)['copied']['bad'] == 0


def test_levels_begin_after_six(tmp_path):
    """c0 has a parent from outside, so c5 stands on level six and c6 on level seven."""
    line = [{**record(f'c{i}'), 'ext': [f'c{i - 1}' if i else 'Outside']} for i in range(7)]
    got = rules(line, tmp_path)['levels']
    assert (got['bad'], got['worst']) == (1, [['c6.py', '', 7]])


def test_parameters_count_what_is_given(tmp_path):
    """`self`, a bare star and the commas inside a default value are no parameters."""
    few = 'def few(self, a, b=(1, 2, 3), *, c="x,y", d=f(1, 2), e, g, h, i, j, k):\n    pass'
    many = 'def many(a, b, c, d, e, f, g, h, i, j, k,):\n    pass'
    one = {**record('a'), 'text': few + '\n' + many + '\n', 'span': {'few': [1, 2], 'many': [3, 4]}}
    got = rules([one], tmp_path)['parameters']
    assert (got['bad'], got['all'], got['worst']) == (1, 2, [['a.py', 'many', 11]])


def test_the_copy_of_a_file_comes_from_its_folder():
    """A file no pattern names still lies in the folder of its copy; an unknown folder is no copy."""
    facts = {'patterns': [{'files': ['parts/{part}/Api.php', 'src/{name}.php']}]}
    page = f'<script id="data" type="application/json">{json.dumps(facts)}</script>'
    files = ['parts/A/deep/x.php', 'parts/Base/x.php', 'parts/x.php', 'other/A/x.php']
    assert own_copies(page, 'part', {'A', 'B'}, files) == {'parts/A/deep/x.php': 'A'}
    assert own_copies(page, '', set(), files) == {}


def test_a_drafted_pattern_describes_nothing(tmp_path):
    """`lekalo14 init` writes TODO: no person has described a kind of file yet."""
    page = {'patterns': [{'description': 'TODO', 'system': False, 'files': ['*.py']}], 'errors': [], 'files': [{'path': 'a.py', 'judged': [[0, 0, {}]]}]}
    (tmp_path / 'a.py').write_text('x')
    got = {one['id']: one for one in score_facts([record('a')], tmp_path, page)}['own']
    assert (got['share'], got['all']) == (0, 0)


def test_parameters_counted_by_the_scanner_are_taken(tmp_path):
    """A reader of another language counts them itself."""
    one = {**record('a'), 'text': 'x\n', 'span': {'f': [1, 1]}, 'params': {'f': 12}}
    assert rules([one], tmp_path)['parameters']['worst'] == [['a.py', 'f', 12]]
