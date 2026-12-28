"""Active Record: an object is a row of a table and saves itself.

The row is a base whose own save writes it (Django, peewee, Tortoise, django-softdelete), or a
declarative row base (SQLAlchemy) whose methods write the class itself. An abstract Meta makes the
class a base for others, not a row.
"""
from ...sign_groups import add

SAVE_BASES = {'django.db.models.Model', 'django.contrib.gis.db.models.Model', 'peewee.Model',
              'tortoise.models.Model', 'django_softdelete.models.SoftDeleteModel'}
ROW_BASES = {'sqlalchemy.orm.DeclarativeBase'}


def short(name):
    return name.rpartition('.')[2]


class Sign:
    """The Active Record sign of Python."""

    def __init__(self):
        self.lines = {}  # class -> its line

    def read(self, reader, tree, module, rel, resolver):
        self.lines.update((full, node.lineno) for node, full in reader.classes)

    def chain(self, record, by_name, by_short):
        """The ancestors of a class, by full name, falling back to the short name once."""
        out, seen, queue = [], set(), list(record.get('ext', []))
        while queue:
            one = queue.pop()
            if one in seen:
                continue
            seen.add(one)
            out.append(one)
            base = by_name.get(one)
            if base is None:
                matches = by_short.get(short(one), [])
                base = matches[0] if len(matches) == 1 else None
            if base:
                queue.extend(base.get('ext', []))
        return out

    def join(self, records, types):
        by_name = {one['name']: one for one in records if one['kind'] != 'module'}
        by_short = {}
        for name in by_name:
            by_short.setdefault(short(name), []).append(name)
        groups = {}
        for record in records:
            if record['kind'] != 'class' or record.get('ar', {}).get('abstract_meta'):
                continue
            base = None
            for one in self.chain(record, by_name, by_short):
                if one in SAVE_BASES:
                    base = one
                    break
                if one in ROW_BASES and record.get('ar', {}).get('self_write'):
                    base = one
                    break
            if base:
                groups.setdefault(base, []).append(record)
        for base, parts in sorted(groups.items()):
            if len(parts) >= 3:
                home = parts[0]
                add(home, 'active_record', base, home['file'], self.lines.get(home['name'], 1),
                    [one['name'] for one in parts])
