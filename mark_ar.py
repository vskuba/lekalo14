#!/usr/bin/env python3
"""Active Record marks: which classes are a row of a table and save themselves.

    python3 mark_ar.py <lang> <facts.json> <root>

Reads the facts of one reader (scan_py, scan_js, scan.php, scan_go, scan_tree) and the
source files behind them, and prints a JSON list of the found types, each with the
conditions it passed. Two facts make a class an Active Record: it is a row of a table,
and it saves itself (a method passes ITSELF to a storage write) - or fact 1 alone when
the base class of the library already carries saving. At most three conditions per
language, each a fact of the code; library bases and ORM marks are full names.
"""

import json
import os
import re
import sys

# --------------------------------------------------------------------------- helpers

def short(name):
    return re.split(r'[.\\]', name)[-1]


def chain_of(record, by_name):
    """The full names of the bases of a type, through the bases of this project."""
    by_short = {}
    for name, rec in by_name.items():
        by_short.setdefault(short(name), []).append(rec)
    out, seen, queue = [], set(), list(record.get('ext', []))
    while queue:
        one = queue.pop()
        if one in seen:
            continue
        seen.add(one)
        out.append(one)
        base = by_name.get(one)
        if base is None:
            matches = by_short.get(short(one), [])
            base = matches[0] if len(matches) == 1 else None
        if base:
            queue.extend(base.get('ext', []))
    return out


def group_parts(record):
    """The names of every group of one kind this record takes part in, by kind."""
    found = {}
    for group in record.get('groups', []):
        found.setdefault(group.get('kind'), set()).update(group.get('parts', []))
    return found


class Sources:
    """The source lines of one project, read once."""

    def __init__(self, root):
        self.root, self.cache = root, {}

    def lines(self, rel):
        if rel not in self.cache:
            try:
                with open(os.path.join(self.root, rel), encoding='utf8', errors='replace') as fh:
                    self.cache[rel] = fh.read().splitlines()
            except OSError:
                self.cache[rel] = []
        return self.cache[rel]

    def span_text(self, record, name):
        span = record.get('span', {}).get(name)
        if not span:
            return ''
        lines = self.lines(record['file'])
        return '\n'.join(lines[span[0] - 1:span[1]])

    def method_texts(self, record, skip=None):
        """The text of every method span of a record, the constructor span skipped."""
        for name in record.get('span', {}):
            if name != skip:
                yield name, self.span_text(record, name)

    def class_index(self, record):
        """The line index of the declaration of a type, in its own file, or None."""
        lines = self.lines(record['file'])
        pattern = re.compile(r'^\s*(?:(?:public|private|protected|internal|abstract|sealed|partial|static|pub|export|declare)\s+)*(?:class|struct|interface|trait)\s+'
                             + re.escape(short(record['name'])) + r'\b')
        for i, line in enumerate(lines):
            if pattern.search(line):
                return i
        return None

    def before_class(self, record, lines_back=12):
        """The lines above the declaration of a type, in its own file."""
        lines = self.lines(record['file'])
        index = self.class_index(record)
        return '\n'.join(lines[max(0, index - lines_back):index]) if index is not None else ''

    def below_class(self, record, lines_forward=40):
        """The lines below the declaration of a type, in its own file."""
        lines = self.lines(record['file'])
        index = self.class_index(record)
        return '\n'.join(lines[index + 1:index + 1 + lines_forward]) if index is not None else ''


def has_method(record, name):
    return name in record.get('methods', {})


# --------------------------------------------------------------------------- Go

GO_WRITE = r'(?:Save|Create|Updates|Update|Delete|Insert|FirstOrCreate|FirstOrInit|SaveChanges)'


def go_is_row(record, by_short, src, seen):
    """A gorm/xorm tag in the struct, an embedded gorm.Model, a TableName(), or an
    embedded project type that is itself a row."""
    if record['name'] in seen:
        return False
    seen.add(record['name'])
    text = src.span_text(record, short(record['name']))
    if not text:
        return False
    if 'gorm:"' in text or 'xorm:"' in text or re.search(r'\b(?:gorm\.Model|\*gorm\.Model)\b', text):
        return True
    if has_method(record, 'TableName'):
        return True
    for line in text.splitlines():
        embedded = re.match(r'^\s*(\*?[\w./]+\.?\w*)\s*$', line)
        if embedded and not embedded.group(1) in ('string', 'int', 'bool'):
            for candidate in by_short.get(short(embedded.group(1)), []):
                if candidate is not record and go_is_row(candidate, by_short, src, seen):
                    return True
    return False


