"""Proves the domain model sign on small PHP sources, and what is left out as no logic of the project."""
import json
import os
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'scan.php'
VENDOR = Path(os.environ['LEKALO14_PHP_VENDOR']) if os.environ.get('LEKALO14_PHP_VENDOR') else None
pytestmark = pytest.mark.skipif(
    not VENDOR or not (VENDOR / 'nikic/php-parser').is_dir(),
    reason='LEKALO14_PHP_VENDOR is not set' if not VENDOR else 'no nikic/php-parser in LEKALO14_PHP_VENDOR')


def found(tmp_path, files, kind):
    """The groups of one kind of a small project; the path of a file starts at its root."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    if not (tmp_path / 'vendor').exists():
        (tmp_path / 'vendor').symlink_to(VENDOR)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('\\')[-1] for p in g['parts']], g['file'], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


NAMES = ('Bill', 'Mail', 'Shop')


def entities(mark, folder='src', names=NAMES, space='App'):
    """Classes Doctrine keeps."""
    return {f'{folder}/{name}.php': f'<?php\nnamespace {space};\nuse Doctrine\\ORM\\Mapping as ORM;\n{mark}\nclass {name} {{ function sum($x) {{ return $x + 1; }} }}\n'
            for name in names}


def test_classes_doctrine_keeps_are_a_domain_model(tmp_path):
    # an @Entity is an active record now; an @Embeddable keeps the data and its rules
    for i, mark in enumerate(('#[ORM\\Entity]', '/** @ORM\\Entity(repositoryClass="X") */')):
        assert found(tmp_path / str(i), entities(mark), 'domain_model') == []
        assert found(tmp_path / str(i), entities(mark), 'active_record') == [('Entity', list(NAMES), 'src/Bill.php', 4 + (mark[0] == '/'))]
    assert found(tmp_path / 'embeddable', entities('#[ORM\\Embeddable]'), 'domain_model') == [
        ('Entity', list(NAMES), 'src/Bill.php', 4)]


def test_two_classes_or_plain_ones_are_no_domain_model(tmp_path):
    assert found(tmp_path / 'two', entities('#[ORM\\Entity]', names=NAMES[:2]), 'domain_model') == []
    assert found(tmp_path / 'plain', entities(''), 'domain_model') == []


def test_migrations_tests_and_folders_for_development_are_not_read(tmp_path):
    step = '<?php\nnamespace App;\nuse Doctrine\\Migrations\\AbstractMigration;\nclass V1 extends AbstractMigration { function up($x) { return $x + 1; } }\n'
    files = {**entities('', names=('Bill',)), 'src/Steps/V1.php': step, 'src/Test/Helper.php': '<?php\nclass Helper {}\n',
             'tests/BillTest.php': '<?php\nclass BillTest {}\n', 'features/Steps.php': '<?php\nclass Steps {}\n',
             'composer.json': json.dumps({'autoload': {'psr-4': {'App\\': 'src/'}}, 'autoload-dev': {'psr-4': {'F\\': ['features']}}})}
    found(tmp_path, files, 'domain_model')
    out = tmp_path / 'all.json'
    done = subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src', 'tests', 'features'], check=True, capture_output=True, text=True, timeout=30)
    assert sorted(one['name'] for one in json.loads(out.read_text())) == ['App\\Bill', 'Helper']
    assert done.stdout.startswith('2 files')
