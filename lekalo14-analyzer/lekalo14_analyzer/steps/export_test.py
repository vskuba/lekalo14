"""Every sign kind in patterns.json has its parts and its role in export."""
import json
import subprocess
import sys
from pathlib import Path

from lekalo14.kinds import kind_roles
from lekalo14_analyzer.steps import export

PACKAGE_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = Path(__file__).resolve().parents[2]


def test_js_parts_inside_a_function_get_the_file_and_the_method(tmp_path):
    """An observer whose subscribe and notify live inside one function: the parts
    carry their file, and the owners hold the index of the function they live in."""
    root = tmp_path / 'proj'
    root.mkdir()
    (root / 'a.js').write_text(
        'function makeBus() {\n'
        ' const listeners = new Set();\n'
        ' function subscribe(fn) { listeners.add(fn); }\n'
        ' function notify(payload) { for (const fn of listeners) fn(payload); }\n'
        ' return { subscribe, notify };\n'
        '}\n', encoding='utf-8')
    facts = tmp_path / 'facts.json'
    subprocess.run(['node', str(PACKAGE_DIR / 'js' / 'scan_js.js'), str(root), str(facts), '.'],
                   check=True, capture_output=True, text=True)
    items = tmp_path / 'items.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.steps.items', '--root', str(root),
                    '--facts', str(facts), '--out', str(items), '--provider-rule', 'none',
                    '--exclude', '', '--hide-strings'], check=True, capture_output=True, text=True,
                   cwd=str(ROOT_DIR))
    logic = tmp_path / 'logic.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.steps.export', '--root', str(root),
                    '--facts', str(facts), '--items', str(items), '--out', str(logic),
                    '--provider-rule', 'none', '--exclude', '', '--ignore-words', '',
                    '--own', 'js', '--found', ''], check=True, capture_output=True, text=True,
                   cwd=str(ROOT_DIR))
    data = json.loads(logic.read_text(encoding='utf-8'))
    assert len(data['fg']) == 1
    kind, name, file, line, part_count, owners, parts = data['fg'][0]
    assert (kind, name, part_count) == ('observer', 'listeners', 2)
    assert parts == [['notify', 'a.js'], ['subscribe', 'a.js']]
    assert owners == [[0, [0, 1]]], owners  # the only item is makeBus, both parts live in it


def test_every_sign_kind_has_parts_and_role():
    data = json.loads((Path(__file__).resolve().parents[1] / 'patterns.json').read_text(encoding='utf-8'))
    kinds = {entry['kind'] for entries in data['signs'].values() for entry in entries}
    kinds |= {entry['kind'] for part in ('single', 'composite') for entry in data[part]}
    assert 'repository' in kinds and 'layers' in kinds and 'observer' in kinds
    for kind in sorted(kinds):
        assert kind in export.PARTS, kind
        assert kind in export.ROLE, kind
        assert set(export.PARTS[kind].values()) <= set(kind_roles(kind)), f'{kind}: a role lekalo14 does not know'


def test_the_name_of_a_module_is_its_last_part_also_under_a_folder_with_a_dash():
    """A dash in the name of a folder does not bring the whole path into the name."""
    assert export.head('shop.trees.class_signs') == 'Class signs'
    assert export.head('shop-tools.trees.class_signs') == 'Class signs'


def test_a_guess_leaves_where_the_language_has_an_exact_sign():
    """A guess by shape stays only for a pattern without an exact sign; a framework's own class is no guess."""
    data = json.loads((PACKAGE_DIR / 'patterns.json').read_text(encoding='utf-8'))
    for language, signs in data['signs'].items():
        exact = {one['kind'] for one in signs}
        rules = export.rules_without_guesses(data['single'], signs)
        guessed = {one['kind'] for one in rules if one.get('contract') != 'external' and not one.get('whole')}
        assert not guessed & exact, language
        assert [one['kind'] for one in rules if one.get('whole')] == ['strategy', 'page_controller', 'data_transfer_object'], language
        assert [one for one in rules if one.get('contract') == 'external'] == [
            one for one in data['single'] if one.get('contract') == 'external'], language


def test_a_class_without_logic_keeps_its_file_as_a_part(monkeypatch):
    """A repository that only names its table has no circle, yet the list of files names it."""
    from lekalo14_analyzer.steps import model
    monkeypatch.setattr(model, 'D', [
        {'name': 'shop.UserRepository', 'kind': 'class', 'file': 'shop/user.py', 'methods': ['table']},
        {'name': 'shop', 'kind': 'module', 'file': 'shop/__init__.py', 'methods': ['run']}], raising=False)
    monkeypatch.setattr(model, 'A', {}, raising=False)
    home = export.part_home()
    assert export.resolve_group_part('shop.UserRepository', {}, home, {}) == ([], ['UserRepository', 'shop/user.py'])
    assert export.resolve_group_part('shop.run', {}, home, {})[1] == ['run', 'shop/__init__.py']
