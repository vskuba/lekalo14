"""Proves the builder sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='builder'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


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
