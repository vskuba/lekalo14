"""Proves the builder sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='builder'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_fluent_setters_and_a_making_method_are_builder(tmp_path):
    text = '''export class Order {
  constructor(public item: string, public qty: number, public address: string) {}
}
export class OrderBuilder {
  private item = ""; private qty = 0; private address = "";
  setItem(item: string): this { this.item = item; return this; }
  setQty(qty: number): this { this.qty = qty; return this; }
  setAddress(address: string): this { this.address = address; return this; }
  build(): Order { return new Order(this.item, this.qty, this.address); }
}
'''
    assert found(tmp_path, {'builder.ts': text}) == [('OrderBuilder', ['OrderBuilder'], 9)]


def test_immutable_copy_setters_are_builder(tmp_path):
    text = '''export class Order {
  constructor(public item: string, public qty: number, public address: string) {}
}
export class OrderBuilder {
  constructor(public item = "", public qty = 0, public address = "") {}
  withItem(item: string): OrderBuilder { return new OrderBuilder(item, this.qty, this.address); }
  withQty(qty: number): OrderBuilder { return new OrderBuilder(this.item, qty, this.address); }
  withAddress(address: string): OrderBuilder { return new OrderBuilder(this.item, this.qty, address); }
  build(): Order { return new Order(this.item, this.qty, this.address); }
}
'''
    assert found(tmp_path, {'builder.ts': text}) == [('OrderBuilder', ['OrderBuilder'], 9)]


def test_a_product_made_in_the_constructor_is_builder(tmp_path):
    text = '''class Request { constructor() { this.url = ""; this.method = ""; this.payload = {}; } }
class RequestBuilder {
  constructor() { this.request = new Request(); }
  forUrl(url) { this.request.url = url; return this; }
  useMethod(method) { this.request.method = method; return this; }
  payload(payload) { this.request.payload = payload; return this; }
  build() { return this.request; }
}
'''
    assert found(tmp_path, {'builder.js': text}) == [('RequestBuilder', ['RequestBuilder'], 7)]


def test_two_fluent_setters_are_no_builder(tmp_path):
    text = '''export class Order {
  constructor(public item: string, public qty: number) {}
}
export class OrderBuilder {
  private item = ""; private qty = 0;
  setItem(item: string): this { this.item = item; return this; }
  setQty(qty: number): this { this.qty = qty; return this; }
  build(): Order { return new Order(this.item, this.qty); }
}
'''
    assert found(tmp_path, {'builder.ts': text}) == []


def test_fluent_setters_without_a_making_method_are_no_builder(tmp_path):
    text = '''export class OrderBuilder {
  private item = ""; private qty = 0; private address = "";
  setItem(item: string): this { this.item = item; return this; }
  setQty(qty: number): this { this.qty = qty; return this; }
  setAddress(address: string): this { this.address = address; return this; }
  describe(): string { return "order"; }
}
'''
    assert found(tmp_path, {'builder.ts': text}) == []


def test_a_making_method_using_one_field_is_no_builder(tmp_path):
    text = '''export class Order {
  constructor(public item: string) {}
}
export class OrderBuilder {
  private item = ""; private qty = 0; private address = "";
  setItem(item: string): this { this.item = item; return this; }
  setQty(qty: number): this { this.qty = qty; return this; }
  setAddress(address: string): this { this.address = address; return this; }
  build(): Order { return new Order(this.item); }
}
'''
    assert found(tmp_path, {'builder.ts': text}) == []


def test_setters_giving_back_text_are_no_builder(tmp_path):
    text = '''export class OrderBuilder {
  private item = ""; private qty = 0; private address = "";
  setItem(item: string): string { this.item = item; return "set"; }
  setQty(qty: number): string { this.qty = qty; return "set"; }
  setAddress(address: string): string { this.address = address; return "set"; }
  build(): object { return { item: this.item, qty: this.qty, address: this.address }; }
}
'''
    assert found(tmp_path, {'builder.ts': text}) == []
