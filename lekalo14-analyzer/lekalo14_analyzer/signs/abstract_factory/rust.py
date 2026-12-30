"""Abstract factory: one trait of this project makes two or more kinds of objects, and two or more types answer for it.

Every method the trait demands gives an object back (not a number, not text, not nothing), and the methods name
different kinds. Two or more types of the project write the trait, each making two or more objects of its own:
no class may be made by two of them, because then they are not two families of products.
"""
from ...trees.rust_signs import (CONTAINERS, EVERYDAY, MAPS, PLAIN, add, given_back, head, kept, text, type_args,
                                walk)



class AbstractFactorySign:
    def __init__(self):
        self.contracts = {}  # trait record -> {method: the kind it gives back}
        self.makers = {}  # record -> {method: [made kind, line]}

    # ---- read: one file at a time ----

    def read(self, signs, source):
        for name, info in signs.traits.items():
            if info.source is not source or info.word in EVERYDAY or not info.required:
                continue
            kinds, every = {}, True
            for method, node in info.required.items():
                answer = answer_kind(node.child_by_field_name('return_type'))
                if answer is None or answer[0] == 'fn':
                    every = False  # a method that gives plain data, or nothing, makes no product
                    break
                kinds[method] = answer[1] or 'fn'
            if every and len(kinds) >= 2 and len({tail_sign(one) for one in kinds.values()}) >= 2:
                self.contracts[name] = kinds
        for impl in signs.file_impls.get(source, []):
            if impl.trait_full not in self.contracts or impl.record not in signs.language.records:
                continue
            kinds = self.contracts[impl.trait_full]
            for function in impl.functions:
                method = signs.own(function)
                if method not in kinds:
                    continue
                made_here = self.makes(signs, function, impl)
                if made_here is not None:
                    self.makers.setdefault(impl.record, {})[method] = made_here

    def makes(self, signs, function, impl):
        """(the kind made, its line) when the body gives back an object made here."""
        body = signs.body(function)
        if body is None:
            return None
        bound = {}
        for one in walk(body):
            if one.type == 'let_declaration':
                target, value = one.child_by_field_name('pattern'), one.child_by_field_name('value')
                if target is not None and target.type == 'identifier':
                    bound[text(target)] = value
        for value in given_back(body):
            node = value.child_by_field_name('value') or value
            word = self.made_kind(signs, node, impl)
            if word is not None:
                return word, node.start_point.row + 1
            if node.type == 'identifier' and text(node) in bound:
                word = self.made_kind(signs, bound[text(node)], impl)
                if word is not None:
                    return word, bound[text(node)].start_point.row + 1
        return None

    def made_kind(self, signs, node, impl):
        """The kind an expression makes: a construction, a box of one, or a call the project declares to give it."""
        word = signs.maker(node, impl.source, impl.space)
        return plain_name(word) if word else None

    # ---- join: all files are known ----

    def join(self, signs, records):
        for trait_full, kinds in self.contracts.items():
            if trait_full not in records:
                continue
            makers, given = {}, []
            for record in sorted(signs.below(trait_full)):
                written = {one: two for one, two in self.makers.get(record, {}).items() if one in kinds}
                if len(written) < 2:
                    continue  # this type makes fewer objects than the contract demands
                makers[record] = written
                given += [tail_sign(two[0]) for two in written.values()]
            if len(makers) < 2 or len(set(given)) < 2 * len(makers):
                continue  # each implementation must bring its own classes
            line = min(two[1] for one in makers.values() for two in one.values())
            add(records[trait_full], 'abstract_factory', trait_full, records[trait_full]['file'], line,
                [trait_full] + sorted(makers))


def answer_kind(node):
    """What a demanded method gives back: the object inside a Result or an Option counts too."""
    while node is not None and head(node) in ('Result', 'Option'):
        args = type_args(node)
        node = args[0] if args else None
    return kept(node)


def plain_name(word):
    """A product type of this project: not a container, not plain data."""
    last = (word or '').split('.')[-1]
    return last if last and last not in CONTAINERS | MAPS | PLAIN | {'Option', 'Result'} else None


def tail_sign(word):
    """The last name of a product type: gui.Button -> Button."""
    return (word or '').split('.')[-1]


SIGN = AbstractFactorySign
