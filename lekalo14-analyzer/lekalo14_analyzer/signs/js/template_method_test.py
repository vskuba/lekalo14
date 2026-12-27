"""Proves the template_method sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='template_method'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


PARENT = '''export abstract class Processor {
  process(order: string): void {
    this.validate(order);
    this.execute(order);
  }
  abstract validate(order: string): void;
  abstract execute(order: string): void;
}
'''
CHILD = '''export class {name}Processor extends Processor {{
  validate(order: string): void {{ if (!order) throw new Error("empty"); }}
  execute(order: string): void {{ console.log("{name}", order); }}
}}
'''


def test_abstract_steps_written_by_two_children_are_template_method(tmp_path):
    text = PARENT + CHILD.format(name='Card') + CHILD.format(name='Cash')
    assert found(tmp_path, {'template.ts': text}) == [
        ('Processor::process', ['CardProcessor', 'CashProcessor', 'Processor'], 3)]


def test_only_throws_is_an_abstract_step_in_plain_javascript(tmp_path):
    text = '''class Processor {
  process(order) { this.validate(order); this.execute(order); }
  validate(order) { throw new Error("abstract"); }
  execute(order) { throw new Error("abstract"); }
}
class CardProcessor extends Processor {
  validate(order) { if (!order) throw new Error("empty"); }
  execute(order) { console.log("card", order); }
}
class CashProcessor extends Processor {
  validate(order) { if (!order) throw new Error("empty"); }
  execute(order) { console.log("cash", order); }
}
'''
    assert found(tmp_path, {'template.js': text}) == [
        ('Processor::process', ['CardProcessor', 'CashProcessor', 'Processor'], 2)]


def test_one_child_is_no_template_method(tmp_path):
    text = PARENT + CHILD.format(name='Card')
    assert found(tmp_path, {'template.ts': text}) == []


def test_a_step_only_making_objects_is_a_factory_method(tmp_path):
    text = '''export abstract class Factory {
  make(): object { return this.create(); }
  abstract create(): object;
}
export class CardFactory extends Factory {
  create(): object { return new Card(); }
}
export class CashFactory extends Factory {
  create(): object { return new Cash(); }
}
class Card {}
class Cash {}
'''
    assert found(tmp_path, {'factory.ts': text}) == []


def test_steps_all_constant_are_no_template_method(tmp_path):
    text = '''export abstract class Report {
  render(): string { return this.renderHeader(); }
  abstract renderHeader(): string;
}
export class HtmlReport extends Report {
  renderHeader(): string { return "<h1>"; }
}
export class TextReport extends Report {
  renderHeader(): string { return "HEADER"; }
}
'''
    assert found(tmp_path, {'report.ts': text}) == []


def test_children_without_work_are_no_template_method(tmp_path):
    text = PARENT + '''export class EmptyOne extends Processor {
  validate(order: string): void {}
  execute(order: string): void {}
}
export class EmptyTwo extends Processor {
  validate(order: string): void {}
  execute(order: string): void {}
}
'''
    assert found(tmp_path, {'template.ts': text}) == []
