"""Tests for template_method.py: a parent's ready method calls steps that children fill in."""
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


def templates(tmp_path, text):
    return [one for one in groups_of(tmp_path, text) if one[0] == 'template_method']


def test_template_method_abstract_decorator(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Exporter(ABC):
            @abstractmethod
            def format(self, data):
                raise NotImplementedError

            def export(self, data):
                self.log()
                return self.format(data)

        class CsvExporter(Exporter):
            def format(self, data):
                return ','.join(str(item) for item in data)

        class JsonExporter(Exporter):
            def format(self, data):
                return {'data': data}
    '''
    assert templates(tmp_path, source) == [
        ('template_method', 'shop.Exporter::export',
         ['shop.CsvExporter', 'shop.Exporter', 'shop.JsonExporter']),
    ]


def test_template_method_a_step_handed_on_in_one_line_is_another_name(tmp_path):
    """One step and nothing beside it keeps no order; the arguments worked out before the step are work."""
    source = '''
        class Asker:
            def ask_many(self, items):
                raise NotImplementedError

            def ask(self, item):
                """Ask about one."""
                return self.ask_many([{'item': item}])[0]

        class NearAsker(Asker):
            def ask_many(self, items):
                return [str(one) for one in items]

        class FarAsker(Asker):
            def ask_many(self, items):
                return [repr(one) for one in items]
    '''
    assert templates(tmp_path, source) == []
    worked = source.replace("[{'item': item}]", '[item.strip()]')
    assert [one[1] for one in templates(tmp_path / 'worked', worked)] == ['shop.Asker::ask']


def test_template_method_raising_not_implemented(tmp_path):
    source = '''
        class Renderer:
            def write(self, payload):
                raise NotImplementedError

            def render(self, payload):
                self.log()
                return self.write(payload)

        class TextRenderer(Renderer):
            def write(self, payload):
                return str(payload)

        class HtmlRenderer(Renderer):
            def write(self, payload):
                return '<p>' + str(payload) + '</p>'
    '''
    assert templates(tmp_path, source) == [
        ('template_method', 'shop.Renderer::render',
         ['shop.HtmlRenderer', 'shop.Renderer', 'shop.TextRenderer']),
    ]


def test_template_method_two_steps(tmp_path):
    source = '''
        class Workflow:
            def prepare(self):
                raise NotImplementedError

            def finish(self):
                raise NotImplementedError

            def run(self):
                self.prepare()
                self.finish()

        class FirstWorkflow(Workflow):
            def prepare(self):
                return 'prepared:' + str(self)

            def finish(self):
                return 'finished:' + str(self)

        class SecondWorkflow(Workflow):
            def prepare(self):
                return 'prepared:' + str(self)

            def finish(self):
                return 'finished:' + str(self)
    '''
    assert templates(tmp_path, source) == [
        ('template_method', 'shop.Workflow::run',
         ['shop.FirstWorkflow', 'shop.SecondWorkflow', 'shop.Workflow']),
    ]


def test_template_method_not_factory_or_constant(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Product:
            pass

        class OtherProduct:
            pass

        class Maker(ABC):
            @abstractmethod
            def make(self):
                raise NotImplementedError

            def build(self):
                return self.make()

        class ProductMaker(Maker):
            def make(self):
                return Product()

        class OtherMaker(Maker):
            def make(self):
                return OtherProduct()

        class Describer:
            def kind(self):
                raise NotImplementedError

            def describe(self):
                return self.kind()

        class NumericDescriber(Describer):
            def kind(self):
                return 1

        class TextDescriber(Describer):
            def kind(self):
                return 'thing'
    '''
    assert templates(tmp_path, source) == []


def test_template_method_not_single_child_or_plain_call(tmp_path):
    source = '''
        class OneChildBase:
            def step(self):
                raise NotImplementedError

            def run(self):
                self.log()
                return self.step()

        class OnlyChild(OneChildBase):
            def step(self):
                return 'done:' + str(self)

        class PlainCall:
            def helper(self):
                return 'helped'

            def run(self):
                self.log()
                return self.helper()

        class AbstractRunner:
            @property
            def step(self):
                raise NotImplementedError

            def run(self):
                raise NotImplementedError
    '''
    assert templates(tmp_path, source) == []


def test_template_method_one_find_per_parent_best_then_first(tmp_path):
    source = '''
        class Workflow:
            def prepare(self):
                raise NotImplementedError

            def finish(self):
                raise NotImplementedError

            def extra(self):
                raise NotImplementedError

            def short(self):
                return self.prepare()

            def run(self):
                self.prepare()
                self.finish()
                self.extra()

        class FirstWorkflow(Workflow):
            def prepare(self):
                return 'prepared:' + str(self)

            def finish(self):
                return 'finished:' + str(self)

            def extra(self):
                return 'extra:' + str(self)

        class SecondWorkflow(Workflow):
            def prepare(self):
                return 'prepared:' + str(self)

            def finish(self):
                return 'finished:' + str(self)

            def extra(self):
                return 'extra:' + str(self)

        class TieWorkflow:
            def prepare(self):
                raise NotImplementedError

            def finish(self):
                raise NotImplementedError

            def first(self):
                self.log()
                return self.prepare()

            def second(self):
                self.log()
                return self.finish()

        class FirstTie(TieWorkflow):
            def prepare(self):
                return 'prepared:' + str(self)

            def finish(self):
                return 'finished:' + str(self)

        class SecondTie(TieWorkflow):
            def prepare(self):
                return 'prepared:' + str(self)

            def finish(self):
                return 'finished:' + str(self)
    '''
    assert sorted(templates(tmp_path, source), key=lambda one: one[1]) == [
        ('template_method', 'shop.TieWorkflow::first',
         ['shop.FirstTie', 'shop.SecondTie', 'shop.TieWorkflow']),
        ('template_method', 'shop.Workflow::run',
         ['shop.FirstWorkflow', 'shop.SecondWorkflow', 'shop.Workflow']),
    ]


def test_template_method_factory_step_does_not_count(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Connection:
            pass

        class Handler(ABC):
            @abstractmethod
            def create_connection(self, alias):
                raise NotImplementedError

            def __getitem__(self, alias):
                connection = self.create_connection(alias)
                return connection

        class FirstHandler(Handler):
            def create_connection(self, alias):
                self.alias = alias
                return self.Connection()

        class SecondHandler(Handler):
            def create_connection(self, alias):
                self.alias = alias
                return self.Connection()
    '''
    assert templates(tmp_path, source) == []


def test_template_method_parent_with_another_step_stays(tmp_path):
    source = '''
        class Connection:
            pass

        class Handler:
            def create_connection(self):
                raise NotImplementedError

            def finish(self):
                raise NotImplementedError

            def get(self):
                connection = self.create_connection()
                self.finish()
                return connection

        class FirstHandler(Handler):
            def create_connection(self):
                return Connection()

            def finish(self):
                return 'ready:' + str(self)

        class SecondHandler(Handler):
            def create_connection(self):
                return Connection()

            def finish(self):
                return 'done:' + str(self)
    '''
    assert templates(tmp_path, source) == [
        ('template_method', 'shop.Handler::get',
         ['shop.FirstHandler', 'shop.Handler', 'shop.SecondHandler']),
    ]


def test_template_method_making_objects_is_no_step_whatever_its_name(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Product:
            pass

        class Maker(ABC):
            @abstractmethod
            def fetch(self):
                raise NotImplementedError

            def run(self):
                self.log()
                return self.fetch()

        class FirstMaker(Maker):
            def fetch(self):
                self.kind = 'first'
                return Product()

        class SecondMaker(Maker):
            def fetch(self):
                self.kind = 'second'
                return Product()
    '''
    assert templates(tmp_path, source) == []


def test_template_method_step_named_like_a_factory_returns_data(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Handler(ABC):
            @abstractmethod
            def create_step(self):
                raise NotImplementedError

            def run(self):
                self.log()
                return self.create_step()

        class FirstHandler(Handler):
            def create_step(self):
                return self.kind()

        class SecondHandler(Handler):
            def create_step(self):
                return self.kind()
    '''
    assert templates(tmp_path, source) == [
        ('template_method', 'shop.Handler::run', ['shop.FirstHandler', 'shop.Handler', 'shop.SecondHandler']),
    ]


def test_template_method_a_step_calling_a_maker_of_one_kind_is_factory_work(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Product:
            pass

        class Maker(ABC):
            @abstractmethod
            def create(self):
                raise NotImplementedError

            def run(self):
                self.log()
                return self.create()

        class FirstMaker(Maker):
            def create(self):
                return self.fetch()

            def fetch(self):
                return Product()

        class SecondMaker(Maker):
            def create(self):
                return self.fetch()

            def fetch(self):
                return Product()
    '''
    assert templates(tmp_path, source) == []


def test_template_method_a_step_that_works_then_makes_an_object_stays(tmp_path):
    source = '''
        from abc import ABC, abstractmethod

        class Request:
            pass

        class Headers:
            pass

        class Connection(ABC):
            @abstractmethod
            def parse_headers(self, event):
                raise NotImplementedError

            def handle(self, event):
                self.log()
                return self.parse_headers(event)

        class Server(Connection):
            def parse_headers(self, event):
                data = parse_h2(event.headers)
                request = Request()
                return Headers(data, request)

        class Client(Connection):
            def parse_headers(self, event):
                data = parse_h2(event.headers)
                response = Request()
                return Headers(data, response)

        def parse_h2(headers):
            return headers
    '''
    assert templates(tmp_path, source) == [
        ('template_method', 'shop.Connection::handle',
         ['shop.Client', 'shop.Connection', 'shop.Server']),
    ]


RUNNER = """
    def run_round(shops, gate=None, work=None, name=''):
        return [work(one) for one in shops if gate(one)]
"""
ROUND = """
    from app.runner import run_round
    def _gate(one): return one.open
    def _work(one): return one.name
    def start(shops): return run_round({given})
"""


def function_groups(tmp_path, given, count=3, runner=RUNNER):
    (tmp_path / 'app').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'app/__init__.py').write_text('')
    (tmp_path / 'app/runner.py').write_text(textwrap.dedent(runner))
    for name in ('mail', 'bill', 'tax')[:count]:
        (tmp_path / f'app/{name}.py').write_text(textwrap.dedent(ROUND.replace('{given}', given)))
    return templates(tmp_path, '')


def test_a_function_that_gets_its_steps_from_three_files_is_a_template_method(tmp_path):
    steps = sorted(f'app.{one}.{name}' for one in ('mail', 'bill', 'tax') for name in ('_gate', '_work', 'start'))
    found = [('template_method', 'app.runner.run_round', sorted(steps + ['app.runner.run_round']))]
    assert function_groups(tmp_path / 'by_name', 'shops, gate=_gate, work=_work') == found
    assert function_groups(tmp_path / 'by_place', 'shops, _gate, _work') == found
    handed_on = RUNNER.replace('[work(one) for one in shops if gate(one)]', 'print(shops, gate=gate, work=work)')
    assert function_groups(tmp_path / 'handed_on', 'shops, gate=_gate, work=_work', runner=handed_on) == found


def test_one_step_two_files_or_unused_steps_are_no_template_method(tmp_path):
    assert function_groups(tmp_path / 'callback', 'shops, work=_work') == []
    assert function_groups(tmp_path / 'two', 'shops, gate=_gate, work=_work', count=2) == []
    unused = RUNNER.replace('[work(one) for one in shops if gate(one)]', 'work(shops)')
    assert function_groups(tmp_path / 'unused', 'shops, gate=_gate, work=_work', runner=unused) == []
