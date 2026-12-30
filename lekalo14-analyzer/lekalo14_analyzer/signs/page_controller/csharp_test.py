"""Proves the page_controller sign on small C# sources."""
from lekalo14_analyzer.trees import scan_tree


def found(tmp_path, lang, files, kind='page_controller'):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan(lang, str(tmp_path), ['.'])
    assert not bad
    return [(g['name'], sorted(p.split('.')[-1] for p in g['parts']), g['file'], g['line'])
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind]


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
