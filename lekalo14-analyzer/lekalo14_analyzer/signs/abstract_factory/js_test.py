"""Proves the abstract_factory sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='abstract_factory'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


CONTRACT = '''export interface FurnitureFactory {
  createChair(): Chair;
  createTable(): Table;
}
export class Chair {}
export class Table {}
'''
MAKER = '''export class {name}Factory implements FurnitureFactory {{
  createChair(): Chair {{ return new {name}Chair(); }}
  createTable(): Table {{ return new {name}Table(); }}
}}
export class {name}Chair extends Chair {{}}
export class {name}Table extends Table {{}}
'''


def test_two_factories_with_own_kinds_are_abstract_factory(tmp_path):
    text = CONTRACT + MAKER.format(name='Modern') + MAKER.format(name='Classic')
    assert found(tmp_path, {'factory.ts': text}) == [
        ('FurnitureFactory', ['ClassicFactory', 'FurnitureFactory', 'ModernFactory'], 8)]


def test_one_factory_is_no_abstract_factory(tmp_path):
    text = CONTRACT + MAKER.format(name='Modern')
    assert found(tmp_path, {'factory.ts': text}) == []


def test_the_same_made_classes_in_both_are_no_abstract_factory(tmp_path):
    text = CONTRACT + '''export class ModernFactory implements FurnitureFactory {
  createChair(): Chair { return new Chair(); }
  createTable(): Table { return new Table(); }
}
export class ClassicFactory implements FurnitureFactory {
  createChair(): Chair { return new Chair(); }
  createTable(): Table { return new Table(); }
}
'''
    assert found(tmp_path, {'factory.ts': text}) == []


def test_a_contract_method_not_making_an_object_is_no_abstract_factory(tmp_path):
    text = '''export interface FurnitureFactory {
  createChair(): Chair;
  describe(): string;
}
export class Chair {}
export class ModernFactory implements FurnitureFactory {
  createChair(): Chair { return new ModernChair(); }
  describe(): string { return "modern"; }
}
export class ClassicFactory implements FurnitureFactory {
  createChair(): Chair { return new ClassicChair(); }
  describe(): string { return "classic"; }
}
export class ModernChair extends Chair {}
export class ClassicChair extends Chair {}
'''
    assert found(tmp_path, {'factory.ts': text}) == []


def test_an_abstract_class_contract_is_abstract_factory(tmp_path):
    text = '''export abstract class FurnitureFactory {
  abstract createChair(): Chair;
  abstract createTable(): Table;
}
export class Chair {}
export class Table {}
export class ModernFactory extends FurnitureFactory {
  createChair(): Chair { return new ModernChair(); }
  createTable(): Table { return new ModernTable(); }
}
export class ClassicFactory extends FurnitureFactory {
  createChair(): Chair { return new ClassicChair(); }
  createTable(): Table { return new ClassicTable(); }
}
export class ModernChair extends Chair {}
export class ModernTable extends Table {}
export class ClassicChair extends Chair {}
export class ClassicTable extends Table {}
'''
    assert found(tmp_path, {'factory.ts': text}) == [
        ('FurnitureFactory', ['ClassicFactory', 'FurnitureFactory', 'ModernFactory'], 8)]
