"""What init proposes for a project: groups, lines, types, files and the test."""
import yaml

from lekalo14.propose import TEST_FILE, propose_files, propose_groups, propose_lines, propose_model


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


def test_leftovers_are_one_free_pattern_with_exact_names(tmp_path):
    """Everything no group takes is listed by name under other."""
    paths = ['docs/a.md', 'docs/b.md', 'docs/c.md', 'notes.md', 'README.md']
    (tmp_path / 'docs').mkdir()
    for path in paths[:3]:
        (tmp_path / path).write_text('# Page — x\n')
    model = propose_model(tmp_path, paths)
    other = model[-1]
    assert other['name'] == 'other'
    assert other['files'] == ['README.md', 'notes.md']
    assert other['type'] == 'free'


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
        text = f'\"\"\"Search: thing {number}\nDocumentation: page{number}\n\"\"\"\n'
        (tmp_path / path).write_text(text)
        files.append(path)
    (tmp_path / 'mod/n0.py').write_text('\"\"\"Documentation: page0\n\"\"\"\n')
    (tmp_path / 'mod/n1.py').write_text('\"\"\"Documentation: page1\n\"\"\"\n')
    lines = propose_lines(tmp_path, files)
    assert [item['line'] for item in lines] == ['Documentation: *']


def test_a_word_that_leads_to_a_page_becomes_page_gap(tmp_path):
    """A single word naming a file of another pattern is remembered as {page}."""
    files = []
    known = []
    for number in range(10):
        path = f'mod/n{number}.py'
        (tmp_path / 'mod').mkdir(exist_ok=True)
        (tmp_path / 'docs').mkdir(exist_ok=True)
        text = f'\"\"\"Search: thing\nDocumentation: page{number}\n\"\"\"\n'
        (tmp_path / path).write_text(text)
        (tmp_path / f'docs/page{number}.md').write_text('# Page\n')
        files.append(path)
        known.append(f'docs/page{number}.md')
    lines = propose_lines(tmp_path, files, known)
    assert [(item['line'], item['count'], item['targets']) for item in lines] == [
        ('Documentation: {page}', 10, {f'page{number}': f'docs/page{number}.md' for number in range(10)}),
        ('Search: *', 10, {})]


def test_test_line_is_a_code_requirement(tmp_path):
    """def test_*(* is looked for in code and belongs to the code field."""
    files = []
    for number in range(10):
        path = f'tests/test_n{number}.py'
        (tmp_path / 'tests').mkdir(exist_ok=True)
        (tmp_path / path).write_text(f'def test_{number}():\n    assert True\n')
        files.append(path)
    lines = propose_lines(tmp_path, files)
    assert lines == [{'line': 'def test_*(*', 'count': 10, 'field': 'code', 'targets': {}}]


def test_types_and_demanded_fields_pair_and_link(tmp_path):
    """A code group gets its test pair and page path; test gets tests; data gets read_by."""
    paths = []
    (tmp_path / 'tools').mkdir()
    (tmp_path / 'tools_test').mkdir()
    (tmp_path / 'docs').mkdir()
    for name in ('a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j'):
        code = f'tools/{name}_.py'
        test = f'tools/{name}__test.py'
        doc = f'docs/{name}.md'
        (tmp_path / code).write_text(f'\"\"\"Search: x\nDocumentation: {name}\n\"\"\"\n')
        (tmp_path / test).write_text(f'def test_{name}():\n    assert True\n')
        (tmp_path / doc).write_text('# Page — x\n')
        paths.extend([code, test, doc])
    paths += ['data/a.json', 'data/b.json', 'data/c.json']
    for path in paths[-3:]:
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text('{}\n')
    model = propose_model(tmp_path, paths)
    by_name = {p['name']: p for p in model}
    tool = next(p for p in model if p['type'] == 'code')
    test = next(p for p in model if p['type'] == 'test')
    page = next(p for p in model if p['type'] == 'page')
    data = next(p for p in model if p['type'] == 'data')
    assert tool['test'] == test['path']
    assert test['tests'] == tool['path']
    assert tool['doc'] == 'docs/{page}.md'
    assert page['type'] == 'page'
    assert data['read_by'] == 'none, TODO'


def test_leftovers_are_type_free(tmp_path):
    """The other pattern is free and has no requirements."""
    paths = ['docs/a.md', 'docs/b.md', 'docs/c.md', 'notes.txt']
    (tmp_path / 'docs').mkdir()
    for path in paths[:3]:
        (tmp_path / path).write_text('# Page — x\n')
    (tmp_path / 'notes.txt').write_text('note\n')
    model = propose_model(tmp_path, paths)
    other = model[-1]
    assert other['name'] == 'other' and other['type'] == 'free'


def test_propose_files_returns_the_folder_and_the_test(tmp_path):
    """The answer has the three YAML files and the test that calls the check."""
    (tmp_path / 'docs').mkdir()
    for name in ('a', 'b', 'c'):
        (tmp_path / 'docs' / f'{name}.md').write_text('# Page — x\n\nSearch: x\n')
    out = propose_files(tmp_path)
    assert set(out) == {'.lekalo14/project.yaml', '.lekalo14/patterns.yaml',
                        '.lekalo14/links.yaml', TEST_FILE}
    assert yaml.load(out['.lekalo14/project.yaml'], Loader=yaml.BaseLoader) == {'format': '1'}
    assert yaml.load(out['.lekalo14/links.yaml'], Loader=yaml.BaseLoader) == {}
    assert 'assert lekalo14_check(Path(__file__).parents[1]) == []' in out[TEST_FILE]
    assert out[TEST_FILE].startswith('"""')
    assert '\n\n\ndef test_lekalo14():\n    """' in out[TEST_FILE]
    assert out['.lekalo14/patterns.yaml'].startswith('# 3 of 3\n')


def test_patterns_yaml_reads_back_with_types_and_comments_above(tmp_path):
    """Counts stand on their own comment lines; quotes keep a line requirement a value."""
    (tmp_path / 'docs').mkdir()
    for name in ('a', 'b', 'c'):
        (tmp_path / 'docs' / f'{name}.md').write_text('# Page — x\n\nSearch: x\n')
    out = propose_files(tmp_path)
    text = out['.lekalo14/patterns.yaml']
    assert '    - "Search: *"\n' in text
    data = yaml.load(text, Loader=yaml.BaseLoader)
    doc = data['doc']
    assert doc['type'] == 'page'
    assert doc['files'] == 'docs/{name}.md'
    assert doc['why'] == 'TODO'
    assert doc['text'] == ['# * — *', 'Search: *']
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
    source = next(pattern for pattern in model if pattern['type'] == 'code')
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


def test_code_uses_lists_the_imported_patterns_or_says_none(tmp_path):
    """Absolute, relative and lazy imports name the patterns they reach today."""
    support = [f'app/support/lib/helper_{name}.py' for name in 'abc']
    relative = [f'app/rel/one/two/helper_{name}.py' for name in 'abc']
    lazy = [f'app/lazy/one/two/three/helper_{name}.py' for name in 'abc']
    tools = [f'app/tools/run_{name}.py' for name in 'abc']
    plain = [f'app/plain/one/two/item_{name}.py' for name in 'abc']
    texts = {
        tools[0]: 'import os\nimport app.support.lib.helper_a\n',
        tools[1]: 'from ..rel.one.two.helper_b import thing\n',
        tools[2]: 'def run():\n    import app.lazy.one.two.three.helper_c\n',
    }
    for path in support + relative + lazy + tools + plain:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(texts.get(path, '# plain\n'))
    out = propose_files(tmp_path)
    data = yaml.load(out['.lekalo14/patterns.yaml'], Loader=yaml.BaseLoader)
    assert data['tool']['uses'] == ['support', 'three', 'two']
    assert data['support']['uses'] == 'none, nothing imported today'
    assert data['two']['uses'] == 'none, nothing imported today'
    assert data['three']['uses'] == 'none, nothing imported today'


def test_test_partner_is_found_by_name_in_any_folder(tmp_path):
    """test_name and name_test in tests/ pair with app/name.py, and both fields are written."""
    for style in ("test_{name}.py", "{name}_test.py"):
        root = tmp_path / ("prefix" if style.startswith("test_") else "suffix")
        paths = []
        for name in "abcdefghij":
            code = f"app/{name}.py"
            test = f"tests/{style.format(name=name)}"
            (root / code).parent.mkdir(parents=True, exist_ok=True)
            (root / test).parent.mkdir(parents=True, exist_ok=True)
            (root / code).write_text(f'"""App {name}."""\n')
            (root / test).write_text(f"def test_{name}():\n    assert True\n")
            paths.extend([code, test])
        model = propose_model(root, sorted(paths))
        code = next(pattern for pattern in model if pattern['type'] == 'code')
        test = next(pattern for pattern in model if pattern['type'] == 'test')
        assert code['test'] == test['path']
        assert test['tests'] == code['path']


def test_test_partner_below_nine_of_ten_leaves_both_fields_empty(tmp_path):
    """Eight paired files of ten keep both test and tests as TODO."""
    paths = []
    for number, name in enumerate("abcdefghij"):
        code = f"app/{name}.py"
        (tmp_path / code).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / code).write_text(f'"""App {name}."""\n')
        paths.append(code)
        if number < 8:
            test = f"tests/test_{name}.py"
            (tmp_path / test).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / test).write_text(f"def test_{name}():\n    assert True\n")
            paths.append(test)
    model = propose_model(tmp_path, sorted(paths))
    code = next(pattern for pattern in model if pattern['type'] == 'code')
    test = next(pattern for pattern in model if pattern['type'] == 'test')
    assert code['test'] == 'none, TODO'
    assert test['tests'] == 'none, TODO'


def test_generated_uses_finds_an_import_through_another_root(tmp_path):
    """The generator names a pattern imported through a non-repository root."""
    target = tmp_path / ".agents/tools/shop_/api"
    source = tmp_path / ".agents/other/use"
    target.mkdir(parents=True)
    source.mkdir(parents=True)
    paths = []
    for name in ("a", "b", "c"):
        (target / f"{name}.py").write_text(f"x = {name!r}\n")
        paths.append(f".agents/tools/shop_/api/{name}.py")
    for name in ("x", "y", "z"):
        text = "from shop_.api import a\n" if name == "x" else "x = 1\n"
        (source / f"{name}.py").write_text(text)
        paths.append(f".agents/other/use/{name}.py")
    model = propose_model(tmp_path, paths)
    target_pattern = next(item for item in model
                          if ".agents/tools/shop_/api/a.py" in item["files"])
    source_pattern = next(item for item in model
                          if ".agents/other/use/x.py" in item["files"])
    assert target_pattern["type"] == "code"
    assert source_pattern["type"] == "code"
    assert target_pattern["name"] in source_pattern["uses"]


def test_the_builtin_test_is_not_counted_or_excepted(tmp_path):
    """The generator leaves test_lekalo14.py to the built-in test pattern."""
    (tmp_path / "tests").mkdir()
    paths = []
    for name in ("a", "b", "c"):
        path = f"tests/test_{name}.py"
        (tmp_path / path).write_text("def test_x():\n    pass\n")
        paths.append(path)
    (tmp_path / "tests/test_lekalo14.py").write_text("pass\n")
    out = propose_files(tmp_path)
    text = out[".lekalo14/patterns.yaml"]
    assert "test_lekalo14.py" not in text


def test_a_single_generated_file_gets_a_free_pattern_with_a_gap(tmp_path):
    """One hex-named file is a free pattern with a gap, not a name in other."""
    (tmp_path / 'data').mkdir()
    path = 'data/0123456789abcdef.json'
    (tmp_path / path).write_text('{}\n')
    model = propose_model(tmp_path, [path])
    assert len(model) == 1
    assert model[0]['type'] == 'free' and model[0]['path'] == 'data/{name}.json'
    assert model[0]['files'] == [path]


def test_generated_names_in_one_folder_share_one_free_pattern(tmp_path):
    """Hex, date and number names in one folder become one free pattern."""
    paths = ['data/0123456789abcdef.json', 'data/2024-01-15.json', 'data/42.json']
    for path in paths:
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text('{}\n')
    model = propose_model(tmp_path, paths)
    assert len(model) == 1 and model[0]['type'] == 'free'
    assert model[0]['path'] == 'data/{name}.json' and model[0]['files'] == sorted(paths)


def test_generated_names_beside_named_files_stay_in_other(tmp_path):
    """A folder with named files keeps its generated files in other, by name."""
    paths = ['data/0123456789abcdef.json', 'data/report.json']
    for path in paths:
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text('{}\n')
    model = propose_model(tmp_path, paths)
    assert model == [{'name': 'other', 'path': None, 'paths': [], 'files': sorted(paths),
                      'type': 'free', 'lines': [], 'except': [], 'total': 2}]


def test_except_for_test_partners_is_the_short_form(tmp_path):
    """The contract keeps exactly one pattern, so except names only `*_test.py`."""
    paths = []
    for name in 'abcd':
        code = f'tools/db_/db_{name}.py'
        test = f'tools/db_/db_{name}_test.py'
        (tmp_path / code).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / code).write_text('x = 1\n')
        (tmp_path / test).write_text('def test_x():\n    pass\n')
        paths.extend([code, test])
    model = propose_model(tmp_path, sorted(paths))
    code = next(pattern for pattern in model if pattern['type'] == 'code')
    assert code['except'] == ['tools/db_/*_test.py']
    assert code['path'] == 'tools/db_/{name}.py'
