"""Proves the active record sign of Python: a row that saves itself, and what is left out."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]


def groups_of(tmp_path, text, kind='active_record'):
    (tmp_path / 'pkg').mkdir(exist_ok=True)
    (tmp_path / 'pkg' / '__init__.py').write_text('')
    (tmp_path / 'pkg' / 'models.py').write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), 'pkg'],
                   check=True, capture_output=True, env={'PYTHONPATH': str(HERE), 'PATH': '/usr/bin:/bin'})
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']))
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def django_models(names=('Bill', 'Mail', 'Shop')):
    return '\n\n'.join(
        f'class {name}(models.Model):\n    def close(self):\n        self.save()\n' for name in names) + '\n'


def test_django_models_are_an_active_record(tmp_path):
    text = 'from django.db import models\n\n\n' + django_models()
    assert groups_of(tmp_path, text) == [('django.db.models.Model', ['Bill', 'Mail', 'Shop'])]


def test_a_base_alone_is_a_row_when_its_save_is_the_library_one(tmp_path):
    text = 'from django.db import models\n\n\n' + '\n\n'.join(
        f'class {name}(models.Model):\n    def sum(self):\n        return 1\n' for name in ('Bill', 'Mail', 'Shop')) + '\n'
    assert groups_of(tmp_path, text) == [('django.db.models.Model', ['Bill', 'Mail', 'Shop'])]


def test_a_sqlalchemy_row_needs_its_own_write(tmp_path):
    text = 'from sqlalchemy.orm import DeclarativeBase\n\n\n' + '\n\n'.join(
        f'class {name}(DeclarativeBase):\n    def close(self):\n        self.save()\n' for name in ('Bill', 'Mail', 'Shop')) + '\n'
    assert groups_of(tmp_path, text) == [('sqlalchemy.orm.DeclarativeBase', ['Bill', 'Mail', 'Shop'])]

    no_write = 'from sqlalchemy.orm import DeclarativeBase\n\n\n' + '\n\n'.join(
        f'class {name}(DeclarativeBase):\n    def sum(self):\n        return 1\n' for name in ('Bill', 'Mail', 'Shop')) + '\n'
    assert groups_of(tmp_path, no_write) == []


def test_an_abstract_meta_is_a_base_not_a_row(tmp_path):
    text = 'from django.db import models\n\n\n' + '\n\n'.join(
        f'class {name}(models.Model):\n    class Meta:\n        abstract = True\n    def close(self):\n        self.save()\n'
        for name in ('Bill', 'Mail', 'Shop')) + '\n'
    assert groups_of(tmp_path, text) == []


def test_a_project_base_carries_the_library_save(tmp_path):
    text = ('from django.db import models\n\n\n'
            'class Owned(models.Model):\n    class Meta:\n        abstract = True\n\n\n'
            + '\n\n'.join(f'class {name}(Owned):\n    def close(self):\n        self.save()\n'
                           for name in ('Bill', 'Mail', 'Shop')) + '\n')
    assert groups_of(tmp_path, text) == [('django.db.models.Model', ['Bill', 'Mail', 'Shop'])]


def test_an_active_record_is_no_repository(tmp_path):
    text = 'from django.db import models\n\n\n' + '\n\n'.join(
        f'class {name}Repository(models.Model):\n    def close(self):\n        self.save()\n'
        for name in ('Bill', 'Mail', 'Shop')) + '\n'
    assert groups_of(tmp_path, text, 'active_record') == [('django.db.models.Model',
                                                           ['BillRepository', 'MailRepository', 'ShopRepository'])]
    assert groups_of(tmp_path, text, 'repository') == []


def test_a_base_imported_from_below_the_source_root_carries_the_library_save(tmp_path):
    (tmp_path / 'pkg' / 'shared').mkdir(parents=True)
    (tmp_path / 'pkg' / 'shared' / 'owned.py').write_text(
        'from django.db import models\n\n\nclass Owned(models.Model):\n    class Meta:\n        abstract = True\n')
    text = 'from shared.owned import Owned\n\n\n' + '\n\n'.join(
        f'class {name}(Owned):\n    pass\n' for name in ('Bill', 'Mail', 'Shop')) + '\n'
    assert groups_of(tmp_path, text) == [('django.db.models.Model', ['Bill', 'Mail', 'Shop'])]
