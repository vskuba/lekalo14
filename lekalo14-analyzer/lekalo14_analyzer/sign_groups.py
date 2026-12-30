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


def join_one_class(found, types, only=None):
    """Rows (kind, class, type it must be or None, file, line, methods passed on): one group for all classes of a type.

    `only` keeps the groups of one kind: the proof may turn a row of a wrapper into a proxy, so a sign gives all rows
    and takes its own kind.
    """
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
        if only not in (None, kind):
            continue
        name, rel, line = rows[0]
        parts = {one[0] for one in rows}
        if kind in WITH_HEIRS:  # heirs of a wrapper wrap too
            parts |= {heir for one in rows for heir in types.below(one[0])}
        add(types.all[name], kind, of_type, rel, line, parts)


def join_loops(loops, types):
    """Rows (kind, type of the parts, file, line, class with the loop): the parts are all heirs of the type, at least three."""
    for kind, of_type, rel, line, owner in dict.fromkeys(loops):
        if types.all.get(of_type, {}).get('kind') in ('interface', 'abstract'):
            parts = [one for one in types.below(of_type) if one != owner]
            # an owner of the same type is a composite, it does not choose
            if len(parts) >= 3 and of_type not in types.above(owner):
                add(types.all[owner], kind, of_type, rel, line, parts)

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


