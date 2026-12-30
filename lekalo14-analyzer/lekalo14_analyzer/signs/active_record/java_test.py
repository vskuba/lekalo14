"""Proves the active_record sign on small Java sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='active_record'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


JAVA_ENTITY = '''
import jakarta.persistence.Entity;
@Entity public class Bill { private Long id; public void close() { this.persist(); } }
@Entity public class Mail { private Long id; public void close() { this.delete(); } }
@Entity public class Shop { private Long id; public void close() { em.merge(this); } }
@Entity public class Quiet { private Long id; public Long sum() { return id; } }'''


def test_jpa_entities_that_write_themselves_are_an_active_record(tmp_path):
    assert found(tmp_path, 'java', {'A.java': JAVA_ENTITY}) == [
        ('Entity', ['Bill', 'Mail', 'Shop'], 'A.java', 3)]


def test_a_panache_class_is_a_row_on_the_base_alone(tmp_path):
    text = '''
import io.quarkus.hibernate.orm.panache.PanacheEntity;
public class Bill extends PanacheEntity { private Long id; }
public class Mail extends PanacheEntity { private Long id; }
public class Shop extends PanacheEntity { private Long id; }'''
    assert found(tmp_path, 'java', {'A.java': text}) == [
        ('io.quarkus.hibernate.orm.panache.PanacheEntity', ['Bill', 'Mail', 'Shop'], 'A.java', 3)]


def test_an_active_record_is_no_domain_model(tmp_path):
    assert found(tmp_path, 'java', {'A.java': JAVA_ENTITY}, 'domain_model') == []
