"""Read file texts, infer required lines and connect patterns by type.

Search: infer required lines, find test and page links
Documentation: lekalo14_propose
"""
import ast
import fnmatch
import re
from pathlib import Path

from .files import Cache, FileInfo
from .gaps import GapError, gaps_line, gaps_path
from .judge import _imports, import_roots, resolve_import
from .propose_groups import _clean_name, _key, _partner_pairs, propose_groups

def propose_lines(root, files, known=()):
    """Required lines: labels and the few beginnings, when they stand in 9 of 10 files.

    Search: infer required lines, find test and page links
    """
    root = Path(root)
    texts = {path: _read(root / path) for path in files}
    texts = {path: text for path, text in texts.items() if text is not None}
    files = sorted(texts)
    if len(files) < 3:
        return []
    sources = {path: _sources(texts[path], path) for path in files}
    candidates = {'# * — *', '# *', '> *', 'def test_*(*'}
    for path in files:
        for line in sources[path]['doc'].splitlines():
            if ': ' in line:
                candidate = line.split(': ', 1)[0] + ': *'
                try:
                    gaps_line(candidate)
                except GapError:
                    continue
                candidates.add(candidate)
    found = []
    for candidate in candidates:
        count = sum(_stands_source(sources[path], candidate) for path in files)
        if count * 10 < len(files) * 9:
            continue
        line, targets = candidate, {}
        if line.endswith(': *'):
            label, mapped = _promoted(sources, files, line, known)
            if label is not None:
                line, targets = label, mapped
        py = Path(files[0]).suffix == '.py'
        field = ('code' if line == 'def test_*(*' else 'docstring') if py else 'text'
        found.append({'line': line, 'count': count, 'field': field, 'targets': targets})
    found = [item for item in found if not any(
        other is not item and other['count'] == item['count'] and other['line'].startswith(item['line'])
        for other in found)]
    found.sort(key=lambda item: (-item['count'], item['line']))
    return found[:4]

def propose_model(root, paths, all_paths=None):
    """The patterns with their type, required lines and the fields the type demands.

    Search: infer required lines, find test and page links
    """
    root = Path(root)
    paths = sorted(paths)
    all_paths = sorted(all_paths) if all_paths is not None else list(paths)
    patterns, taken = [], set()
    for generated in _generated_patterns(paths):
        patterns.append(generated)
        taken.update(generated["files"])
    for group in propose_groups([path for path in paths if path not in taken]):
        files = sorted(group['files'])
        taken.update(files)
        kind = _type(files)
        lines = [] if kind == 'free' else propose_lines(root, files, [p for p in all_paths if p not in files])
        patterns.append({'name': group['name'], 'path': group['path'], 'paths': [group['path']],
                         'files': files, 'type': kind, 'lines': lines, 'except': [],
                         'total': group.get('total', len(files))})
    rest = [path for path in paths if path not in taken]
    if rest:
        patterns.append({'name': 'other', 'path': None, 'paths': [], 'files': rest,
                         'type': 'free', 'lines': [], 'except': [], 'total': len(rest)})
    seen: set[str] = set()
    for pattern in patterns:
        base, count = pattern['name'], 2
        while pattern['name'] in seen:
            pattern['name'] = f'{base}_{count}'
            count += 1
        seen.add(pattern['name'])
    patterns = _merge_depth(patterns)
    _pairs(patterns)
    _docs(root, patterns)
    _uses(root, patterns)
    _conflicts(patterns, all_paths)
    return patterns

def _is_generated(path: str) -> bool:
    """A name made by a tool: hex digits, a date, or a number only."""
    stem = Path(path).stem
    if stem.isdigit():
        return True
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}([._-].*)?", stem):
        return True
    return bool(re.fullmatch(r"[0-9a-fA-F]{12,}", stem)) and any(ch.isdigit() for ch in stem)


def _generated_patterns(paths: list[str]) -> list[dict]:
    """A free pattern with a gap for each folder holding only generated names."""
    by_folder: dict[tuple[str, str], list[str]] = {}
    for path in paths:
        if _is_generated(path):
            by_folder.setdefault((str(Path(path).parent), Path(path).suffix), []).append(path)
    patterns = []
    for (parent, suffix), files in sorted(by_folder.items()):
        if any(not _is_generated(path) for path in paths
               if str(Path(path).parent) == parent):
            continue
        raw = f"{parent}/{{name}}{suffix}" if parent != "." else f"{{name}}{suffix}"
        patterns.append({"name": _clean_name(parent.rsplit("/", 1)[-1]) or "generated",
                         "path": raw, "paths": [raw], "files": sorted(files),
                         "type": "free", "lines": [], "except": [], "total": len(files)})
    return patterns


