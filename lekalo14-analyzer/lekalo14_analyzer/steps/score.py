"""How well the code is put together: known rules counted in the facts of the scanner, for the score of the page.

Each rule answers with the share of the code that keeps it and the worst places that do not. The share of repeated logic
that has a pattern is the one rule counted on the page itself: only the analyzer knows it.
"""
import collections
import os
import re

from .own import drafted

WAYS = ('if', 'guard', 'case', 'logic', 'loop', 'failure', 'ternary')  # what adds a way through a function
MOST_WAYS = 10  # McCabe, 1976
MOST_LINES = 1000  # the default of pylint and of PHP Mess Detector
MOST_USES = 13  # the default of PHP Mess Detector
NOT_FUNCTIONS = ('top level', 'fields')  # the code between the functions: it lies around them, it is none of them
# the values of a file or a class: `LIMIT = 1`, `export const LIMIT = 1`, `var limit = 1`, `private final int limit;`
DATA = (r'^([A-Za-z_]\w*)\s*(?::[^=\n]+)?=[^=]', r'^\s*(?:export\s+)?(?:const|let|var|static)\s+(?:mut\s+)?(\w+)\b',
        r'^\s*(?:[\w<>\[\],.?@]+\s+)+(\w+)\s*(?:=[^=>]|;)')
PART = 0.1  # a part of a file smaller than this is a detail, not a job of its own
MOST_LEVELS = 6  # the default of PHP Mess Detector
MOST_PARAMETERS = 10  # the default of PHP Mess Detector
COPY_WORDS = 70  # the defaults of PHP Copy/Paste Detector: 70 words of code on at least 5 lines
COPY_LINES = 5
SHOWN = 5  # the worst places named for each rule


def score_facts(facts, folder, page, copy_of=None):
    """[{id, share, bad, all, worst: [[path, name or '', number]]}] for the rules counted in the facts.

    `copy_of` names the copy of a design pattern a file belongs to, for the files that belong to one.
    """
    records = [{**one, **{k: one[k] or {} for k in ('crit', 'uses', 'methods', 'span')}} for one in facts]
    files = sorted({one['file'] for one in records})
    texts = {}
    for one in files:
        with open(os.path.join(folder, one), encoding='utf-8', errors='replace') as text:
            texts[one] = text.read()
    return [_own(page), _apart(records, copy_of or {}), _copied(texts), _circles(records, files), _uses(records, files),
            _levels(records), _ways(records), _parameters(records, texts), _jobs(records, texts)]


def _rule(name, share, bad, everything, worst):
    return {'id': name, 'share': round(share, 4), 'bad': bad, 'all': everything, 'worst': worst[:SHOWN]}


def _own(page):
    """The files a described pattern asks something from, the missing ones too, and which of them keep it."""
    # a pattern of a whole folder asks nothing of a kind of file
    asks = {i for i, one in enumerate(page['patterns']) if not one['system'] and not drafted(one) and not all(p.endswith('/**') for p in one['files'])}
    held = {one['path'] for one in page['files'] if any(row[0] in asks for row in one['judged'])}
    missing = {one[1] for one in page['errors'] if one[0] == 'missing'}
    held |= missing
    wrong = collections.Counter(one[1] for one in page['errors'] if one[0] != 'none' and one[1] in held)
    bad = sorted(wrong, key=lambda p: (-wrong[p], p))
    return _rule('own', 1 - len(bad) / len(held) if held else 0, len(bad), len(held), [[p, '', 0 if p in missing else wrong[p]] for p in bad])


def _links(records):
    """Which file of the project uses which: a used name belongs to the class or the module it starts with."""
    at = {one['name']: one['file'] for one in records}
    links = {one['file']: set() for one in records}
    for one in records:
        for used in one['uses']:
            name = used
            while name not in at and '.' in name:
                name = name.rsplit('.', 1)[0]
            if name in at and at[name] != one['file']:
                links[one['file']].add(at[name])
    return links


def _apart(records, copy_of):
    """Files of one copy that use the files of another copy, `{provider}` of `{provider}`."""
    links = _links(records)
    held = sorted(one for one in links if copy_of.get(one))
    bad = {}
    for one in held:
        others = {copy_of[to] for to in links[one] if copy_of.get(to) and copy_of[to] != copy_of[one]}
        if others:
            bad[one] = sorted(others)
    order = sorted(bad, key=lambda f: (-len(bad[f]), f))
    return _rule('apart', 1 - len(bad) / len(held) if held else 1, len(bad), len(held), [[f, ', '.join(bad[f][:3]), len(bad[f])] for f in order])


