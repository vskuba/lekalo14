"""End-to-end page tests: scan_py -> items -> export -> build for Python."""
import json
import subprocess
import sys
from pathlib import Path

from lekalo14_analyzer.steps.own import own_patterns

PACKAGE_DIR = Path(__file__).resolve().parents[2]


def run(args, cwd=None):
    proc = subprocess.run([sys.executable, *args], capture_output=True, text=True,
                          cwd=cwd or str(PACKAGE_DIR))
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    return proc


def build_py_project(tmp_path):
    root = tmp_path / 'proj'
    (root / 'pkg').mkdir(parents=True)
    (root / 'pkg' / '__init__.py').write_text('', encoding='utf-8')
    (root / 'pkg' / 'mod_a.py').write_text(
        'import json\n\n'
        'def fetch(url):\n'
        '    return json.loads(url)\n', encoding='utf-8')
    (root / 'pkg' / 'mod_b.py').write_text(
        'class Thing:\n'
        '    def run(self):\n'
        '        return 1 + 1\n', encoding='utf-8')
    facts = tmp_path / 'facts.json'
    run(['-m', 'lekalo14_analyzer.scan_py', str(root), str(facts), 'pkg'])
    items = tmp_path / 'items.json'
    run(['-m', 'lekalo14_analyzer.steps.items', '--root', str(root), '--facts', str(facts),
         '--out', str(items), '--provider-rule', 'py', '--exclude', ''])
    logic = tmp_path / 'logic.json'
    run(['-m', 'lekalo14_analyzer.steps.export', '--root', str(root), '--facts', str(facts),
         '--items', str(items), '--out', str(logic), '--provider-rule', 'py',
         '--exclude', '', '--own', 'py', '--found', ''])
    return root, facts, items, logic


def php_logic(tmp_path):
    """The PHP data alone, without the facts beside it: the project itself is not needed here."""
    (tmp_path / 'php').mkdir(exist_ok=True)
    path = tmp_path / 'php' / 'logic.json'
    path.write_text(json.dumps({'own': 'php', 'files': [], 'cls': []}), encoding='utf-8')
    return str(path)


def test_py_export_marks_kinds_and_drops_package_word(tmp_path):
    _, _, _, logic = build_py_project(tmp_path)
    data = json.loads(logic.read_text(encoding='utf-8'))
    kinds = {row[0]: row[11] for row in data['cls']}
    assert kinds['pkg.mod_a'] == 'module'
    assert kinds['pkg.mod_b.Thing'] == 'class'
    assert 'pkg' not in data['ob']
    assert data['own'] == 'py'


def test_py_build_says_modules_and_one_provider_is_not_named(tmp_path, plain_map):
    root, _, _, logic = build_py_project(tmp_path)
    out = tmp_path / 'page.html'
    run(['-m', 'lekalo14_analyzer.steps.build', str(plain_map), str(out), str(root), str(logic)], cwd=str(PACKAGE_DIR))
    page = out.read_text(encoding='utf-8')
    assert 'kinds.get("module")' in page
    assert 'plural(classCount, "class", "classes")' not in page
    assert 'providers.size == 1 && !withoutProvider' not in page


def test_py_build_names_70_percent_groups_after_their_module(tmp_path, plain_map):
    root, _, _, logic = build_py_project(tmp_path)
    out = tmp_path / 'page.html'
    run(['-m', 'lekalo14_analyzer.steps.build', str(plain_map), str(out), str(root), str(logic)], cwd=str(PACKAGE_DIR))
    page = out.read_text(encoding='utf-8')
    assert 'f1[1] >= 0.7 * totalWeight' in page
    assert ".split('/').pop()" in page  # `pkg/deep/mod_a.py` is Mod a
    out2 = tmp_path / 'page2.html'
    run(['-m', 'lekalo14_analyzer.steps.build', str(plain_map), str(out2), php_logic(tmp_path)], cwd=str(PACKAGE_DIR))
    assert 'f1[1] >= 0.7 * totalWeight' not in out2.read_text(encoding='utf-8')


