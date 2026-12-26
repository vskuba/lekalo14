"""Facts of the project; every group sign here is found in the code, nothing is listed by hand."""
import json, collections, re

ALL = []
D = []
N = {}
A = {}
IMPL = collections.defaultdict(set)
REP = set()
ROOT = None
PROVIDER_RULE = 'none'


def provider_of(file, rule):
    """Which provider a file belongs to under the chosen rule."""
    q = file.split('/')
    if rule in ('php', 'processors'):
        return q[1] if len(q) > 1 and q[0] == 'processors' and q[1] != 'Prototype' else None
    if rule in ('py', 'python', 'package'):
        return q[0] if len(q) > 1 else None
    if rule in ('none', ''):
        return None
    if callable(rule):
        return rule(file)
    raise ValueError(f'unknown provider rule: {rule}')


def parse_exclude(value):
    """A comma-separated list of file prefixes, or None for no prefixes."""
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        return tuple(value)
    if value in ('', 'none'):
        return ()
    return tuple(x.strip() for x in value.split(',') if x.strip())


def load(facts, root, provider_rule, exclude=()):
    global ALL, D, N, A, IMPL, REP, ROOT, PROVIDER_RULE
    ROOT = root
    PROVIDER_RULE = provider_rule
    with open(facts, encoding='utf-8') as fh:
        ALL = json.load(fh)
    for c in ALL:
        c['methods'] = c['methods'] or {}
        c['uses'] = c['uses'] or {}
        c['crit'] = c['crit'] or {}
    prefixes = tuple(p for p in (exclude or ()) if p)
    D = [c for c in ALL if not (prefixes and c['file'].startswith(prefixes))]
    N = {c['name']: c for c in D}

    def anc(n, s):
        for p in (N[n]['ext'] + N[n]['impl'] if n in N else []):
            if p not in s:
                s.add(p)
                anc(p, s)
        return s

    A = {n: anc(n, set()) for n in N}
    SH = lambda n: n.split('\\')[-1]
    IMPL = collections.defaultdict(set)
    for c in D:
        c['prov'] = provider_of(c['file'], provider_rule)
        for a in A[c['name']]:
            IMPL[a].add(c['name'])
    rep = collections.defaultdict(set)
    for c in D:
        own = [a for a in sorted(A[c['name']]) if len(IMPL[a]) >= 5 and 'Exception' not in a]
        # the same input gives the same choice: sorted names make ties stable
        c['con'] = max(own, key=lambda a: (a in N and N[a]['kind'] == 'interface',
                                           -len(IMPL[a]))) if own else None
        if not c['con'] and c['prov'] and c['dec'] and c['kind'] != 'trait':
            rep[key(c['name'])].add(c['prov'])
    REP = {k for k, v in rep.items() if len(v) >= 4}
    for c in D:
        c['rep'] = (key(c['name']) if not c['con'] and c['prov'] and c['dec']
                    and c['kind'] != 'trait' and key(c['name']) in REP else None)
    return D


SH = lambda n: n.split('\\')[-1]
key = lambda s: re.sub(r'Interface$|^Abstract|^Base|^Default|Api|Http|V\d', '', SH(s)) or SH(s)
