"""What lines and links a pattern needs from the text of its files."""
from lekalo14.propose_lines import propose_lines, propose_model


def test_lines_need_a_label_in_nine_of_ten_files(tmp_path):
    """A label beginning in nine of ten files becomes one required docstring line."""
    files = []
    (tmp_path / 'mod').mkdir()
    for number in range(10):
        path = f'mod/n{number}.py'
        text = f'\"\"\"Search: thing {number}\nDocumentation: page{number}\n\"\"\"\n'
        (tmp_path / path).write_text(text)
        files.append(path)
    (tmp_path / 'mod/n0.py').write_text('\"\"\"Documentation: page0\n\"\"\"\n')
    (tmp_path / 'mod/n1.py').write_text('\"\"\"Documentation: page1\n\"\"\"\n')
    assert [item['line'] for item in propose_lines(tmp_path, files)] == ['Documentation: *']


def test_model_pairs_code_and_test_fields(tmp_path):
    """A code group gets its test path and the test gets its proof path."""
    paths = []
    (tmp_path / 'app').mkdir()
    for name in 'abc':
        code = f'app/item_{name}.py'
        test = f'app/item_{name}_test.py'
        (tmp_path / code).write_text('# code\n')
        (tmp_path / test).write_text(f'def test_{name}():\n    assert True\n')
        paths += [code, test]
    model = propose_model(tmp_path, paths)
    code = next(item for item in model if item['type'] == 'code')
    test = next(item for item in model if item['type'] == 'test')
    assert code['test'] == test['path']
    assert test['tests'] == code['path']
