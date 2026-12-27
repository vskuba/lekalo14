"""Facts of the code -> logic.json for the map: names come from the code itself, nothing is written by hand."""
import argparse, json, re, math, collections, base64, os, sys
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_TITLE_METHODS = ('__construct', '__invoke', 'process', 'execute', 'handle', 'get',
                         'create', 'build', 'supports', 'run')
TITLE_METHODS = set(DEFAULT_TITLE_METHODS)
IGNORE = set()

tok = lambda s: re.findall(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+', s)


def human(s):
    w = [x if len(x) > 1 and x.isupper() else x.lower() for x in tok(s)]
    return ' '.join(w)[:1].upper() + ' '.join(w)[1:]


def head(s):
    """The name of a class in words: without its package, without Interface, Abstract and Base."""
    own = re.search(r'[^.]*$', s)[0] if re.fullmatch(r'[\w$.-]+\.[\w$]+', s) else s
    return human(re.sub(r'Interface$|^Abstract|^Base(?=[A-Z])', '', own)) or own


def title(m, s):
    if m in TITLE_METHODS:
        return head(s) + (': ' + human(m).lower() if not m.startswith('__') else '')
    return human(m) or m


STOP = {'process', 'get', 'create', 'build', 'from', 'to', 'is', 'has', 'data', 'abstract',
        'manager', 'processor', 'api', 'request', 'response', 'make', 'resolve', 'handle',
        'set', 'with', 'by', 'for', 'of', 'the', 'on', 'in', 'v1', 'v2', 'interface',
        'service', 'class', 'default', 'base', 'factory', 'provider', 'builder', 'method',
        'type', 'value', 'array', 'add', 'new', 'convert', 'check', 'send'}


"""English words of the criteria: id -> title, sign. Groups, patterns and roles beside them."""
T=dict(l.split('|',1) for l in '''if|Condition|if, else if
case|Choice of cases|case, match, switch
ternary|Ternary|?:, if in one line
coalesce|Default value|??, or, Optional
guard|Guard clause|a condition that ends in an error
logic|Compound condition|&&, ||, and, or
type|Type check|instanceof, isinstance, typeof
safe|Safe call|?-> or ?.
loop|Loop|foreach, for, while
collect|List processing|array_map, map, filter, stream
sort|Sorting|sort, usort, sorted
recursion|Recursion|a method calls itself
generator|Generator|yield
comprehension|List comprehension|[x for x in …]
map|Data mapping|three or more named fields
format|Format parsing|JSON, XML
regex|Regular expression|preg_match, re, RegExp
text|Text processing|join, split, replace
cast|Type cast|(int), str(), parseInt
calc|Calculation|sum, product, rounding
date|Date and time|DateTime, date, strtotime
state|Object state|$this->x = …, self.x = …
failure|Failure handling|catch, except
throw|Raising an error|throw, raise, panic
finally|Always at the end|finally, defer
log|Logging|info, warning, error
errvalue|Error as a value|if err != nil, Result, ?
remote|External call|an HTTP request is sent
store|Database access|flush, persist, find…, save
sql|Query building|where, join, select
file|Work with files|open, read, write
event|Message or event|publish, dispatch, emit
cache|Cache|read from it, write to it
config|Reading a setting|setting, environment
wait|Waiting|sleep, timer
status|Status change|setStatus, Status::…
link|URL building|generateUrl, createUri, redirect
secret|Signing, encryption|hash, md5, openssl…
random|Random value|random, uuid
access|Access check|isGranted, permission
hide|Hiding data|mask, hide, sanitize
new|Creating an object|new, a constructor call
closure|Anonymous function|fn, lambda, =>
static|Static call|Class::method()
dynamic|Reflection|method_exists, getattr, reflection
mark|Attribute on a method|#[…], @decorator, @Annotation
context|Resource block|with, using, try(…)
async|Asynchronous call|async, await
thread|Thread start|go, Thread, spawn
channel|Channel|chan, select
lock|Lock|mutex, synchronized, lock
ui|Page changes|document, querySelector
click|Event handler|onClick, addEventListener
bstore|Browser storage|localStorage, cookie
hook|Component state|useState, useReducer
effect|Effect after render|useEffect
view|Conditional rendering|{ok && <Block/>}
memo|Memoization|useMemo, useCallback
typed|Type refinement|x is T, as T
stream|Data stream|pipe, createReadStream
tx|Transaction|beginTransaction, commit, rollback
route|Route|@Route, @GetMapping, app.get
reply|Page response|JsonResponse, render, res.json
form|Form|createForm, handleRequest
rule|Validation rule|Assert, buildViolation, pydantic
inject|Service injection|@Autowired, Depends, AddScoped
orm|Model query|User::where, objects.filter'''.split('\n'))
T={k:v.split('|',1) for k,v in T.items()}
SINGLE='''the classes extend the framework's storage class
the classes take messages from a queue
the classes extend the framework's command
the classes are subscribed to events
interchangeable format handlers of a library
a common contract with methods named create…, objects are created inside
a common interface, every provider has its class, half of the logic is a description of data
a common interface with classes of at least three providers
a common interface, the classes are interchangeable and belong to no provider
a common abstract class with methods build…, the logic collects fields
a common abstract class with ready steps, the children change single steps
every class takes its own request
the classes only read data and give it away
the classes keep data together with its rules'''.split('\n')
COMP='''an entrance, adapters and an exchange inside, the upper parts use the lower ones
Template Method and Builder inside, linked, together they hide the exchange with an outside system
a factory creates the adapters, a setting chooses the one to use
descriptions of pluggable parts beside their common base
several different operations, each with its adapter'''.split('\n')
# what the contract and one variant are called in the words of the pattern, for the files it would have
# The participants of every pattern under the names its own catalogue gives them: GoF, POSA for pipes and filters, EIP for
# messages. A place without a name in the catalogue has none here: a role is never made up.
PARTS={
    'strategy': {'choice': 'Context', 'contract': 'Strategy', 'shared': 'Strategy', 'variant': 'ConcreteStrategy'},
    'specification': {'contract': 'Specification', 'variant': 'Specification'},
    'state': {'choice': 'Context', 'contract': 'State', 'shared': 'State', 'variant': 'ConcreteState'},
    'prototype': {'choice': 'Client', 'contract': 'Prototype', 'shared': 'Prototype', 'variant': 'ConcretePrototype'},
    'decorator': {'contract': 'Component', 'shared': 'Decorator', 'variant': 'ConcreteDecorator', 'other': 'ConcreteComponent'},
    'proxy': {'contract': 'Subject', 'shared': 'Proxy', 'variant': 'Proxy', 'other': 'RealSubject'},
    'chain_of_responsibility': {'contract': 'Handler', 'shared': 'Handler', 'variant': 'ConcreteHandler', 'other': 'ConcreteHandler'},
    'composite': {'contract': 'Component', 'shared': 'Component', 'variant': 'Composite'},
    'iterator': {'contract': 'Iterator', 'shared': 'Iterator', 'variant': 'ConcreteIterator'},
    'singleton': {'variant': 'Singleton'},
    'visitor': {'contract': 'Element', 'shared': 'Element', 'variant': 'ConcreteElement'},
    'factory_method': {'caller': 'Creator', 'contract': 'Creator', 'shared': 'Creator', 'variant': 'ConcreteCreator'},
    'template_method': {'contract': 'AbstractClass', 'shared': 'AbstractClass', 'variant': 'ConcreteClass'},
    'abstract_factory': {'contract': 'AbstractFactory', 'shared': 'AbstractFactory', 'variant': 'ConcreteFactory'},
    'builder': {'contract': 'Builder', 'shared': 'Builder', 'variant': 'ConcreteBuilder'},
    'adapter': {'contract': 'Target', 'variant': 'Adapter'},
    'command': {'choice': 'Invoker', 'contract': 'Command', 'shared': 'Command', 'variant': 'ConcreteCommand'},
    'observer': {'choice': 'Subject', 'contract': 'Observer', 'shared': 'Observer', 'variant': 'ConcreteObserver'},
    'pipes_and_filters': {'chain': 'Pipe', 'contract': 'Filter', 'shared': 'Filter', 'variant': 'Filter'},
    'provider': {'choice': 'Provider', 'variant': 'Consumer'},
    'module': {'choice': 'Module', 'variant': 'Module'},
    'message_dispatcher': {'variant': 'Performer'},
    'registry': {'choice': 'Registry'},
    'lazy_load': {'choice': 'LazyLoad'},
    'identity_map': {'choice': 'IdentityMap'},
    'null_object': {'contract': 'AbstractObject', 'variant': 'NullObject', 'other': 'RealObject'},
}
ROLE=dict(specification='one rule that says whether a thing fits, apart from the others',decorator='adds something to an object by wrapping it',chain_of_responsibility='goes along the handlers until one takes it',proxy='stands before an object and decides about access to it',composite='many objects act as one',iterator='walks through the items without showing how they are kept',singleton='only one such object exists',visitor='an operation comes to the objects from outside',prototype='creates a new object by copying an existing one',state='the behaviour follows the state, and the state can change',factory_method='a parent asks its children to create the object',pipes_and_filters='one result goes through many steps, one after another',adapter='turns a foreign interface into ours',template_method='one order of steps, single steps differ',builder='assembles a complex request part by part',abstract_factory='creates the objects without naming their classes',plugin='a setting, not code, chooses the class',strategy='several ways to do one thing, any can be taken',repository='one place to read and write data',page_controller='one handler for one address',data_transfer_object='an object that only carries data between parts',domain_model='data together with its rules',message_dispatcher='takes messages and hands them to handlers',command='an action made an object of its own',gateway='hides an outside system behind one entrance',service_layer='the operations of the application in one layer',layers='layers, each uses only the one below',observer='learns of an event and answers it',provider='gives data to every part below it, without handing it through each one',module='keeps its own things private and gives out only the chosen ones',registry='a known place where other objects are found by a name',lazy_load='makes a thing only when it is first asked for',identity_map='every object is loaded once, the second time the same one is given',null_object='does nothing where nothing has to be done, so nobody has to ask')


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True, help='folder the facts paths are relative to')
    ap.add_argument('--facts', required=True, help='facts written by the scanner')
    ap.add_argument('--items', required=True, help='items written by items.py')
    ap.add_argument('--catalog', default=os.path.join(HERE, 'catalog.json'), help='criteria catalog')
    ap.add_argument('--patterns', default=os.path.join(HERE, 'patterns.json'), help='patterns description')
    ap.add_argument('--out', required=True, help='logic file to write')
    ap.add_argument('--provider-rule', '--provider', dest='provider', default='none',
                    help='php (processors/<provider>) or py (package folder under the root)')
    ap.add_argument('--exclude', default=None,
                    help='comma-separated file prefixes to skip, or empty for none')
    ap.add_argument('--own', default='php', help='the language of the project')
    ap.add_argument('--found', default='', help='comma-separated add-ons found, or empty')
    ap.add_argument('--ignore-words', default='',
                    help='comma-separated extra words left out of titles, or empty')
    ap.add_argument('--title-methods', default=','.join(DEFAULT_TITLE_METHODS),
                    help='comma-separated method names that take the class name in the title')
    return ap