def go_self_save(record, src):
    """A method of the type passes the receiver to a storage write."""
    name = short(record['name'])
    for method, text in src.method_texts(record, skip=name):
        match = re.search(r'func\s*\(\s*(\w+)\s*\*?\s*' + re.escape(name) + r'\b', text)
        if match and re.search(r'\.' + GO_WRITE + r'\s*\(\s*&?\s*' + re.escape(match.group(1)) + r'\b', text):
            return method
    return None


def find_go(records, src):
    by_name = {one['name']: one for one in records}
    by_short = {}
    for one in records:
        if one.get('kind') == 'class':
            by_short.setdefault(short(one['name']), []).append(one)
    found = []
    for record in records:
        if record.get('kind') != 'class':
            continue
        if not go_is_row(record, by_short, src, set()):
            continue
        method = go_self_save(record, src)
        if method:
            found.append((record, 'struct tag / embed / TableName', 'receiver to .' + method))
    return found


# --------------------------------------------------------------------------- Rust

RUST_ROW_DERIVE = re.compile(r'derive\s*\([^)]*(?:Queryable|Identifiable|DeriveEntityModel|FromRow)[^)]*\)')
RUST_ROW_TABLE = re.compile(r'#\[(?:diesel|sea_orm)\s*\(\s*(?:table_name|table)\s*=')


def rust_is_row(record, src):
    """A diesel / sea-orm / sqlx row mark above the struct declaration."""
    above = src.before_class(record, lines_back=10)
    return bool(RUST_ROW_DERIVE.search(above) or RUST_ROW_TABLE.search(above))


def rust_self_save(record, src):
    """A method passes `self` to a diesel write, or calls a sea-orm save on itself."""
    for method, text in src.method_texts(record):
        if re.search(r'\.(?:values|set)\s*\(\s*&?\*?self\b', text):
            return method
        if re.search(r'\bself\.(?:save|insert|update|delete)\s*\(', text):
            return method
    return None


def find_rust(records, src):
    found = []
    for record in records:
        if record.get('kind') != 'class':
            continue
        if not rust_is_row(record, src):
            continue
        method = rust_self_save(record, src)
        if method:
            found.append((record, 'diesel / sea-orm / sqlx row mark', 'self in .' + method))
    return found


# --------------------------------------------------------------------------- PHP

# Eloquent Model and the library bases that extend it; a library base lives outside
# the scanned set, so the chain stops at its full name.
PHP_ELOQUENT_BASES = {'Illuminate\\Database\\Eloquent\\Model',
                      'Illuminate\\Foundation\\Auth\\User',
                      'Illuminate\\Database\\Eloquent\\Relations\\Pivot',
                      'Laravel\\Passkeys\\Passkey',
                      'Laravel\\Sanctum\\PersonalAccessToken',
                      'OwenIt\\Auditing\\Models\\Audit'}


def php_is_row(record, by_name):
    """The ext chain reaches an Eloquent base: the base carries save()."""
    return bool(PHP_ELOQUENT_BASES & set(chain_of(record, by_name)))


def php_is_entity(record, src):
    """An ORM Entity / Document mark above the class, not an Embeddable."""
    above = src.before_class(record, lines_back=40)
    return bool(re.search(r'#\[(?:ORM|ODM)\\(?:Entity|Document)\b|@(?:ORM|ODM)\\(?:Entity|Document)\b', above))


def php_self_save(record, src):
    """A method calls a write on $this, or hands $this to persist / merge."""
    for method, text in src.method_texts(record):
        if re.search(r'\$this->(?:save|delete|update|forceDelete)\s*\(', text):
            return method
        if re.search(r'->(?:persist|merge)\s*\(\s*\$this\b', text):
            return method
    return None


