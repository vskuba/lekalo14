"""Prototype: a method returns a copy of self, proved by a call on a kept object of its type."""
import ast

from ...signs.prototype._join import join_prototypes
from ...signs_py import own_property


def method_returns_stored_copy(method):
    """Whether the method name says it hands out a stored copy rather than a prototype."""
    return method.name == '__init__' or method.name in ('snapshot', 'save', 'memento')


def signature_is_plain(method):
    """Whether a method takes optional parameters only with defaults, none required after the first."""
    positional = method.args.posonlyargs + method.args.args
    first_default = len(positional) - len(method.args.defaults)
    return not (any(index < first_default for index in range(1, len(positional)))
                or any(one is None for one in method.args.kw_defaults))


def own_attribute(node):
    """Whether an expression reads or writes an own field of self."""
    return any(isinstance(one, ast.Attribute) and own_property(one) is not None for one in ast.walk(node))


def copy_target(func, class_name, resolved):
    """The class a call copies from, when it is self, type(self), self.__class__ or the class name."""
    if (isinstance(func, ast.Call) and isinstance(func.func, ast.Name) and func.func.id == 'type'
            and func.args and isinstance(func.args[0], ast.Name) and func.args[0].id == 'self'):
        return class_name
    if (isinstance(func, ast.Attribute) and func.attr == '__class__'
            and isinstance(func.value, ast.Name) and func.value.id == 'self'):
        return class_name
    if isinstance(func, (ast.Name, ast.Attribute)) and resolved == class_name:
        return class_name
    return None


def uses_own_value(value):
    """Whether an argument is self or reads an own field of self."""
    return (isinstance(value, ast.Name) and value.id == 'self') or own_attribute(value)


def copy_call_uses_own(node):
    """Whether a copy call hands self or an own field to the constructor."""
    return any(uses_own_value(arg) for arg in node.args) or any(own_attribute(kw.value) for kw in node.keywords)


def is_copy_call(node, class_name, resolver):
    """Whether a call makes a copy of self or of the class with an own field or self in its arguments."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    resolved = resolver.resolve_dotted(func) if isinstance(func, (ast.Name, ast.Attribute)) else None
    if (resolved in ('copy.copy', 'copy.deepcopy') and node.args
            and isinstance(node.args[0], ast.Name) and node.args[0].id == 'self'):
        return True
    if copy_target(func, class_name, resolved) is None:
        return False
    return copy_call_uses_own(node)


def root_name(target):
    """The root name a target reads or writes through attributes and subscripts."""
    root = target
    while isinstance(root, (ast.Attribute, ast.Subscript)):
        root = root.value
    return root.id if isinstance(root, ast.Name) else None


def scan_copy_assign(one, copied, mutated, class_name, resolver):
    """Scan assignments for copied locals and changes made through them."""
    for target in one.targets:
        if isinstance(target, ast.Name):
            if is_copy_call(one.value, class_name, resolver):
                copied.add(target.id)
            else:
                copied.discard(target.id)
        else:
            name = root_name(target)
            if name in copied:
                mutated.add(name)


def scan_copy_mutation(one, copied, mutated):
    """Scan an augmented or annotated assignment for a change made through a copied local."""
    name = root_name(one.target)
    if name in copied:
        mutated.add(name)


def copied_and_mutated(method, class_name, resolver):
    """The locals holding a copy of self and the copied locals the method changes."""
    copied = set()
    mutated = set()
    for node in ast.walk(method):
        if isinstance(node, ast.Assign):
            scan_copy_assign(node, copied, mutated, class_name, resolver)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            scan_copy_mutation(node, copied, mutated)
    return copied, mutated


def returns_copy(method, class_name, resolver, copied, mutated):
    """Whether the method returns a copy of self or an unchanged copied local."""
    for node in ast.walk(method):
        if not (isinstance(node, ast.Return) and node.value is not None):
            continue
        if is_copy_call(node.value, class_name, resolver):
            return True
        if isinstance(node.value, ast.Name) and node.value.id in copied and node.value.id not in mutated:
            return True
    return False


def read_copy_method(method, class_name, rel, resolver, fields, params):
    """A method that returns a copy of self, unless it builds a new value by changing the copy."""
    if method_returns_stored_copy(method) or not signature_is_plain(method):
        return None
    copied, mutated = copied_and_mutated(method, class_name, resolver)
    if returns_copy(method, class_name, resolver, copied, mutated):
        return (class_name, method.name, rel, method.lineno)
    return None


class Sign:
    """The Prototype sign of Python."""

    def __init__(self):
        self.copies = []  # (class, method, file, line)
        self.kept_calls = []  # (method, receiver type, file, line)

    def read(self, reader, tree, module, rel, resolver):
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                class_name = module + '.' + node.name if module else node.name
                fields = reader.class_fields.get(class_name, {})
                params = reader.class_params.get(class_name, {})
                for method in node.body:
                    if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    for one in ast.walk(method):
                        if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                            info, kept = reader.kept_receiver_info(one.func.value, class_name, fields, params, resolver, reader.registries)
                            if kept and info[0]:
                                self.kept_calls.append((one.func.attr, info[0], rel, one.lineno))
                    found = read_copy_method(method, class_name, rel, resolver, fields, params)
                    if found:
                        self.copies.append(found)
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    info, kept = reader.kept_receiver_info(call.func.value, '', {}, {}, resolver, reader.registries)
                    if kept and info[0]:
                        self.kept_calls.append((call.func.attr, info[0], rel, call.lineno))

    def join(self, records, types):
        join_prototypes(self.copies, self.kept_calls, [], types)


SIGN = Sign
