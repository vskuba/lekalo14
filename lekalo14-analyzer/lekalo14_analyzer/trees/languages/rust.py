"""Rust."""
import collections, os, re

import tree_sitter_rust

from ..language import Language
from ..nodes import base, given, text
from ..rules import Rules, words
from ..rust_signs import RustSigns, module_items, test_marked


class Rust(Language):
    ending = '.rs'
    types_of = words('struct_item:class enum_item:class union_item:class trait_item:interface')
    functions = {'function_item', 'function_signature_item'}
    direct = words('for_expression:loop while_expression:loop loop_expression:loop type_cast_expression:cast closure_expression:closure '
                     'await_expression:async try_expression:errvalue')
    rules = Rules(
            last=r'''
    format (serde_json|serde_yaml|toml|bincode|quick_xml)\.\w+
    date (Instant|SystemTime|Duration|Utc|Local|NaiveDate\w*)\.\w+
    wait (time|thread)\.(sleep\w*|timeout|interval)
    random (rand|thread_rng|rng|Uuid)\.\w+
    secret (Sha\d+|Hmac|Md5|Aes\w*|BASE64\w*)\.\w+
    file (fs|File|OpenOptions)\.\w+
    remote (TcpStream|UdpSocket|UnixStream)\.connect|reqwest\.\w+|(?i:\w*client)\.(get|post|put|delete|request|execute|send)
    store (?i:\w*(repo|repository|db|pool|store|database))\.(get|set|insert|update|delete|find|fetch\w*|save|execute|query\w*)
    event \w+\.(publish|emit|dispatch)
    cache (?i:\w*cache)\.(get|insert|put|remove)
    config env\.(var|vars|args|var_os)
    thread (tokio|thread|task|rayon)\.(spawn\w*|scope)
    channel (mpsc|broadcast|oneshot|watch|crossbeam_channel|channel)\.(channel|unbounded\w*|bounded)|(?i:\w*(tx|rx|sender|receiver|notify\w*|shutdown\w*))\.(send|recv|try_recv|try_send|subscribe)
    lock (?i:\w*(mutex|lock|semaphore|limit_connections))\.(read|write|acquire\w*)
    regex Regex\.\w+|(?i:re|regex)\.(captures\w*|find\w*|is_match|replace\w*)
    dynamic TypeId\.\w+
''', chain=r'''
    collect (iter|iter_mut|into_iter|chars|bytes|lines|split|split_whitespace|keys|values|values_mut|range|drain|windows|chunks)\.(map|filter\w*|collect|fold|for_each|flat_map|any|all|zip|enumerate|take\w*|skip\w*|chain|rev|sum|count|find\w*|position|max\w*|min\w*|next|last|copied|cloned)
''', name=r'''
    coalesce unwrap_or|unwrap_or_else|unwrap_or_default|or_else
    errvalue map_err|ok_or|ok_or_else
    lock lock|try_lock
    sort sort|sort_by\w*|sort_unstable\w*
    text trim\w*|split\w*|replace\w*|to_lowercase|to_uppercase|push_str|strip_\w+|eq_ignore_ascii_case
    cast parse|try_from|try_into|from_utf8|from_str\w*
''')
    macros = {'format': 'text', 'write': 'text', 'writeln': 'text', 'concat': 'text', 'panic': 'throw', 'unreachable': 'throw', 'todo': 'throw',
              'unimplemented': 'throw', 'assert': 'guard', 'assert_eq': 'guard', 'ensure': 'guard', 'bail': 'errvalue', 'select': 'channel',
              'json': 'format', 'join': 'async', 'try_join': 'async', 'env': 'config',
              **dict.fromkeys('println print eprintln eprint info warn error debug trace'.split(), 'log')}
    folders = frozenset({'bin'})
    by_path = True

    def grammar(self):
        return tree_sitter_rust.language()

    def __init__(self, root):
        super().__init__(root)
        self.items = collections.defaultdict(dict)  # module -> name -> ('type'|'func'|'use', target)
        self.crates = {}
        self.signs = RustSigns(self)

    def folder(self, folder, files):
        if 'Cargo.toml' in files:
            self.crate(folder)

    def crate(self, folder):
        with open(os.path.join(folder, 'Cargo.toml'), encoding='utf8') as f:
            name = re.search(r'^\s*name\s*=\s*"([^"]+)"', f.read(), re.M)
        rel = os.path.relpath(folder, self.root).replace(os.sep, '/')
        if name:
            self.crates[name[1].replace('-', '_')] = '' if rel == '.' else rel

    def module(self, rel):
        """src/cmd/get.rs -> the crate and cmd.get, the way the compiler names it."""
        crate = max((one for one in self.crates.values() if not one or rel.startswith(one + '/')), key=len, default='')
        parts = rel[len(crate) + 1 if crate else 0:].removesuffix('.rs').split('/')
        if parts[0] == 'src':
            parts = parts[1:]
        if parts[-1] in ('lib', 'main', 'mod'):
            parts = parts[:-1]
        return '.'.join([crate.replace('/', '.') + '!'] + parts)

    def test_module_files(self):
        """The files a test-marked `mod tests;` names, so every file of the test module is left out."""
        found = set()
        for source in self.sources:
            for one in module_items(source.tree):
                if one.type != 'mod_item' or one.child_by_field_name('body') is not None or not test_marked(one):
                    continue
                name = text(one.child_by_field_name('name'))
                folder = os.path.dirname(source.rel)
                stem = os.path.basename(source.rel)[:-3]
                if stem not in ('lib', 'main', 'mod'):
                    folder = os.path.join(folder, stem)
                for rel in (os.path.join(folder, name + '.rs'), os.path.join(folder, name, 'mod.rs')):
                    found.add(os.path.normpath(rel).replace(os.sep, '/'))
        return found

    def declare(self):
        test_files = self.test_module_files()
        if test_files:
            kept = []
            for source in self.sources:
                if source.rel in test_files:
                    self.files -= 1
                    continue
                kept.append(source)
            self.sources = kept
            self.bad = [one for one in self.bad if one.split(':', 1)[0] not in test_files]
        for source in self.sources:
            self.learn(source, source.tree, source.space)

    def learn(self, source, node, space):
        for one in node.named_children:
            if one.type == 'attribute_item' or test_marked(one):
                continue
            name = text(one.child_by_field_name('name'))
            if one.type in self.types_of:
                self.types[space + '.' + name] = self.at(source, name)
                self.kinds[self.at(source, name)] = self.types_of[one.type]
                self.items[space][name] = ('type', self.at(source, name))
            elif one.type == 'function_item':
                self.items[space][name] = ('func', self.at(source))
            elif one.type == 'mod_item' and one.child_by_field_name('body') is not None:
                self.learn(source, one.child_by_field_name('body'), space + '.' + name)
            elif one.type == 'use_declaration':
                self.learn_use(one.child_by_field_name('argument'), [], space)

    def learn_use(self, node, before, space):
        at, kind = node.child_by_field_name, node.type
        parts = lambda n: [x.strip() for x in text(n).split('::')] if n is not None else []
        if kind == 'use_as_clause':
            self.items[space][text(at('alias'))] = ('use', before + parts(at('path')))
        elif kind == 'scoped_use_list':
            self.learn_use(at('list'), before + parts(at('path')), space)
        elif kind == 'use_list':
            for one in node.named_children:
                self.learn_use(one, before, space)
        elif kind == 'use_wildcard':
            self.items[space].setdefault('*', ('all', []))[1].append(before + parts(node.named_children[0] if node.named_children else None))
        elif kind == 'self':
            self.items[space][before[-1]] = ('use', before)
        else:
            whole = before + parts(node)
            self.items[space].setdefault(whole[-1], ('use', whole))

    def find(self, name, source, space):
        return self.look(name.split('.'), space or source.space)

    def look(self, parts, space, deep=0):
        if deep > 9 or not parts or not parts[0]:
            return None
        crate = space.split('!')[0] + '!'
        first = parts[0]
        if first in ('crate', 'self', 'super'):
            to = {'crate': crate, 'self': space, 'super': space.rpartition('.')[0] or space}[first]
            return self.look_in(to, parts[1:], deep)
        if first in self.items[space]:
            return self.look_in(space, parts, deep)
        if len(parts) > 1 and any(one == space + '.' + first or one.startswith(space + '.' + first + '.') for one in list(self.items)):
            return self.look_in(space, parts, deep)
        if first in self.crates:
            return self.look_in(self.crates[first].replace('/', '.') + '!', parts[1:], deep)
        for one in self.items[space].get('*', ('all', []))[1]:
            hit = self.look(one + parts, space, deep + 1)
            if hit in self.records or hit in self.kinds:
                return hit
        return '.'.join(parts) if len(parts) > 1 and first[:1].islower() else None

    def look_in(self, space, parts, deep):
        while parts:
            hit = self.items[space].get(parts[0])
            if hit and hit[0] in ('type', 'func'):
                return hit[1]
            if hit and hit[0] == 'use':
                return None if hit[1] == parts and deep else self.look_use(hit[1] + parts[1:], space, deep + 1)
            if space + '.' + parts[0] not in self.items:
                for one in self.items[space].get('*', ('all', []))[1]:
                    found = self.look_use(one + parts, space, deep + 1)
                    if found in self.kinds:
                        return found
                return None
            space, parts = space + '.' + parts[0], parts[1:]
        return None

    def look_use(self, parts, space, deep):
        """The path of a `use`: its first name is a module beside, or a crate outside."""
        if deep > 9:
            return None
        if parts[0] not in ('crate', 'self', 'super') and parts[0] not in self.crates and space + '.' + parts[0] not in self.items:
            return '.'.join(parts)
        if space + '.' + parts[0] in self.items:
            return self.look_in(space + '.' + parts[0], parts[1:], deep)
        return self.look(parts, space, deep)

    def facts(self):
        for source in self.sources:
            home = self.record(self.at(source), 'module', source)
            home['lines'] = source.tree.end_point.row + 1
            self.module_facts(source, source.tree, source.space, home)
        self.signs.join(self.records.values())
        return list(self.records.values())

    def module_facts(self, source, node, space, home):
        marks, loose = [], []
        for one in node.named_children:
            at = one.child_by_field_name
            name = text(at('name'))
            if one.type == 'attribute_item':
                marks.append(one)
                continue
            if test_marked(one):
                marks = []
                continue
            if one.type in self.types_of:
                r = self.record(self.at(source, name), self.types_of[one.type], source)
                r['lines'] += one.end_point.row - one.start_point.row + 1
                if one.type == 'trait_item':
                    if at('bounds') is not None:
                        r['ext'] += [x for x in (self.find(base(c), source, space) for c in at('bounds').named_children if c.type != 'lifetime') if x]
                    for f in at('body').named_children:
                        if f.type == 'function_signature_item':
                            r['methods'][text(f.child_by_field_name('name'))] = 0
                    self.function_facts(source, at('body'), space, r)
                else:
                    self.take(source, space, r, None, [one], None, {}, set())
            elif one.type == 'impl_item' and at('body') is not None:
                word = base(at('type'))
                full = self.find(word, source, space)
                r = home
                if full in self.kinds:
                    r = self.record(full if full.startswith(self.at(source) + '.') else self.at(source, word.split('.')[-1]), 'class', source)
                    r['lines'] += one.end_point.row - one.start_point.row + 1
                    if r['name'] != full:
                        r['uses'][full] = r['uses'].get(full, 0) + 1
                    kept = self.find(base(at('trait')), source, space) if at('trait') is not None else None
                    if kept and kept not in r['impl']:
                        r['impl'].append(kept)
                self.function_facts(source, at('body'), space, r)
            elif one.type == 'function_item':
                if not any('test' in text(m) for m in marks):
                    self.take(source, space, home, name, marks + [one], one, {}, set())
            elif one.type == 'mod_item':
                if at('body') is not None:
                    self.module_facts(source, at('body'), space + '.' + name, home)
            elif one.type in ('const_item', 'static_item', 'macro_invocation', 'expression_statement'):
                loose.append(one)
            marks = []
        if loose:
            self.take(source, space, home, 'top level', loose, None, {}, set())

    def function_facts(self, source, body, space, r):
        marks = []
        for f in body.named_children:
            if f.type == 'attribute_item':
                marks.append(f)
                continue
            if f.type == 'function_item':
                name = text(f.child_by_field_name('name'))
                if test_marked(f) or any('test' in text(m) for m in marks):
                    marks = []
                    continue
                if name == 'new':
                    r['ctor'] += [x for x in (self.find(t, source, space) for _, t in given(f.child_by_field_name('parameters'))) if x]
                self.take(source, space, r, name, marks + [f], f, {}, set())
            marks = []
