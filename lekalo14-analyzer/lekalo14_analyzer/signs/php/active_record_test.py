"""Proves the active record sign on small PHP sources."""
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


def eloquent(names=NAMES, base='Illuminate\\Database\\Eloquent\\Model'):
    return {f'src/{name}.php': f'<?php\nnamespace App;\nuse {base};\nclass {name} extends {base.split(chr(92))[-1]} {{ function sum($x) {{ return $x + 1; }} }}\n'
            for name in names}


def test_eloquent_models_are_an_active_record(tmp_path):
    assert found(tmp_path, eloquent(), 'active_record') == [
        ('Illuminate.Database.Eloquent.Model', list(NAMES), 'src/Bill.php', 4)]


def test_a_base_extended_by_the_project_is_not_a_row(tmp_path):
    files = eloquent(names=('Base',))
    files.update({f'src/{name}.php': f'<?php\nnamespace App;\nclass {name} extends Base {{ function sum($x) {{ return $x + 1; }} }}\n'
                 for name in NAMES})
    files['src/Base.php'] = ('<?php\nnamespace App;\nuse Illuminate\\Database\\Eloquent\\Model;\n'
                             'abstract class Base extends Model { function sum($x) { return $x + 1; } }\n')
    assert found(tmp_path, files, 'active_record') == [
        ('Illuminate.Database.Eloquent.Model', list(NAMES), 'src/Bill.php', 3)]


def test_doctrine_entities_are_an_active_record(tmp_path):
    files = {f'src/{name}.php': f'<?php\nnamespace App;\nuse Doctrine\\ORM\\Mapping as ORM;\n#[ORM\\Entity]\nclass {name} {{ function sum($x) {{ return $x + 1; }} }}\n'
            for name in NAMES}
    assert found(tmp_path, files, 'active_record') == [('Entity', list(NAMES), 'src/Bill.php', 4)]


def test_embeddables_and_plain_classes_are_no_active_record(tmp_path):
    files = {f'src/{name}.php': f'<?php\nnamespace App;\nuse Doctrine\\ORM\\Mapping as ORM;\n#[ORM\\Embeddable]\nclass {name} {{ function sum($x) {{ return $x + 1; }} }}\n'
            for name in NAMES}
    assert found(tmp_path, files, 'active_record') == []


def test_an_active_record_is_no_domain_model(tmp_path):
    files = {f'src/{name}.php': f'<?php\nnamespace App;\nuse Doctrine\\ORM\\Mapping as ORM;\n#[ORM\\Entity]\nclass {name} {{ function sum($x) {{ return $x + 1; }} }}\n'
            for name in NAMES}
    assert found(tmp_path, files, 'domain_model') == []
