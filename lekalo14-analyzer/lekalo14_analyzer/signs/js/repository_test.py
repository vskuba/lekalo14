"""Proves the repository sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='repository'):
    """The groups of one kind of a small project; the path of a file starts at its root."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_classes_that_extend_the_library_repository_are_repositories(tmp_path):
    """Three classes extend Repository of typeorm, one of them an interface."""
    text = """import { Repository } from 'typeorm';
export class UserRepository extends Repository { }
export class PlanRepository extends Repository { }
export class ToolRepository extends Repository { }
export interface MailRepository extends Repository { }
"""
    assert found(tmp_path, {'src/repositories.ts': text}) == [('typeorm.Repository', ['MailRepository', 'PlanRepository', 'ToolRepository', 'UserRepository'], 2)]


def test_three_classes_of_one_named_base_are_repositories(tmp_path):
    """Three classes named …Repository extend one base class named so, from a library or from the project."""
    library = """import { AbstractRepository } from 'store';
export class UserRepository extends AbstractRepository { }
export class PlanRepository extends AbstractRepository { }
export class ToolRepository extends AbstractRepository { }
"""
    assert found(tmp_path / 'library', {'src/repositories.ts': library}) == [('store.AbstractRepository', ['PlanRepository', 'ToolRepository', 'UserRepository'], 2)]
    own = """export class AbstractRepository { find(key) { return key; } }
export class UserRepository extends AbstractRepository { }
export class PlanRepository extends AbstractRepository { }
export class ToolRepository extends AbstractRepository { }
"""
    assert found(tmp_path / 'own', {'src/repositories.js': own}) == [('src.repositories.AbstractRepository', ['PlanRepository', 'ToolRepository', 'UserRepository'], 1)]


def test_a_base_between_belongs_to_the_upper_one(tmp_path):
    """SqlRepository between the upper base and the rest is part of the upper find."""
    text = """import { AbstractRepository } from 'store';
export class SqlRepository extends AbstractRepository { }
export class UserRepository extends SqlRepository { }
export class PlanRepository extends SqlRepository { }
export class ToolRepository extends SqlRepository { }
"""
    assert found(tmp_path, {'src/repositories.ts': text}) == [('store.AbstractRepository', ['PlanRepository', 'SqlRepository', 'ToolRepository', 'UserRepository'], 2)]


def test_two_classes_other_names_or_no_base_are_no_repository(tmp_path):
    """Two instead of three, names without Repository, and no base prove nothing."""
    two = """import { AbstractRepository } from 'store';
export class UserRepository extends AbstractRepository { }
export class PlanRepository extends AbstractRepository { }
"""
    assert found(tmp_path / 'two', {'src/repositories.ts': two}) == []
    names = """import { AbstractRepository } from 'store';
export class UserStore extends AbstractRepository { }
export class PlanStore extends AbstractRepository { }
export class ToolStore extends AbstractRepository { }
"""
    assert found(tmp_path / 'names', {'src/repositories.ts': names}) == []
    no_base = "export class UserRepository { }\nexport class PlanRepository { }\nexport class ToolRepository { }\n"
    assert found(tmp_path / 'no_base', {'src/repositories.ts': no_base}) == []


def test_a_local_class_named_repository_is_no_library_base(tmp_path):
    """A Repository class of the project itself is no library type, and two of its children are few."""
    text = """export class Repository { }
export class UserRepository extends Repository { }
export class PlanRepository extends Repository { }
"""
    assert found(tmp_path, {'src/repositories.ts': text}) == []


def test_a_base_from_another_file_of_the_project_counts(tmp_path):
    """The base may be a class of the project, brought in by a relative import."""
    files = {
        'src/base.js': "export class AbstractRepository { find(key) { return key; } }\n",
        'src/repositories.js': """import { AbstractRepository } from './base';
export class UserRepository extends AbstractRepository { }
export class PlanRepository extends AbstractRepository { }
export class ToolRepository extends AbstractRepository { }
""",
    }
    assert found(tmp_path, files) == [('src.base.AbstractRepository', ['PlanRepository', 'ToolRepository', 'UserRepository'], 1)]
