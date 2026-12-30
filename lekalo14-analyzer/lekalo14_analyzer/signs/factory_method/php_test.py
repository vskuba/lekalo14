"""Proves the factory method sign on small PHP sources: what it finds and what it must not find."""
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

PARTS = """<?php
namespace App\\Part;
interface PartInterface { public function supports($x): bool; public function change($x); }
abstract class Base implements PartInterface {}
class One extends Base {}
class Two extends Base {}
class Three implements PartInterface {}
"""


def groups(tmp_path, loop, *, parts=PARTS, comment='@var iterable<PartInterface>', more=''):
    """The groups found for a manager whose method holds this loop."""
    (tmp_path / 'src').mkdir()
    (tmp_path / 'vendor').symlink_to(VENDOR)
    (tmp_path / 'src/parts.php').write_text(parts)
    (tmp_path / 'src/Manager.php').write_text(f'''<?php
namespace App;
use App\\Part\\PartInterface;
class Manager {{
    /** {comment} */
    private iterable $parts;
    {more}
    public function run($x) {{ {loop} }}
}}''')
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['kind'], [p.split('\\')[-1] for p in g['parts']]) for one in json.loads(out.read_text()) for g in one.get('groups', ())]


CREATOR = """<?php
namespace App\\Make;
class Product {}
abstract class Creator { public function run() { return $this->make(); } abstract protected function make(); }
"""


def created(tmp_path, bodies, creator=CREATOR):
    """The groups found for children whose method has these bodies."""
    kids = ''.join(f'class Kid{i} extends Creator {{ protected function make() {{ {body} }} }}\n' for i, body in enumerate(bodies))
    return [one for one in groups(tmp_path, '', parts=creator + kids)]


@pytest.mark.parametrize('body', ['return new Product;', '$p = new Product; $p->x = 1; return $p;'])
def test_children_create_what_the_parent_asks_for(tmp_path, body):
    """Factory Method: at once or through a variable."""
    assert created(tmp_path, [body] * 3) == [('factory_method', ['Kid0', 'Kid1', 'Kid2'])]


@pytest.mark.parametrize('bodies, creator', [
    (['return new Product;'] * 2, CREATOR),
    (['return new Product;'] * 2 + ['return $this->old;'], CREATOR),
    (['$p = new Product; $p = $this->x; return $p;'] * 3, CREATOR),
    (['return new Product;'] * 3, CREATOR.replace('return $this->make();', '')),
])
def test_not_a_factory_method(tmp_path, bodies, creator):
    """Two children, a child that gives an old object, a variable that changes, a parent that never calls."""
    assert created(tmp_path, bodies, creator) == []
