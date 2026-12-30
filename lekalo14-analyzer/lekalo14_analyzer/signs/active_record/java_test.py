"""Proves the active_record sign on small Java sources."""

JAVA_ENTITY = '''
import jakarta.persistence.Entity;
@Entity public class Bill { private Long id; public void close() { this.persist(); } }
@Entity public class Mail { private Long id; public void close() { this.delete(); } }
@Entity public class Shop { private Long id; public void close() { em.merge(this); } }
@Entity public class Quiet { private Long id; public Long sum() { return id; } }'''


def test_jpa_entities_that_write_themselves_are_an_active_record(tmp_path, found):
    assert found(tmp_path, {'A.java': JAVA_ENTITY}) == [
        ('Entity', ['Bill', 'Mail', 'Shop'], 'A.java', 3)]


def test_a_panache_class_is_a_row_on_the_base_alone(tmp_path, found):
    text = '''
import io.quarkus.hibernate.orm.panache.PanacheEntity;
public class Bill extends PanacheEntity { private Long id; }
public class Mail extends PanacheEntity { private Long id; }
public class Shop extends PanacheEntity { private Long id; }'''
    assert found(tmp_path, {'A.java': text}) == [
        ('io.quarkus.hibernate.orm.panache.PanacheEntity', ['Bill', 'Mail', 'Shop'], 'A.java', 3)]


def test_an_active_record_is_no_domain_model(tmp_path, found):
    assert found(tmp_path, {'A.java': JAVA_ENTITY}, 'domain_model') == []
