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


def test_builder_immutable_same_class_with_new_value(tmp_path):
    source = '''
        class Token:
            def __init__(self, subject=None, claims=None):
                self.subject = subject
                self.claims = claims

        class TokenBuilder:
            def __init__(self, subject=None, claims=None):
                self._subject = subject
                self._claims = claims or []

            def subject(self, name):
                return TokenBuilder(name, self._claims)

            def claim(self, key, value):
                item = (key, value)
                return TokenBuilder(self._subject, [*self._claims, item])

            def audience(self, name):
                return TokenBuilder(self._subject, [*self._claims, ('aud', name)])

            def build(self):
                return Token(self._subject, self._claims)
    '''
    assert builders(tmp_path, source) == [
        ('builder', 'shop.TokenBuilder', ['shop.TokenBuilder'])]


def test_builder_not_query_text_or_private_steps_or_no_new_value(tmp_path):
    source = '''
        class Context:
            def __init__(self, a=None, b=None):
                self.a = a
                self.b = b

        class Result:
            def __init__(self, a=None, b=None):
                self.a = a
                self.b = b

        class Query:
            def __init__(self, a=None, b=None):
                self._a = a
                self._b = b

            def where(self, a):
                return Query(a, self._b)

            def limit(self, b):
                return Query(self._a, b)

            def order(self, value):
                return Query(self._a, value)

            def context(self):
                return Context(self._a, self._b)

            def get_sql(self) -> str:
                return f'{self._a} {self._b}'

        class ExecutionContext:
            def _init_a(self, a):
                self.a = a
                return self

            def _init_b(self, b):
                self.b = b
                return self

            def _init_c(self, c):
                self.c = c
                return self

            def result(self):
                return Result(self.a, self.b)

        class CopyBuilder:
            def __init__(self, a=None, b=None):
                self._a = a
                self._b = b

            def set_a(self, a):
                return CopyBuilder(self._a, self._b)

            def set_b(self, b):
                return CopyBuilder(self._a, self._b)

            def set_c(self, c):
                return CopyBuilder(self._a, self._b)

            def build(self):
                return Result(self._a, self._b)
    '''
    assert builders(tmp_path, source) == []


def test_builder_a_text_made_by_a_library_is_no_built_object(tmp_path):
    source = '''
        import json

        class Product:
            def __init__(self, a=None, b=None):
                self.a = a
                self.b = b

        class ProductBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def to_json(self):
                return json.dumps({'a': self.a, 'b': self.b})
    '''
    assert builders(tmp_path, source) == []


def test_builder_declared_answer_of_the_making_method_is_proof(tmp_path):
    files = {
        'lib.py': '''
            class _Rust:
                class CertificateSigningRequest:
                    pass

                @staticmethod
                def create_x509_csr(builder, *args):
                    return _Rust.CertificateSigningRequest()

            rust_x509 = _Rust()
        ''',
        'shop.py': '''
            from lib import rust_x509

            CertificateSigningRequest = rust_x509.CertificateSigningRequest

            class CertificateSigningRequestBuilder:
                def set_a(self, a):
                    self.a = a
                    return self

                def set_b(self, b):
                    self.b = b
                    return self

                def set_c(self, c):
                    self.c = c
                    return self

                def sign(self, key, algorithm) -> CertificateSigningRequest:
                    return rust_x509.create_x509_csr(self, key, algorithm)
        ''',
    }
    assert run_files(tmp_path, files) == [
        ('builder', 'shop.CertificateSigningRequestBuilder', ['shop.CertificateSigningRequestBuilder']),
    ]


def test_builder_declared_answer_that_is_no_class_is_no_proof(tmp_path):
    source = '''
        from typing import Any, TypeVar
        from lib import rust_x509

        CertificateSigningRequest = rust_x509.CertificateSigningRequest
        T = TypeVar('T')

        class TextBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def make(self) -> str:
                return rust_x509.create_x509_csr(self)

        class AnyBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def make(self) -> Any:
                return rust_x509.create_x509_csr(self)

        class SelfBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def make(self) -> 'SelfBuilder':
                return rust_x509.create_x509_csr(self)

        class TypeBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def make(self) -> T:
                return rust_x509.create_x509_csr(self)

        class ListBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def make(self) -> list[CertificateSigningRequest]:
                return rust_x509.create_x509_csr(self)

        class IntBuilder:
            def set_a(self, a):
                self.a = a
                return self

            def set_b(self, b):
                self.b = b
                return self

            def set_c(self, c):
                self.c = c
                return self

            def make(self) -> int:
                return rust_x509.create_x509_csr(self)
    '''
    files = {
        'lib.py': '''
            class _Rust:
                class CertificateSigningRequest:
                    pass

                @staticmethod
                def create_x509_csr(builder, *args):
                    return _Rust.CertificateSigningRequest()

            rust_x509 = _Rust()
        ''',
        'shop.py': source,
    }
    assert run_files(tmp_path, files) == []
