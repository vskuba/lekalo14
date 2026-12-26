"""What init proposes for a project: groups, lines, files and the test."""
import yaml

from lekalo14.propose import propose_files
from lekalo14.drafts import propose_model
from lekalo14.drafts.groups import propose_groups
from lekalo14.drafts.sources import propose_lines


def test_groups_repeat_the_folder_name_as_one_gap():
    """The topic in a folder is the same gap in the file name; test and source stay apart."""
    paths = ['app/tools/db_/db_.py', 'app/tools/db_/db_read.py']
    paths += ['app/tools/ci_/ci_.py', 'app/tools/ci_/ci_run.py']
    paths += ['app/tools/db_/db_read_test.py', 'app/tools/db_/db_.py']
    paths += ['app/tools/ci_/ci_run_test.py', 'app/tools/ci_/ci_.py']
    paths += ['app/tools/db_/db_.py', 'app/tools/db_/db_more_test.py']
    groups = {g['name']: g for g in propose_groups(sorted(set(paths)))}
    assert groups['tool']['path'] == 'app/tools/{topic}_/{topic}_{matter?}.py'
    assert groups['tool_test']['path'] == 'app/tools/{topic}_/{topic}_{matter?}_test.py'


def test_groups_keep_a_test_prefix_before_the_name():
    """A test_ prefix is fixed in the file segment, the rest becomes the name."""
    paths = ['tests/test_a.py', 'tests/test_b.py', 'tests/test_c.py']
    group = propose_groups(paths)[0]
    assert group['path'] == 'tests/test_{name}.py'
    assert group['name'] == 'test'


def test_a_group_of_two_is_not_a_pattern():
    """A proposal needs at least three files."""
    assert propose_groups(['docs/a.md', 'docs/b.md']) == []


def test_leftovers_are_one_place_pattern_with_exact_names(tmp_path):
    """Everything no group takes is listed by name under other."""
    paths = ['docs/a.md', 'docs/b.md', 'docs/c.md', 'notes.md', 'README.md']
    (tmp_path / 'docs').mkdir()
    for path in paths[:3]:
        (tmp_path / path).write_text('# Page — x\n')
    model = propose_model(tmp_path, paths)
    other = model[-1]
    assert other['name'] == 'other'
    assert other['files'] == ['README.md', 'notes.md']


def test_a_file_that_does_not_fit_one_topic_widens_the_pattern():
    """A misfit stays in its group and becomes a wider gap rather than rest."""
    paths = [
        'app/tools/db_/db_.py', 'app/tools/db_/db_read.py',
        'app/tools/ci_/ci_.py', 'app/tools/ci_/ci_run.py',
        'app/tools/provider_/crypto_callback.py',
    ]
    groups = propose_groups(paths)
    assert sorted(path for group in groups for path in group['files']) == sorted(paths)


def test_lines_take_a_label_only_when_it_stands_in_nine_of_ten(tmp_path):
    """A label beginning that is in nine of ten files becomes one required line."""
    files = []
    for number in range(10):
        path = f'mod/n{number}.py'
        (tmp_path / 'mod').mkdir(exist_ok=True)
        text = f'"""Search: thing {number}\nDocumentation: page{number}\n"""\n'
        (tmp_path / path).write_text(text)
        files.append(path)
    (tmp_path / 'mod/n0.py').write_text('"""Documentation: page0\n"""\n')
    (tmp_path / 'mod/n1.py').write_text('"""Documentation: page1\n"""\n')
    lines = propose_lines(tmp_path, files)
    assert [item['line'] for item in lines] == ['Documentation: *']


def test_propose_files_returns_only_the_folder(tmp_path):
    """Init writes .lekalo14 only; the test is optional and comes by hand."""
    out = propose_files(tmp_path)
    assert set(out) == {".lekalo14/project.yaml", ".lekalo14/patterns.yaml",
                        ".lekalo14/design_patterns.yaml"}

