"""Files alike by name and place, with the lines their files require.

Search: group project paths by shape, name pattern groups
Documentation: lekalo14_propose
"""
from __future__ import annotations

from pathlib import Path

from ..gaps import GapError, gaps_path
from .base import Draft, _clean_name, _key
from .sources import propose_lines

_PATH_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")

def step(draft: Draft) -> Draft:
    """Group the paths no earlier step took, and ask each group for its required lines."""
    taken = draft.taken
    for group in propose_groups([path for path in draft.paths if path not in taken]):
        files = sorted(group["files"])
        lines = propose_lines(draft.root, files)
        draft.patterns.append({"name": group["name"], "path": group["path"],
                               "paths": [group["path"]], "files": files,
                               "lines": lines, "except": [],
                               "total": group.get("total", len(files))})
    return draft


def propose_groups(paths):
    """Group paths whose shape is the same and give each group one path with gaps.

    Search: group project paths by shape, name pattern groups
    """
    buckets = {}
    for path in paths:
        buckets.setdefault(_key(path), []).append(path)
    found = []
    for key, files in sorted(buckets.items()):
        files = sorted(files)
        if len(files) < 3:
            continue
        template = _template(files)
        if template is None:
            continue
        matcher = gaps_path(template)
        fitted = [path for path in files if matcher.match(path) is not None]
        if len(fitted) < 3:
            continue
        found.append({'name': '', 'path': template, 'files': fitted, 'key': key, 'total': len(files)})
    return _assign_names(found)

def _partner_pairs(code_files, test_files):
    """Pairs of a code file and its test, by test_ prefix or _test suffix in any folder."""
    by_name = {}
    for test in test_files:
        path = Path(test)
        stem = path.stem
        if stem.endswith('_test'):
            name = stem[:-5]
        elif stem.startswith('test_'):
            name = stem[5:]
        else:
            continue
        if name:
            by_name.setdefault(name, []).append(test)
    pairs = []
    for code in code_files:
        options = by_name.get(Path(code).stem, [])
        if options:
            options = sorted(options, key=lambda test: (
                Path(test).parent != Path(code).parent, test))
            pairs.append((code, options[0]))
    return pairs

def _assign_names(groups):
    """Name patterns after the test partner, a fixed folder, a stem ending or a suffix."""
    used = set()
    for is_test in (False, True):
        for group in (item for item in groups if item['key'][3] == is_test):
            partner = None
            if is_test:
                best = []
                for code in (item for item in groups if not item['key'][3]):
                    pairs = _partner_pairs(code['files'], group['files'])
                    if pairs and (len(pairs) >= 2 or len(pairs) * 2 >= len(group['files'])):
                        best.append((len(pairs), code['name']))
                partner = max(best)[1] if best else None
            candidates = _name_candidates(group, partner)
            name = next((item for item in candidates if item not in used), None)
            if name is None:
                base = candidates[0] if candidates else 'pattern'
                count = 2
                while f'{base}_{count}' in used:
                    count += 1
                name = f'{base}_{count}'
            used.add(name)
            group['name'] = name
    return groups

def _name_candidates(group, partner=None):
    """Plain names from the test partner, fixed folder, stem ending or suffix."""
    files = group['files']
    candidates = [partner + '_test'] if partner else []
    folder = _fixed_folder(group['path'], files, group['key'][3] and not partner)
    if folder:
        candidates.append(folder)
    stems = [Path(path).stem for path in files]
    ending = ''
    for chars in zip(*[stem[::-1] for stem in stems]):
        if len(set(chars)) != 1:
            break
        ending = chars[0] + ending
    ending = _clean_name(ending)
    if ending:
        candidates.append(ending)
    if group['key'][3] and not partner:
        base = candidates[0] if candidates else ''
        if base and not base.endswith('test'):
            candidates.append(base + '_test')
    if not candidates:
        suffix = Path(files[0]).suffix.lstrip('.')
        if suffix:
            candidates.append(suffix)
    out = []
    for candidate in candidates:
        candidate = _clean_name(candidate)
        if candidate and candidate not in out:
            out.append(candidate)
    return out or ['pattern']