WORD = re.compile(r"""(?P<skip>\s+|/\*.*?\*/|//[^\n]*|\#(?!\[)[^\n]*)|\"{3}.*?\"{3}|\'{3}.*?\'{3}|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\w+|\S""", re.S)
NAMES = re.compile(r'^[ \t]*(?:(?:use|namespace|import|from)\s[^\n]*|(?:const|let|var)\s[^\n=]*=\s*require\([^\n]*)$', re.M)  # the names a file takes from others are no logic


def _words(text):
    """The words of the code with their lines, without comments and the names taken from other files."""
    text = NAMES.sub('', text)
    line, at, found = 1, 0, []
    for one in WORD.finditer(text):
        line += text.count('\n', at, one.start())
        at = one.start()
        if one['skip'] is None:
            found.append((one[0], line))
    return found


def _copied(texts):
    """The same COPY_WORDS words in two places: every place but the first is a copy, weighed by its words."""
    words = {one: _words(text) for one, text in sorted(texts.items())}
    number, first, copied, partner = {}, {}, collections.defaultdict(set), collections.defaultdict(collections.Counter)
    for one, row in words.items():
        ids = [number.setdefault(word, len(number)) for word, _line in row]
        for i in range(len(ids) - COPY_WORDS + 1):
            if row[i + COPY_WORDS - 1][1] - row[i][1] + 1 < COPY_LINES:
                continue
            where = first.setdefault(tuple(ids[i:i + COPY_WORDS]), (one, i))
            # a piece that overlaps itself is one long row of alike lines, not a copy
            if where[0] != one or i - where[1] >= COPY_WORDS:
                copied[one].update(range(i, i + COPY_WORDS))
                partner[one][where[0]] += 1
    lines = {one: len({words[one][i][1] for i in found}) for one, found in copied.items()}
    order = sorted(copied, key=lambda f: (-lines[f], f))
    everything = sum(map(len, words.values()))
    return _rule('copied', 1 - sum(map(len, copied.values())) / everything if everything else 1, len(copied), len(texts),
                 [[f, min(partner[f], key=lambda p: (-partner[f][p], p)), lines[f]] for f in order])


def _levels(records):
    """Classes more than MOST_LEVELS levels below the first class of their line; a parent from outside is a level too."""
    at = {one['name']: one for one in records}
    depth = {}

    def of(name, seen=()):
        if name not in at or name in seen:
            return 0
        if name not in depth:
            parents = at[name]['ext'] if at[name]['kind'] != 'interface' else []
            depth[name] = max((1 + of(parent, (*seen, name)) for parent in parents), default=0)
        return depth[name]

    classes = [one for one in records if one['kind'] != 'module']
    bad = sorted((one for one in classes if of(one['name']) > MOST_LEVELS), key=lambda one: (-of(one['name']), one['file']))
    return _rule('levels', 1 - len(bad) / len(classes) if classes else 1, len(bad), len(classes),
                 [[one['file'], '', of(one['name'])] for one in bad])


def _parameters(records, texts):
    """Functions that take more than MOST_PARAMETERS values."""
    rows, total = [], 0
    split = {one: text.split('\n') for one, text in texts.items()}
    for one in records:
        for name, (first, last) in one['span'].items():
            total += 1
            taken = one['params'].get(name, 0) if 'params' in one else _taken('\n'.join(split[one['file']][first - 1:last]), name.split('.')[-1])
            if taken > MOST_PARAMETERS:
                rows.append([one['file'], name, taken])
    rows.sort(key=lambda row: (-row[2], row))
    return _rule('parameters', 1 - len(rows) / total if total else 1, len(rows), total, rows)


def _taken(text, name):
    """How many values the function `name` takes by the brackets of its first line; `self` and a bare `*` are none."""
    start = re.search(rf'\b(?:function\s+&?\s*|def\s+){re.escape(name)}\s*\(', text)
    if not start:
        return 0
    deep, one, found = 1, '', []
    for piece in WORD.finditer(text, start.end()):
        if piece['skip'] is not None:
            continue
        word = piece[0]
        deep += (word in '([{') - (word in ')]}')
        if not deep or (deep == 1 and word == ','):
            found.append(one)
            one = ''
            if not deep:
                break
        else:
            one += word
    return sum(1 for one in found if one and one not in ('self', 'cls', '*', '/'))


