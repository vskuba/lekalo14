"""Proves the singleton sign on small PHP sources: what it finds and what it must not find."""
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

WRAPPED = """<?php
namespace App;
interface Mail { public function send($x); public function check($x); }
class Plain implements Mail { public function send($x) {} public function check($x) {} }
"""


def one_class(tmp_path, body, *, head=WRAPPED, extra='', implements='implements Mail', given='private Mail $inner'):
    """The groups of a class that holds an object and has this body of send()."""
    (tmp_path / 'src').mkdir()
    (tmp_path / 'vendor').symlink_to(VENDOR)
    (tmp_path / 'src/a.php').write_text(f'{head}class Wrap {implements} {{ private $kept; private ?Mail $late = null; public function __construct({given}) {{}} '
                                        f'public function send($x) {{ {body} }} public function check($x) {{}} {extra} }}')
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [g['kind'] for one in json.loads(out.read_text()) for g in one.get('groups', ())]


def test_a_private_constructor_with_a_kept_static_object_is_singleton(tmp_path):
    head = '''<?php
class Only { private static $one; private function __construct() {} public static function get() { return self::$one ??= new self; } }
class Plain { private static $one; public function __construct() {} public static function get() { return self::$one ??= new self; } }
interface Mail {}
'''
    assert one_class(tmp_path, '', head=head) == ['singleton']


def test_a_public_constructor_is_no_singleton(tmp_path):
    head = '''<?php
class Open { private static $one; public function __construct() {} public static function get() { return self::$one ??= new self; } }
interface Mail {}
'''
    assert one_class(tmp_path, '', head=head) == []
