"""Tests for adapter.py: a class answers for a project interface and hands the work to one kept library object."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path


def run_files(tmp_path, files, dirs=('.',)):
    tmp_path.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), *dirs],
                   check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts'])
            for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())]


def adapters(tmp_path, files):
    return [one for one in run_files(tmp_path, files, dirs=('app',)) if one[0] == 'adapter']


LIB = '''
    class Client:
        def send(self, value):
            return value

        def recv(self):
            return 1

    class Container:
        def get(self, value):
            return value

    class RulesParser:
        def is_allowed(self, agent, url):
            return True

        def get_crawl_delay(self, agent):
            return 0

        @property
        def sitemaps(self):
            return []
'''

def test_adapter_two_methods_and_one_method_interface(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def send(self, value): ...
                def recv(self): ...

            class SinglePort(Protocol):
                def fetch(self): ...

            class ClientAdapter(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return self.client.recv()

            class SingleAdapter(SinglePort):
                def __init__(self, client: Client):
                    self.client = client

                def fetch(self):
                    return self.client.recv()
        ''',
    }
    assert sorted(adapters(tmp_path, files), key=lambda one: one[1]) == [
        ('adapter', 'app.adapters.Port', ['app.adapters.ClientAdapter']),
        ('adapter', 'app.adapters.SinglePort', ['app.adapters.SingleAdapter']),
    ]


def test_adapter_abstract_parent_and_kept_by_instantiation(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from abc import ABC, abstractmethod
            from lib import Client

            def parse(data):
                return str(data)

            class Port(ABC):
                @abstractmethod
                def send(self, value):
                    raise NotImplementedError

                @abstractmethod
                def recv(self):
                    raise NotImplementedError

            class ClientAdapter(Port):
                def __init__(self):
                    self.client = Client()

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    data = self.client.recv()
                    return parse(data)
        ''',
    }
    assert adapters(tmp_path, files) == [('adapter', 'app.adapters.Port', ['app.adapters.ClientAdapter'])]


def test_adapter_two_adapters_share_one_group(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def fetch(self): ...

            class FirstAdapter(Port):
                def __init__(self, client: Client):
                    self.client = client

                def fetch(self):
                    return self.client.recv()

            class SecondAdapter(Port):
                def __init__(self, client: Client):
                    self.client = client

                def fetch(self):
                    return self.client.recv()
        ''',
    }
    assert adapters(tmp_path / 'two', files) == [
        ('adapter', 'app.adapters.Port', ['app.adapters.FirstAdapter', 'app.adapters.SecondAdapter'])]


def test_adapter_half_and_bare_or_helper_only(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def send(self, value): ...
                def recv(self): ...
                def ping(self): ...

            class BareCalls(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    self.client.send(value)

                def recv(self):
                    self.client.recv()

                def ping(self):
                    return 'pong'

            class OneDelegated(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return 'nothing'

                def ping(self):
                    return 'pong'

            class OneOfThree(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return 'nothing'

                def ping(self):
                    return 'pong'

            class HelperOnly(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return 'nothing'

                def recv(self):
                    return 'nothing'

                def ping(self):
                    return 'pong'

                def helper(self, value):
                    return self.client.send(value)
        ''',
    }
    # A call that is the whole work of the method delegates: BareCalls hands send and recv over whole.
    # OneDelegated and OneOfThree each write three interface methods and delegate one, less than half.
    assert adapters(tmp_path, files) == [
        ('adapter', 'app.adapters.Port', ['app.adapters.BareCalls'])]


def test_adapter_not_second_foreign_or_plain_things(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            import datetime
            import logging
            from collections import deque
            from threading import Event, Lock
            from typing import Protocol
            from lib import Client, Container, OtherClient

            class Service:
                def send(self, value):
                    return value

                def recv(self):
                    return 1

            class Port(Protocol):
                def send(self, value): ...
                def recv(self): ...

            class WithProjectObject(Port):
                def __init__(self, client: Client, service: Service):
                    self.client = client
                    self.service = service

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return self.client.recv()

            class TwoForeignObjects(Port):
                def __init__(self, client: Client, other: OtherClient, service: Service):
                    self.client = client
                    self.other = other
                    self.service = service

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return self.client.recv()

            class OnlyProjectObject(Port):
                def __init__(self, service: Service):
                    self.service = service

                def send(self, value):
                    return self.service.send(value)

                def recv(self):
                    return self.service.recv()

            class CollectionOfClients(Port):
                def __init__(self, clients: list[Client]):
                    self.clients = clients

                def send(self, value):
                    return self.clients[0].send(value)

                def recv(self):
                    return self.clients[0].recv()

            class PlainThings(Port):
                def __init__(self, value: str, date: datetime.date, log: logging.Logger,
                             lock: Lock, event: Event, items: deque):
                    self.value = value
                    self.date = date
                    self.log = log
                    self.lock = lock
                    self.event = event
                    self.items = items

                def send(self, value):
                    self.log.info(str(value))
                    self.lock.acquire()
                    self.event.set()
                    return None

                def recv(self):
                    self.items.append(self.date)
                    return str(self.date)

            class WithContainer(Port):
                def __init__(self, container: Container):
                    self.container = container

                def send(self, value):
                    return self.container.get(value)

                def recv(self):
                    return self.container.get(None)

            class PlainLogger(Port):
                def __init__(self, log: logging.Logger):
                    self.log = log

                def send(self, value):
                    return self.log.info(str(value))

                def recv(self):
                    return self.log.warning('nothing')
        ''',
    }
    assert adapters(tmp_path, files) == [
        ('adapter', 'app.adapters.Port',
         ['app.adapters.WithContainer', 'app.adapters.WithProjectObject'])]


def test_adapter_half_of_written_interface_methods(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def send(self, value): ...
                def recv(self): ...
                def ping(self): ...

            class OneOfTwo(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return 'nothing'

            class OneOfThree(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return 'nothing'

                def ping(self):
                    return 'pong'
        ''',
    }
    assert adapters(tmp_path, files) == [
        ('adapter', 'app.adapters.Port', ['app.adapters.OneOfTwo'])]


def test_adapter_project_object_foreign_class_and_creator(tmp_path):
    files = {
        'lib.py': LIB,
        'app/robot.py': '''
            from abc import ABC, abstractmethod
            from urllib.robotparser import RobotFileParser
            from lib import RulesParser

            class Spider:
                pass

            class ParserBase(ABC):
                @classmethod
                @abstractmethod
                def from_crawler(cls, crawler):
                    raise NotImplementedError

                @abstractmethod
                def allowed(self, url):
                    raise NotImplementedError

                @abstractmethod
                def crawl_delay(self, user_agent):
                    raise NotImplementedError

                def sitemaps(self):
                    return []

            class StdlibParser(ParserBase):
                def __init__(self, spider: Spider):
                    self.spider = spider
                    self.rp = RobotFileParser()

                @classmethod
                def from_crawler(cls, crawler):
                    return cls(crawler)

                def allowed(self, url):
                    return self.rp.can_fetch('*', url)

                def crawl_delay(self, user_agent):
                    return self.rp.crawl_delay(user_agent)

            class NestedImportParser(ParserBase):
                def __init__(self, spider: Spider):
                    from lib import RulesParser as Parser
                    self.spider = spider
                    self.rp = Parser()

                @classmethod
                def from_crawler(cls, crawler):
                    return cls(crawler)

                def allowed(self, url):
                    return self.rp.is_allowed('*', url)

                def crawl_delay(self, user_agent):
                    return self.rp.get_crawl_delay(user_agent)

                def sitemaps(self):
                    return self.rp.sitemaps

            class AliasParser(ParserBase):
                def __init__(self, spider: Spider):
                    from lib import RulesParser as LocalParser
                    self.spider = spider
                    self.rp = LocalParser.parse('')

                @classmethod
                def from_crawler(cls, crawler):
                    return cls(crawler)

                def allowed(self, url):
                    return self.rp.can_fetch(url)

                def crawl_delay(self, user_agent):
                    return self.rp.crawl_delay(user_agent)

                def sitemaps(self):
                    return self.rp.sitemaps

            class CreatorOnlyParser(ParserBase):
                def __init__(self, spider: Spider):
                    self.spider = spider
                    self.rp = RobotFileParser()

                @classmethod
                def from_crawler(cls, crawler):
                    return cls(crawler)

                def allowed(self, url):
                    return self.rp.can_fetch('*', url)

                def crawl_delay(self, user_agent):
                    return 0

            class TwoForeign(ParserBase):
                def __init__(self, spider: Spider):
                    self.spider = spider
                    self.rp = RobotFileParser()
                    self.other = RulesParser()

                @classmethod
                def from_crawler(cls, crawler):
                    return cls(crawler)

                def allowed(self, url):
                    return self.rp.can_fetch('*', url)

                def crawl_delay(self, user_agent):
                    return self.rp.crawl_delay(user_agent)
        ''',
    }
    assert adapters(tmp_path, files) == [
        ('adapter', 'app.robot.ParserBase',
         ['app.robot.AliasParser', 'app.robot.CreatorOnlyParser',
          'app.robot.NestedImportParser', 'app.robot.StdlibParser'])]


def test_adapter_unproven_import_is_not_a_foreign_class(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import make_parser

            class Port(Protocol):
                def send(self, value): ...
                def recv(self): ...

            class Unproven(Port):
                def __init__(self, value):
                    self.parser = make_parser.parse(value)

                def send(self, value):
                    return self.parser.send(value)

                def recv(self):
                    return self.parser.recv()
        ''',
    }
    assert adapters(tmp_path, files) == []


def test_adapter_project_encoder_and_plain_stream_are_not_foreign(tmp_path):
    files = {
        'app/adapters.py': '''
            import io
            from io import BytesIO
            from json import JSONEncoder
            from typing import Protocol

            class Encoder:
                def encode(self, value):
                    return str(value)

            class Port(Protocol):
                def send(self, value): ...

            class StreamAdapter(Port):
                def __init__(self, file: BytesIO):
                    self.file: BytesIO = file
                    self.encoder: JSONEncoder = Encoder()

                def send(self, value):
                    return self.encoder.encode(value)

            class BareStreamAdapter(Port):
                def __init__(self, file: StringIO):
                    self.file: StringIO = file

                def send(self, value):
                    return self.file.write(value)

            class IOStreamAdapter(Port):
                def __init__(self, file: io.StringIO):
                    self.file: io.StringIO = file

                def send(self, value):
                    return self.file.write(value)
        ''',
    }
    assert adapters(tmp_path, files) == []


def test_adapter_a_kept_weak_map_is_a_collection_not_a_worker(tmp_path):
    files = {'app/adapters.py': LIB + '''
    import weakref

    class Port:
        def draw(self, data):
            raise NotImplementedError

    class Holder(Port):
        def __init__(self):
            self._cache = weakref.WeakKeyDictionary()

        def draw(self, data):
            cache = self._cache.setdefault(data, {})
            return cache
    '''}
    assert adapters(tmp_path, files) == []


def test_adapter_a_function_handed_in_is_no_kept_object(tmp_path):
    files = {
        'app/adapters.py': '''
            from typing import Callable, Protocol

            Handler = Callable[[object], object]

            class Port(Protocol):
                def send(self, value): ...

            class FunctionAdapter(Port):
                def __init__(self, handler: Handler):
                    self.handler = handler

                def send(self, value):
                    return self.handler(value)
        ''',
    }
    assert adapters(tmp_path, files) == []


def test_adapter_a_typeshed_callable_stub_is_no_object_of_a_library(tmp_path):
    files = {
        'app/adapters.py': '''
            from typing import Protocol
            from _typeshed.wsgi import WSGIApplication

            class Port(Protocol):
                def send(self, value): ...

            class WsgiAdapter(Port):
                def __init__(self, app: WSGIApplication):
                    self.app = app

                def send(self, value):
                    return self.app(value)
        ''',
    }
    assert adapters(tmp_path, files) == []


def test_adapter_kept_object_is_helper_inside_own_calculation(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def sample(self, values): ...
                def classify(self, value): ...

            class KMeans(Port):
                def __init__(self, rng: Client):
                    self._rng = rng
                    self._means = []

                def sample(self, values):
                    self._means = self._rng.send(values)
                    return len(self._means)

                def classify(self, value):
                    self._last = self._rng.recv()
                    return 'ok'
        ''',
    }
    assert adapters(tmp_path, files) == []


def test_adapter_answer_changed_in_locals(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def send(self, value): ...
                def recv(self): ...

            class Wrapped(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    result = self.client.send(value)
                    return {'value': result}

                def recv(self):
                    data = self.client.recv()
                    return str(data)
        ''',
    }
    assert adapters(tmp_path, files) == [
        ('adapter', 'app.adapters.Port', ['app.adapters.Wrapped'])]


def test_adapter_answer_yielded_from_loop(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def send(self, values): ...
                def recv(self): ...

            class Streamed(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, values):
                    records = self.client.send(values)
                    for record in records:
                        yield record

                def recv(self):
                    records = self.client.recv()
                    for record in records:
                        yield record
        ''',
    }
    assert adapters(tmp_path, files) == [
        ('adapter', 'app.adapters.Port', ['app.adapters.Streamed'])]