def _circles(records, files):
    """Files that use each other in a circle, by Tarjan's strongly connected components without recursion.

    In a language whose package is one whole (`unit`), the files of one package are one part: only circles of packages count.
    """
    links, order, low, stack, held, found = _links(records), {}, {}, [], set(), []
    unit = {one['file']: one.get('unit', one['file']) for one in records}
    links = {one: {to for to in used if unit[to] != unit[one]} for one, used in links.items()}
    for start in files:
        if start in order:
            continue
        work = [(start, iter(sorted(links[start])))]
        order[start] = low[start] = len(order)
        stack.append(start)
        held.add(start)
        while work:
            node, rest = work[-1]
            for one in rest:
                if one not in order:
                    order[one] = low[one] = len(order)
                    stack.append(one)
                    held.add(one)
                    work.append((one, iter(sorted(links[one]))))
                    break
                if one in held:
                    low[node] = min(low[node], order[one])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == order[node]:
                    ring = stack[stack.index(node):]
                    del stack[-len(ring):]
                    held.difference_update(ring)
                    if len(ring) > 1:
                        found.append(sorted(ring))
    found.sort(key=lambda ring: (-len(ring), ring))
    bad = sum(map(len, found))
    return _rule('circles', 1 - bad / len(files), bad, len(files), [[ring[0], '', len(ring)] for ring in found])


def _uses(records, files):
    """Files that use more than MOST_USES other files of the project."""
    links = _links(records)
    bad = sorted((f for f in files if len(links[f]) > MOST_USES), key=lambda f: (-len(links[f]), f))
    return _rule('uses', 1 - len(bad) / len(files), len(bad), len(files), [[f, '', len(links[f])] for f in bad])


def _ways(records):
    """Functions with more than MOST_WAYS ways through them, weighed by the actions they hold."""
    rows, total, inside = [], 0, 0
    for one in records:
        for name, found in one['crit'].items():
            ways, actions = 1 + sum(found.get(k, 0) for k in WAYS), sum(found.values())
            total += actions
            if ways > MOST_WAYS:
                inside += actions
                rows.append([one['file'], name, ways])
    rows.sort(key=lambda row: (-row[2], row))
    return _rule('ways', 1 - inside / total if total else 1, len(rows), sum(len(one['methods']) for one in records), rows)


def _jobs(records, texts):
    """Long files that do several jobs, weighed by their lines: length alone is no fault, one job may need it."""
    size, several = {}, {}
    spans = collections.defaultdict(list)
    for one in records:
        spans[one['file']] += [(name, *span) for name, span in one['span'].items()]
    for one, text in texts.items():
        rows = text.splitlines()
        size[one] = len(rows)
        if len(rows) > MOST_LINES:
            parts = _parts(rows, spans[one])
            if parts > 1:
                several[one] = parts
    bad = sorted(several, key=lambda f: (-several[f], f))
    return _rule('lines', 1 - sum(size[f] for f in bad) / sum(size.values()), len(bad), len(texts), [[f, '', several[f]] for f in bad])


def _parts(rows, spans):
    """How many unrelated parts the functions of a file make, by LCOM4 (Hitz and Montazeri, 1995).

    Two functions belong together when one names the other or both name the same data of the file: a value written at
    the top of the file, or a field of the object. A value that names functions belongs to them.
    """
    spans = [one for one in spans if one[0] not in NOT_FUNCTIONS]
    inside = {number for _name, first, last in spans for number in range(first, last + 1)}
    outer = '\n'.join(row for number, row in enumerate(rows, 1) if number not in inside)
    data = {name for found in DATA for name in re.findall(found, outer, re.M)}
    group = list(range(len(spans)))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i

    first_with = {}
    names = {name for name, _first, _last in spans}
    for value in re.split(r'\n(?=\S)', outer):  # a table of functions ties them together, a list of exports does not
        if any(re.match(found, value) for found in DATA):
            used = set(re.findall(r'\w+', value))
            group.append(len(group))
            for mark in {('f', word) for word in used & names} | {('d', word) for word in used & data}:
                group[root(len(group) - 1)] = root(first_with.setdefault(mark, len(group) - 1))
    for i, (name, first, last) in enumerate(spans):
        body = '\n'.join(rows[first - 1:last])
        words = set(re.findall(r'\w+', body))
        fields = set(re.findall(r'(?:\bself\.|\bthis\.|\$this->)\w+', body))
        for mark in {('f', word) for word in words & names} | {('f', name)} | {('d', word) for word in words & data} | {('o', f) for f in fields}:
            group[root(i)] = root(first_with.setdefault(mark, i))
    held = collections.Counter()
    for i, (_name, first, last) in enumerate(spans):
        held[root(i)] += last - first + 1
    return sum(lines >= PART * len(rows) for lines in held.values())
