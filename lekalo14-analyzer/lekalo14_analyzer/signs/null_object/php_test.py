"""Proves the null_object sign on small PHP sources: what it finds and what it must not find."""
import json
import os
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'scan.php'
VENDOR = Path(os.environ['LEKALO14_PHP_VENDOR']) if os.environ.get('LEKALO14_PHP_VENDOR') else None
pytestmark = pytest.mark.skipif(
    not VENDOR or not (VENDOR / 'nikic/php-parser').is_dir(),
    reason='LEKALO14_PHP_VENDOR is not set' if not VENDOR else 'no nikic/php-parser in LEKALO14_PHP_VENDOR')


def found(tmp_path, files, kind='null_object', source='src'):
    """The groups of one kind of a small project."""
    (tmp_path / source).mkdir(parents=True, exist_ok=True)
    if not (tmp_path / 'vendor').exists():
        (tmp_path / 'vendor').symlink_to(VENDOR)
    for name, text in files.items():
        (tmp_path / source / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), source], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('\\')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


CONTRACT = '''<?php
namespace App;

interface Context {
    public function getBasePath(): string;
    public function isSecure(): bool;
}

class RealContext implements Context {
    public function getBasePath(): string { return '/app'; }
    public function isSecure(): bool { return true; }
}

class NullContext implements Context {
    public function getBasePath(): string { return ''; }
    public function isSecure(): bool { return false; }
}
'''


def test_a_class_of_neutral_answers_is_null_object(tmp_path):
    """All methods do nothing, the interface has real work elsewhere."""
    assert found(tmp_path, {'context.php': CONTRACT}) == [('App.NullContext', ['Context', 'NullContext'], 15)]


def test_a_class_under_a_tests_path_is_judged_by_structure(tmp_path):
    """The folder name is no proof: the same neutral class is found under Tests."""
    assert found(tmp_path, {'context.php': CONTRACT}, source='src/Tests') == [
        ('App.NullContext', ['Context', 'NullContext'], 15)]


def test_an_empty_void_class_is_null_object(tmp_path):
    """Empty void methods count as doing nothing."""
    text = CONTRACT.replace(
        "    public function getBasePath(): string { return ''; }\n    public function isSecure(): bool { return false; }",
        "    public function getBasePath(): string { return ''; }\n    public function isSecure(): bool {}")
    assert found(tmp_path, {'context.php': text}) == [('App.NullContext', ['Context', 'NullContext'], 15)]


def test_a_class_with_one_real_method_is_not_null_object(tmp_path):
    """One method doing work breaks the rule."""
    text = CONTRACT.replace("public function isSecure(): bool { return false; }",
                            "public function isSecure(): bool { return $this->check(); }")
    assert found(tmp_path, {'context.php': text}) == []


def test_a_class_that_throws_is_not_null_object(tmp_path):
    """Throwing is work, not nothing."""
    text = CONTRACT.replace("public function getBasePath(): string { return ''; }",
                            "public function getBasePath(): string { throw new \\RuntimeException(); }")
    assert found(tmp_path, {'context.php': text}) == []


def test_hooks_of_a_parent_with_empty_methods_are_not_null_object(tmp_path):
    """If the parent's own methods are empty too, there is no real work to stand against."""
    text = '''<?php
namespace App;

abstract class Base {
    public function hook(): void {}
}

class Child extends Base {
    public function hook(): void {}
}
'''
    assert found(tmp_path, {'base.php': text}) == []


def test_an_empty_hook_of_an_error_object_is_not_null_object(tmp_path):
    """An exception answering a tip hook with null is an error, not an absent object."""
    text = '''<?php
namespace App;

abstract class BaseError extends \\Exception {
    abstract public function getTip(): ?string;
}

class RealError extends BaseError {
    public function getTip(): ?string { return 'fix it'; }
}

class QuietError extends BaseError {
    public function getTip(): ?string { return null; }
}
'''
    assert found(tmp_path, {'errors.php': text}) == []


def test_giving_back_the_argument_is_work_not_nothing(tmp_path):
    """Handing the argument straight back is work, not nothing."""
    text = CONTRACT.replace(
        "    public function isSecure(): bool { return false; }",
        "    public function isSecure(): bool { return false; }\n    public function getBasePath(): string { return $this->path; }")
    text = text.replace("class NullContext implements Context {\n    public function getBasePath(): string { return ''; }",
                        "class NullContext implements Context {\n    public function getBasePath(): string { return $path; }")
    # NullContext now hands the argument back in getBasePath; RealContext still works.
    assert found(tmp_path, {'context.php': text}) == []


def test_writing_only_one_of_two_abstract_methods_is_not_null_object(tmp_path):
    """It must write all abstract methods it inherits."""
    text = CONTRACT.replace(
        "class NullContext implements Context {\n    public function getBasePath(): string { return ''; }\n    public function isSecure(): bool { return false; }\n}",
        "class NullContext implements Context {\n    public function getBasePath(): string { return ''; }\n}")
    assert found(tmp_path, {'context.php': text}) == []


def test_an_empty_answer_under_a_working_parent_is_not_null_object(tmp_path):
    """A request without a body: its parent signs and sends it, so the object does work."""
    text = '''<?php
namespace App;
abstract class Request {
    abstract public function body(): array;
    public function headers(): array { return ['Sign' => md5(json_encode($this->body()))]; }
}
class Pay extends Request { public function body(): array { return ['sum' => 5]; } }
class ListCoins extends Request { public function body(): array { return []; } }
'''
    assert found(tmp_path, {'request.php': text}) == []
    quiet = text.replace("return ['Sign' => md5(json_encode($this->body()))];", 'return [];')
    assert [one[0] for one in found(tmp_path, {'request.php': quiet})] == ['App.ListCoins']
