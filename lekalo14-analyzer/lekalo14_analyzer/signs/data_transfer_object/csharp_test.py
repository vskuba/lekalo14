"""Proves the data_transfer_object sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='data_transfer_object'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


def test_csharp_from_body_types_that_only_carry_data(tmp_path):
    text = '''
using Microsoft.AspNetCore.Mvc;
[ApiController] public class ShopController {
    [HttpPost] public IActionResult Add([FromBody] ShopDto dto) => Ok();
    [HttpPost] public IActionResult AddUser([FromBody] UserDto dto) => Ok();
    [HttpPost] public IActionResult AddPlan([FromBody] PlanDto dto) => Ok();
}
public class ShopDto { public string Name { get; set; } }
public class UserDto { public string Name { get; set; } }
public class PlanDto { public string Name { get; set; } public void Save() {} }'''
    assert found(tmp_path / 'work', 'cs', {'A.cs': text}) == []
    text = text.replace(' public void Save() {}', '')
    assert found(tmp_path, 'cs', {'A.cs': text}) == [
        ('FromBody', ['PlanDto', 'ShopDto', 'UserDto'], 'A.cs', 8)]
