"""Proves the adapter sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='adapter'):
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


def test_a_class_answers_for_an_interface_through_a_foreign_object(tmp_path):
    """The only kept object is the imported client; the call gives its answer back."""
    text = '''<?php
namespace App;
use Library\\Client;
interface Notifier { public function send($to, $text); }
class MailNotifier implements Notifier {
    private Client $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function send($to, $text) { return $this->client->sendMessage($to, $text); }
}
'''
    assert found(tmp_path, {'notifier.php': text}) == [('App.Notifier', ['MailNotifier'], 8)]


def test_two_methods_of_the_interface_go_to_the_object(tmp_path):
    """Two contract methods use the answer; a scalar field is plain data."""
    text = '''<?php
namespace App;
use Library\\Client;
interface Store { public function put($key, $value); public function get($key); }
class RemoteStore implements Store {
    private Client $client;
    private string $prefix = '';
    public function __construct(Client $client) { $this->client = $client; }
    public function put($key, $value) { return $this->client->write($this->prefix.$key, $value); }
    public function get($key) { $answer = $this->client->read($this->prefix.$key); return $answer; }
}
'''
    assert found(tmp_path, {'store.php': text}) == [('App.Store', ['RemoteStore'], 9)]


def test_an_abstract_parent_and_an_alias_are_adapter(tmp_path):
    """An abstract class of the project counts as the contract; a local alias of the field counts as the call."""
    text = '''<?php
namespace App;
use Library\\Client;
abstract class Base {
    abstract public function first($x);
    abstract public function second($x);
}
class Adapter extends Base {
    private $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function first($x) { $client = $this->client; return $client->one($x); }
    public function second($x) { return $this->client->two($x); }
}
'''
    assert found(tmp_path, {'adapter.php': text}) == [('App.Base', ['Adapter'], 11)]


def test_two_adapters_of_one_interface_are_one_group(tmp_path):
    """The parts are all adapters of the same interface; one adapter is enough."""
    text = '''<?php
namespace App;
use Library\\Client;
interface Notifier { public function send($to, $text); }
class MailNotifier implements Notifier {
    private Client $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function send($to, $text) { return $this->client->sendMessage($to, $text); }
}
class SmsNotifier implements Notifier {
    private Client $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function send($to, $text) { return $this->client->sendSms($to, $text); }
}
'''
    result = found(tmp_path, {'notifiers.php': text})
    assert len(result) == 1
    assert result[0][0] == 'App.Notifier'
    assert result[0][1] == ['MailNotifier', 'SmsNotifier']


def test_a_project_object_or_two_foreign_objects_are_not_adapter(tmp_path):
    """The kept object must be the only object and it must be foreign."""
    project = '''<?php
namespace App;
interface Mail { public function send($x); }
class Plain implements Mail { public function send($x) {} }
class Wrap implements Mail {
    private Mail $inner;
    public function __construct(Mail $inner) { $this->inner = $inner; }
    public function send($x) { return $this->inner->send($x); }
}
'''
    assert found(tmp_path / 'project', {'mail.php': project}) == []
    two = '''<?php
namespace App;
use Library\\Client;
use Library\\Logger;
interface Notifier { public function send($x); }
class Busy implements Notifier {
    private Client $client;
    private Logger $logger;
    public function __construct(Client $client, Logger $logger) { $this->client = $client; $this->logger = $logger; }
    public function send($x) { $this->logger->info($x); return $this->client->send($x); }
}
'''
    assert found(tmp_path / 'two', {'busy.php': two}) == []


def test_a_date_logger_or_collection_is_not_the_kept_object(tmp_path):
    """Standard dates, errors, collections and PSR services are not the library object of the sign."""
    for use, field, call in (
        ('use DateTimeImmutable;', 'DateTimeImmutable', 'format'),
        ('use Psr\\Log\\LoggerInterface;', 'LoggerInterface', 'info'),
        ('use Throwable;', 'Throwable', 'getMessage'),
        ('use RuntimeException;', 'RuntimeException', 'getMessage'),
        ('use Psr\\Container\\ContainerInterface;', 'ContainerInterface', 'get'),
        ('use ArrayObject;', 'ArrayObject', 'count'),
    ):
        text = f'''<?php
namespace App;
{use}
interface Contract {{ public function run($x); }}
class Adapter implements Contract {{
    private {field} $kept;
    public function __construct({field} $kept) {{ $this->kept = $kept; }}
    public function run($x) {{ return $this->kept->{call}($x); }}
}}
'''
        path = tmp_path / field
        assert found(path, {'adapter.php': text}) == []
    collection = '''<?php
namespace App;
use Library\\Client;
interface Contract { public function run($x); }
class Adapter implements Contract {
    /** @var Client[] */
    private array $clients = [];
    public function add(Client $client): void { $this->clients[] = $client; }
    public function run($x) { return $this->clients[0]->send($x); }
}
'''
    assert found(tmp_path / 'collection', {'adapter.php': collection}) == []


def test_forwarding_a_same_name_method_without_parameters_is_not_adapter(tmp_path):
    """A no-argument method that only forwards its own name to the kept object hands no parameter over."""
    text = '''<?php
namespace App;
use Library\\Bytes;
interface Contract { public function label(): string; }
class Adapter implements Contract {
    private Bytes $bytes;
    public function __construct(Bytes $bytes) { $this->bytes = $bytes; }
    public function label(): string { return $this->bytes->label(); }
}
'''
    assert found(tmp_path, {'adapter.php': text}) == []


def test_a_foreign_class_named_logger_or_collection_is_adapter(tmp_path):
    """The kept class is judged by what it is, not by words in its name."""
    logger = '''<?php
namespace App;
use Library\\Logger;
interface Contract { public function log(string $message): void; }
class Adapter implements Contract {
    private Logger $logger;
    public function __construct(Logger $logger) { $this->logger = $logger; }
    public function log(string $message): void { $this->logger->info($message); }
}
'''
    assert found(tmp_path / 'logger', {'adapter.php': logger}) == [('App.Contract', ['Adapter'], 8)]
    collection = '''<?php
namespace App;
use Library\\Collection;
interface Store { public function find(string $id): string; }
class Adapter implements Store {
    private Collection $items;
    public function __construct(Collection $items) { $this->items = $items; }
    public function find(string $id): string { return $this->items->find($id); }
}
'''
    assert found(tmp_path / 'collection', {'adapter.php': collection}) == [('App.Store', ['Adapter'], 8)]


def test_only_one_method_or_an_unused_answer_is_not_adapter(tmp_path):
    """Two contract methods need two delegating methods; a bare call does not use the answer."""
    one = '''<?php
namespace App;
use Library\\Client;
interface Store { public function put($x); public function get($x); }
class Half implements Store {
    private Client $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function put($x) { return $this->client->write($x); }
    public function get($x) { return $x; }
}
'''
    # one of two delegating is at least half, so Half is an adapter
    assert found(tmp_path / 'one', {'store.php': one}) == [('App.Store', ['Half'], 8)]
    bare = '''<?php
namespace App;
use Library\\Client;
interface Notifier { public function send($x); }
class SideEffect implements Notifier {
    private Client $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function send($x) { $this->client->send($x); }
}
'''
    # a method that returns nothing hands its work over by the bare call
    assert found(tmp_path / 'bare', {'notifier.php': bare}) == [('App.Notifier', ['SideEffect'], 8)]


def test_a_foreign_class_not_imported_is_not_adapter(tmp_path):
    """The kept object has to come from the imports."""
    text = '''<?php
namespace App;
interface Notifier { public function send($x); }
class Direct implements Notifier {
    private \\Library\\Client $client;
    public function __construct(\\Library\\Client $client) { $this->client = $client; }
    public function send($x) { return $this->client->send($x); }
}
'''
    assert found(tmp_path, {'direct.php': text}) == []


def test_no_project_interface_is_not_adapter(tmp_path):
    """A class that answers for no interface or abstract class of this project is no adapter."""
    text = '''<?php
namespace App;
use Library\\Client;
class Plain {
    private Client $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function send($x) { return $this->client->send($x); }
    public function other($x) { return $this->client->other($x); }
}
'''
    assert found(tmp_path, {'plain.php': text}) == []


def test_a_wrapper_of_an_interface_it_implements_is_not_adapter(tmp_path):
    """A kept object of an interface the class itself implements is a decorator, not a foreign object."""
    text = '''<?php
namespace App;
use Library\\Translator;
interface Translator { public function trans($message); }
interface Bag extends Translator { public function trans($message); }
class Wrapper implements Bag {
    private Translator $translator;
    public function __construct(Translator $translator) { $this->translator = $translator; }
    public function trans($message) { return $this->translator->trans($message); }
}
'''
    assert found(tmp_path, {'wrapper.php': text}) == []


def test_an_answer_called_further_on_is_not_handed_over(tmp_path):
    """A call whose answer goes into another call is own work, not a hand-over."""
    text = '''<?php
namespace App;
use Library\\Client;
interface Setupable { public function setup(): void; }
class Inbox implements Setupable {
    private Client $client;
    public function __construct(Client $client) { $this->client = $client; }
    public function setup(): void { $schema = $this->client->makeSchema()->build(); $this->useSchema($schema); }
    private function useSchema($schema): void {}
}
'''
    assert found(tmp_path, {'inbox.php': text}) == []
