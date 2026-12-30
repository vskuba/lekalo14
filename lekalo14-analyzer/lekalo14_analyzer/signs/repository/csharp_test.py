"""Proves the repository sign on small C# sources."""


def test_csharp_classes_over_one_repository_base(tmp_path, found):
    text = '''
public class BaseRepository<T> {}
public class ShopRepository : BaseRepository<Shop> {}
public class UserRepository : BaseRepository<User> {}
public class PlanRepository : BaseRepository<Plan> {}
public class Shop {}
public class User {}
public class Plan {}'''
    assert found(tmp_path, {'A.cs': text}) == [
        ('BaseRepository', ['PlanRepository', 'ShopRepository', 'UserRepository'], 'A.cs', 3)]


def test_two_csharp_repositories_or_no_common_base_are_no_repository(tmp_path, found):
    text = '''
public class BaseRepository<T> {}
public class ShopRepository : BaseRepository<Shop> {}
public class UserRepository : BaseRepository<User> {}
public class Shop {}
public class User {}'''
    assert found(tmp_path / 'two', {'A.cs': text}) == []
    separate = '''
public class ShopRepository : ShopBase {}
public class UserRepository : UserBase {}
public class PlanRepository : PlanBase {}
public class ShopBase {}
public class UserBase {}
public class PlanBase {}'''
    assert found(tmp_path / 'separate', {'A.cs': separate}) == []