def _merge_depth(patterns):
    """Join groups under one folder that differ by one gap level and agree on lines and type."""
    out = []
    for pattern in patterns:
        if pattern['path'] is None:
            out.append(pattern)
            continue
        for kept in out:
            if kept['path'] is not None and _depth_family(kept, pattern):
                kept['paths'] = sorted(set(kept['paths'] + pattern['paths']))
                kept['files'] = sorted(set(kept['files'] + pattern['files']))
                kept['total'] = kept.get('total', len(kept['files'])) + pattern.get('total', len(pattern['files']))
                if len(kept['path'].split('/')) > len(pattern['path'].split('/')):
                    kept['path'], kept['name'] = pattern['path'], pattern['name']
                break
        else:
            out.append(pattern)
    return out

def _depth_family(first, second):
    """Whether one path only adds one folder under the common fixed parent folder."""
    if first['type'] != second['type']:
        return False
    if Path(first['files'][0]).suffix != Path(second['files'][0]).suffix:
        return False
    if _key(first['files'][0])[3] != _key(second['files'][0])[3]:
        return False
    first_lines = sorted((item['line'], item['field']) for item in first['lines'])
    second_lines = sorted((item['line'], item['field']) for item in second['lines'])
    if first_lines != second_lines:
        return False
    return any(_paths_are_depth(one, two) for one in first['paths'] for two in second['paths'])

def _paths_are_depth(first, second):
    """One path is the other plus one folder under a common fixed parent."""
    one, two = first.split('/')[:-1], second.split('/')[:-1]
    common = 0
    while common < min(len(one), len(two)) and one[common] == two[common] and not (
            '{' in one[common] or '*' in one[common]):
        common += 1
    if common == 0:
        return False
    one, two = one[common:], two[common:]
    if len(one) > len(two):
        one, two = two, one
    return len(two) == len(one) + 1 and two[:len(one)] == one

def _type(files):
    """The type of a pattern from its files: test, page, code, data or free."""
    if _key(files[0])[3]:
        return 'test'
    return {'.md': 'page', '.py': 'code', '.txt': 'data', '.json': 'data',
            '.csv': 'data', '.yaml': 'data'}.get(Path(files[0]).suffix, 'free')

def _uses(root, patterns):
    """Fill uses for code from the project imports its files make today."""
    owner = {path: pattern['name'] for pattern in patterns for path in pattern['files']}
    cache = Cache()
    infos = []
    for path in sorted(owner):
        if not path.endswith('.py'):
            continue
        text = _read(Path(root) / path)
        if text is not None:
            infos.append(FileInfo(path=path, text=text))
    paths = [info.path for info in infos]
    roots = import_roots(infos, cache)
    by_path = {info.path: info for info in infos}
    for pattern in patterns:
        if pattern['type'] != 'code':
            continue
        used = set()
        for path in pattern['files']:
            info = by_path.get(path)
            if info is None:
                continue
            for _line, module in _imports(info, cache):
                for target in resolve_import(module, path, paths, roots):
                    used.add(owner[target])
        pattern['uses'] = sorted(used)


def _pairs(patterns):
    """Fill test and tests from the pair of patterns that differs only by the test suffix."""
    for code in (pattern for pattern in patterns if pattern['type'] == 'code'):
        best = None
        for test in (pattern for pattern in patterns if pattern['type'] == 'test'):
            pairs = _partner_pairs(code['files'], test['files'])
            if not pairs or len(pairs) * 10 < len(code['files']) * 9 \
                    or len(pairs) * 10 < len(test['files']) * 9:
                continue
            if best is None or len(pairs) > len(best[1]) or (
                    len(pairs) == len(best[1]) and test['name'] < best[0]['name']):
                best = (test, pairs)
        if best is None:
            code['test'] = 'none, TODO'
            continue
        test, pairs = best
        code['test'] = _field_path(code, test, pairs, True)
        test['tests'] = _field_path(test, code, [(t, c) for c, t in pairs], True)
    for pattern in patterns:
        if pattern['type'] == 'test':
            pattern.setdefault('tests', 'none, TODO')
        elif pattern['type'] == 'code':
            pattern.setdefault('test', 'none, TODO')
            pattern.setdefault('doc', 'none, TODO')
        elif pattern['type'] == 'data':
            pattern['read_by'] = 'none, TODO'

