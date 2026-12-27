"""Proves the command sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind='command'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    if not (tmp_path / 'vendor').exists():
        (tmp_path / 'vendor').symlink_to(VENDOR)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('\\')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


COMMANDS = '''<?php
namespace App;

interface Command {
    public function execute(): void;
}

class SendCommand implements Command {
    public function __construct(private string $address) {}
    public function execute(): void {}
}

class LogCommand implements Command {
    public function __construct(private string $message) {}
    public function execute(): void {}
}

class Invoker {
    /** @var Command */
    private $onStart;
    public function setOnStart(Command $command): void { $this->onStart = $command; }
    public function doSomethingImportant(): void { $this->onStart->execute(); }
}
'''


def test_commands_kept_by_an_invoker_is_command(tmp_path):
    """Two commands with constructor data, kept and called later by an invoker."""
    assert found(tmp_path, {'commands.php': COMMANDS}) == [
        ('App.Command', ['Command', 'SendCommand', 'LogCommand', 'Invoker'], 22)]


def test_commands_called_at_once_are_not_command(tmp_path):
    """A caller that calls execute right where it puts it keeps nothing."""
    text = COMMANDS.replace(
        "    public function doSomethingImportant(): void { $this->onStart->execute(); }",
        "    public function setOnStart(Command $command): void { $this->onStart = $command; $command->execute(); }")
    assert found(tmp_path, {'commands.php': text}) == []


def test_commands_without_an_invoker_are_not_command(tmp_path):
    """No invoker keeping them: just implementations of one contract."""
    text = COMMANDS[:COMMANDS.index('class Invoker')]
    assert found(tmp_path, {'commands.php': text}) == []


def test_a_contract_with_two_run_methods_is_not_command(tmp_path):
    """One run method only."""
    text = COMMANDS.replace("    public function execute(): void;\n}",
                            "    public function execute(): void;\n    public function undo(): void;\n}")
    assert found(tmp_path, {'commands.php': text}) == []
