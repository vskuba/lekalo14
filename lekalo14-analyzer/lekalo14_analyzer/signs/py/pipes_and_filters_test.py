"""Tests for pipes_and_filters.py: a list of filters, and a loop that hands the answer of one to the next."""
import json
import subprocess
import sys
import textwrap


FILTERS = '''
def trim(x, n=0): return x[n:] if x else x
def join(x): return x if x else [1]
def sort(x): return x if x else [2]
'''
THREE = [('pipes_and_filters', 'shop.run', ['shop.join', 'shop.sort', 'shop.trim'])]


def pipes(tmp_path, files):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(textwrap.dedent(text), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'],
                   check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts'])
            for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())
            if one['kind'] == 'pipes_and_filters']


def test_a_list_of_filters_and_a_loop_over_it(tmp_path):
    """The list of the module, of the function, written in the loop; the answer may come with another one."""
    for at, body in enumerate((
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
            'STEPS: list = [trim, join, sort]\n\ndef run(x):\n    for step in STEPS:\n        x, bad = step(x, 1)\n        if bad:\n            break\n    return x\n',
            'def run(x):\n    steps = [trim, join, sort]\n    for step in steps:\n        x = step(x)\n    return x\n',
            'async def run(x):\n    for step in (trim, join, sort):\n        x = await step(value=x)\n    return x\n')):
        assert pipes(tmp_path / str(at), {'shop.py': FILTERS + body}) == THREE


def test_a_filter_in_a_file_of_its_own(tmp_path):
    """One filter per file: the list names them through their modules."""
    step = 'def step(x):\n    return x if x else [1]\n'
    files = {'pipe/__init__.py': 'from . import one, three, two\nSTEPS = (one.step, two.step, three.step)\n\n'
                                 'def run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
             'pipe/one.py': step, 'pipe/two.py': step, 'pipe/three.py': step}
    assert pipes(tmp_path, files) == [('pipes_and_filters', 'pipe.run', ['pipe.one.step', 'pipe.three.step', 'pipe.two.step'])]


def test_a_list_kept_by_an_object(tmp_path):
    """The lists stand in fields, one of them in the body of the class; the loop goes over both."""
    body = ('class Shop:\n    first = [trim]\n\n    def __init__(self):\n        self.rest = [join, sort]\n\n'
            '    def run(self, x):\n        for step in self.first + self.rest:\n            x = step(x)\n        return x\n')
    assert pipes(tmp_path, {'shop.py': FILTERS + body}) == [('pipes_and_filters', 'shop.Shop.run', THREE[0][2])]


def test_a_loop_that_hands_nothing_on_is_no_pipe(tmp_path):
    """Every part gets the same data, the answers are gathered, two filters, or functions of nobody here."""
    for at, body in enumerate((
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    for step in STEPS:\n        y = step(x)\n    return y\n',
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    found = []\n    for step in STEPS:\n        found += step(x)\n    return found\n',
            'STEPS = (trim, join, sort)\n\ndef run(x):\n    for step in STEPS:\n        step(x)\n    return x\n',
            'STEPS = (trim, join)\n\ndef run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
            'STEPS = (str, repr, len)\n\ndef run(x):\n    for step in STEPS:\n        x = step(x)\n    return x\n',
            'STEPS = (trim, join, sort)\n\ndef run(x, others):\n    for step in others:\n        x = step(x)\n    return x\n')):
        assert pipes(tmp_path / str(at), {'shop.py': FILTERS + body}) == []
