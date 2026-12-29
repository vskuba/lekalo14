"""Proves the page_controller sign on small Java and C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='page_controller'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


SPRING = '''
import org.springframework.web.bind.annotation.*;
@RestController public class ShopController { @GetMapping("/shops") public void list() {} }
@RestController public class UserController { @GetMapping("/users") public void list() {} }
@RestController public class PlanController { @GetMapping("/plans") public void list() {} }'''


def test_spring_rest_controllers_are_page_controllers(tmp_path):
    assert found(tmp_path, 'java', {'A.java': SPRING}) == [
        ('Spring', ['PlanController', 'ShopController', 'UserController'], 'A.java', 3)]


def test_a_method_mapping_alone_makes_a_handler(tmp_path):
    text = '''
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
@RequestMapping("/shops") public class ShopController { @GetMapping public void list() {} }
public class UserController { @GetMapping("/users") public void list() {} }
public class PlanController { @GetMapping("/plans") public void list() {} }'''
    assert found(tmp_path, 'java', {'A.java': text}) == [
        ('Spring', ['PlanController', 'ShopController', 'UserController'], 'A.java', 4)]


def test_two_or_only_the_name_are_no_handlers(tmp_path):
    assert found(tmp_path / 'two', 'java', {'A.java': SPRING.replace(
        '@RestController public class PlanController { @GetMapping("/plans") public void list() {} }', '')}) == []
    named = 'public class ShopController { public void list() {} }\npublic class UserController { public void list() {} }\npublic class PlanController { public void list() {} }'
    assert found(tmp_path / 'named', 'java', {'A.java': named}) == []
    # a @Controller without a mapping answers nothing
    plain = 'import org.springframework.web.bind.annotation.Controller;\n' + named.replace(
        'public class', '@Controller public class')
    assert found(tmp_path / 'plain', 'java', {'A.java': plain}) == []


def test_a_mark_of_the_same_name_from_another_library_is_no_spring(tmp_path):
    text = SPRING.replace('import org.springframework.web.bind.annotation.*;',
                          'import com.example.web.bind.annotation.*;')
    assert found(tmp_path, 'java', {'A.java': text}) == []


def test_jax_rs_path_is_a_handler(tmp_path):
    text = '''
import jakarta.ws.rs.Path;
import jakarta.ws.rs.GET;
@Path("/shops") public class ShopResource { @GET public void list() {} }
@Path("/users") public class UserResource { @GET public void list() {} }
@Path("/plans") public class PlanResource { @GET public void list() {} }'''
    assert found(tmp_path, 'java', {'A.java': text}) == [
        ('JAX-RS', ['PlanResource', 'ShopResource', 'UserResource'], 'A.java', 4)]


def test_csharp_api_controllers_and_controller_base(tmp_path):
    text = '''
using Microsoft.AspNetCore.Mvc;
[ApiController] public class ShopController { [HttpGet] public IActionResult List() => Ok(); }
[ApiController] public class UserController { [HttpGet] public IActionResult List() => Ok(); }
public class PlanController : ControllerBase { [HttpGet] public IActionResult List() => Ok(); }
public class FakeController { public IActionResult List() => Ok(); }'''
    assert found(tmp_path, 'cs', {'A.cs': text}) == [
        ('ASP.NET Core', ['PlanController', 'ShopController', 'UserController'], 'A.cs', 3)]


def test_csharp_razor_page_models_are_handlers(tmp_path):
    text = '''
using Microsoft.AspNetCore.Mvc.RazorPages;
public class ShopPage : PageModel { public IActionResult OnGet() => Page(); }
public class UserPage : PageModel { public IActionResult OnPost() => Page(); }
public class PlanPage : PageModel { public IActionResult OnGet() => Page(); }'''
    assert found(tmp_path, 'cs', {'A.cs': text}) == [
        ('Razor', ['PlanPage', 'ShopPage', 'UserPage'], 'A.cs', 3)]


def test_csharp_minimal_api_map_calls_are_handlers(tmp_path):
    text = '''
using Microsoft.AspNetCore.Builder;
var app = WebApplication.CreateBuilder(args).Build();
app.MapGet("/shops", () => Results.Ok());
app.MapGet("/users", () => Results.Ok());
app.MapPost("/plans", () => Results.Ok());'''
    rows = found(tmp_path, 'cs', {'Program.cs': text})
    assert rows and rows[0][0] == 'Microsoft.AspNetCore.Builder' and len(rows[0][1]) == 3
    two = text.replace('app.MapPost("/plans", () => Results.Ok());', '')
    assert found(tmp_path / 'two', 'cs', {'Program.cs': two}) == []


def test_spring_graphql_mappings_are_page_controllers(tmp_path):
    text = '''
import org.springframework.graphql.data.method.annotation.*;
import org.springframework.stereotype.Controller;
@Controller public class BookController {
  @QueryMapping public Object bookById() { return null; }
  @QueryMapping public String greeting() { return ""; }
  @MutationMapping public Object addBook() { return null; }
}'''
    assert found(tmp_path, 'java', {'A.java': text}) == [
        ('Spring GraphQL', ['addBook', 'bookById', 'greeting'], 'A.java', 5)]


def test_spring_graphql_needs_the_resolved_mark_and_three_roots(tmp_path):
    text = '''
import org.springframework.data.jpa.repository.Query;
public class BookController {
  @Query("select b") public Object bookById() { return null; }
  @Query("select g") public String greeting() { return ""; }
  @Query("select p") public Object project() { return null; }
}'''
    assert found(tmp_path / 'data', 'java', {'A.java': text}) == []
    text = '''
import org.springframework.graphql.data.method.annotation.*;
public class BookController {
  @QueryMapping public Object bookById() { return null; }
  @QueryMapping public String greeting() { return ""; }
  @SchemaMapping public Object author() { return null; }
}'''
    assert found(tmp_path / 'field', 'java', {'A.java': text}) == []


def test_hotchocolate_marks_are_page_controllers(tmp_path):
    text = '''
using HotChocolate;
public class ShopQuery {
  [Query] public string List() { return ""; }
  [Mutation] public string Add() { return ""; }
  [Subscription] public string Watch() { return ""; }
}'''
    assert found(tmp_path, 'cs', {'A.cs': text}) == [
        ('HotChocolate', ['Add', 'List', 'Watch'], 'A.cs', 4)]


def test_hotchocolate_needs_the_resolved_mark_and_three_roots(tmp_path):
    text = '''
using MyApp;
public class ShopQuery {
  [Query] public string List() { return ""; }
  [Mutation] public string Add() { return ""; }
  [Subscription] public string Watch() { return ""; }
}'''
    assert found(tmp_path / 'other', 'cs', {'A.cs': text}) == []
    text = '''
using HotChocolate;
public class ShopQuery {
  [Query] public string List() { return ""; }
  [Mutation] public string Add() { return ""; }
  public string Watch() { return ""; }
}'''
    assert found(tmp_path / 'unmarked', 'cs', {'A.cs': text}) == []
