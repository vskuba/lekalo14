"""Proves the chain of responsibility sign on small PHP sources: what it finds and what it must not find."""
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


@pytest.mark.parametrize('body, kind', [
    ('if ($x > 1) { return $this->work($x); } return $this->inner->send($x);', 'chain_of_responsibility'),
    ('if (!$this->work($x)) { $this->inner->send($x); }', 'chain_of_responsibility'),
])
def test_what_a_chain_link_does_with_the_call(tmp_path, body, kind):
    """Does the work itself on some way and passes it on otherwise."""
    assert one_class(tmp_path, body) == [kind]


def test_a_chain_whose_next_link_comes_with_the_call(tmp_path):
    """handle($request, callable $next); a sort by $next is no chain, no parent has the method."""
    extra = 'public function handle($x, callable $next) { return $next($x); }'
    (tmp_path / 'a').mkdir()
    (tmp_path / 'b').mkdir()
    assert one_class(tmp_path / 'a', '', extra=extra) == []
    head = WRAPPED.replace('public function check($x); }', 'public function check($x); public function handle($x, callable $next); }')
    assert one_class(tmp_path / 'b', '', extra=extra, head=head) == ['chain_of_responsibility']
