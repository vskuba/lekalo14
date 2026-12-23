"""Performance: a thousand files check in under two seconds."""
import subprocess
import time

from lekalo14 import lekalo14_check


def test_thousand_files_under_two_seconds(tmp_path):
    """1000 files, one free pattern: the whole check stays under 2 seconds."""
    root = tmp_path / "proj"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for index in range(1000):
        folder = root / f"src/pkg{index % 50}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"mod{index}.py").write_text("x = 1\n")
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(
        "source:\n  why: Source files.\n  files: 'src/**/*.py'\n  type: free\n")
    started = time.perf_counter()
    assert lekalo14_check(root) == []
    assert time.perf_counter() - started < 2.0


def _committed_project(root, patterns, files):
    """A git repository on master with one base commit."""
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=root, check=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    folder = root / ".lekalo14"
    folder.mkdir()
    (folder / "project.yaml").write_text("format: 1\n")
    (folder / "patterns.yaml").write_text(patterns)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "base"], cwd=root, check=True)


def test_each_file_is_parsed_at_most_once(tmp_path, monkeypatch):
    """One run parses every file once: docstring, fingerprint, uses and links share the tree."""
    import ast
    from lekalo14.cli import main
    root = tmp_path / "proj"
    patterns = """code:
  type: code
  why: Code needs search.
  files: "app/{name}.py"
  docstring: "Search: *"
  test: "app/{name}_test.py"
  doc: "docs/{name}.md"
  uses: []
test:
  type: test
  why: Tests prove code.
  files: "app/{name}_test.py"
  code: "def test_*(*"
  tests: "app/{name}.py"
docs_page:
  type: page
  why: Pages describe code.
  files: "docs/{name}.md"
"""
    files = {}
    for name in ("a", "b", "c"):
        files[f"app/{name}.py"] = f'"""Topic {name}.\n\nSearch: {name}\n"""\n'
        files[f"app/{name}_test.py"] = (
            f"import app.{name}\n\ndef test_{name}():\n    assert True\n")
        files[f"docs/{name}.md"] = f"# Page {name}\n\nSee `app/{name}.py`.\n"
    _committed_project(root, patterns, files)
    lines = (root / "app/a.py").read_text()
    lines2 = (root / "app/b.py").read_text()
    lines3 = (root / "app/c.py").read_text()
    real_parse = ast.parse
    counts = {}

    def counting_parse(source, *args, **kwargs):
        text = source.decode() if isinstance(source, bytes) else source
        counts[text] = counts.get(text, 0) + 1
        return real_parse(source, *args, **kwargs)

    monkeypatch.setattr(ast, "parse", counting_parse)
    main(["check", "--profile", "soft", str(root)])
    assert set(counts) >= {lines, lines2, lines3}
    assert max(counts.values()) == 1


def test_git_process_count_does_not_depend_on_file_count(tmp_path, monkeypatch):
    """The base description costs a constant number of git processes however many files."""
    from lekalo14 import lekalo14_check
    patterns = "tool:\n  type: free\n  why: Tools.\n  files: 'tools/**'\n"

    def make(name, count):
        root = tmp_path / name
        files = {f"tools/f{index}.py": f"x = {index}\n" for index in range(count)}
        _committed_project(root, patterns, files)
        subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=root, check=True)
        return root

    def git_calls(root):
        real_run = subprocess.run
        seen = []

        def counting_run(*args, **kwargs):
            command = args[0] if args else kwargs.get("args")
            if command and command[0] == "git":
                seen.append(command)
            return real_run(*args, **kwargs)

        monkeypatch.setattr(subprocess, "run", counting_run)
        try:
            lekalo14_check(root)
        finally:
            monkeypatch.setattr(subprocess, "run", real_run)
        return len(seen)

    small = make("small", 2)
    large = make("large", 30)
    assert git_calls(small) == git_calls(large)
