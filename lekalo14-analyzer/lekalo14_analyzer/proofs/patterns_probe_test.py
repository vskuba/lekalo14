"""Tests for patterns_probe.py."""
import ast

from lekalo14_analyzer.proofs import patterns_probe


def find(source, kind):
    tree = ast.parse(source)
    return [(rel, line) for k, rel, line in patterns_probe.scan_tree(tree, 'm.py') if k == kind]


def test_interpreter_is_a_recursive_type_branch():
    src = '''
import ast

def evaluate(node):
    if isinstance(node, ast.Call):
        return evaluate(node.args[0]) if node.args else 0
    return 0
'''
    assert find(src, 'interpreter') == [('m.py', 4)]


def test_pipes_need_three_calls_in_a_row():
    src = '''
def f(x):
    return a(b(c(x)))

def g(x):
    return a(b(x))
'''
    assert find(src, 'pipes') == [('m.py', 3)]
