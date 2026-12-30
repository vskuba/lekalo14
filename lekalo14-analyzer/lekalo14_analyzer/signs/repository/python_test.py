"""Tests for repository.py: classes that keep the tables of a project behind one base class."""
from ..template_method.python_test import groups_of

OUTSIDE = '    from store.base import AbstractRepository\n'
OWN = '    class AbstractRepository:\n        def find(self, key): return self.table(), key\n'
THREE = ''.join(f'    class {name}Repository(AbstractRepository):\n        def table(self): return "{name}"\n' for name in ('User', 'Tool', 'Plan'))
PARTS = ['shop.PlanRepository', 'shop.ToolRepository', 'shop.UserRepository']


def test_three_classes_of_one_base_are_repositories(tmp_path):
    assert groups_of(tmp_path / 'library', OUTSIDE + THREE) == [('repository', 'store.base.AbstractRepository', PARTS)]
    assert ('repository', 'shop.AbstractRepository', PARTS) in groups_of(tmp_path / 'own', OWN + THREE)


def test_a_base_between_belongs_to_the_upper_one(tmp_path):
    between = OUTSIDE + '    class SqlRepository(AbstractRepository): pass\n' + THREE.replace('(AbstractRepository)', '(SqlRepository)')
    assert groups_of(tmp_path, between) == [('repository', 'store.base.AbstractRepository', sorted([*PARTS, 'shop.SqlRepository']))]


def test_two_classes_other_names_or_no_base_are_no_repository(tmp_path):
    two = THREE.split('    class Plan')[0]
    assert groups_of(tmp_path / 'two', OUTSIDE + two) == []
    assert groups_of(tmp_path / 'names', OUTSIDE + THREE.replace('Repository(', 'Store(')) == []
    assert groups_of(tmp_path / 'base', OUTSIDE + THREE.replace('(AbstractRepository)', '')) == []
    assert groups_of(tmp_path / 'other', '    from store import Base\n' + THREE.replace('(AbstractRepository)', '(Base)')) == []
