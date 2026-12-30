"""Proves the active_record sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='active_record'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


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


def test_dbset_items_that_write_themselves_are_an_active_record(tmp_path):
    assert found(tmp_path, 'cs', {'A.cs': CS_DBSET}) == [
        ('DbSet', ['Bill', 'Mail', 'Shop'], 'A.cs', 8)]


def test_an_active_record_is_no_domain_model(tmp_path):
    assert found(tmp_path, 'cs', {'A.cs': CS_DBSET}, 'domain_model') == []
