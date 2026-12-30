"""Proves State when all classes are known, the same for the languages whose signs are written in Python."""
from ...sign_groups import add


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