def test_patterns_yaml_reads_back_with_new_fields_and_comments_above(tmp_path):
    """Counts stand on their own comment lines; quotes keep a line requirement a value."""
    (tmp_path / 'docs').mkdir()
    for name in ('a', 'b', 'c'):
        (tmp_path / 'docs' / f'{name}.md').write_text('# Page — x\n\nSearch: x\n')
    out = propose_files(tmp_path)
    text = out['.lekalo14/patterns.yaml']
    assert '    - "Search: *"\n' in text
    data = yaml.load(text, Loader=yaml.BaseLoader)
    doc = data['doc']
    assert doc['description'] == 'TODO'
    assert doc['files'] == 'docs/{name}.md'
    assert doc['text']['contain'] == ['# * — *', 'Search: *']
    assert list(data) == ['doc']


def test_a_longer_comment_line_drops_the_bare_comment_line(tmp_path):
    """When both stand in every file, only the more specific comment line is required."""
    (tmp_path / 'docs').mkdir()
    files = []
    for name in ('a', 'b', 'c'):
        path = f'docs/{name}.md'
        (tmp_path / path).write_text('# Page — x\n\n> quote\n\nSearch: x\n')
        files.append(path)
    lines = propose_lines(tmp_path, files)
    assert [item['line'] for item in lines] == ['# * — *', '> *', 'Search: *']


def test_a_markdown_page_named_test_is_not_a_test_group():
    """A page whose name ends in _test stays a page; only Python names are tests."""
    paths = ['docs/guide/a.md', 'docs/guide/b.md', 'docs/guide/deposit_test.md']
    group = propose_groups(paths)[0]
    assert group['name'] == 'guide'
    assert group['key'][3] is False
    assert 'docs/guide/deposit_test.md' in group['files']


def test_a_builtin_package_file_is_not_excepted(tmp_path):
    """The package pattern keeps __init__.py; a project pattern does not except it."""
    paths = ['app/tools/a.py', 'app/tools/b.py', 'app/tools/c.py']
    all_paths = paths + ['app/tools/__init__.py']
    model = propose_model(tmp_path, paths, all_paths=all_paths)
    source = next(pattern for pattern in model if 'app/tools/a.py' in pattern['files'])
    assert '__init__.py' not in source['except']
    assert source['except'] == []


def test_code_naming_the_check_is_not_taken_for_the_builtin_test(tmp_path):
    """Only a test that really calls lekalo14_check is the built-in test."""
    (tmp_path / 'tools').mkdir()
    (tmp_path / 'tests').mkdir()
    paths = []
    for name in ('a', 'b', 'c'):
        path = f'tools/{name}.py'
        (tmp_path / path).write_text(f'"""Mentions lekalo14_check in prose."""\n')
        paths.append(path)
    check_test = 'tests/test_check.py'
    (tmp_path / check_test).write_text(
        'from lekalo14 import lekalo14_check\n\ndef test_check():\n    assert lekalo14_check(".") == []\n')
    out = propose_files(tmp_path)
    text = out['.lekalo14/patterns.yaml']
    assert 'tools/{name}.py' in text
    assert check_test not in text


def test_nasty_names_read_back_as_the_same_strings(tmp_path):
    """Every awkward file name survives the YAML writer and PyYAML BaseLoader."""
    names = ["a: b.md", "# x.py", "*.md", "-dash", "yes", "[x]", "{y}",
             'a "quote".md', "\u0444.md", "trail.md "]
    expected = []
    for number, name in enumerate(names):
        folder = f"d{number}"
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).write_text("x\n")
        expected.append(f"{folder}/{name}")
    out = propose_files(tmp_path)
    data = yaml.load(out['.lekalo14/patterns.yaml'], Loader=yaml.BaseLoader)
    assert data['other']['files'] == sorted(expected)


def test_names_take_the_last_fixed_folder():
    """statusline, hooks and widgets are names a person would recognise."""
    paths = ['app/statusline/fixtures/statusline.a.sh', 'app/statusline/fixtures/statusline.b.sh', 'app/statusline/fixtures/statusline.c.sh']
    paths += ['app/hooks/claude_session/claude_session_a.py', 'app/hooks/claude_session/claude_session_b.py', 'app/hooks/claude_session/claude_session_c.py']
    paths += ['app/hooks/claude_session/widgets/a.ans', 'app/hooks/claude_session/widgets/b.ans', 'app/hooks/claude_session/widgets/c.ans']
    names = {group['name'] for group in propose_groups(sorted(paths))}
    assert names == {'statusline', 'hooks', 'widgets'}


