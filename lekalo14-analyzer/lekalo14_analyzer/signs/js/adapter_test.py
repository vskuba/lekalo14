"""Proves the adapter sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='adapter'):
    """The groups of one kind of a small project."""
    (tmp_path / 'src').mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (tmp_path / 'src' / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'].split('.')[-1], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_a_class_passing_on_to_a_library_object_is_adapter(tmp_path):
    text = '''import { Mailer } from "mail-lib";
export interface Notifier {
  send(to: string, text: string): void;
  ping(): void;
}
export class EmailNotifier implements Notifier {
  constructor(private mailer: Mailer) {}
  send(to: string, text: string): void { this.mailer.send(to, text); }
  ping(): void { this.mailer.ping(); }
}
'''
    assert found(tmp_path, {'adapter.ts': text}) == [('Notifier', ['EmailNotifier'], 8)]


def test_half_of_the_contract_handing_over_is_adapter(tmp_path):
    text = '''import { Mailer } from "mail-lib";
export interface Notifier {
  send(to: string, text: string): void;
  describe(): string;
}
export class EmailNotifier implements Notifier {
  constructor(private mailer: Mailer) {}
  send(to: string, text: string): void { this.mailer.send(to, text); }
  describe(): string { return "email"; }
}
'''
    assert found(tmp_path, {'adapter.ts': text}) == [('Notifier', ['EmailNotifier'], 8)]


def test_a_kept_object_of_this_project_is_not_an_adapter(tmp_path):
    text = '''export interface Notifier {
  send(to: string, text: string): void;
}
export class Mailer {
  send(to: string, text: string): void {}
}
export class EmailNotifier implements Notifier {
  constructor(private mailer: Mailer) {}
  send(to: string, text: string): void { this.mailer.send(to, text); }
}
'''
    assert found(tmp_path, {'adapter.ts': text}) == []


def test_a_second_object_field_is_not_an_adapter(tmp_path):
    text = '''import { Mailer, Logger } from "mail-lib";
export interface Notifier {
  send(to: string, text: string): void;
}
export class EmailNotifier implements Notifier {
  constructor(private mailer: Mailer, private logger: Logger) {}
  send(to: string, text: string): void { this.mailer.send(to, text); }
}
'''
    assert found(tmp_path, {'adapter.ts': text}) == []


def test_a_date_or_error_kept_object_is_not_an_adapter(tmp_path):
    text = '''import { Moment } from "moment";
export interface Clock {
  now(): string;
}
export class MomentClock implements Clock {
  constructor(private moment: Moment) {}
  now(): string { return this.moment.now(); }
}
'''
    assert found(tmp_path, {'adapter.ts': text}) == []


def test_calls_doing_their_own_work_are_not_adapter(tmp_path):
    text = '''import { Mailer } from "mail-lib";
export interface Notifier {
  send(to: string, text: string): void;
  ping(): void;
}
export class EmailNotifier implements Notifier {
  constructor(private mailer: Mailer) {}
  send(to: string, text: string): void { console.log(to); }
  ping(): void { console.log("ping"); }
}
'''
    assert found(tmp_path, {'adapter.ts': text}) == []
