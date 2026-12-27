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


def test_a_bool_maker_is_not_lazy_load(tmp_path):
    """A call whose answer is plainly a bool is no object maker, whatever its name."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    private ?Client $client = null;
    public function getClient(): Client { return $this->client ??= $this->hasClient(); }
    private function hasClient(): bool { return true; }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == []


def test_a_collection_filled_through_array_access_is_no_lazy_load(tmp_path):
    """Making an empty collection and filling it in place is a calculation, not a lazy object."""
    text = '''<?php
namespace App;
class MixedStore { public function offsetSet($key, $value): void {} }
class Lookup {
    private ?MixedStore $store = null;
    /** @var array<int, string> */
    private array $values = [];
    public function getStore(): MixedStore {
        if ($this->store === null) {
            $this->store = new MixedStore();
            foreach ($this->values as $value) { $this->store->offsetSet($value, $value); }
        }
        return $this->store;
    }
}
'''
    assert found(tmp_path, {'lookup.php': text}) == []


def test_a_collection_filled_through_dimensions_is_no_lazy_load(tmp_path):
    """A map written through its own dimensions is a computed lookup, not a lazy object."""
    text = '''<?php
namespace App;
class MapStore { public function set($key, $value): void {} }
class Lookup {
    private ?MapStore $store = null;
    public function getStore(): MapStore {
        if ($this->store === null) {
            $this->store = new MapStore();
            $this->store['a'] = 'b';
        }
        return $this->store;
    }
}
'''
    assert found(tmp_path, {'lookup.php': text}) == []


def test_configuring_a_lazy_object_is_still_lazy_load(tmp_path):
    """Calling an ordinary method on a made object does not turn it into a collection."""
    text = '''<?php
namespace App;
class Service { public function configure(): void {} }
class Holder {
    private ?Service $service = null;
    public function getService(): Service {
        if ($this->service === null) {
            $this->service = new Service();
            $this->service->configure();
        }
        return $this->service;
    }
}
'''
    groups = found(tmp_path, {'holder.php': text})
    assert [name for name, _, _ in groups] == ['App.Holder']


def test_a_bool_named_maker_that_makes_an_object_is_lazy_load(tmp_path):
    """The maker's name is no proof of its answer; its declared object type counts."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    private ?Client $client = null;
    public function getClient(): Client { return $this->client ??= $this->hasClient(); }
    private function hasClient(): Client { return new Client(); }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == [('App.Gateway', ['Gateway'], 6)]


def test_a_nullable_or_union_bool_maker_is_not_lazy_load(tmp_path):
    """A nullable or union answer of plain types is no object, whatever the field's type."""
    for answer in ("?bool { return null; }", "bool|int { return true; }"):
        text = f'''<?php
namespace App;
class Client {{}}
class Gateway {{
    private ?Client $client = null;
    public function getClient(): Client {{ return $this->client ??= $this->maybeClient(); }}
    private function maybeClient(): {answer}
}}
'''
        assert found(tmp_path, {'gateway.php': text}) == []


def test_an_empty_language_collection_is_not_lazy_load(tmp_path):
    """An empty array-like collection of the standard library is a kept calculation, not a class of work."""
    text = '''<?php
namespace App;
class Cache {
    private ?\\WeakMap $map = null;
    public function getMap(): \\WeakMap { return $this->map ??= new \\WeakMap(); }
}
'''
    assert found(tmp_path, {'cache.php': text}) == []


def test_an_object_made_by_another_method_is_lazy_load(tmp_path):
    """A call whose own method declares a class answer makes an object."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    private ?Client $client = null;
    public function getClient(): Client { return $this->client ??= $this->createClient(); }
    private function createClient(): Client { return new Client(); }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == [('App.Gateway', ['Gateway'], 6)]


def test_a_scalar_cache_is_not_lazy_load(tmp_path):
    """A computed string kept in an untyped field is no object of work."""
    text = '''<?php
namespace App;
class Client {
    private $name;
    public function name() {
        if ($this->name === null) {
            $this->name = trim('x');
        }
        return $this->name;
    }
}
'''
    assert found(tmp_path, {'client.php': text}) == []


def test_a_typed_scalar_cache_is_not_lazy_load(tmp_path):
    """A computed string kept in a string field is no object of work."""
    text = '''<?php
namespace App;
class Client {
    private string $name;
    public function name(): string {
        if ($this->name === null) {
            $this->name = trim('x');
        }
        return $this->name;
    }
}
'''
    assert found(tmp_path, {'client.php': text}) == []


def test_a_nullable_object_field_with_a_foreign_maker_is_lazy_load(tmp_path):
    """A field whose comment names an object keeps the answer of a foreign factory as one."""
    text = '''<?php
namespace App;
class Client {}
class Gateway {
    /** @var ?Client */
    private $client;
    public function getClient(): Client {
        return $this->client ??= Factory::create();
    }
}
'''
    assert found(tmp_path, {'gateway.php': text}) == [('App.Gateway', ['Gateway'], 8)]


def test_a_language_collection_from_an_own_method_is_not_lazy_load(tmp_path):
    """A field of the standard ArrayObject is a collection, even when an own method fills it."""
    text = '''<?php
namespace App;
class Model {
    private ?\\ArrayObject $validators = null;
    public function getValidators(): \\ArrayObject {
        return $this->validators ??= $this->createValidators();
    }
    private function createValidators(): \\ArrayObject {
        return new \\ArrayObject();
    }
}
'''
    assert found(tmp_path, {'model.php': text}) == []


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
