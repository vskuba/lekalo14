"""What lines a pattern needs from the text of its files."""
from lekalo14.drafts import propose_model
from lekalo14.drafts.sources import propose_lines


def test_free_patterns_under_one_parent_become_one(tmp_path):
    """Vendored css, js and type files under one parent need one place pattern."""
    paths = []
    for name in ("a", "b", "c"):
        for path in (f"pkg/static/vendor/lib/{name}.js",
                     f"pkg/static/vendor/lib/{name}.css",
                     f"pkg/static/vendor/lib/{name}.ts"):
            (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / path).write_text("x\n")
            paths.append(path)
    model = propose_model(tmp_path, sorted(paths))
    assert len(model) == 1
    assert model[0]["path"] == "pkg/static/vendor/lib/**"
    assert len(model[0]["files"]) == 9


def test_lines_need_a_label_in_nine_of_ten_files(tmp_path):
    """A label beginning in nine of ten files becomes one required docstring line."""
    files = []
    (tmp_path / 'mod').mkdir()
    for number in range(10):
        path = f'mod/n{number}.py'
        text = f'"""Search: thing {number}\nDocumentation: page{number}\n"""\n'
        (tmp_path / path).write_text(text)
        files.append(path)
    (tmp_path / 'mod/n0.py').write_text('"""Documentation: page0\n"""\n')
    (tmp_path / 'mod/n1.py').write_text('"""Documentation: page1\n"""\n')
    assert [item['line'] for item in propose_lines(tmp_path, files)] == ['Documentation: *']


def test_test_line_is_a_code_requirement(tmp_path):
    """def test_*(* is looked for in code and belongs to the code field."""
    files = []
    for number in range(10):
        path = f'tests/test_n{number}.py'
        (tmp_path / 'tests').mkdir(exist_ok=True)
        (tmp_path / path).write_text(f'def test_{number}():\n    assert True\n')
        files.append(path)
    lines = propose_lines(tmp_path, files)
    assert lines == [{'line': 'def test_*(*', 'count': 10, 'field': 'code'}]


def test_model_has_patterns_without_old_types(tmp_path):
    """The model keeps only paths, files, lines and except."""
    (tmp_path / 'app').mkdir()
    paths = []
    for name in 'abc':
        code = f'app/item_{name}.py'
        (tmp_path / code).write_text('# code\n')
        paths.append(code)
    model = propose_model(tmp_path, paths)
    assert model and all('type' not in item for item in model)
    assert model[0]['files'] == sorted(paths)
