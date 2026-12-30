"""Tests for pipes_and_filters.py: a list of filters, and a loop that hands the answer of one to the next."""

import pytest


FILTERS = '''
def trim(x, n=0): return x[n:] if x else x
def join(x): return x if x else [1]
def sort(x): return x if x else [2]
'''
THREE = [('pipes_and_filters', 'shop.run', ['shop.join', 'shop.sort', 'shop.trim'])]


@pytest.fixture


def pipes(scan_py):
    def run(at, files):
        data, _ = scan_py(at, files)
        return [(one['kind'], one['name'], one['parts'])
                for row in data for one in row.get('groups', ())
                if one['kind'] == 'pipes_and_filters']

    return run


def test_a_list_of_filters_and_a_loop_over_it(tmp_path, pipes):
    """The list of the module, of the function, written in the loop; the answer may come with another one."""
    for at, body in enumerate((
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
            'STEPS: list = [trim, join, sort]\n\ndef run(x):\n    for step in STEPS:\n        x, bad = step(x, 1)\n        if bad:\n            break\n    return x\n',
            'def run(x):\n    steps = [trim, join, sort]\n    for step in steps:\n        x = step(x)\n    return x\n',
            'async def run(x):\n    for step in (trim, join, sort):\n        x = await step(value=x)\n    return x\n')):
        assert pipes(tmp_path / str(at), {'shop.py': FILTERS + body}) == THREE


def test_a_filter_in_a_file_of_its_own(tmp_path, pipes):
    """One filter per file: the list names them through their modules."""
    step = 'def step(x):\n    return x if x else [1]\n'
    files = {'pipe/__init__.py': 'from . import one, three, two\nSTEPS = (one.step, two.step, three.step)\n\n'
                                 'def run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
             'pipe/one.py': step, 'pipe/two.py': step, 'pipe/three.py': step}
    assert pipes(tmp_path, files) == [('pipes_and_filters', 'pipe.run', ['pipe.one.step', 'pipe.three.step', 'pipe.two.step'])]


def test_a_list_kept_by_an_object(tmp_path, pipes):
    """The lists stand in fields, one of them in the body of the class; the loop goes over both."""
    body = ('class Shop:\n    first = [trim]\n\n    def __init__(self):\n        self.rest = [join, sort]\n\n'
            '    def run(self, x):\n        for step in self.first + self.rest:\n            x = step(x)\n        return x\n')
    assert pipes(tmp_path, {'shop.py': FILTERS + body}) == [('pipes_and_filters', 'shop.Shop.run', THREE[0][2])]


def test_a_loop_that_hands_nothing_on_is_no_pipe(tmp_path, pipes):
    """Every part gets the same data, the answers are gathered, two filters, or functions of nobody here."""
    for at, body in enumerate((
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    for step in STEPS:\n        y = step(x)\n    return y\n',
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    found = []\n    for step in STEPS:\n        found += step(x)\n    return found\n',
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    for step in STEPS:\n        step(x)\n    return x\n',
            'STEPS = (trim, join)\n\ndef run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
            'STEPS = (str, repr, len)\n\ndef run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
            'STEPS = (trim, join, sort)\n\ndef run(x, others):\n    for step in others:\n        x = step(x)\n    return x\n')):
        assert pipes(tmp_path / str(at), {'shop.py': FILTERS + body}) == []



STEPS = """
    def trim(x, n=0): return x[n:] if x else x
    def join(x): return x if x else [1]
    def sort(x): return x if x else [2]
    def fix(x): x.append(3) if x else None
"""


def test_data_that_goes_through_three_functions_is_pipes_and_filters(tmp_path, groups_of):
    three = [('pipes_and_filters', 'shop.run', ['shop.join', 'shop.sort', 'shop.trim'])]
    for body in ("x = trim(x)\n        x = join(x)\n        x = sort(x)\n        return x",
                 "x = sort(join(trim(x, 2)))\n        return x",
                 "x, bad = trim(x), 1\n        x = trim(x)\n        if bad:\n            x = join(x)\n        x = sort(x)\n        return x"):
        assert groups_of(tmp_path, STEPS + f"    def run(x):\n        {body}\n") == three
    body = "x = join(trim(x))\n        fix(x)\n        return x"
    assert groups_of(tmp_path, STEPS + f"    def run(x):\n        {body}\n") == [('pipes_and_filters', 'shop.run', ['shop.fix', 'shop.join', 'shop.trim'])]


def test_two_steps_a_choice_or_a_change_of_data_are_no_pipes(tmp_path, groups_of):
    for body in ("x = trim(x)\n        x = join(x)\n        return x",
                 "y = trim(x)\n        z = join(y)\n        return sort(z)",
                 "x = str(int(len(x)))\n        return x",
                 "if x:\n            x = trim(x)\n        elif n:\n            x = join(x)\n        else:\n            x = sort(x)\n        return x",
                 "if n:\n            x = trim(x)\n            return x\n        x = join(x)\n        x = sort(x)\n        return x"):
        assert groups_of(tmp_path, STEPS + f"    def run(x, n=0):\n        {body}\n") == []