def find_php(records, src):
    by_name = {one['name']: one for one in records}
    bases = {one for record in records if record.get('kind') in ('class', 'abstract') for one in record.get('ext', [])}
    found = []
    for record in records:
        if record.get('kind') != 'class' or record['name'] in bases:
            continue
        if php_is_row(record, by_name):
            found.append((record, 'Eloquent base carries save()', 'fact 1 alone'))
        elif record['name'] in group_parts(record).get('domain_model', set()) or php_is_entity(record, src):
            if php_is_entity(record, src) and (method := php_self_save(record, src)):
                found.append((record, '#[ORM\\Entity]', 'this in .' + method))
    return found


# --------------------------------------------------------------------------- Python

PY_SAVE_BASES = {'django.db.models.Model', 'django.contrib.gis.db.models.Model',
                 'peewee.Model', 'tortoise.models.Model', 'django_softdelete.models.SoftDeleteModel'}
PY_ROW_BASES = PY_SAVE_BASES | {'sqlalchemy.orm.DeclarativeBase',
                                'sqlalchemy.ext.declarative.declarative_base'}


def py_is_abstract(record, src):
    """A `class Meta:` of the type says abstract = True, before the next type."""
    lines = src.lines(record['file'])
    pattern = re.compile(r'^\s*class\s+' + re.escape(short(record['name'])) + r'\b')
    for i, line in enumerate(lines):
        if pattern.search(line):
            for following in lines[i + 1:i + 400]:
                if re.match(r'^\S', following):
                    break
                if re.match(r'^\s*abstract\s*=\s*True\b', following):
                    return True
            break
    return False


def py_self_save(record, src):
    """A method calls a write on self, or hands self to a storage write."""
    for method, text in src.method_texts(record):
        if re.search(r'\bself\.(?:save|delete|update|insert)\s*\(', text):
            return method
        if re.search(r'\.(?:add|save|insert|update|delete)\s*\(\s*self\b', text):
            return method
    return None


def find_py(records, src):
    by_name = {one['name']: one for one in records}
    found = []
    for record in records:
        if record.get('kind') != 'class':
            continue
        chain = chain_of(record, by_name)
        row = next((one for one in chain if one in PY_ROW_BASES), None)
        if not row:
            continue
        if py_is_abstract(record, src):
            continue
        if row in PY_SAVE_BASES:
            found.append((record, row + ' base carries save()', 'fact 1 alone'))
        elif (method := py_self_save(record, src)):
            found.append((record, row, 'self in .' + method))
    return found


# --------------------------------------------------------------------------- JavaScript

JS_SAVE_BASES = ('sequelize.Model', 'sequelize-typescript.Model', 'sequelize-typescript.SequelizeModel', 'typeorm.BaseEntity', 'objection.Model')


def js_save_base(chain):
    for one in chain:
        if one in JS_SAVE_BASES or (short(one) == 'Model' and ('sequelize' in one or 'objection' in one)):
            return one
    return None


def js_self_save(record, src):
    """A method calls a write on this, or hands this to a repository write."""
    for method, text in src.method_texts(record):
        if re.search(r'\bthis\.(?:save|delete|update|remove|insert)\s*\(', text):
            return method
        if re.search(r'\.(?:save|insert|update|delete|remove)\s*\(\s*this\b', text):
            return method
    return None


def js_module_base(record, by_name, src):
    """A superclass brought through a re-export index: the ext names a module, not the base class.

    The class declaration in the source names the superclass itself; only the known
    library base short names count, and only when the ext resolves to a module."""
    for one in record.get('ext', []):
        target = by_name.get(one)
        if target and target.get('kind') == 'module':
            lines = src.lines(record['file'])
            for line in lines:
                if re.search(r'\bclass\s+' + re.escape(short(record['name'])) + r'\s+extends\s+(?:[\w.]*\.)?(SequelizeModel|Model|BaseEntity)\b', line):
                    return 'sequelize-typescript.Model' if 'SequelizeModel' in line or 'Model' in line else 'typeorm.BaseEntity'
    return None


