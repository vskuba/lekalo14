"""Rules that name an action by the call, the mark or the object made. Each language brings its own."""
import re


def words(text):
    return dict(one.split(':') for one in text.split())


class Rules:
    """Calls by name. `last`: the thing right before the dot, by its name or its type. `chain`: any thing of the chain."""

    def __init__(self, last='', chain='', name='', marks='', made=''):
        self.last, self.chain, self.name, self.marks, self.made = map(self.table, (last, chain, name, marks, made))

    @staticmethod
    def table(text):
        rows = [one.strip().split(' ', 1) for one in text.strip().splitlines() if one.strip()]
        return [(one, re.compile(sign.strip())) for one, sign in rows]


EVERY = Rules(name=r'''
    access (?i:has|is|check|can|require)_?(In)?(?i:permission|access|granted|allowed|role|authority)\w*|AuthorizeAsync
    hide (?i:mask|hide|sanitize|redact)\w*
    status (set|update|change|Set|Update|Change)_?[sS]tatus
    tx (?i:begin_?transaction(async)?|commit(async)?|rollback(async)?)
''')
