"""What groups of files are: shape, names and one gap path."""
from lekalo14.propose_groups import propose_groups


def test_groups_name_a_folder_and_its_test_partner():
    """A made-up project gives a folder name and a test name after its code."""
    paths = [f'app/tools/tool_{name}.py' for name in 'abc']
    paths += [f'app/tools/tool_{name}_test.py' for name in 'abc']
    names = {group['name'] for group in propose_groups(sorted(paths))}
    assert names == {'tool', 'tool_test'}
