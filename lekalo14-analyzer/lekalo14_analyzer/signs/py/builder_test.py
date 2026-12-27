"""Tests for builder.py: fluent setters fill a builder, a making method builds another object from them."""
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


def builders(tmp_path, text):
    return [one for one in run_files(tmp_path, {'shop.py': text}) if one[0] == 'builder']


def test_builder_direct_and_attribute_filling(tmp_path):
    source = '''
        class Product:
            def __init__(self, a=None, b=None, c=None):
                self.a = a
                self.b = b
                self.c = c

        class DirectBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def build(self):
                return Product(self.a, self.b)

        class FillingBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def build(self):
                product = Product()
                product.a = self.a
                product.b = self.b
                return product
    '''
    assert sorted(builders(tmp_path, source), key=lambda one: one[1]) == [
        ('builder', 'shop.DirectBuilder', ['shop.DirectBuilder']),
        ('builder', 'shop.FillingBuilder', ['shop.FillingBuilder']),
    ]


def test_builder_library_object_and_collected_parts(tmp_path):
    files = {
        'lib.py': '''
            class Request:
                def __init__(self, a=None, b=None):
                    self.a = a
                    self.b = b
        ''',
        'app/builders.py': '''
            from lib import Request

            class RequestBuilder:
                def set_a(self, a):
                    self.a = a
                    return self

                def set_b(self, b):
                    self.b = b
                    return self

                def set_c(self, c):
                    self.c = c
                    return self

                def build(self):
                    return Request(self.a, self.b)
        ''',
    }
    found = [one for one in run_files(tmp_path, files, dirs=('app',)) if one[0] == 'builder']
    assert found == [('builder', 'app.builders.RequestBuilder', ['app.builders.RequestBuilder'])]

    collecting = '''
        class Product:
            def __init__(self, name=None, parts=None):
                self.name = name
                self.parts = parts

        class CollectingBuilder:
            def set_name(self, name):
                self.name = name
                return self

            def set_flag(self, flag):
                self.flag = flag
                return self

            def add_part(self, part):
                self.parts.append(part)
                return self

            def build(self):
                return Product(self.name, self.parts)
    '''
    assert builders(tmp_path / 'collecting', collecting) == [
        ('builder', 'shop.CollectingBuilder', ['shop.CollectingBuilder'])]


def test_builder_not_entity_query_or_incomplete(tmp_path):
    source = '''
        class Product:
            def __init__(self, a=None, b=None):
                self.a = a
                self.b = b

        class Entity:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

        class Query:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def describe(self):
                return f'{self.a} {self.b}'

        class TwoSetters:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def build(self):
                return Product(self.a, self.b)

        class OneFieldBuild:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def build(self):
                return Product(self.a)

        class SameObjectBuild:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def build(self):
                return SameObjectBuild(self.a, self.b)
    '''
    assert builders(tmp_path, source) == []
