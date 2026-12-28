"""Joins the signs of design patterns into groups, the same for every language whose reader is written in Python.

A reader sees one class at a time; only here all classes are known, so a sign can be proved: the class is of the type it
wraps, the parent has the method. A record gets `groups`, each {kind, name, file, line, parts}.
"""
WITH_HEIRS = ('decorator', 'chain_of_responsibility')


class Types:
    """All classes of the project with their parents and heirs."""

    def __init__(self, records):
        self.all = {one['name']: one for one in records if one['kind'] != 'module'}
        self.children = {}
        for one in self.all.values():
            for parent in one['ext'] + one['impl']:
                self.children.setdefault(parent, []).append(one['name'])

    def above(self, name):
        found, queue = [], [name]
        while queue:
            one = self.all.get(queue.pop(), {})
            for parent in one.get('ext', []) + one.get('impl', []):
                if parent not in found:
                    found.append(parent)
                    queue.append(parent)
        return found

    def below(self, name):
        """The heirs one can create."""
        found, seen, queue = [], {name}, [name]
        while queue:
            for child in self.children.get(queue.pop(), ()):
                if child not in seen:
                    seen.add(child)
                    queue.append(child)
                    if self.all[child]['kind'] == 'class':
                        found.append(child)
        return found

    def methods(self, name):
        return {one for one in self.all.get(name, {}).get('methods', ()) if not one.startswith('__')}


def add(record, kind, name, file, line, parts):
    record.setdefault('groups', []).append({'kind': kind, 'name': name, 'file': file, 'line': line, 'parts': sorted(set(parts))})


def join_one_class(found, types):
    """Rows (kind, class, type it must be or None, file, line, methods passed on): one group for all classes of a type."""
    groups = {}
    for kind, name, of_type, rel, line, same in found:
        if name not in types.all:
            continue
        above = types.above(name)
        if of_type == name and kind == 'composite':
            if not types.below(name):
                continue
        elif of_type == name:  # links of one class: the heirs do the work, the parent passes it on
            if sum(1 for one in types.below(name) if same & types.methods(one)) < 2:
                continue
        elif of_type is not None and of_type not in above:
            # a proxy may hold the real class: both are of one type then
            both = [one for one in types.above(of_type) if one in above and same & types.methods(one)] if kind != 'decorator' else []
            if not both:
                continue
            kind, of_type = kind if kind == 'composite' else 'proxy', both[0]
        can = types.methods(of_type)
        if of_type not in (None, name) and same and 2 * len(same & can) < len(can):
            continue  # one shared name is a question to a parent in a tree
        if of_type is None and kind in ('visitor', 'chain_of_responsibility'):
            shared = [one for one in above if one not in types.all or same & types.methods(one)]
            if not shared and kind != 'visitor':
                continue
            of_type = shared[-1] if shared else name  # the farthest parent names them all
        groups.setdefault((kind, of_type or name), []).append((name, rel, line))
    for (kind, of_type), rows in groups.items():
        name, rel, line = rows[0]
        parts = {one[0] for one in rows}
        if kind in WITH_HEIRS:  # heirs of a wrapper wrap too
            parts |= {heir for one in rows for heir in types.below(one[0])}
        add(types.all[name], kind, of_type, rel, line, parts)


def join_factory_methods(methods, types):
    """A method the parent has and calls itself, and three or more children create the object in."""
    children = {}
    for name, own in methods.items():
        for method, facts in own.items():
            if facts.get('creates'):
                for parent in types.above(name):
                    asked = methods.get(parent, {}).get(method, {})
                    if parent in types.all and 'called' in asked and 'creates' in asked:
                        children.setdefault((parent, method), []).append(name)
    for (parent, method), parts in sorted(children.items()):
        if len(parts) >= 3:
            home = types.all[parent]
            add(home, 'factory_method', parent + '::' + method, home['file'], methods[parent][method]['called'], parts)


def join_loops(loops, types):
    """Rows (kind, type of the parts, file, line, class with the loop): the parts are all heirs of the type, at least three."""
    for kind, of_type, rel, line, owner in dict.fromkeys(loops):
        if types.all.get(of_type, {}).get('kind') in ('interface', 'abstract'):
            parts = [one for one in types.below(of_type) if one != owner]
            # an owner of the same type is a composite, it does not choose
            if len(parts) >= 3 and of_type not in types.above(owner):
                add(types.all[owner], kind, of_type, rel, line, parts)

def own_field(setters, context, method):
    return setters.get(context, {}).get(method)


