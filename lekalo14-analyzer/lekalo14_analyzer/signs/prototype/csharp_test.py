"""Proves the prototype sign on small C# sources."""


def test_csharp_a_copy_named_snapshot_or_save_is_not_a_prototype(tmp_path, groups):
    for name in ('Snapshot', 'Save'):
        assert not groups(tmp_path, f'''class Sample {{ public Sample {name}() {{ return new Sample(this); }} }}
            class Registry {{ private readonly Sample _kept; public Registry(Sample kept) {{ _kept = kept; }}
                public Sample Take() {{ return _kept.{name}(); }} }}''')


def test_csharp_a_copy_method_asked_from_a_kept_object_is_prototype(tmp_path, groups):
    assert groups(tmp_path, '''class Sample { public Sample Copy() { return new Sample(this); } }
        class Registry { private readonly Dictionary<string, Sample> _samples = new(); public Sample Take(string key) { return _samples[key].Copy(); } }''') == {
        ('prototype', 'Sample::Copy', 1)}
    assert groups(tmp_path, '''class Shape : ICloneable { public object Clone() { return MemberwiseClone(); } }
        class Registry { private readonly Shape _kept; public Registry(Shape kept) { _kept = kept; } public object Get() { return _kept.Clone(); } }''') == {
        ('prototype', 'Shape::Clone', 1)}
    assert not groups(tmp_path, '''class Value : ICloneable { private int _x;
        public Value WithX(int x) { var copy = (Value)MemberwiseClone(); copy._x = x; return copy; } }
        class Registry { private readonly Value _kept; public Registry(Value kept) { _kept = kept; } public Value Make() { return _kept.WithX(2); } }''')
