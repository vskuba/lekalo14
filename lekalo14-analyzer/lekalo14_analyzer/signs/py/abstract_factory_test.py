"""Tests for abstract_factory.py: an interface with two making methods of different kinds."""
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


def factories(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'abstract_factory']


def test_abstract_factory_two_objects_and_two_implementations(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Connection:
            pass

        class Cursor:
            pass

        class Database(ABC):
            @abstractmethod
            def connection(self):
                raise NotImplementedError

            @abstractmethod
            def cursor(self):
                raise NotImplementedError

        class FirstDatabase(Database):
            def connection(self):
                return Connection()

            def cursor(self):
                return Cursor()

        class SecondDatabase(Database):
            def connection(self):
                return Connection()

            def cursor(self):
                return Cursor()
    '''
    assert factories(tmp_path, source) == [
        ('abstract_factory', 'shop.Database',
         ['shop.Database', 'shop.FirstDatabase', 'shop.SecondDatabase']),
    ]


def test_abstract_factory_not_one_method_or_same_class_or_plain_data(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Product:
            pass

        class OneMaker(ABC):
            @abstractmethod
            def make(self):
                raise NotImplementedError

        class FirstMaker(OneMaker):
            def make(self):
                return Product()

        class SecondMaker(OneMaker):
            def make(self):
                return Product()

        class SameKind(ABC):
            @abstractmethod
            def first(self):
                raise NotImplementedError

            @abstractmethod
            def second(self):
                raise NotImplementedError

        class FirstSame(SameKind):
            def first(self):
                return Product()

            def second(self):
                return Product()

        class SecondSame(SameKind):
            def first(self):
                return Product()

            def second(self):
                return Product()

        class PlainMaker(ABC):
            @abstractmethod
            def text(self):
                raise NotImplementedError

            @abstractmethod
            def number(self):
                raise NotImplementedError

        class FirstPlain(PlainMaker):
            def text(self):
                return 'text'

            def number(self):
                return 1

        class SecondPlain(PlainMaker):
            def text(self):
                return 'text'

            def number(self):
                return 1

        class Cursor:
            pass

        class Single(ABC):
            @abstractmethod
            def connection(self):
                raise NotImplementedError

            @abstractmethod
            def cursor(self):
                raise NotImplementedError

        class OnlyOne(Single):
            def connection(self):
                return Product()

            def cursor(self):
                return Cursor()
    '''
    assert factories(tmp_path, source) == []


def test_abstract_factory_more_exact_than_template_method(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Connection:
            pass

        class Cursor:
            pass

        class Database(ABC):
            @abstractmethod
            def connection(self):
                raise NotImplementedError

            @abstractmethod
            def cursor(self):
                raise NotImplementedError

            def connect(self):
                return self.connection()

        class FirstDatabase(Database):
            def connection(self):
                return self.make_connection()

            def cursor(self):
                return self.make_cursor()

            def make_connection(self):
                return Connection()

            def make_cursor(self):
                return Cursor()

        class SecondDatabase(Database):
            def connection(self):
                return self.make_connection()

            def cursor(self):
                return self.make_cursor()

            def make_connection(self):
                return Connection()

            def make_cursor(self):
                return Cursor()
    '''
    rows = groups_of(tmp_path, source)
    assert [one for one in rows if one[0] == 'abstract_factory'] == [
        ('abstract_factory', 'shop.Database',
         ['shop.Database', 'shop.FirstDatabase', 'shop.SecondDatabase']),
    ]
    assert [one for one in rows if one[0] == 'template_method'] == []


def test_abstract_factory_backend_data_operations_are_not_objects(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Store(ABC):
            @abstractmethod
            def get(self, key):
                raise NotImplementedError

            @abstractmethod
            def delete(self, key):
                raise NotImplementedError

        class Client:
            def get(self, key):
                return key

            def delete(self, key):
                return False

        class FirstStore(Store):
            def __init__(self):
                self.client = Client()

            def get(self, key):
                return self.client.get(key)

            def delete(self, key):
                return self.client.delete(key)

        class SecondStore(Store):
            def __init__(self):
                self.client = Client()

            def get(self, key):
                return self.client.get(key)

            def delete(self, key):
                return self.client.delete(key)
    '''
    assert factories(tmp_path, source) == []
