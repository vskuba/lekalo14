"""Tests for specification/python.py: many rules of one kind whose answers go into one list."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

from .python import last_word


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text))
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'], check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts']) for row in json.loads(out.read_text()) for one in row.get('groups', ())]


def test_last_word():
    """Brothers may be named in the singular and in the plural."""
    assert {last_word(one) for one in ('a.debt_loss', '_move_losses', 'loss')} == {'loss'}
    assert {last_word(one) for one in ('box_fix', 'box_fixes')} == {'fix'}
    assert last_word('_Name_Checks') == 'check'

RULES = """
    def size_errors(x): return [x] if x else []
    def name_errors(x): return [x] if x else []
    def _date_error(x): return [x] if x else []
    def price_errors(x): return [x] if x else []
    def note(x): return [x]
    def size_rows(x): return [x] if x else []
    def name_rows(x): return [x] if x else []
    def date_rows(x): return [x] if x else []
    def price_rows(x): return [x] if x else []
"""
FOUR = ('specification', 'shop.check', ['shop._date_error', 'shop.name_errors', 'shop.price_errors', 'shop.size_errors'])


def test_many_rules_whose_answers_go_into_one_list_are_a_specification(tmp_path):
    ways = ("found = size_errors(x)\n        found += name_errors(x)\n        found.extend(_date_error(x))\n"
            "        more = price_errors(x)\n        found.extend(more)\n        found += note(x)\n        return found",
            "return [*size_errors(x), *name_errors(x), *_date_error(x), *price_errors(x), *note(x)]",
            "return size_errors(x) + name_errors(x) + _date_error(x) + price_errors(x)")
    for body in ways[1:]:
        assert groups_of(tmp_path, RULES + f"    def check(x):\n        {body}\n") == [FOUR]
    text = RULES + "    def check(x):\n        found = []\n        found += size_errors(x)\n        " + ways[0].split('\n        ', 1)[1] + '\n'
    assert groups_of(tmp_path, text) == [FOUR]


def test_rules_that_collect_rules_are_one_specification(tmp_path):
    more = """
    def slow_errors(x):
        return [*size_errors(x), *name_errors(x), *_date_error(x)]
    def check(x):
        return [*slow_errors(x), *price_errors(x), *old_errors(x)]
    def old_errors(x): return []
"""
    assert groups_of(tmp_path, RULES + more) == [('specification', 'shop.slow_errors', sorted([*FOUR[2], 'shop.old_errors']))]


def test_rows_of_a_report_three_rules_or_other_names_are_no_specification(tmp_path):
    for body in ("return [*size_errors(x), *name_errors(x), *_date_error(x)]",
                 "return [*size_errors(x), *name_errors(x), *_date_error(x), *note(x)]",
                 # functions that gather data judge nothing
                 "return [*size_rows(x), *name_rows(x), *date_rows(x), *price_rows(x)]",
                 "found = []\n        found.append(size_errors(x))\n        found.append(name_errors(x))\n"
                 "        found.append(_date_error(x))\n        found.append(price_errors(x))\n        return found"):
        assert groups_of(tmp_path, RULES + f"    def check(x):\n        {body}\n") == []
