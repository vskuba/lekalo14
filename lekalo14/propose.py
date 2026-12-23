"""Read a project and propose its pattern files.

Search: read a project into patterns, draft pattern files
Documentation: lekalo14_propose
"""
from __future__ import annotations

import ast
import os
import subprocess
from pathlib import Path

from .propose_groups import propose_groups
from .propose_lines import _builtin, _read, _sources, _stands_source, propose_lines, propose_model

TEST_FILE = 'tests/test_lekalo14.py'
_TEST = '''"""Check that the project obeys its patterns, from any folder."""

from pathlib import Path

from lekalo14 import lekalo14_check


def test_lekalo14():
    """Assert the project passes its patterns, so a broken pattern fails here."""
    assert lekalo14_check(Path(__file__).parents[1]) == []


if __name__ == "__main__":
    test_lekalo14()
'''

def propose_files(root):
    """All files init writes: the pattern folder that proposes them and the test.

    Search: read a project into patterns, draft pattern files
    """
    root = Path(root)
    all_paths = _tracked_files(root)
    paths = []
    for path in all_paths:
        if _builtin(path):
            continue
        text = _read(root / path)
        if _is_check_test(path, text):
            continue
        paths.append(path)
    patterns = propose_model(root, paths, all_paths=all_paths)
    if not patterns:
        patterns = [{'name': 'source', 'path': '**/*.py', 'paths': ['**/*.py'],
                     'files': [], 'type': 'free', 'lines': [], 'except': [], 'total': 0}]
    return {
        '.lekalo14/project.yaml': 'format: 1\n',
        '.lekalo14/patterns.yaml': _patterns_yaml(root, patterns),
        '.lekalo14/links.yaml': '{}\n',
        TEST_FILE: _TEST,
    }

def _is_check_test(path, text):
    """Whether this is the built-in test that calls the check, not code that names it."""
    if path == TEST_FILE:
        return True
    if text is None or Path(path).suffix != '.py':
        return False
    name = Path(path).name
    if not (name.startswith('test_') or name.endswith('_test.py')):
        return False
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == 'lekalo14_check':
            return True
        if isinstance(func, ast.Attribute) and func.attr == 'lekalo14_check':
            return True
    return False

def _tracked_files(root):
    """The tracked files of a git checkout, in a stable order."""
    clean = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    try:
        done = subprocess.run(
            ['git', '-c', 'core.fsmonitor=false', '-C', str(root), 'ls-files', '-z',
             '--cached', '--others', '--exclude-standard'],
            env=clean, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        out = []
        for base, dirs, names in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in {'.git', '__pycache__'})
            for name in sorted(names):
                out.append(Path(base, name).relative_to(root).as_posix())
        return sorted(out)
    names = sorted(part.decode('utf-8') for part in done.stdout.split(b'\0') if part)
    return [name for name in names if (Path(root) / name).is_file()]

def _patterns_yaml(root, patterns):
    """Write patterns.yaml by hand, each pattern with its count on the line above."""
    blocks = []
    for pattern in patterns:
        total = pattern.get('total', len(pattern['files']))
        covered = 0
        for path in pattern['files']:
            text = _read(Path(root) / path)
            if text is not None and all(_stands_source(_sources(text, path), item['line']) for item in pattern['lines']):
                covered += 1
        lines = [f'# {covered} of {total}', f"{pattern['name']}:"]
        lines.append(f"  type: {pattern['type']}")
        lines.append('  why: TODO')
        if pattern['path'] is not None:
            paths = pattern.get('paths') or [pattern['path']]
            value = _list_value(paths) if len(paths) > 1 else _yaml_text(paths[0])
        else:
            value = _list_value(pattern['files'])
        lines.append('  files:' + value if value.startswith('\n') else f'  files: {value}')
        if pattern['except']:
            value = _list_value(pattern['except'])
            lines.append('  except:' + value if value.startswith('\n') else f'  except: {value}')
        for field in ('text', 'docstring', 'code'):
            items = [item for item in pattern['lines'] if item['field'] == field]
            if not items:
                continue
            lines.append(f'  {field}:')
            for item in items:
                lines.append(f"    # {item['count']} of {len(pattern['files'])}")
                lines.append(f"    - {_yaml_text(item['line'], force=True)}")
        if pattern['type'] == 'code':
            lines.append(f"  test: {_yaml_text(pattern.get('test', 'none, TODO'))}")
            lines.append(f"  doc: {_yaml_text(pattern.get('doc', 'none, TODO'))}")
            uses = pattern.get('uses', [])
            value = 'none, nothing imported today' if not uses else '[' + ', '.join(
                _yaml_text(name, flow=True) for name in uses) + ']'
            lines.append(f'  uses: {value}')
        elif pattern['type'] == 'test':
            lines.append(f"  tests: {_yaml_text(pattern.get('tests', 'none, TODO'))}")
        elif pattern['type'] == 'data':
            lines.append(f"  read_by: {_yaml_text(pattern.get('read_by', 'none, TODO'))}")
        blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks) + ('\n' if blocks else '')

def _list_value(items):
    """One item stands alone; several are a compact list or a block list when long."""
    if len(items) == 1:
        return _yaml_text(items[0])
    if len(items) <= 4:
        return '[' + ', '.join(_yaml_text(item, flow=True) for item in items) + ']'
    inner = ', '.join(_yaml_text(item, flow=True) for item in items)
    if len(inner) <= 70:
        return '[' + inner + ']'
    return '\n' + '\n'.join(f'    - {_yaml_text(item)}' for item in items)

def _yaml_text(raw, force=False, flow=False):
    """A YAML scalar that reads back as exactly the same text."""
    special = '#-?:,[]{}&*!|>\'\"%@` '
    unsafe = (force or not raw or raw[0] in special or raw != raw.strip()
              or ': ' in raw or '#' in raw or raw.endswith(':')
              or any(ch in raw for ch in '\'\"'))
    if flow:
        unsafe = unsafe or any(ch in raw for ch in ',[]{}')
    if unsafe or raw in {'yes', 'no', 'true', 'false', 'null', '~'}:
        out = raw.replace('\\', '\\\\').replace('"', '\\"')
        out = out.replace('\n', '\\n').replace('\t', '\\t')
        return '"' + out + '"'
    return raw
