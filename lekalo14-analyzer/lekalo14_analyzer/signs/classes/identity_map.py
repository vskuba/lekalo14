"""Identity map for Java and C#: the key is the parameter itself, plain or through one
conversion; the kept thing is loaded from a store or a mapper when missing, then kept under
that key."""
import re

from ...sign_groups import add
from ...trees.class_signs import (Call, bare, field_type_node, generic_arguments, is_plain_type,
                                  return_type, short_of, walk)
from ...trees.nodes import base, given, text

MAP_TYPES = {'Map', 'Dictionary', 'IDictionary', 'Hashtable', 'SortedMap', 'SortedDictionary',
             'ConcurrentMap', 'ConcurrentDictionary'}
LOAD = re.compile(r'load|fetch|find|query|execute|open|read|get', re.I)


class IdentityMapSign:
    def __init__(self):
        self.found = []  # (owner, file, line)

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) != 'class':
            return
        maps = []
        for field in one.fields:
            node = field_type_node(one, field)
            if node is not None and short_of(base(node)) in MAP_TYPES and len(generic_arguments(node)) >= 2:
                maps.append(field)
        if not maps:
            return
        for function in one.functions:
            if function in one.creates or function.type == 'property_declaration':
                continue
            if is_plain_type(return_type(function)) or return_type(function) == 'void':
                continue
            if self.is_identity(function, one, maps):
                self.found.append((one.name, source.rel, function.start_point.row + 1))
                return

    def is_identity(self, function, one, maps):
        params = dict(given(function.child_by_field_name('parameters')))
        if not params:
            return False
        returns = []
        for node in walk(function):
            if node.type == 'return_statement' and node.named_children:
                returns.append(bare(node.named_children[0]))
        if not returns:
            return False
        # the key names: parameters themselves, plus locals made by one conversion of a parameter
        key_names = set(params)
        locals_ = {}
        for node in walk(function):
            if node.type == 'variable_declarator':
                nm = text(node.child_by_field_name('name'))
                value = node.child_by_field_name('value') or (node.named_children[1] if len(node.named_children) > 1 else None)
                if nm and value is not None:
                    locals_[nm] = value
                    if self.one_conversion(value, params):
                        key_names.add(nm)
            elif node.type == 'assignment_expression':
                left = node.child_by_field_name('left')
                if left is not None and left.type == 'identifier':
                    locals_[text(left)] = node.child_by_field_name('right')
                    if self.one_conversion(node.child_by_field_name('right'), params):
                        key_names.add(text(left))
        for field in maps:
            hit = self.map_shape(function, one, field, params, key_names, locals_)
            if hit:
                return True
        return False

    @staticmethod
    def one_conversion(node, params):
        node = bare(node)
        if node is None:
            return False
        if node.type in ('field_access', 'member_access_expression'):
            obj = node.child_by_field_name('object') or node.child_by_field_name('expression')
            return obj is not None and obj.type == 'identifier' and text(obj) in params
        if node.type in ('method_invocation', 'invocation_expression'):
            call = Call(node)
            if call.object is not None and call.object.type == 'identifier' and text(call.object) in params:
                return True
            return len(call.args) == 1 and call.args[0].type == 'identifier' and text(call.args[0]) in params
        if node.type == 'cast_expression':
            inner = node.child_by_field_name('value') or (node.named_children[-1] if node.named_children else None)
            return inner is not None and inner.type == 'identifier' and text(inner) in params
        return False

    def map_shape(self, function, one, field, params, key_names, locals_):
        look, entry_returns, puts, loads = None, [], [], []
        for node in walk(function):
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if one.held(call.object, set()) != field:
                    continue
                if call.name in ('containsKey', 'ContainsKey', 'TryGetValue', 'TryGet') and call.args \
                        and call.args[0].type == 'identifier' and text(call.args[0]) in key_names:
                    look = node
                elif call.name in ('get', 'Get', 'getOrDefault') and call.args \
                        and call.args[0].type == 'identifier' and text(call.args[0]) in key_names:
                    entry_returns.append(node)
                elif call.name in ('put', 'Put') and len(call.args) >= 2 \
                        and call.args[0].type == 'identifier' and text(call.args[0]) in key_names:
                    puts.append(node)
            elif node.type == 'assignment_expression':
                left = node.child_by_field_name('left')
                if left is not None and left.type == 'element_access_expression' \
                        and one.held(left.child_by_field_name('expression'), set()) == field:
                    key = self.access_key(left)
                    if key is not None and key.type == 'identifier' and text(key) in key_names:
                        puts.append(node)
        if look is None or not puts:
            return False
        # a load of the kept thing between the look and the put
        load_nodes = []
        for node in walk(function):
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if LOAD.search(call.name) and any(a.type == 'identifier' and text(a) in key_names for a in call.args):
                    load_nodes.append(node)
        if not load_nodes:
            return False
        first_put = min(puts, key=lambda n: n.start_byte)
        if not any(look.start_byte < load.start_byte < first_put.start_byte for load in load_nodes):
            return False
        # the method gives back the entry (or the loaded thing) and nothing else
        if not entry_returns and not self.has_out_return(function, field, key_names):
            return False
        return True

    def has_out_return(self, function, field, key_names):
        """C# TryGetValue: a return of the out local after a TryGetValue on the field."""
        for node in walk(function):
            if node.type in ('method_invocation', 'invocation_expression'):
                call = Call(node)
                if call.name == 'TryGetValue' and len(call.args) >= 2:
                    out_text = text(call.args[1])
                    if any(r.type == 'identifier' and out_text.endswith(' ' + text(r))
                           for r in self.return_values(function)):
                        return True
        return False

    @staticmethod
    def return_values(function):
        out = []
        for node in walk(function):
            if node.type == 'return_statement' and node.named_children:
                out.append(bare(node.named_children[0]))
        return out

    @staticmethod
    def access_key(node):
        if node is None or len(node.named_children) < 2:
            return None
        bracket = node.named_children[1]
        if not bracket.named_children:
            return None
        arg = bracket.named_children[-1]
        if arg.type == 'argument' and arg.named_children:
            arg = arg.named_children[-1]
        return bare(arg)

    def join(self, signs, types, records):
        for owner, rel, line in self.found:
            if owner in types.all:
                add(types.all[owner], 'identity_map', owner, rel, line, [owner])


SIGN = IdentityMapSign
