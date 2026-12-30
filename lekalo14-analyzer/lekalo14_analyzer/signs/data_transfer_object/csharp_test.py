"""Proves the data_transfer_object sign on small C# sources."""


def test_csharp_from_body_types_that_only_carry_data(tmp_path, found):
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
    assert found(tmp_path / 'work', {'A.cs': text}) == []
    text = text.replace(' public void Save() {}', '')
    assert found(tmp_path, {'A.cs': text}) == [
        ('FromBody', ['PlanDto', 'ShopDto', 'UserDto'], 'A.cs', 8)]