def _field_path(own, other, pairs, own_names):
    """A path for a demanded field, using the gap names of the own pattern."""
    if not pairs or own['path'] is None or other['path'] is None:
        return 'none, TODO'
    own_matcher, other_matcher = gaps_path(own['path']), gaps_path(other['path'])
    for first, second in pairs:
        source, target = (first, second) if own_names else (second, first)
        names = own_matcher.match(source)
        if names is None or other_matcher.fill(names) != target:
            return 'none, TODO'
    return other['path']

def _docs(root, patterns):
    """Fill doc from a {page} line, or from a page with the same stem."""
    pages = [path for pattern in patterns if pattern['type'] == 'page' for path in pattern['files']]
    for pattern in patterns:
        if pattern['type'] == 'code':
            pattern['doc'] = _doc_from_line(root, pattern) or _doc_from_stem(pattern, pages) or 'none, TODO'

def _doc_from_line(root, pattern):
    """The page path built from a promoted Word: {page} line."""
    for line in pattern['lines']:
        if '{page}' not in line['line'] or not line['targets']:
            continue
        pairs = []
        matcher = gaps_line(line['line'])
        for path in pattern['files']:
            text = _read(root / path)
            if text is None:
                continue
            found = matcher.lines(_sources(text, path)['doc'])
            names = found[0][1] if found else None
            if names and 'page' in names and line['targets'].get(names['page']):
                word = names['page']
                pairs.append((word, line['targets'][word]))
        if len(pairs) * 10 < len(pattern['files']) * 9:
            continue
        parents = {Path(target).parent.as_posix() for _, target in pairs}
        suffixes = {Path(target).suffix for _, target in pairs}
        if len(parents) == 1 and len(suffixes) == 1 and all(Path(target).stem == word for word, target in pairs):
            parent, suffix = next(iter(parents)), next(iter(suffixes))
            raw = (parent + '/' if parent not in ('', '.') else '') + '{page}' + suffix
            try:
                checker = gaps_path(raw)
            except GapError:
                return None
            if all(checker.fill({'page': word}) == target for word, target in pairs):
                return raw
    return None

def _doc_from_stem(pattern, pages):
    """The page path when the page has the same stem as the code file."""
    pairs = []
    for path in pattern['files']:
        matches = [page for page in pages if Path(page).stem == Path(path).stem]
        if matches:
            matches.sort(key=lambda page: (Path(page).suffix != '.md', page))
            pairs.append((path, matches[0]))
    if not pairs or len(pairs) * 10 < len(pattern['files']) * 9:
        return None
    parents = {Path(target).parent.as_posix() for _, target in pairs}
    suffixes = {Path(target).suffix for _, target in pairs}
    if len(parents) != 1 or len(suffixes) != 1:
        return None
    parent, suffix = next(iter(parents)), next(iter(suffixes))
    own = gaps_path(pattern['path'])
    filename = pattern['path'].rsplit('/', 1)[-1]
    own_suffix = Path(pattern['files'][0]).suffix
    stem = filename[:-len(own_suffix)] if own_suffix and filename.endswith(own_suffix) else filename
    raw = (parent + '/' if parent not in ('', '.') else '') + stem + suffix
    try:
        checker = gaps_path(raw)
    except GapError:
        return None
    for path, target in pairs:
        names = own.match(path)
        if names is None or checker.fill(names) != target:
            return None
    return raw

def _conflicts(patterns, all_paths):
    """Add except paths when a pattern path also fits files of another pattern."""
    for pattern in patterns:
        if pattern['path'] is None:
            continue
        matcher, own = gaps_path(pattern['path']), set(pattern['files'])
        conflicts = [path for path in all_paths if not _builtin(path) and path not in own
                     and matcher.match(path) is not None]
        excepts = []
        for other in patterns:
            if other is pattern or other['path'] is None:
                continue
            hits = set(conflicts) & set(other['files'])
            if not hits or hits != set(other['files']):
                continue
            if any(gaps_path(other['path']).match(path) is not None for path in own):
                continue
            short = _short_except(pattern['path'], other['path'], pattern['files'], hits)
            if short not in excepts:
                excepts.append(short)
            conflicts = [path for path in conflicts if path not in hits]
        for path in sorted(conflicts):
            if path not in excepts:
                excepts.append(path)
        pattern['except'] = excepts

