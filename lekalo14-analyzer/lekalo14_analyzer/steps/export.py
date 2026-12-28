"""Facts of the code -> logic.json for the map: names come from the code itself, nothing is written by hand."""
import argparse, json, re, math, collections, base64, os, sys
import numpy as np
from dataclasses import dataclass, field
from typing import Any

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


def rules_without_guesses(rules, signs):
    """The rules by shape, without those for a pattern the language finds by an exact sign.

    A rule about a framework's own class stays: extending that class is a fact, not a guess. So does a rule marked
    `whole`: the shape it asks for is the whole pattern, the sign only knows one more way to choose from it.
    """
    exact = {one['kind'] for one in signs}
    return [one for one in rules if one.get('contract') == 'external' or one.get('whole') or one['kind'] not in exact]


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
    'null_object': {'contract': 'AbstractObject', 'variant': 'NullObject', 'other': 'RealObject'},
    # one participant: the catalogue calls it by the name of the pattern
    'repository': {'variant': 'Repository'},
    'data_transfer_object': {'variant': 'DataTransferObject'},
    'domain_model': {'variant': 'DomainModel'},
    'active_record': {'variant': 'ActiveRecord'},
    'page_controller': {'variant': 'PageController'},
    'gateway': {'variant': 'Gateway'},
    'plugin': {'variant': 'Plugin'},
    'service_layer': {'variant': 'ServiceLayer'},
    'layers': {'variant': 'Layer'},
}
ROLE=dict(specification='one rule that says whether a thing fits, apart from the others',decorator='adds something to an object by wrapping it',chain_of_responsibility='goes along the handlers until one takes it',proxy='stands before an object and decides about access to it',composite='many objects act as one',iterator='walks through the items without showing how they are kept',singleton='only one such object exists',visitor='an operation comes to the objects from outside',prototype='creates a new object by copying an existing one',state='the behaviour follows the state, and the state can change',factory_method='a parent asks its children to create the object',pipes_and_filters='one result goes through many steps, one after another',adapter='turns a foreign interface into ours',template_method='one order of steps, single steps differ',builder='assembles a complex request part by part',abstract_factory='creates the objects without naming their classes',plugin='a setting, not code, chooses the class',strategy='several ways to do one thing, any can be taken',repository='one place to read and write data',page_controller='one handler for one address',data_transfer_object='an object that only carries data between parts',domain_model='data together with its rules',active_record='an object is a row of a table and saves itself',message_dispatcher='takes messages and hands them to handlers',command='an action made an object of its own',gateway='hides an outside system behind one entrance',service_layer='the operations of the application in one layer',layers='layers, each uses only the one below',observer='learns of an event and answers it',provider='gives data to every part below it, without handing it through each one',module='keeps its own things private and gives out only the chosen ones',registry='a known place where other objects are found by a name',lazy_load='makes a thing only when it is first asked for',null_object='does nothing where nothing has to be done, so nobody has to ask')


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


@dataclass
class ExportRun:
    """The inputs and the parts built from them for one export run."""
    args: Any
    items: list = field(default_factory=list)
    catalog: dict = field(default_factory=dict)
    patterns: dict = field(default_factory=dict)
    ids: list = field(default_factory=list)
    classes: list = field(default_factory=list)
    class_index: dict = field(default_factory=dict)
    contracts: list = field(default_factory=list)
    contract_index: dict = field(default_factory=dict)
    files: list = field(default_factory=list)
    providers: list = field(default_factory=list)
    dim: int = 56
    matrix_B: Any = None
    matrix_P: Any = None
    scale: float = 0.0
    class_rows: list = field(default_factory=list)
    method_rows: list = field(default_factory=list)
    highlights: list = field(default_factory=list)
    word_index: list = field(default_factory=list)


def load_model(args):
    """Load the facts of the project into the model module."""
    from . import model
    model.load(facts=args.facts, root=args.root, provider_rule=args.provider,
               exclude=model.parse_exclude(args.exclude))


def load_items(args):
    """Read the items written by items.py."""
    with open(args.items, encoding='utf-8') as fh:
        return json.load(fh)


def set_title_words(args, items):
    """Set the words left out of titles and the name helpers for the language."""
    global IGNORE, TITLE_METHODS, STOP, head
    IGNORE = {x.strip().lower() for x in args.ignore_words.split(',') if x.strip()}
    TITLE_METHODS = {x.strip() for x in args.title_methods.split(',') if x.strip()}
    STOP = STOP | IGNORE
    if args.own != 'php':
        # The package's own name is not a topic: drop its first segment from
        # the words a group name can be built from.
        roots = collections.Counter(i['c'].split('.')[0] for i in items if '.' in i['c'])
        if roots and roots.most_common(1)[0][1] > len(items) / 2:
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
    return titled


