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
