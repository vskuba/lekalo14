"""Proves the repository sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='repository'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


SPRING_DATA = '''
import org.springframework.data.jpa.repository.JpaRepository;
public interface ShopRepository extends JpaRepository<Shop, Long> {}
public interface UserRepository extends JpaRepository<User, Long> {}
public interface PlanRepository extends JpaRepository<Plan, Long> {}
public class Shop {}
public class User {}
public class Plan {}'''


def test_spring_data_repositories(tmp_path):
    assert found(tmp_path, 'java', {'A.java': SPRING_DATA}) == [
        ('org.springframework.data.jpa.repository.JpaRepository',
         ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.java', 3)]


def test_mixed_spring_data_bases_are_one_family(tmp_path):
    text = '''
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.repository.Repository;
public interface ShopRepository extends JpaRepository<Shop, Long> {}
public interface UserRepository extends JpaRepository<User, Long> {}
public interface PlanRepository extends Repository<Plan, Long> {}
public class Shop {}
public class User {}
public class Plan {}'''
    assert found(tmp_path, 'java', {'A.java': text}) == [
        ('org.springframework.data', ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.java', 4)]


def test_two_or_a_crud_repository_of_another_library(tmp_path):
    assert found(tmp_path / 'two', 'java', {'A.java': SPRING_DATA.replace(
        'public interface PlanRepository extends JpaRepository<Plan, Long> {}', '')}) == []
    other = SPRING_DATA.replace('JpaRepository', 'Store')
    assert found(tmp_path / 'other', 'java', {'A.java': other}) == []


def test_three_classes_named_repository_of_one_base(tmp_path):
    text = '''
public abstract class BaseRepository { public void find() {} }
public class ShopRepository extends BaseRepository {}
public class UserRepository extends BaseRepository {}
public class PlanRepository extends BaseRepository {}'''
    assert found(tmp_path, 'java', {'A.java': text}) == [
        ('BaseRepository', ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.java', 3)]


def test_csharp_classes_over_one_repository_base(tmp_path):
    text = '''
public class BaseRepository<T> {}
public class ShopRepository : BaseRepository<Shop> {}
public class UserRepository : BaseRepository<User> {}
public class PlanRepository : BaseRepository<Plan> {}
public class Shop {}
public class User {}
public class Plan {}'''
    assert found(tmp_path, 'cs', {'A.cs': text}) == [
        ('BaseRepository', ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.cs', 3)]


def test_two_csharp_repositories_or_no_common_base_are_no_repository(tmp_path):
    text = '''
public class BaseRepository<T> {}
public class ShopRepository : BaseRepository<Shop> {}
public class UserRepository : BaseRepository<User> {}
public class Shop {}
public class User {}'''
    assert found(tmp_path / 'two', 'cs', {'A.cs': text}) == []
    separate = '''
public class ShopRepository : ShopBase {}
public class UserRepository : UserBase {}
public class PlanRepository : PlanBase {}
public class ShopBase {}
public class UserBase {}
public class PlanBase {}'''
    assert found(tmp_path / 'separate', 'cs', {'A.cs': separate}) == []
