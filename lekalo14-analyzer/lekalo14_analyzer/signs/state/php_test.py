"""Proves the state sign on small PHP sources: what it finds and what it must not find."""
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
