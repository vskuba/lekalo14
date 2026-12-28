"""The analyzer page of a project: read one language, then put its logic on the map.

`page_add` reads the project, runs the three steps and writes the finished page over the
plain map in one move. A language whose reader is missing leaves the plain map untouched.
"""
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
# -P: a json.py in the folder of the user must not stand in for the one of Python
PYTHON = (sys.executable, '-P')

NAMES = {'php': 'PHP', 'py': 'Python', 'js': 'JavaScript', 'go': 'Go', 'java': 'Java', 'cs': 'C#', 'rust': 'Rust'}

EXTENSIONS = {
    'php': {'.php'},
    'py': {'.py'},
    'js': {'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx'},
    'go': {'.go'},
    'java': {'.java'},
    'cs': {'.cs'},
    'rust': {'.rs'},
}

READERS = {
    'php': {'kind': 'script', 'path': 'scan.php', 'executable': 'php',
            'missing': 'the reader of PHP is missing: install php, and nikic/php-parser in the project or in LEKALO14_PHP_VENDOR'},
    'py': {'kind': 'module', 'module': 'lekalo14_analyzer.scan_py', 'missing': None},
    'js': {'kind': 'script', 'path': 'js/scan_js.js', 'executable': 'node',
           'missing': 'Node.js is missing: install node'},
    'go': {'kind': 'go', 'path': 'golang/scan_go.go', 'executable': 'go',
           'missing': 'Go is missing: install go'},
    'java': {'kind': 'tree', 'grammar': 'tree_sitter_java',
             'missing': 'the tree-sitter reader is missing: install lekalo14-analyzer with its grammars'},
    'cs': {'kind': 'tree', 'grammar': 'tree_sitter_c_sharp',
           'missing': 'the tree-sitter reader is missing: install lekalo14-analyzer with its grammars'},
    'rust': {'kind': 'tree', 'grammar': 'tree_sitter_rust',
             'missing': 'the tree-sitter reader is missing: install lekalo14-analyzer with its grammars'},
}

# manifest word -> ((add-on, word to find in the file or None for any), ...); only an add-on
# of the catalog for the language of the project counts
ADD_ONS = (
    ('composer.json', (('symfony', 'symfony'), ('laravel', 'laravel'))),
    ('pyproject.toml', (('django', 'django'), ('fastapi', 'fastapi'))),
    ('requirements*.txt', (('django', 'django'), ('fastapi', 'fastapi'))),
    ('package.json', (('node', None), ('react', 'react'))),
    ('pom.xml', (('spring', 'spring'),)),
    ('build.gradle', (('spring', 'spring'),)),
    ('*.csproj', (('dotnet', None),)),
)


def page_add(page, root, language=None):
    """Add the analyzer to the map at `page` for the project at `root`; the lines to print.

    The language is the most common code language among the git-tracked files unless it is
    given. The page is built in a folder of its own and written over `page` in one move;
    when the reader is missing the plain map stays untouched and one line says what is missing.
    """
    page = Path(page)
    root = Path(root)
    files = _tracked_files(root)
    if language is None:
        language = _detect_language(files)
    if language is None:
        return []
    if language not in READERS:
        return [f'no reader for {language}']
    folders = _folders(files, language) if files else ['.']
    if not _reader_ready(language, root):
        return [READERS[language]['missing']]
    adds = _add_ons(root, files, language)
    with tempfile.TemporaryDirectory(prefix='lekalo14-analyzer-') as tmp:
        tmp = Path(tmp)
        facts = tmp / 'facts.json'
        items = tmp / 'items.json'
        logic = tmp / 'logic.json'
        reader = _run(_reader_command(language, root, facts, folders))
        if reader.returncode:
            return [_stopped(language, 'reader', reader)]
        stopped = _items_and_logic(language, root, facts, items, logic, adds, _read(reader, NAMES[language]))
        if stopped:
            return [stopped]
        staging = page.parent / (page.name + '.tmp-analyzer')
        env = dict(os.environ, COMMAND=_full_command(root))
        build = _run([*PYTHON, '-m', 'lekalo14_analyzer.steps.build',
                      str(page), str(staging), str(root), str(logic)], env=env)
        if build.returncode:
            staging.unlink(missing_ok=True)
            return [_stopped(language, 'build', build)]
        os.replace(staging, page)
        return [f'the analyzer read {_read(reader, NAMES[language])}']


def _full_command(root):
    """The command that writes this map again from any folder: into the project, then its own lekalo14.

    A lekalo14 that lives inside the project is named from there, the home folder is `~`.
    """
    root = Path(os.path.abspath(root))
    program = Path(sys.executable).with_name('lekalo14')
    if program.is_relative_to(root):
        program = shlex.quote(str(program.relative_to(root)))
    elif program.exists():
        program = _shell_path(program)
    else:
        program = 'lekalo14'
    return f'cd {_shell_path(root)} && {program} map --html'


def _shell_path(path):
    """The path for a terminal, `~` for the home folder and quotes only where they are needed."""
    home = Path.home()
    if path != home and path.is_relative_to(home):
        return '~/' + shlex.quote(str(path.relative_to(home)))
    return shlex.quote(str(path))


