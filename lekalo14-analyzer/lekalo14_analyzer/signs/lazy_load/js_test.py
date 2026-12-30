"""Proves the lazy_load sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='lazy_load'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_an_empty_check_that_fills_the_field_is_lazy_load(tmp_path):
    text = '''export class Service {}
export class Client {
  private service: Service | null = null;
  getService(): Service {
    if (!this.service) {
      this.service = new Service();
    }
    return this.service;
  }
}
'''
    assert found(tmp_path, {'lazy.ts': text}) == [('Client', ['Client'], 6)]


def test_coalescing_assignment_is_lazy_load(tmp_path):
    text = '''export class Service {}
export class Client {
  private service: Service | null = null;
  getService(): Service { return this.service ??= new Service(); }
}
'''
    assert found(tmp_path, {'lazy.ts': text}) == [('Client', ['Client'], 4)]


def test_a_field_filled_from_a_call_is_lazy_load(tmp_path):
    text = '''export class Service { static make(): Service { return new Service(); } }
export class Client {
  private service: Service | null = null;
  getService(): Service {
    if (this.service === null) {
      this.service = Service.make();
    }
    return this.service;
  }
}
'''
    assert found(tmp_path, {'lazy.ts': text}) == [('Client', ['Client'], 6)]


def test_a_method_with_a_key_from_the_caller_is_not_lazy_load(tmp_path):
    text = '''export class Service {}
export class Client {
  private cache: Record<string, Service> = {};
  getService(key: string): Service {
    if (!this.cache[key]) {
      this.cache[key] = new Service();
    }
    return this.cache[key];
  }
}
'''
    assert found(tmp_path, {'lazy.ts': text}) == []


def test_a_method_making_the_value_each_time_is_not_lazy_load(tmp_path):
    text = '''export class Service {}
export class Client {
  getService(): Service { return new Service(); }
}
'''
    assert found(tmp_path, {'lazy.ts': text}) == []


def test_a_text_answer_is_not_lazy_load(tmp_path):
    text = '''export class Client {
  private text: string | null = null;
  getText(): string {
    if (!this.text) {
      this.text = "made";
    }
    return this.text;
  }
}
'''
    assert found(tmp_path, {'lazy.ts': text}) == []
