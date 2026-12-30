"""Proves the factory_method sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_factory_method(tmp_path):
    kids = ''.join('class K%d : Top { public Item Make() { return new Item%d(); } }\n' % (i, i) for i in range(3))
    assert groups(tmp_path, 'cs', 'abstract class Top { public abstract Item Make(); public void Run() { Make().Go(); } }\n' + kids) == {('factory_method', 'Top::Make', 3)}


def test_csharp_factory_method_needs_children_that_create(tmp_path):
    kids = ''.join('class K%d : Top { public Item Make() { return null; } }\n' % i for i in range(3))
    assert not groups(tmp_path, 'cs', 'abstract class Top { public abstract Item Make(); public void Run() { Make().Go(); } }\n' + kids)
