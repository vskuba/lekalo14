"""Proves the prototype sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def groups(tmp_path, lang, text):
    (tmp_path / ('a' + scan_tree.LANGUAGES[lang].ending)).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in rows for g in one.get('groups', ())}

def test_csharp_a_copy_named_snapshot_or_save_is_not_a_prototype(tmp_path):
    for name in ('Snapshot', 'Save'):
        assert not groups(tmp_path, 'cs', f'''class Sample {{ public Sample {name}() {{ return new Sample(this); }} }}
            class Registry {{ private readonly Sample _kept; public Registry(Sample kept) {{ _kept = kept; }}
                public Sample Take() {{ return _kept.{name}(); }} }}''')


def test_csharp_a_copy_method_asked_from_a_kept_object_is_prototype(tmp_path):
    assert groups(tmp_path, 'cs', '''class Sample { public Sample Copy() { return new Sample(this); } }
        class Registry { private readonly Dictionary<string, Sample> _samples = new(); public Sample Take(string key) { return _samples[key].Copy(); } }''') == {
        ('prototype', 'Sample::Copy', 1)}
    assert groups(tmp_path, 'cs', '''class Shape : ICloneable { public object Clone() { return MemberwiseClone(); } }
        class Registry { private readonly Shape _kept; public Registry(Shape kept) { _kept = kept; } public object Get() { return _kept.Clone(); } }''') == {
        ('prototype', 'Shape::Clone', 1)}
    assert not groups(tmp_path, 'cs', '''class Value : ICloneable { private int _x;
        public Value WithX(int x) { var copy = (Value)MemberwiseClone(); copy._x = x; return copy; } }
        class Registry { private readonly Value _kept; public Registry(Value kept) { _kept = kept; } public Value Make() { return _kept.WithX(2); } }''')
