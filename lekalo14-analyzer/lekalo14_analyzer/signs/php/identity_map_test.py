"""Proves the identity_map sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='identity_map'):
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


def test_a_map_look_then_load_is_identity_map(tmp_path):
    """Look in the map, load through a store call, keep under the same id."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    /** @var array<string, Client> */
    private array $clients = [];
    public function get(string $id): Client {
        if (isset($this->clients[$id])) {
            return $this->clients[$id];
        }
        $client = $this->store->loadClient($id);
        $this->clients[$id] = $client;
        return $this->clients[$id];
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == [('App.Gateway', ['Gateway'], 8)]


def test_a_map_look_without_a_load_is_a_registry(tmp_path):
    """No loading call: the map is filled from outside, not loaded here."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    /** @var array<string, Client> */
    private array $clients = [];
    public function get(string $id): Client {
        if (isset($this->clients[$id])) {
            return $this->clients[$id];
        }
        return new Client();
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []


def test_a_pool_that_makes_connections_is_not_identity_map(tmp_path):
    """Making a new connection is not loading one."""
    text = '''<?php
namespace App;
class Connection {}
class Pool {
    /** @var array<string, Connection> */
    private array $connections = [];
    public function get(string $alias): Connection {
        if (isset($this->connections[$alias])) {
            return $this->connections[$alias];
        }
        $this->connections[$alias] = new Connection();
        return $this->connections[$alias];
    }
}
'''
    assert found(tmp_path, {'pool.php': text}) == []


def test_a_memo_of_numbers_is_not_identity_map(tmp_path):
    """A cache of computed plain values keeps no objects."""
    text = '''<?php
namespace App;
class Counter {
    /** @var array<string, int> */
    private array $counts = [];
    public function count(string $name): int {
        if (isset($this->counts[$name])) {
            return $this->counts[$name];
        }
        $this->counts[$name] = $this->store->loadCount($name);
        return $this->counts[$name];
    }
}
'''
    assert found(tmp_path, {'counter.php': text}) == []


def test_a_key_joined_of_several_parts_is_not_identity_map(tmp_path):
    """A key joined of several parts is not one conversion of the parameter."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    /** @var array<string, Client> */
    private array $clients = [];
    public function get(string $kind, string $id): Client {
        $key = $kind . ':' . $id;
        if (isset($this->clients[$key])) {
            return $this->clients[$key];
        }
        $client = $this->store->loadClient($key);
        $this->clients[$key] = $client;
        return $this->clients[$key];
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []


def test_a_key_through_two_conversions_is_not_identity_map(tmp_path):
    """One conversion only: a key made from a key made from the parameter."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    /** @var array<string, Client> */
    private array $clients = [];
    public function get(string $id): Client {
        $clean = ltrim($id, '\\\\');
        $key = strtoupper($clean);
        if (isset($this->clients[$key])) {
            return $this->clients[$key];
        }
        $client = $this->store->loadClient($key);
        $this->clients[$key] = $client;
        return $this->clients[$key];
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []
