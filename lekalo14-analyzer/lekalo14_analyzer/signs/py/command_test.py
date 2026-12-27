"""Tests for command.py: one run method, kept by an invoker and called later."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text), encoding='utf-8')
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'],
                   check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts'])
            for row in json.loads(out.read_text(encoding='utf-8')) for one in row.get('groups', ())]


def commands(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'command']


def test_command_kept_and_run_later(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Command(ABC):
            @abstractmethod
            def execute(self):
                raise NotImplementedError

        class Save(Command):
            def __init__(self, item):
                self.item = item

            def execute(self):
                return self.item.save()

        class Delete(Command):
            def __init__(self, item):
                self.item = item

            def execute(self):
                return self.item.delete()

        class Invoker:
            def __init__(self):
                self.queue = []

            def add(self, command):
                self.queue.append(command)

            def run_all(self):
                for command in self.queue:
                    command.execute()
    '''
    assert commands(tmp_path, source) == [
        ('command', 'shop.Command', ['shop.Command', 'shop.Delete', 'shop.Invoker', 'shop.Save']),
    ]


def test_command_not_direct_or_observer(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Command(ABC):
            @abstractmethod
            def execute(self):
                raise NotImplementedError

        class Save(Command):
            def __init__(self, item):
                self.item = item

            def execute(self):
                return self.item.save()

        class Delete(Command):
            def __init__(self, item):
                self.item = item

            def execute(self):
                return self.item.delete()

        class Direct:
            def run(self, command):
                command.execute()

        class Subject:
            def __init__(self):
                self.observers = []

            def add(self, observer):
                self.observers.append(observer)

            def notify(self):
                for observer in self.observers:
                    observer.update()

        class SameMethod:
            def __init__(self):
                self.queue = []

            def add_and_run(self, command):
                self.queue.append(command)
                for item in self.queue:
                    item.execute()
    '''
    assert commands(tmp_path, source) == []


def test_command_single_public_abstract_method_is_a_run_method(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Handler(ABC):
            @abstractmethod
            def download_request(self, request):
                raise NotImplementedError

        class First(Handler):
            def __init__(self, request):
                self.request = request

            def download_request(self, request):
                return self.request

        class Second(Handler):
            def __init__(self, request):
                self.request = request

            def download_request(self, request):
                return self.request

        class Downloader:
            def __init__(self):
                self.handlers = []

            def add(self, handler):
                self.handlers.append(handler)

            def run(self):
                for handler in self.handlers:
                    handler.download_request(None)
    '''
    assert commands(tmp_path, source) == [
        ('command', 'shop.Handler', ['shop.Downloader', 'shop.First', 'shop.Handler', 'shop.Second']),
    ]


def test_command_private_single_abstract_method_is_not_a_run_method(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Item(ABC):
            @abstractmethod
            def _copy(self, target):
                raise NotImplementedError

        class First(Item):
            def __init__(self, value):
                self.value = value

            def _copy(self, target):
                return self.value

        class Second(Item):
            def __init__(self, value):
                self.value = value

            def _copy(self, target):
                return self.value

        class Holder:
            def __init__(self):
                self.items = []

            def add(self, item):
                self.items.append(item)

            def copy_all(self):
                for item in self.items:
                    item._copy(None)
    '''
    assert commands(tmp_path, source) == []
