"""Proves the data_transfer_object sign on small Java sources."""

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


def test_request_body_types_that_only_carry_data(tmp_path, found):
    assert found(tmp_path, {'A.java': JAVA}) == [
        ('RequestBody', ['PlanDto', 'ShopDto', 'UserDto'], 'A.java', 9)]


def test_two_work_or_another_request_body_are_no_carriers(tmp_path, found):
    assert found(tmp_path / 'two', {'A.java': JAVA.replace(
        '@PostMapping public ResponseEntity<PlanDto> addPlan(@RequestBody PlanDto dto) { return null; }', '')
        .replace('public class PlanDto { public String name; }', '')}) == []
    work = JAVA.replace('public class PlanDto { public String name; }',
                        'public class PlanDto { public String name; public void save() {} }')
    assert found(tmp_path / 'work', {'A.java': work}) == []
    other = JAVA.replace('import org.springframework.web.bind.annotation.*;',
                         'import com.example.web.bind.annotation.*;')
    assert found(tmp_path / 'other', {'A.java': other}) == []


def test_handler_return_types_that_only_carry_data(tmp_path, found):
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
    assert found(tmp_path, {'A.java': text}) == [
        ('handler return', ['PlanDto', 'ShopDto', 'UserDto'], 'A.java', 9)]
