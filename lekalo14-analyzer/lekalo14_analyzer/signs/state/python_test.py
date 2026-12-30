"""Tests for state/python.py: a context whose state field really changes to another member of its family."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path


def groups_of(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'shop.py').write_text(textwrap.dedent(text))
    out = tmp_path / 'out.json'
    subprocess.run([sys.executable, '-m', 'lekalo14_analyzer.scan_py', str(tmp_path), str(out), '.'], check=True, capture_output=True)
    return [(one['kind'], one['name'], one['parts']) for row in json.loads(out.read_text()) for one in row.get('groups', ())]


STATE = '''
    class DoorState:
        def open(self, door): ...

    class Closed(DoorState):
        def open(self, door):
            {change}

    class Open(DoorState):
        def open(self, door): ...

    class Locked(DoorState):
        def open(self, door): ...

    class Door:
        def __init__(self):
            self.state: DoorState = Closed()
        def open(self):
            self.state.open(self)
'''


def test_a_context_whose_state_changes_is_state(tmp_path):
    parts = ['shop.Closed', 'shop.Locked', 'shop.Open']
    assert groups_of(tmp_path / 'a', STATE.format(change='door.state = Open()')) == [('state', 'shop.DoorState', parts)]
    own = STATE.format(change='door.state = Open()').replace(
        '        def open(self):\n            self.state.open(self)',
        '        def open(self):\n            self.state = Open()\n            self.state.open(self)')
    assert groups_of(tmp_path / 'b', own) == [('state', 'shop.DoorState', parts)]
    setter = STATE.format(change='door.transition(Open())').replace(
        '        def open(self):\n            self.state.open(self)',
        '        def transition(self, state):\n            self.state = state\n        def open(self):\n            self.state.open(self)')
    assert groups_of(tmp_path / 'c', setter) == [('state', 'shop.DoorState', parts)]


def test_state_chosen_in_one_method_is_a_choice_not_a_state(tmp_path):
    choice = '''
        class DoorState:
            def open(self, door): ...

        class Closed(DoorState):
            def open(self, door): ...

        class Open(DoorState):
            def open(self, door): ...

        class Locked(DoorState):
            def open(self, door): ...

        class Door:
            def __init__(self):
                self.state: DoorState = Closed()
            def pick(self, env):
                if env:
                    self.state = Open()
                else:
                    self.state = Locked()
            def open(self):
                self.state.open(self)
    '''
    assert groups_of(tmp_path / 'a', choice) == []
    booted = choice.replace(
        '            self.state: DoorState = Closed()',
        '            self.state: DoorState = Closed()\n            self._boot(True)')
    booted = booted.replace('            def pick(self, env):', '            def _boot(self, env):')
    assert groups_of(tmp_path / 'b', booted) == []


def test_state_put_in_by_two_context_methods_is_state(tmp_path):
    two = '''
        class DoorState:
            def open(self, door): ...

        class Closed(DoorState):
            def open(self, door): ...

        class Open(DoorState):
            def open(self, door): ...

        class Locked(DoorState):
            def open(self, door): ...

        class Door:
            def __init__(self):
                self.state: DoorState = Closed()
            def open_door(self):
                self.state = Open()
            def lock_door(self):
                self.state = Locked()
            def open(self):
                self.state.open(self)
    '''
    parts = ['shop.Closed', 'shop.Locked', 'shop.Open']
    assert groups_of(tmp_path / 'a', two) == [('state', 'shop.DoorState', parts)]
    via_setter = two.replace(
        '            def open_door(self):\n                self.state = Open()\n            def lock_door(self):\n                self.state = Locked()',
        '            def transition(self, state):\n                self.state = state\n'
        '            def open_door(self):\n                self.transition(Open())\n'
        '            def lock_door(self):\n                self.transition(Locked())')
    assert groups_of(tmp_path / 'b', via_setter) == [('state', 'shop.DoorState', parts)]


def test_state_needs_three_heirs_a_change_to_another_heir_and_a_class_field(tmp_path):
    assert groups_of(tmp_path / 'a', STATE.format(change='door.state = Open()').replace('class Locked(DoorState):', 'class Locked:')) == []
    assert groups_of(tmp_path / 'b', STATE.format(change='door.state = Other()')) == []
    assert groups_of(tmp_path / 'c', STATE.format(change='door.state = door.state')) == []
    assert groups_of(tmp_path / 'd', STATE.format(change='door.name = "open"').replace('self.state: DoorState = Closed()', 'self.state = "closed"')) == []
    strategy = '''
        class Choice:
            def run(self): ...

        class One(Choice):
            def run(self): ...

        class Two(Choice):
            def run(self): ...

        class Three(Choice):
            def run(self): ...

        class Context:
            def __init__(self):
                self.choice: Choice = One()
            def run(self):
                self.choice.run()
    '''
    assert groups_of(tmp_path / 'e', strategy) == []
