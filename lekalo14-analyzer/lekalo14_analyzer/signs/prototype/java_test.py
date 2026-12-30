"""Proves the prototype sign on small Java sources."""


def test_java_a_copy_method_asked_from_a_kept_object_is_prototype(tmp_path, groups):
    assert groups(tmp_path, '''class Sample { public Sample copy() { return new Sample(this); } }
        class Registry { private final Map<String, Sample> samples = new HashMap<>(); public Sample take(String key) { return samples.get(key).copy(); } }''') == {
        ('prototype', 'Sample::copy', 1)}
    assert groups(tmp_path, '''class Shape implements Cloneable { public Shape clone() { return (Shape) super.clone(); } }
        class Registry { private final Shape kept; Registry(Shape kept) { this.kept = kept; } public Shape get() { return kept.clone(); } }''') == {
        ('prototype', 'Shape::clone', 1)}
    assert not groups(tmp_path, '''class Value implements Cloneable { private int x;
        public Value withX(int x) { Value copy = (Value) super.clone(); copy.x = x; return copy; } }
        class Registry { private final Value kept; Registry(Value kept) { this.kept = kept; } public Value make() { return kept.withX(2); } }''')


def test_java_a_copy_named_snapshot_or_memento_is_not_a_prototype(tmp_path, groups):
    for name in ('snapshot', 'memento'):
        assert not groups(tmp_path, f'''class Sample {{ public Sample {name}() {{ return new Sample(this); }} }}
            class Registry {{ private final Sample kept; Registry(Sample kept) {{ this.kept = kept; }}
                public Sample take() {{ return kept.{name}(); }} }}''')
