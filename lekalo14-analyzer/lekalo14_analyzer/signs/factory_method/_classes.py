"""Factory Method for Java and C#: a method the parent has and calls itself, and three or more children create the object in."""
from ...trees.class_signs import CREATES, bare, calls, steps_of, text, value_of, walk
from ._join import join_factory_methods


class FactoryMethodSign:
    def __init__(self):
        self.methods = {}  # class -> method -> {'creates': bool, 'called': line}

    def read(self, signs, one, source, space):
        if signs.language.types_of.get(one.node.type) == 'interface':
            return
        own = self.methods.setdefault(one.name, {})
        for function in one.functions:
            if function in one.creates:
                continue
            steps = steps_of(function)
            facts = own.setdefault(text(function.child_by_field_name('name')), {})
            facts['creates'] = facts.get('creates', True) and self.only_creates(steps)
            for step in steps:
                for call in calls(step):
                    if call.on_itself:
                        own.setdefault(call.name, {}).setdefault('called', call.node.start_point.row + 1)

    @staticmethod
    def only_creates(steps):
        made, gives = {}, []
        for step in steps:
            for one in walk(step):
                if one.type == 'variable_declarator':
                    value = value_of(one)
                    made[text(one.child_by_field_name('name'))] = value is not None and value.type in CREATES
                elif one.type == 'assignment_expression' and one.child_by_field_name('left').type == 'identifier':
                    made[text(one.child_by_field_name('left'))] = False
                elif one.type == 'return_statement':
                    gives.append(bare(one.named_children[0]) if one.named_children else None)
        if len(steps) == 1 and steps[0].type in CREATES:  # => new Product()
            return True
        return bool(gives) and all(one is not None and (one.type in CREATES or made.get(text(one), False)) for one in gives)

    def join(self, signs, types, records):
        join_factory_methods(self.methods, types)


SIGN = FactoryMethodSign