def test_a_test_takes_the_partner_name_and_a_stem_ending_is_the_fallback():
    """A test is named after its code; without a folder the fixed ending of the stem names it."""
    paths = [f'app/tools/tool_{name}.py' for name in 'abc']
    paths += [f'app/tools/tool_{name}_test.py' for name in 'abc']
    paths += [f'.config/part_{name}_panel.json' for name in 'abc']
    names = {group['name'] for group in propose_groups(sorted(paths))}
    assert {'tool', 'tool_test', 'panel'} <= names


def test_a_number_only_when_every_name_is_taken():
    """The second group with the same folder and no stem ending gets a number."""
    paths = [f'app/widgets/a{name}.ans' for name in 'abc'] + [f'app/widgets/b{name}.json' for name in 'abc']
    names = sorted(group['name'] for group in propose_groups(sorted(paths)))
    assert names == ['widgets', 'widgets_2']


def test_groups_that_differ_only_by_depth_become_one_pattern(tmp_path):
    """The same pages one folder deeper join one pattern with a list of files."""
    paths = [f'app/docs/{name}.md' for name in 'abc']
    paths += [f'app/docs/topic/{name}.md' for name in 'abc']
    for path in paths:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text('# Page — x\n\nSearch: x\n')
    out = propose_files(tmp_path)
    data = yaml.load(out['.lekalo14/patterns.yaml'], Loader=yaml.BaseLoader)
    assert data['doc']['files'] == sorted(['app/docs/{name}.md', 'app/docs/topic/{name}.md'])
    assert 'doc_2' not in data


def test_the_builtin_test_is_not_counted_or_excepted(tmp_path):
    """The generator leaves test_lekalo14.py to the built-in test pattern."""
    (tmp_path / "tests").mkdir()
    for name in ("a", "b", "c"):
        path = f"tests/test_{name}.py"
        (tmp_path / path).write_text("def test_x():\n    pass\n")
    (tmp_path / "tests/test_lekalo14.py").write_text("pass\n")
    out = propose_files(tmp_path)
    text = out[".lekalo14/patterns.yaml"]
    assert "test_lekalo14.py" not in text


def test_a_single_generated_file_gets_a_place_pattern_with_a_gap(tmp_path):
    """One hex-named file is a place pattern with a gap, not a name in other."""
    (tmp_path / 'data').mkdir()
    path = 'data/0123456789abcdef.json'
    (tmp_path / path).write_text('{}\n')
    model = propose_model(tmp_path, [path])
    assert len(model) == 1
    assert model[0]['path'] == 'data/{name}.json'
    assert model[0]['files'] == [path]


def test_generated_names_in_one_folder_share_one_place_pattern(tmp_path):
    """Hex, date and number names in one folder become one place pattern."""
    paths = ['data/0123456789abcdef.json', 'data/2024-01-15.json', 'data/42.json']
    for path in paths:
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text('{}\n')
    model = propose_model(tmp_path, paths)
    assert len(model) == 1
    assert model[0]['path'] == 'data/{name}.json' and model[0]['files'] == sorted(paths)


def test_generated_names_beside_named_files_stay_in_other(tmp_path):
    """A folder with named files keeps its generated files in other, by name."""
    paths = ['data/0123456789abcdef.json', 'data/report.json']
    for path in paths:
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text('{}\n')
    model = propose_model(tmp_path, paths)
    assert model == [{'name': 'other', 'path': None, 'paths': [], 'files': sorted(paths),
                      'lines': [], 'except': [], 'total': 2}]


def test_except_for_test_partners_is_the_short_form(tmp_path):
    """The proposal keeps one pattern per file, so except names only `*_test.py`."""
    paths = []
    for name in 'abcd':
        code = f'tools/db_/db_{name}.py'
        test = f'tools/db_/db_{name}_test.py'
        (tmp_path / code).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / code).write_text('x = 1\n')
        (tmp_path / test).write_text('def test_x():\n    pass\n')
        paths.extend([code, test])
    model = propose_model(tmp_path, sorted(paths))
    code = next(pattern for pattern in model if 'tools/db_/db_a.py' in pattern['files'])
    assert code['except'] == ['tools/db_/*_test.py']
    assert code['path'] == 'tools/db_/{name}.py'