def _short_except(own_path: str, other_path: str, own_files, hits) -> str:
    """A short except for a partner path differing by a fixed `_test` or `test_` mark."""
    own_parts, other_parts = own_path.split("/"), other_path.split("/")
    if len(own_parts) != len(other_parts):
        return other_path
    folders = []
    for own_folder, other_folder in zip(own_parts[:-1], other_parts[:-1]):
        if "{" in own_folder or "{" in other_folder or "*" in own_folder or "*" in other_folder:
            folders.append("*")
        elif own_folder == other_folder:
            folders.append(own_folder)
        else:
            return other_path
    own_name, other_name = own_parts[-1], other_parts[-1]
    own_stem, dot, own_ext = own_name.rpartition(".")
    other_stem, dot2, other_ext = other_name.rpartition(".")
    if not dot or not dot2 or own_ext != other_ext:
        return other_path
    if other_stem.startswith(own_stem) and len(other_stem) > len(own_stem) \
            and not any(ch in "{}*" for ch in other_stem[len(own_stem):]):
        stem = "*" + other_stem[len(own_stem):]
    elif other_stem.endswith(own_stem) and len(other_stem) > len(own_stem) \
            and not any(ch in "{}*" for ch in other_stem[:-len(own_stem)]):
        stem = other_stem[:-len(own_stem)] + "*"
    else:
        return other_path
    candidate = "/".join(folders + [stem + "." + own_ext])
    try:
        matcher = gaps_path(candidate)
    except GapError:
        return other_path
    if all(matcher.match(path) is not None for path in hits) \
            and not any(matcher.match(path) is not None for path in own_files):
        return candidate
    return other_path


def _builtin(path):
    """Whether a path is a file of a built-in pattern, at the place its pattern names."""
    name = path.rsplit('/', 1)[-1]
    if path.startswith('.lekalo14/') or name in {'__init__.py', 'test_lekalo14.py', 'conftest.py'}:
        return True
    if '/' in path:
        return False
    return name in {'README.md', 'LICENSE', '.gitignore', 'pyproject.toml', 'pytest.ini'} \
        or fnmatch.fnmatch(name, 'requirements*.txt')

def _read(path):
    try:
        return Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return None

def _sources(text, path):
    """The docstring text and the code text a line candidate may stand in."""
    code = '\n'.join(line.strip() for line in text.splitlines()[:40])
    if Path(path).suffix != '.py':
        return {'doc': code, 'code': code}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {'doc': '', 'code': code}
    found = ast.get_docstring(tree, clean=False) or ''
    return {'doc': '\n'.join(line.strip() for line in found.splitlines()[:40]), 'code': code}

def _stands_source(source, candidate):
    """Whether a candidate stands in the given source text."""
    where = 'code' if candidate == 'def test_*(*' else 'doc'
    try:
        return bool(gaps_line(candidate).lines(source[where]))
    except GapError:
        return False

def _promoted(sources, files, candidate, known):
    """Turn 'Word: *' into 'Word: {page}' when the word leads to another pattern's file."""
    prefix = candidate[:-1]
    mapping, hits = {}, 0
    for path in files:
        for line in sources[path]['doc'].splitlines():
            if not line.startswith(prefix):
                continue
            word = line[len(prefix):].strip()
            if not word or ' ' in word or any(ch not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-' for ch in word):
                continue
            matches = [item for item in known if item != path and Path(item).stem == word]
            if matches:
                matches.sort(key=lambda item: (Path(item).suffix != '.md', item))
                mapping[word] = matches[0]
                hits += 1
            break
    if hits * 10 < len(files) * 9 or not mapping:
        return None, {}
    promoted = prefix + '{page}'
    try:
        gaps_line(promoted)
    except GapError:
        return None, {}
    if sum(_stands_source(sources[path], promoted) for path in files) * 10 < len(files) * 9:
        return None, {}
    return promoted, mapping
