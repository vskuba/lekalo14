"""What `.lekalo14` already says about the classes: the described patterns, for the analyzer.

A design pattern is a group made of its parts. A plain pattern is a group too, unless its paths end with `/**`:
such a pattern names a folder, not a kind of file, and so does `{name}.py` outside a design pattern. A file no part describes still belongs to a design pattern
when its path names one of the copies: `{provider}` is the same.
"""
import json
import re


def drafted(pattern):
    """`lekalo14 init` writes such patterns itself: no person has said yet what they are."""
    return pattern.get('description', '').strip() == 'TODO'


def own_patterns(page, data):
    """{'g': [[name, description, parent, kind, copies]], 'c': [group of every class or -1], 'w': word} or None.

    The word is the name in braces that tells the copies apart, `provider` in `processors/{provider}/…`. Which copy a
    class belongs to is read from the same braces and written into `data`.
    """
    found = re.search(r'<script id="data"[^>]*>(.*?)</script>', page, re.S)
    facts = json.loads(found[1])
    groups, at = [], {}

    def add(name, description, kind, copies):
        at[name] = len(groups)
        groups.append([name, description, -1, kind, copies])

    for one in facts['designs']:
        add(one['name'], one['description'], one['kind'], len(one['copies']))
    names = [one['name'] for one in facts['patterns']]
    parts = {name for one in facts['designs'] for role in one['roles'] for name in role['names']}
    for one in facts['patterns']:
        folder = all(path.endswith('/**') for path in one['files'])
        # `{name}.py` outside a design pattern: every file of a folder, not a kind of file
        every = one['name'] not in parts and all(re.fullmatch(r'(\{[^{}]*\}|\*)(\.\w+)*', path.split('/')[-1]) for path in one['files'])
        if one['name'] not in at and not one['system'] and not folder and not every and not drafted(one):
            add(one['name'], one['description'], '', 0)
    for one in facts['designs']:
        for role in one['roles']:
            for name in role['names']:
                if name in at and groups[at[name]][2] < 0:
                    groups[at[name]][2] = at[one['name']]
    judged = {one['path']: one['judged'] for one in facts['files']}
    tops = [(at[one['name']], one['key'], {tuple(copy['values'][k] for k in one['key']) for copy in one['copies']})
            for one in facts['designs'] if groups[at[one['name']]][2] < 0]
    word = next((key[0] for _group, key, _copies in tops if key), '')
    classes, copy_of = [], []
    for one in data['cls']:
        rows = judged.get(data['files'][one[1]], [])
        mine = [at[names[row[0]]] for row in rows if names[row[0]] in at]
        mine += [group for group, key, copies in tops for row in rows if key and tuple(row[2].get(k) for k in key) in copies]
        classes.append(mine[0] if mine else -1)
        copy_of.append(next((row[2][word] for row in rows if word in row[2]), ''))
    if not any(c >= 0 for c in classes):
        return None
    if word:
        data['prov'] = sorted(set(copy_of) - {''})
        for one, copy in zip(data['cls'], copy_of):
            one[2] = data['prov'].index(copy) if copy else -1
    return {'g': groups, 'c': classes, 'w': word, **described_files(facts, at, word, names)}


def described_files(facts, at, word, names):
    """{'fs': [path], 'fd': {design: [[copy, [path numbers]]]}, 'fr': {design: [[path numbers]]}}: every described file.

    `fr` puts the files of one part together, from all copies: what the code says about one of them is true for the others.
    `fw` is the role a person wrote beside the part, {design: [[role, [path numbers]]]}: it is stronger than the code.

    A file without a single action, a table of words or a test, is on no circle, but it belongs to its design pattern.
    """
    paths, number = [], {}
    for one in facts['files']:
        if any(names[row[0]] in at for row in one['judged']):
            number[one['path']] = len(paths)
            paths.append(one['path'])

    def below(value):
        if isinstance(value, str):
            return [number[value]] if value in number else []
        return [path for inner in (value.values() if isinstance(value, dict) else value or ()) for path in below(inner)]

    designs = {at[one['name']]: [[copy['values'].get(word, ''), sorted(set(below(copy['roles'])))] for copy in one['copies']] for one in facts['designs']}
    parts = {}
    for one in facts['designs']:
        rows = parts[at[one['name']]] = {}
        for copy in one['copies']:
            for role in copy['roles']:
                for name, value in role.items() if isinstance(role, dict) else ():
                    rows.setdefault(name, set()).update(below(value))
    inner = {one['name']: one for one in facts['designs']}

    def under(name, listed):
        """The files of one part; a design pattern stands for all of its own."""
        if name not in inner:
            return set(below(listed))
        return {path for copy in inner[name]['copies'] if ' · '.join(copy['values'].values()) in listed
                for role in copy['roles'] for one, value in role.items() for path in under(one, value)}

    written = {at[one['name']]: [[said['title'], sorted({path for copy in one['copies'] for name, value in copy['roles'][i].items()
                                                         for path in under(name, value)})]
                                 for i, said in enumerate(one['roles']) if said.get('title')] for one in facts['designs']}
    return {'fs': paths, 'fd': designs, 'fw': {design: rows for design, rows in written.items() if rows}, 'fr': {design: [sorted(files) for files in rows.values() if len(files) > 1] for design, rows in parts.items()}}


def own_copies(page, word, known, files):
    """{file: copy} by the folder that carries the word: `processors/{provider}/…` names it for every file below."""
    facts = json.loads(re.search(r'<script id="data"[^>]*>(.*?)</script>', page, re.S)[1])
    mark = '{' + word + '}/'
    starts = sorted({path.split(mark)[0] for one in facts['patterns'] for path in one['files'] if word and mark in path})
    found = {}
    for one in files:
        for start in starts:
            name, slash, _rest = one[len(start):].partition('/')
            if one.startswith(start) and slash and name in known:
                found[one] = name
    return found
