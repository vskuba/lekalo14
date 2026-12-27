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

        class ByKey:
            def __init__(self):
                self.handlers = {}

            def store(self, key, handler):
                self.handlers[key] = handler

            def serve(self, key):
                handler = self.handlers[key]
                handler.execute()

        class Picked:
            def __init__(self):
                self.log = []
                self.h = {}

            def add(self, key, command):
                self.h[key] = command

            def pick(self, key):
                return self.h[key]

            def serve(self, key):
                for note in self.log:
                    c = self.pick(key)
                    c.execute()

        class Sliced:
            def __init__(self):
                self.q = []

            def add(self, job):
                self.q.append(job)

            def drain(self):
                for c in self.q[1:]:
                    c.execute()

        class AfterLoop:
            def __init__(self):
                self.q = []

            def add(self, job):
                self.q.append(job)

            def start(self):
                for job in self.q:
                    job.name
                job.execute()

        class Collects:
            def __init__(self):
                self.items = []

            def add(self, item):
                self.items.append(item)

            def out(self):
                answers = []
                for p in self.items:
                    answers.append(p.execute())
                return answers
    '''
    assert commands(tmp_path, source) == []


def test_command_taken_out_one_by_one(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Job(ABC):
            @abstractmethod
            def run(self):
                raise NotImplementedError

        class Copy(Job):
            def __init__(self, target):
                self.target = target

            def run(self):
                return self.target.copy()

        class Move(Job):
            def __init__(self, target):
                self.target = target

            def run(self):
                return self.target.move()

        class Queue:
            def __init__(self):
                self.jobs = []

            def submit(self, job):
                self.jobs.append(job)

            def work(self):
                while self.jobs:
                    job = self.jobs.pop()
                    job.run()

            def take(self):
                job = self.jobs.pop()
                job.run()
    '''
    assert commands(tmp_path, source) == [
        ('command', 'shop.Job', ['shop.Copy', 'shop.Job', 'shop.Move', 'shop.Queue']),
    ]


def test_command_stored_in_a_tuple_and_run(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Step(ABC):
            @abstractmethod
            def apply(self):
                raise NotImplementedError

        class First(Step):
            def __init__(self, name):
                self.name = name

            def apply(self):
                return 'first:' + self.name

        class Second(Step):
            def __init__(self, name):
                self.name = name

            def apply(self):
                return 'second:' + self.name

        class Plan:
            def __init__(self):
                self.steps = []

            def add(self, step_class, name):
                self.steps.append((1, step_class, name))

            def do_all(self):
                while self.steps:
                    _, step_class, name = self.steps.pop()
                    step = step_class(name)
                    step.apply()
    '''
    assert commands(tmp_path, source) == [
        ('command', 'shop.Step', ['shop.First', 'shop.Plan', 'shop.Second', 'shop.Step']),
    ]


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


def test_a_class_of_commands_may_load_lazily_too(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Log:
            pass

        class Jobs(ABC):
            def __init__(self):
                self._log = None

            @abstractmethod
            def execute(self):
                raise NotImplementedError

            def log(self):
                if self._log is None:
                    self._log = Log()
                return self._log

        class Save(Jobs):
            def __init__(self, item):
                self.item = item

            def execute(self):
                return self.item.save()

        class Delete(Jobs):
            def __init__(self, item):
                self.item = item

            def execute(self):
                return self.item.delete()

        class Runner:
            def __init__(self):
                self.queue = []

            def add(self, command):
                self.queue.append(command)

            def run_all(self):
                for command in self.queue:
                    command.execute()
    '''
    rows = groups_of(tmp_path, source)
    assert [one for one in rows if one[0] == 'command'] == [
        ('command', 'shop.Jobs', ['shop.Delete', 'shop.Jobs', 'shop.Runner', 'shop.Save']),
    ]
    assert [one for one in rows if one[0] == 'lazy_load'] == [('lazy_load', 'shop.Jobs::log', ['shop.Jobs'])]


def test_command_run_method_has_any_name(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Job(ABC):
            @abstractmethod
            def process(self):
                raise NotImplementedError

        class First(Job):
            def __init__(self, item):
                self.item = item

            def process(self):
                return self.item.save()

        class Second(Job):
            def __init__(self, item):
                self.item = item

            def process(self):
                return self.item.delete()

        class Runner:
            def __init__(self):
                self.queue = []

            def add(self, job):
                self.queue.append(job)

            def run_all(self):
                for job in self.queue:
                    job.process()
    '''
    assert commands(tmp_path, source) == [
        ('command', 'shop.Job', ['shop.First', 'shop.Job', 'shop.Runner', 'shop.Second']),
    ]


def test_command_two_abstract_methods_have_no_single_run(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Job(ABC):
            @abstractmethod
            def prepare(self):
                raise NotImplementedError

            @abstractmethod
            def act(self):
                raise NotImplementedError

        class First(Job):
            def __init__(self, item):
                self.item = item

            def prepare(self):
                return self.item

            def act(self):
                return self.item.save()

        class Second(Job):
            def __init__(self, item):
                self.item = item

            def prepare(self):
                return self.item

            def act(self):
                return self.item.delete()

        class Runner:
            def __init__(self):
                self.queue = []

            def add(self, job):
                self.queue.append(job)

            def run_all(self):
                for job in self.queue:
                    job.act()
    '''
    assert commands(tmp_path, source) == []


def test_command_a_hook_called_on_self_is_the_run_method(tmp_path):
    source = '''
        class Command:
            def execute_aggregate(self, invoker):
                self.execute(invoker)

        class First(Command):
            def __init__(self, item):
                self.item = item

            def execute(self, invoker):
                return self.item.save()

        class Second(Command):
            def __init__(self, item):
                self.item = item

            def execute(self, invoker):
                return self.item.delete()

        class Invoker:
            def __init__(self):
                self.queue = []

            def add(self, command):
                self.queue.append(command)

            def run_all(self):
                for command in self.queue:
                    command.execute(self)
    '''
    assert commands(tmp_path, source) == [
        ('command', 'shop.Command', ['shop.Command', 'shop.First', 'shop.Invoker', 'shop.Second']),
    ]


def test_command_a_protocol_method_calling_self_is_no_invoker(tmp_path):
    source = '''
        class Closing:
            def __enter__(self):
                return self

            def __exit__(self, type, value, traceback):
                self.close()

        class Channel(Closing):
            def __init__(self, sock):
                self.sock = sock

            def close(self):
                self.sock.close()

        class Client(Closing):
            def __init__(self, sock):
                self.sock = sock

            def close(self):
                self.sock.close()

        class Server:
            def __init__(self):
                self.handles = []

            def add(self, handle):
                self.handles.append(handle)

            def finish(self):
                for handle in self.handles:
                    handle.close()
    '''
    assert commands(tmp_path, source) == []
