"""Proves the lazy_load sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='lazy_load'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    if not (tmp_path / 'vendor').exists():
        (tmp_path / 'vendor').symlink_to(VENDOR)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('\\')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_a_coalesce_make_is_lazy_load(tmp_path):
    """A field filled only when empty, kept there and given back."""
    text = '''<?php
namespace App;
class Manager {}
class Store {
    private $manager;
    public function getManager(): Manager { return $this->manager ??= new Manager(); }
}
'''
    assert found(tmp_path, {'store.php': text}) == [('App.Store', ['Store'], 6)]


def test_a_guard_then_make_is_lazy_load(tmp_path):
    """A null check, a make only then, and the field given back."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    private $client;
    public function getClient(): Client {
        if (null === $this->client) {
            $this->client = new Client();
        }
        return $this->client;
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == [('App.Gateway', ['Gateway'], 8)]


def test_a_setting_read_once_is_not_lazy_load(tmp_path):
    """A value made by a call but never kept in a field is no lazy load."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    public function getClient(): Client { return new Client(); }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []


def test_a_cache_by_argument_is_not_lazy_load(tmp_path):
    """A map keyed by the caller's argument is memoization, not one lazy field."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    /** @var array<string, Client> */
    private array $clients = [];
    public function getClient(string $name): Client {
        if (!isset($this->clients[$name])) {
            $this->clients[$name] = new Client();
        }
        return $this->clients[$name];
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []


def test_a_number_made_in_a_field_is_not_lazy_load(tmp_path):
    """A counted result kept in a field is not an object."""
    text = '''<?php
namespace App;
class Counter {
    private $total;
    public function total(): int { return $this->total ??= 0; }
}
'''
    assert found(tmp_path, {'counter.php': text}) == []


def test_a_method_with_a_required_argument_is_not_lazy_load(tmp_path):
    """The key comes from the caller's argument: a cache, not a lazy field."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    private ?Client $client = null;
    public function getClient(string $name): Client {
        return $this->client ??= new Client();
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []


def test_a_keyed_branch_elsewhere_makes_it_a_cache(tmp_path):
    """A method that also takes a key from the caller is a cache, even in its plain branch."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    private ?Client $default = null;
    /** @var array<string, Client> */
    private array $clients = [];
    public function getClient(?string $name = null): Client {
        if ($name === null) {
            return $this->default ??= new Client();
        }
        return $this->clients[$name] ??= new Client();
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []
