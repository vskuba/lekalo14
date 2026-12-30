"""Proves the pipes and filters sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""
from lekalo14_analyzer.trees import scan_tree


def scanned(tmp_path, files):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    return {one['name']: one for one in rows}, bad


def groups(tmp_path, text):
    at, bad = scanned(tmp_path, {'a.rs': text})
    assert not bad
    return {(g['kind'], g['name'].split('.')[-1], len(g['parts'])) for one in at.values() for g in one.get('groups', ())}


def test_rust_pipes_and_filters_take_the_same_data_on(tmp_path):
    head = '''pub fn validate(data: String) -> String { data }
        pub fn sanitize(data: String) -> String { data }
        pub fn enrich(data: String) -> String { data }
        '''
    assert groups(tmp_path, head + '''pub fn run(data: String) -> String {
            let mut data = validate(data); data = sanitize(data); data = enrich(data); data }''') == {
        ('pipes_and_filters', 'run', 3)}
    assert groups(tmp_path, '''pub fn validate(data: Result<String, String>) -> Result<String, String> { data }
        pub fn sanitize(data: String) -> String { data }
        pub fn enrich(data: String) -> String { data }
        pub fn audit(data: String) -> String { data }
        pub fn run(data: Result<String, String>) -> Result<String, String> {
            validate(data).map(|s| sanitize(s)).map(|s| enrich(s)).map(|s| audit(s)) }''') == {
        ('pipes_and_filters', 'run', 3)}
    # look-alikes: only two filters, and the same filter twice
    assert not groups(tmp_path, head + '''pub fn run(data: String) -> String {
            let mut data = validate(data); data = sanitize(data); data }''')
    assert not groups(tmp_path, head + '''pub fn run(data: String) -> String {
            let mut data = validate(data); data = sanitize(data); data = sanitize(data); data }''')