def load_catalog_and_patterns(args):
    """Read the criteria catalog and the patterns, dropping guesses with an exact sign."""
    with open(args.catalog, encoding='utf-8') as fh:
        catalog = json.load(fh)
    with open(args.patterns, encoding='utf-8') as fh:
        patterns = json.load(fh)
    patterns['single'] = rules_without_guesses(patterns['single'], patterns.get('signs', {}).get(args.own, []))
    return catalog, patterns, [x['id'] for x in catalog['list']]


def build_indexes(items):
    """The sorted class and contract lists with their index maps."""
    from . import model
    cls = sorted({i['c'] for i in items})
    ci = {c: j for j, c in enumerate(cls)}
    ct = sorted({a for c in cls for a in model.A[c] | {c} if a in model.IMPL and len(model.IMPL[a]) >= 3})
    ti = {a: j for j, a in enumerate(ct)}
    return cls, ci, ct, ti


def apply_legacy(run):
    """Restore the class order of an existing output, if one matches the classes."""
    old_rows, old_con = legacy_order([run.args.out, os.path.join(HERE, 'logic.json')],
                                     run.classes, run.contracts)
    if old_con:
        for i in run.items:
            if i['c'] in old_con and old_con[i['c']] is not None:
                i['con'] = old_con[i['c']]
    return old_rows


def item_features(i):
    """The feature weights of one item: role, path, method, class and words."""
    from . import model
    f = collections.Counter()
    role = i['con'] or i['rep']
    f['R:' + (role or 'own:' + i['s'])] = 2.2
    f['Q:' + model.key(role or i['s'])] = 1.5
    pa = [p for p in i['f'].split('/')[:-1] if p != i['prov']][:4]
    for d in range(1, len(pa) + 1):
        f['A:' + '/'.join(pa[:d])] = .8
    f['M:' + i['m']] = 1.3
    f['C:' + i['c']] = 1.0
    for w in sorted({x.lower() for x in tok(i['m']) + tok(i['s'])} - STOP - IGNORE):
        f['W:' + w] += .6
    return f


def build_feature_rows(items):
    """The feature weights of every item, in the order of the items."""
    return [item_features(i) for i in items]


def vocabulary(rows):
    """The vocabulary of features seen more than once, with document counts."""
    df = collections.Counter(k for f in rows for k in f)
    vocab = {k: j for j, k in enumerate(k for k, v in df.items() if v > 1)}
    return vocab, df


def build_matrix(run, rows, vocab, df):
    """The weighted feature matrix with the normalised criterion counts."""
    n0 = len(vocab)
    X = np.zeros((len(run.items), n0 + len(run.ids)), dtype=np.float32)
    for r, f in enumerate(rows):
        for k, v in f.items():
            if k in vocab:
                X[r, vocab[k]] = v * (1 if k[0] in 'RAQ' else min(1.3, .35 + .14 * math.log(len(run.items) / df[k])))
        h = collections.Counter(k for k, _, _ in run.items[r]['h'])
        s = math.sqrt(sum(v * v for v in h.values())) or 1
        for k, v in h.items():
            X[r, n0 + run.ids.index(k)] = v / s
    return X


def reduce_matrix(run, X, n0):
    """The strongest directions of the matrix, by a seeded random start and three passes."""
    DIM = run.dim
    Q = np.random.default_rng(14).standard_normal((X.shape[1], DIM + 24), dtype=np.float32)
    for _ in range(3):
        Q = np.linalg.qr(X.T @ (X @ Q))[0]
    w, U = np.linalg.eigh((lambda Y: Y.T @ Y)(X @ Q))
    U = Q @ U[:, ::-1][:, :DIM]
    print('kept', round(float(((X @ U) ** 2).sum() / (X ** 2).sum()), 3), X.shape)
    B = X[:, :n0] @ U[:n0]
    P = U[n0:]
    sb = float(np.abs(B).max() / 127)
    return B, P, sb


def encode_matrix(M, s):
    """A matrix as base64 text, clipped to signed bytes."""
    return base64.b64encode(np.clip(np.round(M / s), -127, 127).astype(np.int8).tobytes()).decode()


def collect_files_and_providers(run):
    """The sorted files and providers of the classes."""
    from . import model
    providers = sorted({model.N[c]['prov'] for c in run.classes if model.N[c]['prov']})
    files = sorted({model.N[c]['file'] for c in run.classes})
    return providers, files


def contract_form_fits(rule, form, o):
    """Whether a rule's contract form fits the contract, or any contract."""
    t = rule.get('contract')
    return bool(t) and (t == form or (t == 'any' and o))


