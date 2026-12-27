"""Proves the identity_map sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='identity_map'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_a_cache_loaded_on_a_miss_is_identity_map(tmp_path):
    text = '''export class User {}
export class Store { loadUser(id: string): User { return new User(); } }
export class UserRepository {
  private cache = new Map<string, User>();
  constructor(private store: Store) {}
  findUser(id: string): User {
    if (this.cache.has(id)) return this.cache.get(id)!;
    const user = this.store.loadUser(id);
    this.cache.set(id, user);
    return user;
  }
}
'''
    assert found(tmp_path, {'identity.ts': text}) == [('UserRepository', ['UserRepository'], 9)]


def test_a_plain_object_cache_is_identity_map(tmp_path):
    text = '''export class User {}
export class UserRepository {
  private cache: Record<string, User> = {};
  constructor(private store: Store) {}
  findUser(id: string): User {
    if (this.cache[id]) return this.cache[id];
    const user = this.store.loadUser(id);
    this.cache[id] = user;
    return user;
  }
}
export class Store { loadUser(id: string): User { return new User(); } }
'''
    assert found(tmp_path, {'identity.ts': text}) == [('UserRepository', ['UserRepository'], 8)]


def test_a_key_made_by_one_conversion_is_identity_map(tmp_path):
    text = '''export class User {}
export class UserRepository {
  private cache = new Map<string, User>();
  findUser(id: string): User {
    const key = String(id);
    if (this.cache.has(key)) return this.cache.get(key)!;
    const user = new User();
    this.cache.set(key, user);
    return user;
  }
}
'''
    assert found(tmp_path, {'identity.ts': text}) == [('UserRepository', ['UserRepository'], 8)]


def test_a_cache_without_a_load_is_not_identity_map(tmp_path):
    text = '''export class User {}
export class UserRepository {
  private cache = new Map<string, User>();
  put(id: string, user: User): void { this.cache.set(id, user); }
  findUser(id: string): User | undefined { return this.cache.get(id); }
}
'''
    assert found(tmp_path, {'identity.ts': text}) == []


def test_a_cache_keyed_by_name_not_the_parameter_is_not_identity_map(tmp_path):
    text = '''export class User {}
export class UserRepository {
  private cache = new Map<string, User>();
  findUser(user: User): User {
    const key = user.name;
    if (this.cache.has(key)) return this.cache.get(key)!;
    this.cache.set(key, user);
    return user;
  }
}
'''
    assert found(tmp_path, {'identity.ts': text}) == []


def test_a_cache_filled_without_a_first_read_is_not_identity_map(tmp_path):
    text = '''export class User {}
export class UserRepository {
  private cache = new Map<string, User>();
  findUser(id: string): User {
    const user = new User();
    this.cache.set(id, user);
    return user;
  }
}
'''
    assert found(tmp_path, {'identity.ts': text}) == []
