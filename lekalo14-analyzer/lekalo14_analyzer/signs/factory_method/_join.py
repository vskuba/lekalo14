"""Proves Factory Method when all classes are known, the same for the languages whose signs are written in Python."""
from ...sign_groups import add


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