def contract_skips(o, m, a):
    """Whether a contract has no methods to judge or is an exception type."""
    from . import model
    return bool(o and not m or o and 'Exception' in model.SH(a))


def single_contract_matches(rule, a, o, form, methods):
    """Whether one single rule fits a contract by form, name and methods."""
    if not contract_form_fits(rule, form, o):
        return False
    if 'names' in rule and not any(a.endswith(z) for z in rule['names']):
        return False
    if 'methods_all' in rule and not all(re.search(rule['methods_all'], z) for z in methods):
        return False
    if 'methods_any' in rule and not any(re.search(rule['methods_any'], z) for z in methods):
        return False
    return True


def contract_row(run, a):
    """One contract row: shape, number of implementations and matching rules."""
    from . import model
    o = model.N.get(a)
    form = 'external' if o is None else 'interface' if o['kind'] == 'interface' else 'abstract'
    m = [x for x in (o['methods'] if o else []) if x != '__construct']
    r = []
    if not contract_skips(o, m, a):
        for j, x in enumerate(run.patterns['single']):
            if single_contract_matches(x, a, o, form, m):
                r.append(j)
    return [model.SH(a), len(model.IMPL[a]), r, head(model.SH(a)) if o else '', model.key(a)]


def class_row(run, c):
    """One class row for the map, with its contract rules and order."""
    from . import model
    o = model.N[c]
    r = [j for j, x in enumerate(run.patterns['single'])
         if 'contract' not in x and (re.search(x['class'], c) if 'class' in x
                                     else any(re.search(x['has_method'], m) for m in o['methods']))]
    order = sorted(run.contract_index[a] for a in model.A[c] | {c} if a in run.contract_index)
    row = [model.SH(c), run.files.index(o['file']), run.providers.index(o['prov']) if o['prov'] else -1,
           1 if o['kind'] == 'interface' else 0, 1 if o['new'] else 0, order, r,
           o['rep'] or '', run.contract_index.get(o['con'], -1) if o['con'] else -1, head(model.SH(c)),
           sorted({run.class_index[u] for u in o['uses'] if u in run.class_index}
                  | {-1 - run.contract_index[u] for u in o['uses'] if u in run.contract_index})]
    if run.args.own != 'php':
        row.append(o['kind'])
    return row


def build_class_rows(run, old_rows):
    """The class rows, with the order of an existing output restored where it matches."""
    rows = [class_row(run, c) for c in run.classes]
    for idx, row in enumerate(rows):
        if idx in old_rows:
            row[5], row[8] = old_rows[idx]
    return rows


def build_method_rows(run, titled):
    """The method rows and the highlights of the items, in item order."""
    ob = {}
    M = []
    h = []
    for j, i in enumerate(run.items):
        o = sorted({x.lower() for x in tok(i['s']) + tok(i['m']) if len(x) > 2} - STOP - IGNORE)
        M.append([run.class_index[i['c']], i['m'], titled(i['m'], i['s']),
                  [ob.setdefault(x, len(ob)) for x in o]])
        for k, l, s in sorted(i['h'], key=lambda z: z[1]):
            h.append([j, run.ids.index(k), l, s[:90]])
    return M, h, list(ob)


def build_output(run):
    """Assemble the output document from the built parts."""
    adds = {k: dict(v) for k, v in run.catalog['adds'].items()}
    d = dict(cat=[[x['id'], T[x['id']][0], x['group'], T[x['id']][1], x['langs'], x['adds']]
                  for x in run.catalog['list']],
             langs=run.catalog['langs'], sets=run.catalog['sets'], adds=adds,
             found=[x.strip() for x in run.args.found.split(',') if x.strip()],
             own=run.args.own, dim=run.dim, sb=run.scale, B=encode_matrix(run.matrix_B, run.scale),
             P=[[round(float(z), 4) for z in r] for r in run.matrix_P],
             cls=run.class_rows, ct=[contract_row(run, a) for a in run.contracts],
             prov=run.providers, files=run.files,
             ob=run.word_index, m=run.method_rows, h=run.highlights,
             pj=dict(share=run.patterns['share'], near=run.patterns['near'], files=run.patterns['files'],
                     single=[{**{k: v for k, v in x.items()
                                 if k in ('kind', 'new_share', 'providers', 'logic', 'contract')},
                              'say': x['say']} for x in run.patterns['single']],
                     composite=run.patterns['composite'],
                     repeat={**run.patterns['repeat'],
                             'say': 'classes of different providers share a name but no contract'}),
             r=ROLE, pw=PARTS)
    if run.args.own in run.patterns.get('signs', {}):
        d['pj']['signs'] = run.patterns['signs'][run.args.own]
    return d


