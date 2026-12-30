"""Proves the pipes and filters sign on small PHP sources: what it finds and what it must not find."""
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

PARTS = '''<?php
namespace App\\Part;
interface PartInterface { public function supports($x): bool; public function change($x); }
abstract class Base implements PartInterface {}
class One extends Base {}
class Two extends Base {}
class Three implements PartInterface {}
'''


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


ALL = ['One', 'Three', 'Two']
ASK = 'foreach ($this->parts as $p) { if ($p->supports($x)) { return $p->change($x); } }'


@pytest.mark.parametrize('loop, kind', [
    ('foreach ($this->parts as $p) { $x = $p->change($x); } return $x;', 'pipes_and_filters'),
    ('$all = [...$this->parts]; usort($all, fn($a, $b) => 0); foreach ($all as $p) { $x = $p->change($x); }', 'pipes_and_filters'),
])
def test_a_loop_over_parts_is_found(tmp_path, loop, kind):
    """Both forms of asking, and a sorted copy of the parts."""
    assert groups(tmp_path, loop) == [(kind, ALL)]


def test_a_loop_that_never_changes_the_work_is_not_pipes_and_filters(tmp_path):
    """The part is called, but its answer does not go on as the next work."""
    assert groups(tmp_path, 'foreach ($this->parts as $p) { $y = $p->change($x); }') == []
