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

LOOP_COMMANDS = '''<?php
namespace App;

interface Job {
    public function execute(): void;
}

class SendJob implements Job {
    public function __construct(private string $address) {}
    public function execute(): void {}
}

class LogJob implements Job {
    public function __construct(private string $message) {}
    public function execute(): void {}
}

class Queue {
    /** @var Job[] */
    private array $queue = [];
    public function push(Job $job): void { $this->queue[] = $job; }
    public function runAll(): void { foreach ($this->queue as $job) { $job->execute(); } }
}
'''


def test_commands_run_in_a_loop_is_command(tmp_path):
    """An invoker that keeps jobs in a list and runs all of them in a loop."""
    assert found(tmp_path, {'queue.php': LOOP_COMMANDS}) == [
        ('App.Job', ['Job', 'SendJob', 'LogJob', 'Queue'], 22)]


def test_commands_taken_out_one_after_another_is_command(tmp_path):
    """An invoker that takes jobs out of the list with array_shift and runs them."""
    text = LOOP_COMMANDS.replace(
        "public function runAll(): void { foreach ($this->queue as $job) { $job->execute(); } }",
        "public function runAll(): void { while ($job = array_shift($this->queue)) { $job->execute(); } }")
    assert found(tmp_path, {'queue.php': text}) == [
        ('App.Job', ['Job', 'SendJob', 'LogJob', 'Queue'], 22)]


def test_a_command_picked_by_key_is_not_command(tmp_path):
    """One picked by a key out of a map is no command."""
    text = LOOP_COMMANDS.replace(
        "public function runAll(): void { foreach ($this->queue as $job) { $job->execute(); } }",
        "public function run(string $key): void { $this->queue[$key]->execute(); }")
    assert found(tmp_path, {'queue.php': text}) == []


def test_a_loop_call_whose_answer_is_used_is_not_command(tmp_path):
    """A walk that uses the answer asks each object in turn; the run result decides something."""
    text = LOOP_COMMANDS.replace(
        "public function runAll(): void { foreach ($this->queue as $job) { $job->execute(); } }",
        "public function runAll(): array { $answers = []; foreach ($this->queue as $job) { $answers[] = $job->execute(); } return $answers; }")
    assert found(tmp_path, {'queue.php': text}) == []


def test_a_loop_call_that_stops_at_the_first_answer_is_not_command(tmp_path):
    """Returning the first non-null answer is asking in turn, not running every command."""
    text = LOOP_COMMANDS.replace(
        "public function runAll(): void { foreach ($this->queue as $job) { $job->execute(); } }",
        "public function runAll(): mixed { foreach ($this->queue as $job) { if (null !== $answer = $job->execute()) { return $answer; } } return null; }")
    assert found(tmp_path, {'queue.php': text}) == []


def test_a_direct_call_whose_answer_is_used_is_not_command(tmp_path):
    """The run method gives something back that the caller uses: not the textbook shape."""
    text = COMMANDS.replace(
        "    public function execute(): void;\n}",
        "    public function execute(): string;\n}").replace(
        "    public function execute(): void {}",
        "    public function execute(): string { return ''; }").replace(
        "public function doSomethingImportant(): void { $this->onStart->execute(); }",
        "public function doSomethingImportant(): string { return $this->onStart->execute(); }")
    assert found(tmp_path, {'commands.php': text}) == []


def test_a_shift_call_whose_answer_is_used_is_not_command(tmp_path):
    """Taking jobs out one by one and using each answer asks them, it does not run commands."""
    text = LOOP_COMMANDS.replace(
        "public function runAll(): void { foreach ($this->queue as $job) { $job->execute(); } }",
        "public function runAll(): array { $answers = []; while ($job = array_shift($this->queue)) { $answers[] = $job->execute(); } return $answers; }")
    assert found(tmp_path, {'queue.php': text}) == []


def test_a_getter_loop_whose_answer_is_used_is_not_command(tmp_path):
    """A walk over a getter's list is no invocation when the run answer decides something."""
    text = '''<?php
namespace App;

interface Job {
    public function execute(): void;
}

class SendJob implements Job {
    public function __construct(private string $address) {}
    public function execute(): void {}
}

class LogJob implements Job {
    public function __construct(private string $message) {}
    public function execute(): void {}
}

class Queue {
    /** @var Job[] */
    private array $queue = [];
    public function push(Job $job): void { $this->queue[] = $job; }
    /** @return Job[] */
    public function all(): array { return $this->queue; }
}

class Invoker {
    public function __construct(private Queue $queue) {}
    public function runAll(): array {
        $answers = [];
        foreach ($this->queue->all() as $job) { $answers[] = $job->execute(); }
        return $answers;
    }
}
'''
    assert found(tmp_path, {'getter.php': text}) == []


def test_a_put_and_a_loop_in_the_same_method_is_not_command(tmp_path):
    """The run happens in another method than the one that put the objects there."""
    text = LOOP_COMMANDS.replace(
        "public function runAll(): void { foreach ($this->queue as $job) { $job->execute(); } }",
        "public function enqueueAndRun(Job $job): void { $this->queue[] = $job; foreach ($this->queue as $job) { $job->execute(); } }")
    assert found(tmp_path, {'queue.php': text}) == []


def test_a_run_method_with_a_parameter_is_not_command(tmp_path):
    """The textbook shape needs a run method that takes no parameters."""
    text = COMMANDS.replace(
        "    public function execute(): void;\n}",
        "    public function execute(string $reason): void;\n}").replace(
        "    public function execute(): void {}",
        "    public function execute(string $reason): void {}").replace(
        "public function doSomethingImportant(): void { $this->onStart->execute(); }",
        "public function doSomethingImportant(): void { $this->onStart->execute('now'); }")
    assert found(tmp_path, {'commands.php': text}) == []
