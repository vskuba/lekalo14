"""Proves the strategy that Symfony gathers by a tag: what it finds and what it must not find."""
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


def price(name, more='public function supports($x): bool { return true; }', base='extends Price'):
    """One class of the family, its parent lives in a library."""
    return f'<?php\nnamespace App;\nuse Lib\\Price;\nclass {name} {base} {{ {more} }}\n'


NAMES = ('DayPrice', 'NightPrice', 'SalePrice')
TAGS = """services:
  _instanceof:
    # a type of a library
    Lib\\Price:
      tags: [ 'shop.price' ]

  App\\PriceManager:
    arguments:
      $prices: !tagged_iterator shop.price
"""
MANAGER = '<?php\nnamespace App;\n\nclass PriceManager extends \\Lib\\Manager {}\n'
FAMILY = {f'src/{name}.php': price(name) for name in NAMES}


def test_classes_of_one_tag_that_are_asked_are_a_strategy(tmp_path):
    files = {**FAMILY, 'config/services.yaml': TAGS, 'src/PriceManager.php': MANAGER}
    assert found(tmp_path, files, 'strategy') == [('Lib.Price', list(NAMES), 'src/PriceManager.php', 4)]


def test_without_the_class_that_takes_them_the_place_is_the_tag(tmp_path):
    tags = TAGS.split('  App')[0].replace("tags: [ 'shop.price' ]", "tags:\n        - { name: 'shop.price', priority: 1 }")
    assert found(tmp_path, {**FAMILY, 'config/services.yaml': tags}, 'strategy') == [
        ('Lib.Price', list(NAMES), 'config/services.yaml', 4)]


def test_classes_the_code_picks_by_name_are_a_strategy(tmp_path):
    files = {f'src/{name}.php': price(name, '') for name in NAMES}
    files['config/services.yaml'] = TAGS
    assert found(tmp_path / 'all', files, 'strategy') == []  # nobody chooses: all of them run
    picks = ''.join(f'$x->add({name}::class); ' for name in NAMES)
    files['src/Shop.php'] = f'<?php\nnamespace App;\nclass Shop {{ function run($x) {{ {picks} }} }}\n'
    assert [one[1] for one in found(tmp_path / 'named', files, 'strategy')] == [list(NAMES)]


def test_the_attribute_of_the_interface_is_a_tag_too(tmp_path):
    files = {f'src/{name}.php': price(name, base='implements Priced') for name in NAMES}
    files['src/Priced.php'] = ('<?php\nnamespace App;\nuse Symfony\\Component\\DependencyInjection\\Attribute\\AutoconfigureTag;\n'
                               "#[AutoconfigureTag('shop.price')]\ninterface Priced {}\n")
    assert [one[:2] for one in found(tmp_path, files, 'strategy')] == [('App.Priced', list(NAMES))]


def test_two_classes_or_no_tag_are_no_strategy(tmp_path):
    two = {name: text for name, text in FAMILY.items() if 'Sale' not in name}
    assert found(tmp_path / 'two', {**two, 'config/services.yaml': TAGS}, 'strategy') == []
    assert found(tmp_path / 'none', FAMILY, 'strategy') == []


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
    (ASK, 'strategy'),
    ('foreach ($this->parts as $p) { if (!$p->supports($x)) { continue; } return $p->change($x); }', 'strategy'),
    ('foreach ($this->parts as $p) { if ($p->supports($x)) { return $this->send($p->change($x)); } }', 'strategy'),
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