def _fixed_folder(template, files, keep_repeated=False):
    """The last fixed folder, skipping layout and generic container folders."""
    raw = [part for part in template.split('/')[:-1]
           if part and not part.startswith('.') and not any(ch in part for ch in '{}*')]
    folders = [part for part in raw if part not in {'src', 'lib'}]
    if not folders:
        return ''
    if folders[-1] == 'fixtures' and len(folders) > 1:
        folder = folders[-2]
    elif keep_repeated or len(folders) < 2:
        folder = folders[-1]
    else:
        stems = [Path(path).stem for path in files]
        folder = folders[-1]
        if all(stem == folder or stem.startswith(folder + '_') for stem in stems):
            folder = folders[-2]
    return {'tools': 'tool', 'docs': 'doc', 'tests': 'test'}.get(folder, folder)

def _template(files):
    """One path with gaps for files of one group, or None when it is not safe."""
    split = [path.split('/') for path in files]
    depth = len(split[0])
    if any(len(parts) != depth for parts in split):
        return None
    out, gaps = [], 0
    for index in range(depth - 1):
        values = [parts[index] for parts in split]
        if len(set(values)) == 1:
            out.append(values[0])
            continue
        gap = 'topic' if gaps == 0 else ('part' if gaps == 1 else f'part{gaps}')
        gaps += 1
        out.append(_segments(values, gap))
    stem = _stem_template([Path(path).stem for path in files], split)
    if stem is None:
        return None
    raw = '/'.join(out + [stem + Path(files[0]).suffix])
    try:
        gaps_path(raw)
    except GapError:
        return None
    return raw

def _segments(values, gap):
    """A fixed suffix stays, the rest becomes the gap; a bad segment becomes a star."""
    suffix = _common_suffix(values)
    keep = [value[:-len(suffix)] if suffix else value for value in values]
    bad = sum(1 for value in keep if any(ch not in _PATH_CHARS for ch in value))
    if bad * 10 > len(values) or any(not value for value in keep):
        return '*' + suffix if suffix else '*'
    return '{' + gap + '}' + suffix

def _stem_template(stems, split):
    """The file stem, repeating the first folder gap with a prefix and {matter?} when it fits."""
    prefix = suffix = ''
    if stems and all(stem.endswith('_test') for stem in stems):
        suffix, stems = '_test', [stem[:-5] for stem in stems]
    elif stems and all(stem.startswith('test_') for stem in stems):
        prefix, stems = 'test_', [stem[5:] for stem in stems]
    columns = [index for index in range(len(split[0]) - 1)
               if len({parts[index] for parts in split}) > 1]
    if columns:
        index = columns[0]
        folder_values = [parts[index] for parts in split]
        ending = _common_suffix(folder_values)
        gap_values = [value[:-len(ending)] if ending else value for value in folder_values]
        if sum(stem.startswith(value + '_') for stem, value in zip(stems, gap_values)) * 10 >= len(stems) * 9:
            return prefix + '{topic}_{matter?}' + suffix
    if len(set(stems)) == 1:
        fixed = stems[0]
        if any(ch not in _PATH_CHARS for ch in fixed):
            return prefix + '*' + suffix
        return prefix + fixed + suffix
    bad = sum(any(ch not in _PATH_CHARS for ch in stem) for stem in stems)
    if bad * 10 > len(stems) or any(not stem for stem in stems):
        return prefix + '*' + suffix
    return prefix + '{name}' + suffix

def _common_suffix(values):
    """A common ending that is only punctuation, such as the underscore of topics."""
    suffix = ''
    for chars in zip(*[value[::-1] for value in values]):
        if len(set(chars)) != 1:
            break
        suffix = chars[0] + suffix
    keep = 0
    for ch in reversed(suffix):
        if ch.isalnum():
            break
        keep += 1
    return suffix[-keep:] if keep else ''
