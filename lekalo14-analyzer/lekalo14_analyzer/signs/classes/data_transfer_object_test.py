"""Proves the data_transfer_object sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='data_transfer_object'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


JAVA = '''
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
@RestController public class ShopController {
    @PostMapping public ResponseEntity<ShopDto> add(@RequestBody ShopDto dto) { return null; }
    @PostMapping public ResponseEntity<UserDto> addUser(@RequestBody UserDto dto) { return null; }
    @PostMapping public ResponseEntity<PlanDto> addPlan(@RequestBody PlanDto dto) { return null; }
}
public class ShopDto { public String name; public String getName() { return name; } }
public class UserDto { public String name; }
public class PlanDto { public String name; }'''


def test_request_body_types_that_only_carry_data(tmp_path):
    assert found(tmp_path, 'java', {'A.java': JAVA}) == [
        ('RequestBody', ['PlanDto', 'ShopDto', 'UserDto'], 'A.java', 9)]


def test_two_work_or_another_request_body_are_no_carriers(tmp_path):
    assert found(tmp_path / 'two', 'java', {'A.java': JAVA.replace(
        '@PostMapping public ResponseEntity<PlanDto> addPlan(@RequestBody PlanDto dto) { return null; }', '')
        .replace('public class PlanDto { public String name; }', '')}) == []
    work = JAVA.replace('public class PlanDto { public String name; }',
                        'public class PlanDto { public String name; public void save() {} }')
    assert found(tmp_path / 'work', 'java', {'A.java': work}) == []
    other = JAVA.replace('import org.springframework.web.bind.annotation.*;',
                         'import com.example.web.bind.annotation.*;')
    assert found(tmp_path / 'other', 'java', {'A.java': other}) == []


def test_handler_return_types_that_only_carry_data(tmp_path):
    text = '''
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
@RestController public class ShopController {
    @GetMapping public ShopDto shop() { return null; }
    @GetMapping public UserDto user() { return null; }
    @GetMapping public PlanDto plan() { return null; }
}
public class ShopDto { public String name; }
public class UserDto { public String name; }
public class PlanDto { public String name; }'''
    assert found(tmp_path, 'java', {'A.java': text}) == [
        ('handler return', ['PlanDto', 'ShopDto', 'UserDto'], 'A.java', 9)]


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