def test_every_described_file_is_known():
    """A table of words and a test have no actions, yet they belong to their design pattern."""
    facts = {'designs': [{'name': 'ways', 'description': 'd', 'kind': 'Strategy', 'key': [], 'roles': [{'names': ['way']}, {'names': ['way_test']}],
                          'copies': [{'values': {}, 'roles': [{'way': ['w/a.py', 'w/b.py']}, {'way_test': 'w/a_test.py'}]}]}],
             'patterns': [{'name': name, 'description': 'd', 'files': [path], 'system': False}
                          for name, path in (('way', 'w/{name}.py'), ('way_test', 'w/a_test.py'), ('any', 'lib/**'))],
             'files': [{'path': path, 'judged': [[row, 0, {}, []]]} for path, row in (('w/a.py', 0), ('w/a_test.py', 1), ('w/b.py', 0), ('lib/x.py', 2))]}
    page = f'<script id="data" type="application/json">{json.dumps(facts)}</script>'
    got = own_patterns(page, {'files': ['w/a.py'], 'cls': [['a', 0, -1]]})
    assert got['fs'] == ['w/a.py', 'w/a_test.py', 'w/b.py']
    assert got['fd'] == {0: [['', [0, 1, 2]]]}
    assert got['fr'] == {0: [[0, 2]]}


def test_a_written_role_goes_to_every_file_of_its_part():
    """A role beside a design pattern inside is the role of all its files."""
    facts = {'designs': [{'name': 'shop', 'description': 'd', 'kind': 'Command', 'key': [],
                          'roles': [{'names': ['list'], 'title': 'Invoker'}, {'names': ['action'], 'title': 'ConcreteCommand'}, {'names': ['help'], 'title': ''}],
                          'copies': [{'values': {}, 'roles': [{'list': ['s/list.py']}, {'action': ['buy', 'sell']}, {'help': ['s/help.py']}]}]},
                         {'name': 'action', 'description': 'd', 'kind': 'Custom', 'key': ['action'], 'roles': [{'names': ['run'], 'title': ''}],
                          'copies': [{'values': {'action': one}, 'roles': [{'run': [f's/{one}/run.py']}]} for one in ('buy', 'sell')]}],
             'patterns': [{'name': name, 'description': 'd', 'files': [path], 'system': False}
                          for name, path in (('list', 's/list.py'), ('help', 's/help.py'), ('run', 's/{action}/run.py'))],
             'files': [{'path': path, 'judged': [[row, 0, values, []]]} for path, row, values in
                       (('s/list.py', 0, {}), ('s/help.py', 1, {}), ('s/buy/run.py', 2, {'action': 'buy'}), ('s/sell/run.py', 2, {'action': 'sell'}))]}
    page = f'<script id="data" type="application/json">{json.dumps(facts)}</script>'
    got = own_patterns(page, {'files': ['s/list.py'], 'cls': [['list', 0, -1]]})
    assert got['fw'] == {0: [['Invoker', [0]], ['ConcreteCommand', [2, 3]]]}


def test_build_takes_an_optional_name(tmp_path, plain_map):
    out = tmp_path / 'page.html'
    run(['-m', 'lekalo14_analyzer.steps.build', str(plain_map), str(out), php_logic(tmp_path), 'My Project'],
        cwd=str(PACKAGE_DIR))
    page = out.read_text(encoding='utf-8')
    assert '"project":"My Project"' in page
    assert '<title>My Project · lekalo14 map</title>' in page
    out2 = tmp_path / 'page2.html'
    run(['-m', 'lekalo14_analyzer.steps.build', str(plain_map), str(out2), php_logic(tmp_path)], cwd=str(PACKAGE_DIR))
    other = out2.read_text(encoding='utf-8')
    assert '"project":"My Project"' not in other
    assert '<title>My Project · lekalo14 map</title>' not in other


def test_php_build_keeps_the_old_words(tmp_path, plain_map):
    out = tmp_path / 'page.html'
    run(['-m', 'lekalo14_analyzer.steps.build', str(plain_map), str(out), php_logic(tmp_path)], cwd=str(PACKAGE_DIR))
    page = out.read_text(encoding='utf-8')
    assert 'plural(classCount, "class", "classes")' in page
    assert 'kinds.get("module")' not in page