def find_js(records, src):
    by_name = {one['name']: one for one in records}
    found = []
    for record in records:
        if record.get('kind') != 'class':
            continue
        base = js_save_base(chain_of(record, by_name)) or js_module_base(record, by_name, src)
        if base:
            above, below = src.before_class(record, lines_back=40), src.below_class(record)
            is_row = bool(re.search(r'@(Table|Entity)\b', above)
                          or re.search(r'^\s*static\s+tableName\s*=', below, re.M)
                          or re.search(r'\b' + re.escape(short(record['name'])) + r'\.init\s*\(', '\n'.join(src.lines(record['file']))))
            if is_row:
                found.append((record, base + ' base carries save()', 'fact 1 alone'))
            continue
        elif (method := js_self_save(record, src)) and '@Entity' in src.before_class(record, lines_back=6):
            found.append((record, '@Entity()', 'this in .' + method))
    return found


# --------------------------------------------------------------------------- Java

JAVA_SAVE_BASES = ('io.quarkus.hibernate.orm.panache.PanacheEntity', 'io.quarkus.hibernate.orm.panache.PanacheEntityBase',
                   'com.baomidou.mybatisplus.extension.activejdbc.Model')


def java_self_save(record, src):
    """A method calls a write on this, or hands this to a storage write."""
    for method, text in src.method_texts(record):
        if re.search(r'\bthis\.(?:persist|delete|save|insert|update)\s*\(', text):
            return method
        if re.search(r'\.(?:persist|merge|save|insert|update|delete)\s*\(\s*this\b', text):
            return method
    return None


def find_java(records, src):
    by_name = {one['name']: one for one in records}
    found = []
    for record in records:
        if record.get('kind') != 'class':
            continue
        base = next((one for one in chain_of(record, by_name) if one in JAVA_SAVE_BASES), None)
        if base:
            found.append((record, base + ' base carries saving', 'fact 1 alone'))
        elif (method := java_self_save(record, src)) and re.search(r'@(jakarta|javax)\.persistence\.Entity\b|@Entity\b',
                                                                  src.before_class(record, lines_back=8)):
            found.append((record, '@Entity', 'this in .' + method))
    return found


# --------------------------------------------------------------------------- C#

def cs_is_row(record, records, src):
    """The type is a DbSet<T> item of a DbContext of this project."""
    if record.get('kind') != 'class':
        return False
    by_name = {one['name']: one for one in records}
    for context in records:
        if context.get('kind') != 'class':
            continue
        if not any(short(one) in ('DbContext', 'IdentityDbContext') for one in chain_of(context, by_name)):
            continue
        if re.search(r'DbSet\s*<\s*' + re.escape(short(record['name'])) + r'\s*>', '\n'.join(src.lines(context['file']))):
            return True
    return False


def cs_self_save(record, src):
    """A method hands this to a storage write."""
    for method, text in src.method_texts(record):
        if re.search(r'\bthis\.(?:Save|Persist|Insert|Update)\s*\(', text):
            return method
        if re.search(r'\.(?:Add|Update|Remove|Attach)\s*\(\s*this\b', text):
            return method
    return None


def find_cs(records, src):
    found = []
    for record in records:
        if record.get('kind') != 'class':
            continue
        if not cs_is_row(record, records, src):
            continue
        if (method := cs_self_save(record, src)):
            found.append((record, 'DbSet<T> item of a DbContext', 'this in .' + method))
    return found


# ---------------------------------------------------------------------------

FINDERS = {'go': find_go, 'rust': find_rust, 'php': find_php, 'py': find_py,
           'js': find_js, 'java': find_java, 'cs': find_cs}


def main(argv):
    if len(argv) != 4 or argv[1] not in FINDERS:
        sys.stderr.write('usage: python3 mark_ar.py go|rust|php|py|js|java|cs <facts.json> <root>\n')
        return 2
    with open(argv[2], encoding='utf8') as fh:
        records = json.load(fh)
    found = FINDERS[argv[1]](records, Sources(argv[3]))
    print(json.dumps([{'name': record['name'], 'file': record['file'],
                       'row': row, 'save': save} for record, row, save in found],
                      ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
