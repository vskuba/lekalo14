"""Proves the builder sign on small Java sources."""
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
