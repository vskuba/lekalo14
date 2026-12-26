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


WRAPPED = """<?php
namespace App;
interface Mail { public function send($x); public function check($x); }
class Plain implements Mail { public function send($x) {} public function check($x) {} }
"""


def one_class(tmp_path, body, *, head=WRAPPED, extra='', implements='implements Mail', given='private Mail $inner'):
    """The groups of a class that holds an object and has this body of send()."""
    (tmp_path / 'src').mkdir()
    (tmp_path / 'vendor').symlink_to(VENDOR)
    (tmp_path / 'src/a.php').write_text(f'{head}class Wrap {implements} {{ private $kept; private ?Mail $late = null; public function __construct({given}) {{}} '
                                        f'public function send($x) {{ {body} }} public function check($x) {{}} {extra} }}')
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(HERE / 'scan.php'), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [g['kind'] for one in json.loads(out.read_text()) for g in one.get('groups', ())]


@pytest.mark.parametrize('body, kind', [
    ('log($x); return $this->inner->send($x);', 'decorator'),
    ('if ($x) { return $this->inner->send(1); } return $this->inner->send($x);', 'decorator'),
    ('if (!$x) { throw new \\Exception; } return $this->inner->send($x);', 'proxy'),
    ('if (isset($this->kept[$x])) { return $this->kept[$x]; } return $this->inner->send($x);', 'proxy'),
    ('return $this->kept[$x] ??= $this->inner->send($x);', 'proxy'),
    ('if (!isset($this->kept[$x])) { $this->kept[$x] = $this->inner->send($x); } return $this->kept[$x];', 'proxy'),
    ('if (!$this->late) { $this->late = new Plain; } return $this->late->send($x);', 'proxy'),
    ('if ($x > 1) { return $this->work($x); } return $this->inner->send($x);', 'chain_of_responsibility'),
    ('if (!$this->work($x)) { $this->inner->send($x); }', 'chain_of_responsibility'),
])
def test_what_a_wrapper_does_with_the_call(tmp_path, body, kind):
    """Always passes it on, decides about access, or works itself and passes on the rest."""
    assert one_class(tmp_path, body) == [kind]


def test_a_foreign_object_with_the_same_method_is_no_wrapper(tmp_path):
    """The class is not of the type it holds."""
    assert one_class(tmp_path, 'return $this->inner->send($x);', implements='') == []


def test_a_parent_in_a_tree_is_no_wrapper(tmp_path):
    """Only one of many methods is asked from the object."""
    head = WRAPPED.replace('public function check($x); }', 'public function check($x); public function a(); public function b(); }')
    assert one_class(tmp_path, 'return $this->inner->send($x);', head=head) == []


def test_a_chain_whose_next_link_comes_with_the_call(tmp_path):
    """handle($request, callable $next); a sort by $next is no chain, no parent has the method."""
    extra = 'public function handle($x, callable $next) { return $next($x); }'
    (tmp_path / 'a').mkdir()
    (tmp_path / 'b').mkdir()
    assert one_class(tmp_path / 'a', '', extra=extra) == []
    head = WRAPPED.replace('public function check($x); }', 'public function check($x); public function handle($x, callable $next); }')
    assert one_class(tmp_path / 'b', '', extra=extra, head=head) == ['chain_of_responsibility']


def test_composite_iterator_singleton_visitor(tmp_path):
    """The other patterns one class shows alone."""
    for i, (kind, how) in enumerate({
        'composite': dict(body='foreach ($this->all as $one) { $one->send($x); }', given='/** @var Mail[] */ private array $all'),
        'iterator': dict(body='', implements='implements \\IteratorAggregate'),
        'visitor': dict(body='', extra='public function accept($v) { return $v->visitWrap($this); }'),
    }.items()):
        (tmp_path / str(i)).mkdir()
        assert one_class(tmp_path / str(i), **how) == [kind]
    (tmp_path / 's').mkdir()
    head = '''<?php
class Only { private static $one; private function __construct() {} public static function get() { return self::$one ??= new self; } }
class Plain { private static $one; public function __construct() {} public static function get() { return self::$one ??= new self; } }
interface Mail {}
'''
    assert one_class(tmp_path / 's', '', head=head) == ['singleton']


