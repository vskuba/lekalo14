"""Proves the active_record sign on small C# sources."""

CS_DBSET = '''
using Microsoft.EntityFrameworkCore;
public class ShopContext : DbContext {
    public DbSet<Bill> Bills { get; set; }
    public DbSet<Mail> Mails { get; set; }
    public DbSet<Shop> Shops { get; set; }
}
public class Bill { public void Close() { this.Save(); } }
public class Mail { public void Close() { ctx.Add(this); } }
public class Shop { public void Close() { this.Persist(); } }
public class Quiet { public void Close() { this.Save(); } }'''


def test_dbset_items_that_write_themselves_are_an_active_record(tmp_path, found):
    assert found(tmp_path, {'A.cs': CS_DBSET}) == [
        ('DbSet', ['Bill', 'Mail', 'Shop'], 'A.cs', 8)]


def test_an_active_record_is_no_domain_model(tmp_path, found):
    assert found(tmp_path, {'A.cs': CS_DBSET}, 'domain_model') == []
