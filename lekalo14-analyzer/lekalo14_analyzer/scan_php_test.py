"""Tests for signs_php.php: small PHP sources, the real reader, the parser of a real project."""
import json
import os
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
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
    subprocess.run(['php', str(HERE / 'scan.php'), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['kind'], [p.split('\\')[-1] for p in g['parts']]) for one in json.loads(out.read_text()) for g in one.get('groups', ())]


ALL = ['One', 'Three', 'Two']
ASK = 'foreach ($this->parts as $p) { if ($p->supports($x)) { return $p->change($x); } }'


@pytest.mark.parametrize('loop, kind', [
    (ASK, 'strategy'),
    ('foreach ($this->parts as $p) { if (!$p->supports($x)) { continue; } return $p->change($x); }', 'strategy'),
    ('foreach ($this->parts as $p) { if ($p->supports($x)) { return $this->send($p->change($x)); } }', 'strategy'),
    ('foreach ($this->parts as $p) { $x = $p->change($x); } return $x;', 'pipes_and_filters'),
    ('$all = [...$this->parts]; usort($all, fn($a, $b) => 0); foreach ($all as $p) { $x = $p->change($x); }', 'pipes_and_filters'),
])
def test_a_loop_over_parts_is_found(tmp_path, loop, kind):
    """Both forms of asking, and a sorted copy of the parts."""
    assert groups(tmp_path, loop) == [(kind, ALL)]


@pytest.mark.parametrize('comment', [
    '@var PartInterface[]|iterable', '@var iterable|PartInterface[]', '@var array<string, PartInterface>', '@var \\App\\Part\\PartInterface[]',
])
def test_the_type_is_read_from_every_form_of_comment(tmp_path, comment):
    """The ways a comment names the type of the parts."""
    assert groups(tmp_path, ASK, comment=comment) == [('strategy', ALL)]


@pytest.mark.parametrize('loop', [
    'foreach ($this->parts as $p) { $p->change($x); }',
    'foreach ($this->parts as $p) { $y = $p->change($x); }',
    'foreach ($this->parts as $p) { if (!$p->supports($x)) { return false; } }',
    'foreach ($this->parts as $p) { if ($x > 1) { return $p->change($x); } }',
    '$all = $this->parts; $all = $x; foreach ($all as $p) { $x = $p->change($x); }',
    'foreach ($x as $p) { $x = $p->change($x); }',
])
def test_other_loops_are_not_a_pattern(tmp_path, loop):
    """A plain walk, a check of all, a choice by something else, a foreign list."""
    assert groups(tmp_path, loop) == []


def test_two_parts_or_plain_objects_are_not_enough(tmp_path):
    """The base asks for three parts, and a list of plain classes holds data."""
    assert groups(tmp_path, ASK, parts=PARTS.replace('class Three implements PartInterface {}', '')) == []


def test_plain_classes_hold_data(tmp_path):
    """The type of the parts is a class one can create."""
    assert groups(tmp_path, ASK, parts=PARTS.replace('interface PartInterface { public function supports($x): bool; public function change($x); }', 'class PartInterface {}').replace('implements', 'extends')) == []


def test_a_property_of_the_constructor(tmp_path):
    """The parts come as a promoted property, the comment names them as a parameter."""
    more = '/** @param iterable<PartInterface> $list */ public function __construct(private iterable $list) {}'
    assert groups(tmp_path, ASK.replace('parts', 'list'), more=more) == [('strategy', ALL)]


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