def join_states(contexts, writes, setters, setter_calls, types, callers=None, ctors=None):
    """Rows (context, family, field, file, line): a context calls its field and the field really changes.

    writes: (writer, target or None, field, assigned class, file, line, writing method).
    setters: {context: {method: field}}; setter_calls: (writer, target or None, method, assigned class, file, line,
    calling method). callers: {class: {method: {calling methods}}}; ctors: {class: {constructor names}}.

    The field changes only when (a) a class of the family itself puts another member of the family into the
    context, or (b) at least two different live methods of the context put different members of the family
    into the field. Several assignments in one method, or in branches of one if/switch, are one choice.
    """
    groups = {}
    for context, family, field, rel, line in contexts:
        if context not in types.all or family not in types.all:
            continue
        ctor_names = (ctors or {}).get(context, set())

        def live(method):
            """A writing method counts unless it is a constructor or only constructors call it."""
            if method in ctor_names:
                return False
            srcs = (callers or {}).get(context, {}).get(method)
            return not srcs or not srcs <= ctor_names

        for candidate in [family] + types.above(family):
            if candidate not in types.all:
                continue
            parts = [one for one in types.below(candidate) if one != context]
            if len(parts) < 3:
                continue
            family_set = set(parts)
            chosen = None
            for writer, target, name, assigned, wrel, wline, _caller in writes:
                if name == field and assigned in family_set and assigned not in (family, candidate) \
                        and writer in family_set and assigned != writer and target in (context, None):
                    chosen = (wrel, wline)
                    break
            if chosen is None:
                for writer, target, method, assigned, wrel, wline, _caller in setter_calls:
                    if assigned in family_set and assigned not in (family, candidate) \
                            and own_field(setters, context, method) == field \
                            and writer in family_set and assigned != writer and target in (context, None):
                        chosen = (wrel, wline)
                        break
            if chosen is None:
                by_method = {}
                for writer, target, name, assigned, wrel, wline, caller in writes:
                    if writer == context and target == context and name == field and assigned in family_set \
                            and assigned not in (family, candidate) and live(caller):
                        by_method.setdefault(caller, set()).add(assigned)
                for writer, target, method, assigned, wrel, wline, caller in setter_calls:
                    if writer == context and target == context and own_field(setters, context, method) == field \
                            and assigned in family_set and assigned not in (family, candidate) and live(caller):
                        by_method.setdefault(caller, set()).add(assigned)
                if len(by_method) >= 2 and len(set().union(*by_method.values())) >= 2:
                    for writer, target, name, assigned, wrel, wline, caller in writes:
                        if writer == context and target == context and name == field and caller in by_method:
                            chosen = (wrel, wline)
                            break
                    if chosen is None:
                        for writer, target, method, assigned, wrel, wline, caller in setter_calls:
                            if writer == context and target == context and caller in by_method:
                                chosen = (wrel, wline)
                                break
            if chosen is not None:
                groups[context, candidate] = (candidate, chosen[0], chosen[1], parts)
                break
    for (context, family), (name, rel, line, parts) in groups.items():
        add(types.all[context], 'state', name, rel, line, parts)


def join_prototypes(copies, kept_calls, kept_clones, types):
    """Rows (class, method, file, line): a copy method proved by a call on a kept object of its type.

    kept_calls: (method, receiver type, file, line); kept_clones: (receiver type, file, line) for PHP `clone $kept`.
    """
    seen = set()
    for cls, method, rel, line in copies:
        if cls not in types.all or (cls, method) in seen:
            continue
        ok = False
        for call_method, receiver, crel, cline in kept_calls:
            if call_method == method and receiver and (receiver == cls or cls in types.above(receiver)):
                ok = True
                break
        if not ok:
            for receiver, crel, cline in kept_clones:
                if receiver and (receiver == cls or cls in types.above(receiver)):
                    ok = True
                    break
        if ok:
            seen.add((cls, method))
            add(types.all[cls], 'prototype', cls + '::' + method, rel, line, [cls])


def one_name_per_class(records):
    """An active record is no domain model and no repository: its parts leave those groups."""
    rows = {one for record in records for group in record.get('groups', ()) if group['kind'] == 'active_record'
            for one in group['parts']}
    if not rows:
        return
    for record in records:
        if not record.get('groups'):
            continue
        kept = []
        for group in record['groups']:
            if group['kind'] in ('domain_model', 'repository'):
                group['parts'] = sorted(set(group['parts']) - rows)
                if len(group['parts']) < 3:
                    continue
            kept.append(group)
        record['groups'] = kept