def groups_of_files(tmp_path, files):
    """All groups of a PHP project with the given files."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'vendor').symlink_to(VENDOR)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(HERE / 'scan.php'), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['kind'], g['name'], [p.split('\\')[-1] for p in g['parts']])
            for one in json.loads(out.read_text()) for g in one.get('groups', ())]


STATE = '''<?php
namespace App;

interface DoorState { public function open(Door $door); }

class Closed implements DoorState {
    public function open(Door $door) { {change} }
}

class Open implements DoorState { public function open(Door $door) {} }

class Locked implements DoorState { public function open(Door $door) {} }

class Door {
    /** @var DoorState */
    private $state;
    public function __construct() { $this->state = new Closed(); }
    public function transition(DoorState $state) { $this->state = $state; }
    public function open() { $this->state->open($this); }
}
'''


def test_a_context_whose_state_changes_is_state(tmp_path):
    parts = ['Closed', 'Locked', 'Open']
    assert groups_of_files(tmp_path / 'a', {'door.php': STATE.replace('{change}', '$door->state = new Open();')}) == [
        ('state', 'App.DoorState', parts)]
    assert groups_of_files(tmp_path / 'b', {'door.php': STATE.replace('{change}', '$door->transition(new Open());')}) == [
        ('state', 'App.DoorState', parts)]


def test_state_chosen_in_one_method_is_not_state_but_two_methods_are(tmp_path):
    head = '''<?php
namespace App;
interface DoorState { public function open(Door $door); }
class Closed implements DoorState { public function open(Door $door) {} }
class Open implements DoorState { public function open(Door $door) {} }
class Locked implements DoorState { public function open(Door $door) {} }
'''
    door = '''<?php
namespace App;
class Door {
    /** @var DoorState */
    private $state;
    public function __construct() { $this->state = new Closed(); }
    {methods}
    public function open() { $this->state->open($this); }
}
'''
    choice = door.replace('{methods}', '''    public function choose($env) {
        if ($env) { $this->state = new Open(); } else { $this->state = new Locked(); }
    }''')
    assert groups_of_files(tmp_path / 'a', {'states.php': head, 'door.php': choice}) == []
    two = door.replace('{methods}', '''    public function openDoor() { $this->state = new Open(); }
    public function lockDoor() { $this->state = new Locked(); }''')
    assert groups_of_files(tmp_path / 'b', {'states.php': head, 'door.php': two}) == [
        ('state', 'App.DoorState', ['Closed', 'Locked', 'Open'])]


def test_state_needs_three_heirs_a_change_to_another_heir_and_a_class_field(tmp_path):
    assert groups_of_files(tmp_path / 'a', {'door.php': STATE.replace('{change}', '$door->state = new Open();').replace('class Locked implements DoorState { public function open(Door $door) {} }', 'class Locked {}')}) == []
    assert groups_of_files(tmp_path / 'b', {'door.php': STATE.replace('{change}', '$door->state = new Other();')}) == []
    assert groups_of_files(tmp_path / 'c', {'door.php': STATE.replace('{change}', '$door->state = $door->state;')}) == []
    strategy = '''<?php
namespace App;
interface Choice { public function run(); }
class One implements Choice { public function run() {} }
class Two implements Choice { public function run() {} }
class Three implements Choice { public function run() {} }
class Context { /** @var Choice */ private $choice; public function __construct() { $this->choice = new One(); } public function run() { $this->choice->run(); } }
'''
    assert groups_of_files(tmp_path / 'd', {'choice.php': strategy}) == []


PROTOTYPE = '''<?php
namespace App;

class Component {}

class Shape {
    /** @var Component */
    private $component;
    public function __construct() { $this->component = new Component(); }
    {copy}
}

class Registry {
    /** @var array<string, Shape> */
    private array $samples = [];
    public function __construct() { $this->samples['a'] = new Shape(); }
    public function make($key) { return {ask}; }
}
'''


def test_a_copy_method_asked_from_a_kept_object_is_prototype(tmp_path):
    clone = 'public function __clone() { $this->component = clone $this->component; }'
    assert groups_of_files(tmp_path / 'a', {'shape.php': PROTOTYPE.replace('{copy}', clone).replace('{ask}', 'clone $this->samples[$key]')}) == [
        ('prototype', 'App.Shape::__clone', ['Shape'])]
    copy = 'public function copy() { return clone $this; }'
    assert groups_of_files(tmp_path / 'b', {'shape.php': PROTOTYPE.replace('{copy}', copy).replace('{ask}', '$this->samples[$key]->copy()')}) == [
        ('prototype', 'App.Shape::copy', ['Shape'])]


def test_a_copy_named_snapshot_save_or_memento_is_a_memento_not_a_prototype(tmp_path):
    for name in ('snapshot', 'save', 'memento'):
        copy = f'public function {name}() {{ return clone $this; }}'
        assert groups_of_files(tmp_path / name, {'shape.php': PROTOTYPE.replace('{copy}', copy).replace(
            '{ask}', f'$this->samples[$key]->{name}()')}) == []


def test_copy_without_kept_object_or_with_a_changed_copy_is_no_prototype(tmp_path):
    with_like = 'public function withX($x) { $new = clone $this; $new->x = $x; return $new; }'
    assert groups_of_files(tmp_path / 'a', {'shape.php': PROTOTYPE.replace('{copy}', with_like).replace('{ask}', '$this->samples[$key]->withX(2)')}) == []
    local = 'public function copy() { return clone $this; }'
    assert groups_of_files(tmp_path / 'b', {'shape.php': PROTOTYPE.replace('{copy}', local).replace('{ask}', '(new Shape())->copy()')}) == []
    page = 'public function __clone() { $this->x = 1; }'
    assert groups_of_files(tmp_path / 'c', {'shape.php': PROTOTYPE.replace('{copy}', page).replace('{ask}', 'clone $this->samples[$key]')}) == []