def _items_and_logic(language, root, facts, items, logic, adds, read):
    """Make the items and the logic; one line of what stopped or that there is no logic yet, or None."""
    step = _run([*PYTHON, '-m', 'lekalo14_analyzer.steps.items',
                 '--root', str(root), '--facts', str(facts), '--out', str(items),
                 '--provider-rule', 'none', '--exclude', '', '--hide-strings'])
    if step.returncode:
        return _stopped(language, 'items', step)
    if not any(one['h'] for one in json.loads(items.read_text(encoding='utf-8'))):
        return f'no logic yet: the analyzer read {read} and found no function that does something'
    step = _run([*PYTHON, '-m', 'lekalo14_analyzer.steps.export',
                 '--root', str(root), '--facts', str(facts), '--items', str(items),
                 '--out', str(logic), '--provider-rule', 'none', '--exclude', '',
                 '--ignore-words', '', '--own', language, '--found', ','.join(adds)])
    if step.returncode:
        return _stopped(language, 'logic', step)
    return None


def _reader_command(language, root, facts, folders):
    """The command that reads the project in `language` into `facts`."""
    reader = READERS[language]
    kind = reader['kind']
    if kind == 'script':
        return [reader['executable'], str(PACKAGE_DIR / reader['path']),
                str(root), str(facts), *folders]
    if kind == 'go':
        folder = PACKAGE_DIR / 'golang'
        sources = sorted(str(one) for one in folder.glob('*.go') if not one.name.endswith('_test.go'))
        return ['go', 'run', *sources, str(root), str(facts), *folders]
    if kind == 'module':
        return [*PYTHON, '-m', reader['module'], str(root), str(facts), *folders]
    return [*PYTHON, '-m', 'lekalo14_analyzer.trees.scan_tree', language,
            str(root), str(facts), *folders]


def _reader_ready(language, root):
    """Whether the reader of `language` can run here for the project at `root`."""
    reader = READERS[language]
    if language == 'php' and not any((Path(one) / 'nikic/php-parser').is_dir()
                                     for one in (root / 'vendor', os.environ.get('LEKALO14_PHP_VENDOR')) if one):
        return False
    if reader['kind'] in ('script', 'go'):
        return shutil.which(reader['executable']) is not None
    if reader['kind'] == 'tree':
        import importlib.util
        return (importlib.util.find_spec('tree_sitter') is not None
                and importlib.util.find_spec(reader['grammar']) is not None)
    return True


def _tracked_files(root):
    """The files of the project, relative to `root`: git-tracked, or all of them when not a git folder."""
    proc = subprocess.run(['git', '-C', str(root), 'ls-files', '-z'], capture_output=True)
    if proc.returncode == 0 and proc.stdout:
        return [one.decode() for one in proc.stdout.split(b'\0') if one]
    found = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [one for one in dirs if one not in ('.git', '.venv', 'node_modules', '__pycache__', 'build')]
        for name in names:
            found.append(Path(base, name).relative_to(root).as_posix())
    return sorted(found)


def _detect_language(files):
    """The language with the most code files among `files`, or None."""
    counts = Counter()
    for path in files:
        for language, extensions in EXTENSIONS.items():
            if Path(path).suffix in extensions:
                counts[language] += 1
    if not counts:
        return None
    top = max(counts.values())
    return next(language for language in EXTENSIONS if counts[language] == top)


def _folders(files, language):
    """The top folders holding code of `language`; the whole project when a file lies at its root."""
    paths = [path for path in files if Path(path).suffix in EXTENSIONS[language]]
    if any('/' not in path for path in paths):
        return ['.']
    return sorted({path.split('/', 1)[0] for path in paths}) or ['.']


def _add_ons(root, files, language):
    """The add-ons of the project from its manifests, only ones of the catalog for `language`."""
    with open(PACKAGE_DIR / 'catalog.json', encoding='utf-8') as fh:
        known = json.load(fh)['adds']
    found = []
    for pattern, pairs in ADD_ONS:
        for path in sorted(files):
            if not fnmatch.fnmatch(Path(path).name, pattern):
                continue
            try:
                text = (root / path).read_text(encoding='utf-8', errors='replace').lower()
            except OSError:
                continue
            for name, word in pairs:
                if name in known and known[name]['lang'] == language and (word is None or word in text):
                    if name not in found:
                        found.append(name)
            break
    return found


def _run(command, env=None):
    """Run `command` without noise; the answer keeps its output."""
    return subprocess.run(command, capture_output=True, text=True, env=env)


def _read(proc, name):
    """How much the reader read: `4 Python files`, without the numbers meant for us."""
    found = re.search(r'(\d+) files', proc.stdout or proc.stderr or '')
    count = int(found[1]) if found else 0
    return f'{count} {name} file' + ('' if count == 1 else 's')


def _stopped(language, stage, proc):
    """One line about what stopped in the `stage` of `language`."""
    said = (proc.stderr or proc.stdout or '').strip().splitlines()
    # Python tells the reason in the last line of a traceback, the other readers in their first one
    reason = said[-1 if said[0].startswith('Traceback') else 0] if said else ''
    return f'the {language} {stage} stopped' + (f': {reason}' if reason else '')
