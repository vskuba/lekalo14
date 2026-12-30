"""Proves the prototype sign on small PHP sources: what it finds and what it must not find."""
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


def groups_of_files(tmp_path, files):
    """All groups of a PHP project with the given files."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'vendor').symlink_to(VENDOR)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['kind'], g['name'], [p.split('\\')[-1] for p in g['parts']])
            for one in json.loads(out.read_text()) for g in one.get('groups', ())]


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
