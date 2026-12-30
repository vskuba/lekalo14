"""Proves the repository sign on small Java sources."""

SPRING_DATA = '''
import org.springframework.data.jpa.repository.JpaRepository;
public interface ShopRepository extends JpaRepository<Shop, Long> {}
public interface UserRepository extends JpaRepository<User, Long> {}
public interface PlanRepository extends JpaRepository<Plan, Long> {}
public class Shop {}
public class User {}
public class Plan {}'''


def test_spring_data_repositories(tmp_path, found):
    assert found(tmp_path, {'A.java': SPRING_DATA}) == [
        ('org.springframework.data.jpa.repository.JpaRepository',
         ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.java', 3)]


def test_mixed_spring_data_bases_are_one_family(tmp_path, found):
    text = '''
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.repository.Repository;
public interface ShopRepository extends JpaRepository<Shop, Long> {}
public interface UserRepository extends JpaRepository<User, Long> {}
public interface PlanRepository extends Repository<Plan, Long> {}
public class Shop {}
public class User {}
public class Plan {}'''
    assert found(tmp_path, {'A.java': text}) == [
        ('org.springframework.data', ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.java', 4)]


def test_two_or_a_crud_repository_of_another_library(tmp_path, found):
    assert found(tmp_path / 'two', {'A.java': SPRING_DATA.replace(
        'public interface PlanRepository extends JpaRepository<Plan, Long> {}', '')}) == []
    other = SPRING_DATA.replace('JpaRepository', 'Store')
    assert found(tmp_path / 'other', {'A.java': other}) == []


def test_three_classes_named_repository_of_one_base(tmp_path, found):
    text = '''
public abstract class BaseRepository { public void find() {} }
public class ShopRepository extends BaseRepository {}
public class UserRepository extends BaseRepository {}
public class PlanRepository extends BaseRepository {}'''
    assert found(tmp_path, {'A.java': text}) == [
        ('BaseRepository', ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.java', 3)]