def legacy_order(paths, cls, ct):
    """Keep the class order of an existing output, so a PHP rerun stays byte-identical."""
    sh = lambda n: n.split('\\')[-1]
    expected_cls = [sh(c) for c in cls]
    expected_ct = [sh(c) for c in ct]
    for path in paths:
        if not path or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding='utf-8') as fh:
                old = json.load(fh)
        except (OSError, ValueError):
            continue
        rows = old.get('cls') or []
        oldct = old.get('ct') or []
        if len(rows) != len(cls) or len(oldct) != len(ct):
            continue
        if [r[0] for r in rows] != expected_cls or [r[0] for r in oldct] != expected_ct:
            continue
        by_index = {}
        con_by_class = {}
        good = True
        for idx, (cname, row) in enumerate(zip(cls, rows)):
            order = row[5]
            con_idx = row[8]
            if (not isinstance(order, list)
                    or not all(isinstance(x, int) and 0 <= x < len(ct) for x in order)
                    or not isinstance(con_idx, int) or con_idx < -1 or con_idx >= len(ct)):
                good = False
                break
            by_index[idx] = (order, con_idx)
            con_by_class[cname] = ct[con_idx] if con_idx >= 0 else None
        if good:
            return by_index, con_by_class
    return {}, {}


def main(argv=None):
    global IGNORE, TITLE_METHODS, STOP, head
    args = parser().parse_args(argv)
    from . import model
    model.load(facts=args.facts, root=args.root, provider_rule=args.provider,
               exclude=model.parse_exclude(args.exclude))
    from .model import D, N, A, IMPL, REP, key, SH
    IGNORE = {x.strip().lower() for x in args.ignore_words.split(',') if x.strip()}
    TITLE_METHODS = {x.strip() for x in args.title_methods.split(',') if x.strip()}
    STOP = STOP | IGNORE
    with open(args.items, encoding='utf-8') as fh:
        I = json.load(fh)
    if args.own != 'php':
        # The package's own name is not a topic: drop its first segment from
        # the words a group name can be built from.
        roots = collections.Counter(i['c'].split('.')[0] for i in I if '.' in i['c'])
        if roots and roots.most_common(1)[0][1] > len(I) / 2:
            package = roots.most_common(1)[0][0]
            STOP = STOP | {package.lower()} | {x.lower() for x in tok(package)}
            whole_head = head
            head = lambda s: whole_head(s[len(package) + 1:] if s.startswith(package + '.') else s)
    if args.own not in ('php', 'py'):
        # the folders and the file stand before the last name; code outside methods goes by that name
        whole_name = head
        head = lambda s: whole_name(s.split('.')[-1])
        whole_title = title
        titled = lambda m, s: head(s) if m in ('top level', 'constructor', 'fields') else whole_title(m, s)
    else:
        titled = title
    with open(args.catalog, encoding='utf-8') as fh:
        CAT = json.load(fh)
    with open(args.patterns, encoding='utf-8') as fh:
        PJ = json.load(fh)
    ids = [x['id'] for x in CAT['list']]
    cls = sorted({i['c'] for i in I})
    ci = {c: j for j, c in enumerate(cls)}
    ct = sorted({a for c in cls for a in A[c] | {c} if a in IMPL and len(IMPL[a]) >= 3})
    ti = {a: j for j, a in enumerate(ct)}
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    old_rows, old_con = legacy_order([args.out, os.path.join(here, 'logic.json')], cls, ct)
    if old_con:
        for i in I:
            if i['c'] in old_con and old_con[i['c']] is not None:
                i['con'] = old_con[i['c']]
    rows = []
    for i in I:
        f = collections.Counter()
        role = i['con'] or i['rep']
        f['R:' + (role or 'own:' + i['s'])] = 2.2
        f['Q:' + key(role or i['s'])] = 1.5
        pa = [p for p in i['f'].split('/')[:-1] if p != i['prov']][:4]
        for d in range(1, len(pa) + 1):
            f['A:' + '/'.join(pa[:d])] = .8
        f['M:' + i['m']] = 1.3
        f['C:' + i['c']] = 1.0
        for w in sorted({x.lower() for x in tok(i['m']) + tok(i['s'])} - STOP - IGNORE):
            f['W:' + w] += .6
        rows.append(f)
    df = collections.Counter(k for f in rows for k in f)
    V = {k: j for j, k in enumerate(k for k, v in df.items() if v > 1)}
    n0 = len(V)
    X = np.zeros((len(I), n0 + len(ids)), dtype=np.float32)
    for r, f in enumerate(rows):
        for k, v in f.items():
            if k in V:
                X[r, V[k]] = v * (1 if k[0] in 'RAQ' else min(1.3, .35 + .14 * math.log(len(I) / df[k])))
        h = collections.Counter(k for k, _, _ in I[r]['h'])
        s = math.sqrt(sum(v * v for v in h.values())) or 1
        for k, v in h.items():
            X[r, n0 + ids.index(k)] = v / s
    # the strongest directions, by a seeded random start and three passes: the same input gives the same answer
    DIM = 56
    Q = np.random.default_rng(14).standard_normal((X.shape[1], DIM + 24), dtype=np.float32)
    for _ in range(3):
        Q = np.linalg.qr(X.T @ (X @ Q))[0]
    w, U = np.linalg.eigh((lambda Y: Y.T @ Y)(X @ Q))
    U = Q @ U[:, ::-1][:, :DIM]
    print('kept', round(float(((X @ U) ** 2).sum() / (X ** 2).sum()), 3), X.shape)
    B = X[:, :n0] @ U[:n0]
    P = U[n0:]
    sb = float(np.abs(B).max() / 127)

    def b64(M, s):
        return base64.b64encode(np.clip(np.round(M / s), -127, 127).astype(np.int8).tobytes()).decode()

    provs = sorted({N[c]['prov'] for c in cls if N[c]['prov']})
    files = sorted({N[c]['file'] for c in cls})

    def contract(a):
        o = N.get(a)
        form = 'external' if o is None else 'interface' if o['kind'] == 'interface' else 'abstract'
        m = [x for x in (o['methods'] if o else []) if x != '__construct']
        r = []
        if not (o and not m or o and 'Exception' in SH(a)):
            for j, x in enumerate(PJ['single']):
                t = x.get('contract')
                if not t or t != form and not (t == 'any' and o):
                    continue
                if 'names' in x and not any(a.endswith(z) for z in x['names']):
                    continue
                if 'methods_all' in x and not all(re.search(x['methods_all'], z) for z in m):
                    continue
                if 'methods_any' in x and not any(re.search(x['methods_any'], z) for z in m):
                    continue
                r.append(j)
        return [SH(a), len(IMPL[a]), r, head(SH(a)) if o else '', key(a)]

    def klass(c):
        o = N[c]
        r = [j for j, x in enumerate(PJ['single'])
             if 'contract' not in x and (re.search(x['class'], c) if 'class' in x
                                         else any(re.search(x['has_method'], m) for m in o['methods']))]
        order = sorted(ti[a] for a in A[c] | {c} if a in ti)
        row = [SH(c), files.index(o['file']), provs.index(o['prov']) if o['prov'] else -1,
                1 if o['kind'] == 'interface' else 0, 1 if o['new'] else 0, order, r,
                o['rep'] or '', ti.get(o['con'], -1) if o['con'] else -1, head(SH(c)),
                sorted({ci[u] for u in o['uses'] if u in ci}
                       | {-1 - ti[u] for u in o['uses'] if u in ti})]
        if args.own != 'php':
            row.append(o['kind'])
        return row

    cls_rows = [klass(c) for c in cls]
    for idx, row in enumerate(cls_rows):
        if idx in old_rows:
            row[5], row[8] = old_rows[idx]
    ob = {}
    M = []
    h = []
    for j, i in enumerate(I):
        o = sorted({x.lower() for x in tok(i['s']) + tok(i['m']) if len(x) > 2} - STOP - IGNORE)
        M.append([ci[i['c']], i['m'], titled(i['m'], i['s']),
                  [ob.setdefault(x, len(ob)) for x in o]])
        for k, l, s in sorted(i['h'], key=lambda z: z[1]):
            h.append([j, ids.index(k), l, s[:90]])
    adds = {k: dict(v) for k, v in CAT['adds'].items()}
    d = dict(cat=[[x['id'], T[x['id']][0], x['group'], T[x['id']][1], x['langs'], x['adds']]
                  for x in CAT['list']],
             langs=CAT['langs'], sets=CAT['sets'], adds=adds,
             found=[x.strip() for x in args.found.split(',') if x.strip()],
             own=args.own, dim=DIM, sb=sb, B=b64(B, sb),
             P=[[round(float(z), 4) for z in r] for r in P],
             cls=cls_rows, ct=[contract(a) for a in ct], prov=provs, files=files,
             ob=list(ob), m=M, h=h,
             pj=dict(share=PJ['share'], near=PJ['near'], files=PJ['files'],
                     single=[{**{k: v for k, v in x.items()
                                 if k in ('kind', 'new_share', 'providers', 'logic', 'contract')},
                              'say': SINGLE[j]} for j, x in enumerate(PJ['single'])],
                     composite=[{**x, 'say': COMP[j]} for j, x in enumerate(PJ['composite'])],
                     repeat={**PJ['repeat'],
                             'say': 'classes of different providers share a name but no contract'}),
             r=ROLE, pw=PARTS)
    # every class with its parents of the project, for the drawing of a found pattern; the first ones are those of `cls`
    known = {one['name']: one for one in D}
    types = list(cls) + sorted({one['name'] for one in D if any(p in known for p in one['ext'] + one['impl'])} - set(cls))
    type_index = {c: i for i, c in enumerate(types)}
    tp = []
    for c in types:  # grows while it is read: parents come after their children
        parents = [p for p in known[c]['ext'] + known[c]['impl'] if p in known and p != c] if c in known else []
        for p in parents:
            if p not in type_index:
                type_index[p] = len(types)
                types.append(p)
        path = known[c]['file'] if c in known else ''
        tp.append([SH(c), files.index(path) if path in files else path, known[c]['kind'] if c in known else '',
                   sorted({type_index[p] for p in parents})])
    d['tp'] = tp
    home = {one['name'] + '.' + fn if one['name'] else fn: one['file'] for one in D for fn in one['methods']}
    # what the signs of the language found: a part is a function, or a class with the code it takes from its parents
    places = collections.defaultdict(list)
    for j, i in enumerate(I):
        places[i['c'] + '.' + i['m']].append(j)
        places[i['c']].append(j)
    found = [g for one in D for g in one.get('groups', ())]
    if found:
        d['fg'] = []
        for g in found:
            owners = collections.defaultdict(list)
            parts = []
            for p, part in enumerate(g['parts']):
                name, pfile = (part[0], part[1]) if isinstance(part, list) else (part, home.get(part, ''))
                # the method of the data the part lives in: the longest prefix of its name that is one
                names = [name]
                while '.' in names[-1]:
                    names.append(names[-1].rsplit('.', 1)[0])
                names += sorted(A.get(name, ()))
                for cand in names:
                    if cand in places:
                        for j in places[cand]:
                            owners[j].append(p)
                        break
                parts.append(type_index[name] if name in type_index else [name.split('.')[-1], pfile])
            d['fg'].append([g['kind'], g['name'].split('.')[-1], g['file'], g['line'], len(g['parts']), sorted(owners.items()), parts])
    if args.own in PJ.get('signs', {}):
        d['pj']['signs'] = PJ['signs'][args.own]
    # When the existing output has exactly the same non-matrix fields, keep its
    # projection too: an unchanged PHP map stays byte-for-byte the same.
    for path in (args.out, os.path.join(here, 'logic.json')):
        if not path or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding='utf-8') as fh:
                old = json.load(fh)
        except (OSError, ValueError):
            continue
        if (set(old) == set(d)
                and all(old.get(k) == d.get(k) for k in d if k not in ('sb', 'B', 'P'))):
            d['sb'], d['B'], d['P'] = old['sb'], old['B'], old['P']
            break
    s = json.dumps(d, ensure_ascii=False, separators=(',', ':'))
    with open(args.out, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print(len(I), len(h), len(cls), len(s), 'cyrillic in words:',
          len(re.findall('[\\u0430-\\u044f\\u0451]', json.dumps([d['cat'], d['pj'], d['r'], d['adds'],
                                                [m[2] for m in M]], ensure_ascii=False))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
