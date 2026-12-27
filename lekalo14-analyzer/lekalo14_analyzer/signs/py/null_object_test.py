"""Tests for null_object.py: a class whose own methods do nothing for a real parent."""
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


def nulls(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'null_object']


def test_null_object_real_parent_and_real_sibling(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Renderer(ABC):
            @abstractmethod
            def render(self, value):
                raise NotImplementedError

            def helper(self):
                return 'worked'

        class TextRenderer(Renderer):
            def render(self, value):
                return 'text:' + value

        class NullRenderer(Renderer):
            def render(self, value) -> str:
                return ''
    '''
    assert nulls(tmp_path, source) == [
        ('null_object', 'shop.Renderer', ['shop.NullRenderer', 'shop.Renderer', 'shop.TextRenderer']),
    ]


def test_null_object_two_contract_methods_all_written(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Gateway(ABC):
            @abstractmethod
            def send(self, message):
                raise NotImplementedError

            @abstractmethod
            def receive(self):
                raise NotImplementedError

        class LiveGateway(Gateway):
            def __init__(self, socket):
                self.socket = socket

            def send(self, message):
                return self.socket.write(message)

            def receive(self):
                return self.socket.read()

        class QuietGateway(Gateway):
            def send(self, message):
                pass

            def receive(self) -> str:
                return ''
    '''
    assert nulls(tmp_path, source) == [
        ('null_object', 'shop.Gateway', ['shop.Gateway', 'shop.LiveGateway', 'shop.QuietGateway']),
    ]


def test_null_object_base_with_subclasses_is_not_null(tmp_path):
    source = '''
        class Renderer:
            def render(self, value):
                return 'text:' + value

        class NullRenderer(Renderer):
            def render(self, value):
                pass

        class RealRenderer(NullRenderer):
            def render(self, value):
                return 'real:' + value

        class OtherRenderer(Renderer):
            def render(self, value):
                return 'other:' + value
    '''
    assert nulls(tmp_path, source) == []


def test_null_object_not_hook_or_abstract_or_raising(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Base:
            def hook(self):
                pass

            def work(self):
                return 'worked'

        class HookOnly(Base):
            def hook(self):
                pass

        class Raising(Base):
            def work(self):
                raise NotImplementedError

        class RealSibling(Base):
            def work(self):
                return 'worked'

        class Working(Base):
            def work(self):
                return 'worked'

        class Abstract(ABC):
            @abstractmethod
            def work(self):
                raise NotImplementedError

            def hook(self):
                pass

        class NoMethods(Base):
            pass

        class QuietBase:
            def work(self):
                return 'worked'

        class NullQuiet(QuietBase):
            def work(self):
                pass
    '''
    assert nulls(tmp_path, source) == []


def test_null_object_one_switched_off_and_inherited_work(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Operators(ABC):
            @abstractmethod
            def operate(self, op):
                raise NotImplementedError

            def plus(self, other):
                return self.operate(other)

        class First(Operators):
            def operate(self, op):
                return 'first:' + op

        class Switched(Operators):
            def operate(self, op):
                return None

        class NoContract:
            def render(self, value):
                return 'worked'

        class OnlyHook(NoContract):
            def render(self, value):
                return None
    '''
    # Switched answers the abstract of its own parent, like NoReferrerPolicy does
    assert nulls(tmp_path, source) == [
        ('null_object', 'shop.Operators', ['shop.First', 'shop.Operators', 'shop.Switched']),
    ]


def test_null_object_leaves_an_abstract_unwritten(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Operators(ABC):
            @abstractmethod
            def operate(self, op):
                raise NotImplementedError

        class Real(Operators):
            def operate(self, op):
                return op

        class Unwritten(Operators):
            def helper(self):
                pass
    '''
    assert nulls(tmp_path, source) == []


def test_null_object_sibling_writes_the_same_method(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Base(ABC):
            @abstractmethod
            def work(self):
                raise NotImplementedError

        class Half(Base):
            def work(self):
                pass

            def helper(self):
                return 1

        class Quiet(Base):
            def work(self):
                pass
    '''
    # nobody answers the abstract with work, so Quiet is not a stand-in for a real one
    assert nulls(tmp_path, source) == []


def test_null_object_switching_off_one_deep_method_is_not_null(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Operators(ABC):
            @abstractmethod
            def operate(self, op):
                raise NotImplementedError

        class Middle(Operators):
            def plus(self, other):
                return self.operate(other)

        class One(Operators):
            def operate(self, op):
                return 'one:' + op

        class Null(Middle):
            def operate(self, op):
                return None

        class First(Middle):
            def operate(self, op):
                return 'first:' + op
    '''
    # the direct parent declares no abstract: the class switches one grandparent method off and inherits work
    assert nulls(tmp_path, source) == []
