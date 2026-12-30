"""Tests for data_transfer_object.py: classes that only carry data."""
from ..template_method.python_test import groups_of

HEAD = '    from pydantic import BaseModel, field_validator\n'
THREE = ''.join(f'    class {name}(BaseModel):\n        key: int = 0\n' for name in ('ShopAdd', 'ShopEdit', 'ShopRow'))
PARTS = ['shop.ShopAdd', 'shop.ShopEdit', 'shop.ShopRow']


def carriers(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'data_transfer_object']


def test_three_classes_that_only_carry_data(tmp_path):
    assert carriers(tmp_path / 'plain', HEAD + THREE) == [('data_transfer_object', 'pydantic.BaseModel', PARTS)]
    check = '        @field_validator("key")\n        def key_check(cls, value): return value or 1\n'
    assert carriers(tmp_path / 'check', HEAD + THREE + check) == [('data_transfer_object', 'pydantic.BaseModel', PARTS)]


def test_two_classes_work_of_their_own_or_another_base(tmp_path):
    assert carriers(tmp_path / 'two', HEAD + THREE.split('    class ShopRow')[0]) == []
    assert carriers(tmp_path / 'work', HEAD + THREE + '        def save(self): return self.key + 1\n') == []
    assert carriers(tmp_path / 'base', '    from store import BaseModel\n' + THREE) == []
