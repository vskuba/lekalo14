"""Proves the domain_model sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='domain_model'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


JAVA = '''
import jakarta.persistence.Entity;
import jakarta.persistence.Embeddable;
@Entity public class Shop { private Long id; }
@Entity public class User { private Long id; }
@Embeddable public class Address { private String street; }
public class Plain { private Long id; }'''


def test_jpa_entities_are_a_domain_model(tmp_path):
    assert found(tmp_path, 'java', {'A.java': JAVA}) == [
        ('Entity', ['Address', 'Shop', 'User'], 'A.java', 4)]


def test_two_or_another_library_entity_are_no_domain_model(tmp_path):
    assert found(tmp_path / 'two', 'java', {'A.java': JAVA.replace(
        '@Embeddable public class Address { private String street; }', '')}) == []
    other = JAVA.replace('import jakarta.persistence.Entity;', 'import com.example.Entity;')
    assert found(tmp_path / 'other', 'java', {'A.java': other}) == []


def test_csharp_dbset_items_are_a_domain_model(tmp_path):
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
    assert found(tmp_path, 'cs', {'A.cs': text}) == [
        ('DbSet', ['Plan', 'Shop', 'User'], 'A.cs', 8)]


def test_two_dbsets_or_no_dbcontext_are_no_domain_model(tmp_path):
    text = '''
using Microsoft.EntityFrameworkCore;
public class ShopContext : DbContext {
    public DbSet<Shop> Shops { get; set; }
    public DbSet<User> Users { get; set; }
}
public class Shop { public long Id; }
public class User { public long Id; }'''
    assert found(tmp_path / 'two', 'cs', {'A.cs': text}) == []
    plain = text.replace(' : DbContext', '')
    assert found(tmp_path / 'plain', 'cs', {'A.cs': plain}) == []
