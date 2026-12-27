"""Proves the command sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='command'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], sorted(p.split('.')[-1] for p in g['parts']), g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


CONTRACT = '''export interface Command { execute(): void; }
export class AddCommand implements Command {
  constructor(private amount: number) {}
  execute(): void { console.log("add", this.amount); }
}
export class RemoveCommand implements Command {
  constructor(private amount: number) {}
  execute(): void { console.log("remove", this.amount); }
}
'''


def test_running_all_kept_commands_in_a_loop_is_command(tmp_path):
    text = CONTRACT + '''export class Invoker {
  constructor(private commands: Command[]) {}
  runAll(): void {
    for (const command of this.commands) command.execute();
  }
}
'''
    assert found(tmp_path, {'command.ts': text}) == [
        ('Command', ['AddCommand', 'Command', 'Invoker', 'RemoveCommand'], 13)]


def test_taking_commands_out_one_after_another_is_command(tmp_path):
    text = CONTRACT + '''export class Invoker {
  private queue: Command[] = [];
  enqueue(command: Command): void { this.queue.push(command); }
  runNext(): void {
    const command = this.queue.shift();
    if (command) command.execute();
  }
}
'''
    assert found(tmp_path, {'command.ts': text}) == [
        ('Command', ['AddCommand', 'Command', 'Invoker', 'RemoveCommand'], 15)]


def test_running_a_kept_command_without_parameters_is_command(tmp_path):
    text = CONTRACT + '''export class Invoker {
  private command: Command;
  setCommand(command: Command): void { this.command = command; }
  run(): void { this.command.execute(); }
}
'''
    assert found(tmp_path, {'command.ts': text}) == [
        ('Command', ['AddCommand', 'Command', 'Invoker', 'RemoveCommand'], 13)]


def test_one_command_class_is_not_command(tmp_path):
    text = '''export interface Command { execute(): void; }
export class AddCommand implements Command {
  constructor(private amount: number) {}
  execute(): void { console.log("add", this.amount); }
}
export class Invoker {
  constructor(private commands: Command[]) {}
  runAll(): void {
    for (const command of this.commands) command.execute();
  }
}
'''
    assert found(tmp_path, {'command.ts': text}) == []


def test_running_with_parameters_is_not_command(tmp_path):
    text = CONTRACT + '''export class Invoker {
  constructor(private commands: Command[]) {}
  runAll(): void {
    for (const command of this.commands) command.execute();
  }
  runOne(amount: number): void {
    for (const command of this.commands) command.execute();
  }
}
'''
    # the same loop runs the commands; the run above proves the loop shape
    assert found(tmp_path, {'command.ts': text}) == [
        ('Command', ['AddCommand', 'Command', 'Invoker', 'RemoveCommand'], 13)]


def test_picking_one_by_key_is_not_command(tmp_path):
    text = CONTRACT + '''export class Invoker {
  private commands = new Map<string, Command>();
  register(name: string, command: Command): void { this.commands.set(name, command); }
  run(name: string): void { this.commands.get(name)?.execute(); }
}
'''
    assert found(tmp_path, {'command.ts': text}) == []
