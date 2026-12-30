"""Proves the builder sign on small C# sources."""


def test_csharp_memberwise_clone_builder(tmp_path, found):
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
    assert found(tmp_path, {'Builder.cs': text}) == [('Builder', ['Builder'], 9)]
