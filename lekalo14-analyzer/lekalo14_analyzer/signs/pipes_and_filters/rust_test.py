"""Proves the pipes and filters sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""


def test_rust_pipes_and_filters_take_the_same_data_on(tmp_path, groups):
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
