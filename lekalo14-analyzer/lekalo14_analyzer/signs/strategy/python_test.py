"""Tests for strategy.py: the table goes to a helper, and the class taken when the key is unknown."""

PARTS = """
    class Base:
        def __init__(self, x): self.x = x
    class Card(Base): pass
    class Bank(Base): pass
    class Cash(Base): pass
"""
TABLE = "    TABLE = {'card': Card, 'bank': Bank, 'cash': Cash}\n"
TWO = "    TABLE = {'card': Card, 'bank': Bank}\n"
FOUND = [('strategy', 'shop.TABLE', ['shop.Bank', 'shop.Card', 'shop.Cash'])]


def test_a_table_handed_to_a_helper_that_chooses_is_a_strategy(tmp_path, groups_of):
    helper = '    def pick(table, name, x): return table.get(name, table["card"])(x)\n'
    assert groups_of(tmp_path, PARTS + TABLE + helper + '    def pay(name, x): return pick(TABLE, name, x)\n') == FOUND
    assert groups_of(tmp_path, PARTS + TABLE + helper + '    def pay(name, x): return pick(name=name, x=x, table=TABLE)\n') == FOUND


def test_a_helper_that_does_not_choose_makes_no_strategy(tmp_path, groups_of):
    use = '    def pay(name, x): return pick(TABLE, name, x)\n'
    for body in ('sorted(table)', 'table[name]', 'table["card"](x)', 'x[name](table)'):
        assert groups_of(tmp_path, PARTS + TABLE + '    def pick(table, name, x): return ' + body + '\n' + use) == [], body


def test_the_class_for_an_unknown_key_counts(tmp_path, groups_of):
    assert groups_of(tmp_path, PARTS + TWO + '    def pay(name, x): return TABLE.get(name, Base)(x)\n') == [
        ('strategy', 'shop.TABLE', ['shop.Bank', 'shop.Base', 'shop.Card'])]
    assert groups_of(tmp_path, PARTS + TWO + '    def pay(name, x): return TABLE.get(name, Card)(x)\n') == []
    assert groups_of(tmp_path, PARTS + TWO + '    def pay(name, x): return TABLE.get(name, print)(x)\n') == []

TABLE_PARTS = '''
    def one(x): return x if x else 1
    def two(x): return x if x else 2
    class Three:
        def __init__(self, x): self.x = x or 3
'''
TABLE_THREE = ('strategy', 'shop.TABLE', ['shop.Three', 'shop.one', 'shop.two'])


def test_a_table_of_parts_called_by_key_is_a_strategy(tmp_path, groups_of):
    table = "    TABLE = {'a': one, 'b': two, 'c': Three}\n"
    assert groups_of(tmp_path, TABLE_PARTS + table + '    def run(k, x): return TABLE[k](x)\n') == [TABLE_THREE]
    assert groups_of(tmp_path, TABLE_PARTS + table + '    def run(k, x): return TABLE.get(k, one)(x)\n') == [TABLE_THREE]


def test_a_table_is_no_strategy_without_choice_call_or_three_parts(tmp_path, groups_of):
    table = "    TABLE = {'a': one, 'b': two, 'c': Three}\n"
    assert groups_of(tmp_path, TABLE_PARTS + table + "    def run(x): return TABLE['a'](x)\n") == []
    assert groups_of(tmp_path, TABLE_PARTS + table + '    def run(k, x): return TABLE[k]\n') == []
    assert groups_of(tmp_path, TABLE_PARTS + "    TABLE = {'a': one, 'b': two, 'c': one}\n    def run(k, x): return TABLE[k](x)\n") == []
    assert groups_of(tmp_path, TABLE_PARTS + "    TABLE = {'a': one, 'b': two, 'c': 3, 'd': Three}\n    def run(k, x): return TABLE[k](x)\n") == []
    assert groups_of(tmp_path, TABLE_PARTS + "    TABLE = {'a': int, 'b': str, 'c': len}\n    def run(k, x): return TABLE[k](x)\n") == []
