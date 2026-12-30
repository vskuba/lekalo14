"""Tests for specification/python.py: the last word of a rule name, singular or plural."""
from .python import last_word


def test_last_word():
    """Brothers may be named in the singular and in the plural."""
    assert {last_word(one) for one in ('a.debt_loss', '_move_losses', 'loss')} == {'loss'}
    assert {last_word(one) for one in ('box_fix', 'box_fixes')} == {'fix'}
    assert last_word('_Name_Checks') == 'check'
