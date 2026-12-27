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


def test_adapter_not_bare_one_of_two_or_helper_only(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            from typing import Protocol
            from lib import Client

            class Port(Protocol):
                def send(self, value): ...
                def recv(self): ...

            class BareCalls(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    self.client.send(value)

                def recv(self):
                    self.client.recv()

            class OneDelegated(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return self.client.send(value)

                def recv(self):
                    return 'nothing'

            class HelperOnly(Port):
                def __init__(self, client: Client):
                    self.client = client

                def send(self, value):
                    return 'nothing'

                def recv(self):
                    return 'nothing'

                def helper(self, value):
                    return self.client.send(value)
        ''',
    }
    assert adapters(tmp_path, files) == []


def test_adapter_not_other_objects_or_plain_things(tmp_path):
    files = {
        'lib.py': LIB,
        'app/adapters.py': '''
            import datetime
            import logging
            from typing import Protocol
            from lib import Client, Container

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
                def __init__(self, value: str, date: datetime.date, log: logging.Logger):
                    self.value = value
                    self.date = date
                    self.log = log

                def send(self, value):
                    self.log.info(str(value))
                    return None

                def recv(self):
                    return str(self.date)

            class WithContainer(Port):
                def __init__(self, container: Container):
                    self.container = container

                def send(self, value):
                    return self.container.get(value)

                def recv(self):
                    return self.container.get(None)
        ''',
    }
    assert adapters(tmp_path, files) == []
