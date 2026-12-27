"""Proves the builder sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='builder'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


JAVA_BUILDER = '''
public class Builder {
    private String name;
    private int age;
    private String address;
    public Builder setName(String name) { this.name = name; return this; }
    public Builder setAge(int age) { this.age = age; return this; }
    public Builder setAddress(String address) { this.address = address; return this; }
    public Product build() { return new Product(this.name, this.age, this.address); }
}
class Product { Product(String n, int a, String ad) {} }'''


def test_java_fluent_builder(tmp_path):
    assert found(tmp_path, 'java', {'Builder.java': JAVA_BUILDER}) == [
        ('Builder', ['Builder'], 9)]


def test_java_two_setters_or_no_making_are_not_builder(tmp_path):
    text = JAVA_BUILDER.replace('    public Builder setAddress(String address) { this.address = address; return this; }\n', '')
    assert found(tmp_path, 'java', {'Builder.java': text}) == []
    text2 = JAVA_BUILDER.replace('    public Product build() { return new Product(this.name, this.age, this.address); }\n', '')
    assert found(tmp_path, 'java', {'Builder.java': text2}) == []


def test_csharp_memberwise_clone_builder(tmp_path):
    text = '''
public class Builder {
    public string Name { get; set; }
    public int Age { get; set; }
    public string Address { get; set; }
    public Builder WithName(string name) { var copy = MemberwiseClone(); copy.Name = name; return copy; }
    public Builder WithAge(int age) { var copy = MemberwiseClone(); copy.Age = age; return copy; }
    public Builder WithAddress(string address) { var copy = MemberwiseClone(); copy.Address = address; return copy; }
    public Product Build() { return new Product(Name, Age, Address); }
}
public class Product { public Product(string n, int a, string ad) {} }'''
    assert found(tmp_path, 'cs', {'Builder.cs': text}) == [('Builder', ['Builder'], 9)]
