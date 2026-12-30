"""Proves the domain_model sign on small Java sources."""

JAVA = '''
import jakarta.persistence.Entity;
import jakarta.persistence.Embeddable;
@Entity public class Shop { private Long id; }
@Entity public class User { private Long id; }
@Embeddable public class Address { private String street; }
public class Plain { private Long id; }'''


def test_jpa_entities_are_a_domain_model(tmp_path, found):
    assert found(tmp_path, {'A.java': JAVA}) == [
        ('Entity', ['Address', 'Shop', 'User'], 'A.java', 4)]


def test_two_or_another_library_entity_are_no_domain_model(tmp_path, found):
    assert found(tmp_path / 'two', {'A.java': JAVA.replace(
        '@Embeddable public class Address { private String street; }', '')}) == []
    other = JAVA.replace('import jakarta.persistence.Entity;', 'import com.example.Entity;')
    assert found(tmp_path / 'other', {'A.java': other}) == []
