"""Proves the repository sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='repository'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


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
