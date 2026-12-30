"""Proves the active record sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='active_record'):
    """The groups of one kind of a small project; the path of a file starts at its root."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


NAMES = ('Bill', 'Mail', 'Shop')


def test_table_marked_models_are_an_active_record(tmp_path):
    text = "import { Table, Model } from 'sequelize-typescript';\n" + ''.join(
        f"@Table({{ tableName: '{name}' }})\nexport class {name} extends Model {{}}\n" for name in NAMES)
    assert found(tmp_path, {'src/models.ts': text}) == [('sequelize-typescript.Model', list(NAMES), 2)]


def test_a_base_alone_is_not_a_row_without_a_table_mark(tmp_path):
    text = "import { Model } from 'sequelize';\n" + ''.join(
        f"export class {name} extends Model {{}}\n" for name in NAMES)
    assert found(tmp_path, {'src/models.ts': text}) == []


def test_an_entity_without_a_base_needs_its_own_write(tmp_path):
    text = "import { Entity } from 'typeorm';\n" + ''.join(
        f"@Entity()\nexport class {name} {{ close() {{ this.save(); }} }}\n" for name in NAMES)
    assert found(tmp_path, {'src/models.ts': text}) == [('Entity', list(NAMES), 2)]

    quiet = "import { Entity } from 'typeorm';\n" + ''.join(
        f"@Entity()\nexport class {name} {{ sum() {{ return 1; }} }}\n" for name in NAMES)
    assert found(tmp_path, {'src/models.ts': quiet}) == []


def test_an_entity_that_hands_itself_to_the_store_writes_itself(tmp_path):
    text = "import { Entity } from 'typeorm';\n" + ''.join(
        f"@Entity()\nexport class {name} {{ close(store) {{ store.save(this); }} }}\n" for name in NAMES)
    assert found(tmp_path, {'src/models.ts': text}) == [('Entity', list(NAMES), 2)]


def test_a_project_base_carries_the_library_save(tmp_path):
    text = ("import { Table, Model } from 'sequelize-typescript';\n"
            "abstract class Owned extends Model {}\n"
            + ''.join(f"@Table({{ tableName: '{name}' }})\nexport class {name} extends Owned {{}}\n" for name in NAMES))
    assert found(tmp_path, {'src/models.ts': text}) == [('sequelize-typescript.Model', list(NAMES), 3)]


def test_an_active_record_is_no_domain_model(tmp_path):
    text = "import { Entity } from 'typeorm';\n" + ''.join(
        f"@Entity()\nexport class {name} {{ close() {{ this.save(); }} }}\n" for name in NAMES)
    assert found(tmp_path, {'src/models.ts': text}, 'active_record') == [('Entity', list(NAMES), 2)]
    assert found(tmp_path, {'src/models.ts': text}, 'domain_model') == []


def test_a_project_base_of_another_file_carries_the_library_save(tmp_path):
    files = {'src/shared/owned.ts': "import { Model } from 'sequelize-typescript';\nexport abstract class Owned extends Model {}\n",
             'src/shared/index.ts': "export * from './owned.js';\n",
             'src/models.ts': "import { Table } from 'sequelize-typescript';\nimport { Owned } from './shared/index.js';\n" + ''.join(
                 f"@Table({{ tableName: '{name}' }})\nexport class {name} extends Owned {{}}\n" for name in NAMES)}
    assert found(tmp_path, files) == [('sequelize-typescript.Model', list(NAMES), 3)]
