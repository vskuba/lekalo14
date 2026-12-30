"""Proves the null_object sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='null_object'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_an_empty_implementation_with_a_working_sibling_is_null_object(tmp_path):
    text = '''export interface Logger {
  log(message: string): void;
  isEnabled(): boolean;
}
export class ConsoleLogger implements Logger {
  log(message: string): void { console.log(message); }
  isEnabled(): boolean { return true; }
}
export class NullLogger implements Logger {
  log(message: string): void {}
  isEnabled(): boolean { return false; }
}
'''
    assert found(tmp_path, {'null.ts': text}) == [('Logger', ['Logger', 'NullLogger'], 10)]


def test_neutral_returns_are_null_object(tmp_path):
    text = '''export interface Counter {
  count(): number;
  describe(): string;
  items(): unknown[];
}
export class RealCounter implements Counter {
  count(): number { return 3; }
  describe(): string { return "real"; }
  items(): unknown[] { return [1]; }
}
export class EmptyCounter implements Counter {
  count(): number { return 0; }
  describe(): string { return ""; }
  items(): unknown[] { return []; }
}
'''
    assert found(tmp_path, {'null.ts': text}) == [('Counter', ['Counter', 'EmptyCounter'], 12)]


def test_giving_the_argument_back_is_work(tmp_path):
    text = '''export interface Logger {
  log(message: string): void;
}
export class ConsoleLogger implements Logger {
  log(message: string): void { console.log(message); }
}
export class EchoLogger implements Logger {
  log(message: string): void { console.log(message); }
}
'''
    assert found(tmp_path, {'null.ts': text}) == []


def test_without_a_working_sibling_there_is_no_null_object(tmp_path):
    text = '''export interface Logger {
  log(message: string): void;
}
export class NullLogger implements Logger {
  log(message: string): void {}
}
'''
    assert found(tmp_path, {'null.ts': text}) == []


def test_an_inherited_ready_method_is_not_null_object(tmp_path):
    text = '''export abstract class Logger {
  abstract log(message: string): void;
  describe(): string { return "logger"; }
}
export class ConsoleLogger extends Logger {
  log(message: string): void { console.log(message); }
}
export class NullLogger extends Logger {
  log(message: string): void {}
}
'''
    assert found(tmp_path, {'null.ts': text}) == []


def test_a_missing_abstract_method_is_not_null_object(tmp_path):
    text = '''export interface Logger {
  log(message: string): void;
  isEnabled(): boolean;
}
export class ConsoleLogger implements Logger {
  log(message: string): void { console.log(message); }
  isEnabled(): boolean { return true; }
}
export class NullLogger implements Logger {
  log(message: string): void {}
}
'''
    assert found(tmp_path, {'null.ts': text}) == []


def test_a_stand_in_holding_its_own_data_is_not_null_object(tmp_path):
    text = '''export interface Releasable {
  destroy(): void;
}
export class RealRelease implements Releasable {
  destroy(): void { this.marker = null; }
  private marker: object | null = null;
}
export class HolderRelease implements Releasable {
  public data: object | null = null;
  public destroy(): void {}
}
'''
    assert found(tmp_path, {'null.ts': text}) == []


def test_a_stand_in_with_a_parameter_property_is_not_null_object(tmp_path):
    text = '''export interface Releasable {
  destroy(): void;
}
export class RealRelease implements Releasable {
  destroy(): void { this.marker = null; }
  private marker: object | null = null;
}
export class HolderRelease implements Releasable {
  constructor(public data: object | null) {}
  public destroy(): void {}
}
'''
    assert found(tmp_path, {'null.ts': text}) == []


def test_a_stand_in_that_only_keeps_a_neutral_constant_of_the_contract_is_null_object(tmp_path):
    text = '''export interface Releasable {
  readonly kind: string;
  destroy(): void;
}
export class RealRelease implements Releasable {
  readonly kind = 'real';
  destroy(): void { this.marker = null; }
  private marker: object | null = null;
}
export class HolderRelease implements Releasable {
  readonly kind = '';
  destroy(): void {}
}
'''
    assert found(tmp_path, {'null.ts': text}) == [('Releasable', ['HolderRelease', 'Releasable'], 12)]


def test_a_shape_stand_in_holding_data_is_not_null_object(tmp_path):
    text = '''class Holder {
  public data = null;
  destroy() { return null; }
}
class Real {
  destroy() { return this; }
}
'''
    assert found(tmp_path, {'null.js': text}) == []
