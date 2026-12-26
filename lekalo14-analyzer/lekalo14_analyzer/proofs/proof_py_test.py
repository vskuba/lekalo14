"""Tests for proof_py.py: the independent recount on small sources."""
import ast
import textwrap

from lekalo14_analyzer.proofs import proof_py


def counts(source):
    return proof_py.count_file(ast.parse(textwrap.dedent(source)))


def test_proof_counts_if_guard_and_regex():
    result = counts('''
        import re

        def f(x):
            if not x:
                raise ValueError(x)
            if x:
                return 1
            return re.search("x", str(x))
    ''')
    assert result['guard'] == 1 and result['if'] == 1
    assert result['regex'] == 1 and result['throw'] == 1


def test_proof_counts_only_tracked_origins():
    result = counts('''
        import sqlite3

        def f(path):
            conn = sqlite3.connect(path)
            conn.execute("select 1")
            return conn

        def g(items):
            items.remove(1)
            return items
    ''')
    assert result['store'] == 1