def part_home():
    """The file of every class and of every method, by its full name: a part of a pattern may hold no logic at all."""
    from . import model
    homes = {one['name']: one['file'] for one in model.D if one['kind'] != 'module'}
    return homes | {one['name'] + '.' + fn if one['name'] else fn: one['file'] for one in model.D for fn in one['methods']}


def item_places(run):
    """Which items live under each class and class-and-method name."""
    places = collections.defaultdict(list)
    for j, i in enumerate(run.items):
        places[i['c'] + '.' + i['m']].append(j)
        places[i['c']].append(j)
    return places


def resolve_group_part(part, places, home, type_index):
    """The owners of one group part and its entry in the output."""
    from . import model
    name, pfile = (part[0], part[1]) if isinstance(part, list) else (part, home.get(part, ''))
    names = [name]
    while '.' in names[-1]:
        names.append(names[-1].rsplit('.', 1)[0])
    names += sorted(model.A.get(name, ()))
    indices = []
    for cand in names:
        if cand in places:
            indices = places[cand]
            break
    return indices, type_index[name] if name in type_index else [name.split('.')[-1], pfile]


def add_found_groups(d, run, type_index):
    """Add the found pattern groups, if the facts hold any."""
    from . import model
    found = [g for one in model.D for g in one.get('groups', ())]
    if not found:
        return
    home = part_home()
    places = item_places(run)
    d['fg'] = []
    for g in found:
        owners = collections.defaultdict(list)
        parts = []
        for p, part in enumerate(g['parts']):
            indices, entry = resolve_group_part(part, places, home, type_index)
            for j in indices:
                owners[j].append(p)
            parts.append(entry)
        d['fg'].append([g['kind'], g['name'].split('.')[-1], g['file'], g['line'], len(g['parts']),
                        sorted(owners.items()), parts])


def add_type_paths(d, run):
    """Add every type with its project parents, for the drawing of a found pattern."""
    from . import model
    known = {one['name']: one for one in model.D}
    types = list(run.classes) + sorted({one['name'] for one in model.D
                                        if any(p in known for p in one['ext'] + one['impl'])} - set(run.classes))
    type_index = {c: i for i, c in enumerate(types)}
    tp = []
    for c in types:  # grows while it is read: parents come after their children
        parents = [p for p in known[c]['ext'] + known[c]['impl'] if p in known and p != c] if c in known else []
        for p in parents:
            if p not in type_index:
                type_index[p] = len(types)
                types.append(p)
        path = known[c]['file'] if c in known else ''
        tp.append([model.SH(c), run.files.index(path) if path in run.files else path,
                   known[c]['kind'] if c in known else '', sorted({type_index[p] for p in parents})])
    d['tp'] = tp
    return type_index


def keep_existing_projection(d, run):
    """Keep the projection of an existing output with the same other fields."""
    for path in (run.args.out, os.path.join(HERE, 'logic.json')):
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


def write_and_report(run, d):
    """Write the output document and report what was written."""
    s = json.dumps(d, ensure_ascii=False, separators=(',', ':'))
    with open(run.args.out, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print(len(run.items), len(run.highlights), len(run.classes), len(s), 'cyrillic in words:',
          len(re.findall('[\\u0430-\\u044f\\u0451]', json.dumps([d['cat'], d['pj'], d['r'], d['adds'],
                                                [m[2] for m in run.method_rows]], ensure_ascii=False))))
    return 0


def main(argv=None):
    args = parser().parse_args(argv)
    load_model(args)
    items = load_items(args)
    titled = set_title_words(args, items)
    catalog, patterns, ids = load_catalog_and_patterns(args)
    run = ExportRun(args=args, items=items, catalog=catalog, patterns=patterns, ids=ids)
    run.classes, run.class_index, run.contracts, run.contract_index = build_indexes(items)
    old_rows = apply_legacy(run)
    rows = build_feature_rows(items)
    vocab, df = vocabulary(rows)
    X = build_matrix(run, rows, vocab, df)
    run.matrix_B, run.matrix_P, run.scale = reduce_matrix(run, X, len(vocab))
    run.providers, run.files = collect_files_and_providers(run)
    run.class_rows = build_class_rows(run, old_rows)
    run.method_rows, run.highlights, run.word_index = build_method_rows(run, titled)
    d = build_output(run)
    type_index = add_type_paths(d, run)
    add_found_groups(d, run, type_index)
    keep_existing_projection(d, run)
    return write_and_report(run, d)


if __name__ == '__main__':
    sys.exit(main())
