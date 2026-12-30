"""Proves the builder sign on small Java sources."""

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


def test_java_fluent_builder(tmp_path, found):
    assert found(tmp_path, {'Builder.java': JAVA_BUILDER}) == [
        ('Builder', ['Builder'], 9)]


def test_java_two_setters_or_no_making_are_not_builder(tmp_path, found):
    text = JAVA_BUILDER.replace('    public Builder setAddress(String address) { this.address = address; return this; }\n', '')
    assert found(tmp_path, {'Builder.java': text}) == []
    text2 = JAVA_BUILDER.replace('    public Product build() { return new Product(this.name, this.age, this.address); }\n', '')
    assert found(tmp_path, {'Builder.java': text2}) == []
