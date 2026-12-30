"""Proves the domain_model sign on small C# sources."""


def test_csharp_dbset_items_are_a_domain_model(tmp_path, found):
    text = '''
using Microsoft.EntityFrameworkCore;
public class ShopContext : DbContext {
    public DbSet<Shop> Shops { get; set; }
    public DbSet<User> Users { get; set; }
    public DbSet<Plan> Plans { get; set; }
}
public class Shop { public long Id; }
public class User { public long Id; }
public class Plan { public long Id; }
public class Plain { public long Id; }'''
    assert found(tmp_path, {'A.cs': text}) == [
        ('DbSet', ['Plan', 'Shop', 'User'], 'A.cs', 8)]


def test_two_dbsets_or_no_dbcontext_are_no_domain_model(tmp_path, found):
    text = '''
using Microsoft.EntityFrameworkCore;
public class ShopContext : DbContext {
    public DbSet<Shop> Shops { get; set; }
    public DbSet<User> Users { get; set; }
}
public class Shop { public long Id; }
public class User { public long Id; }'''
    assert found(tmp_path / 'two', {'A.cs': text}) == []
    plain = text.replace(' : DbContext', '')
    assert found(tmp_path / 'plain', {'A.cs': plain}) == []
