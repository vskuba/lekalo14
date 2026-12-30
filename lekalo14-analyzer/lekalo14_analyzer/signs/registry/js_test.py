"""Proves the registry sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='registry'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_a_map_of_objects_is_registry(tmp_path):
    """A parameter is put under another parameter key and given back by that key."""
    text = '''export class Service { getId(): string { return "x"; } }
export class Registry {
  private cache: Map<string, Service> = new Map();
  register(name: string, service: Service): void { this.cache.set(name, service); }
  get(name: string): Service | undefined { return this.cache.get(name); }
}
'''
    assert found(tmp_path, {'registry.ts': text}) == [('Registry', ['Registry'], 5)]


def test_key_read_from_the_kept_object_is_registry(tmp_path):
    """The key may be read from the kept thing itself."""
    text = '''export class Service { getId(): string { return "x"; } }
export class Registry {
  private cache: Map<string, Service> = new Map();
  register(service: Service): void { this.cache.set(service.getId(), service); }
  get(name: string): Service | undefined { return this.cache.get(name); }
}
'''
    assert found(tmp_path, {'registry.ts': text}) == [('Registry', ['Registry'], 5)]


def test_a_plain_object_filled_after_the_constructor_is_registry(tmp_path):
    """Plain JavaScript: a plain object set in the constructor, filled by a method."""
    text = '''class Service {}
class Registry {
  constructor() { this.cache = {}; }
  put(name, service) { if (!(service instanceof Service)) return; this.cache[name] = service; }
  get(name) { return this.cache[name] ?? null; }
}
'''
    assert found(tmp_path, {'registry.js': text}) == [('Registry', ['Registry'], 5)]


def test_a_map_of_functions_is_registry(tmp_path):
    """Functions are kept under keys too."""
    text = '''type Handler = (request: string) => void;
export class Handlers {
  private handlers: Map<string, Handler> = new Map();
  put(name: string, handler: Handler): void { this.handlers.set(name, handler); }
  get(name: string): Handler | undefined { return this.handlers.get(name); }
}
'''
    assert found(tmp_path, {'handlers.ts': text}) == [('Handlers', ['Handlers'], 5)]


def test_the_field_type_proves_the_kept_object(tmp_path):
    """An untyped value parameter is enough when the map field says what it keeps."""
    text = '''export class Item {}
export class Catalog {
  private items: Map<string, Item> = new Map();
  put(id: string, item: any): void { this.items.set(id, item); }
  find(id: string): Item | undefined { return this.items.get(id); }
}
'''
    assert found(tmp_path, {'catalog.ts': text}) == [('Catalog', ['Catalog'], 5)]


def test_plain_data_in_a_map_is_not_registry(tmp_path):
    """Strings and numbers are no kept objects or functions."""
    for kind, param in (('string', 'string'), ('number', 'number')):
        text = f'''export class Data {{
  private data: Map<string, {kind}> = new Map();
  put(key: string, value: {param}): void {{ this.data.set(key, value); }}
  get(key: string): {kind} | undefined {{ return this.data.get(key); }}
}}
'''
        assert found(tmp_path / kind, {'data.ts': text}) == []


def test_a_numeric_key_is_not_registry(tmp_path):
    """A numeric key is no name."""
    text = '''export class Service {}
export class Registry {
  private cache: Map<number, Service> = new Map();
  put(id: number, service: Service): void { this.cache.set(id, service); }
  get(id: number): Service | undefined { return this.cache.get(id); }
}
'''
    assert found(tmp_path, {'registry.ts': text}) == []


def test_a_getter_that_makes_the_missing_entry_is_not_registry(tmp_path):
    """A getter that fills the map itself is no plain give-back."""
    text = '''export class Service {}
export class Cache {
  private items: Map<string, Service> = new Map();
  put(id: string, item: Service): void { this.items.set(id, item); }
  get(id: string): Service {
    if (!this.items.has(id)) this.items.set(id, new Service());
    return this.items.get(id);
  }
}
'''
    assert found(tmp_path, {'cache.ts': text}) == []


def test_a_map_filled_only_in_the_constructor_is_not_registry(tmp_path):
    """The put must be a method of its own."""
    text = '''export class Service {}
export class Registry {
  private cache: Map<string, Service> = new Map();
  constructor(service: Service) { this.cache.set("one", service); }
  get(name: string): Service | undefined { return this.cache.get(name); }
}
'''
    assert found(tmp_path, {'registry.ts': text}) == []


def test_a_literal_key_is_not_a_name(tmp_path):
    """A fixed key is no parameter name."""
    text = '''export class Service {}
export class Registry {
  private cache: Map<string, Service> = new Map();
  put(service: Service): void { this.cache.set("fixed", service); }
  get(name: string): Service | undefined { return this.cache.get(name); }
}
'''
    assert found(tmp_path, {'registry.ts': text}) == []


def test_an_untyped_map_made_in_the_constructor_is_registry(tmp_path):
    """Object.create(null) in the constructor, a local alias, a key read from the item."""
    text = '''export class Registry {
  declare items: any;
  constructor() { this.items = Object.create(null); }
  register(item: any): void {
    const items = this.items;
    const id = item.id;
    items[id] = item;
  }
  get(id: string): any { return this.items[id]; }
}
'''
    assert found(tmp_path, {'registry.ts': text}) == [('Registry', ['Registry'], 9)]
