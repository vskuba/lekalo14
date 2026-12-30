"""Proves the domain model sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='domain_model'):
    """The groups of one kind of a small project; the path of a file starts at its root."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


NAMES = ('Bill', 'Mail', 'Shop')


def test_typeorm_entities_are_a_domain_model(tmp_path):
    """@Entity() of typeorm on three classes."""
    text = "import { Entity } from 'typeorm';\n" + ''.join(
        f"@Entity()\nexport class {name} {{ id: number; }}\n" for name in NAMES)
    assert found(tmp_path, {'src/models.ts': text}) == [('typeorm', list(NAMES), 2)]


def test_sequelize_extends_model_and_define_are_a_domain_model(tmp_path):
    """A class extends Model of sequelize, and sequelize.define(...) on an instance."""
    text = """import { Model, Sequelize, DataTypes } from 'sequelize';
export class Bill extends Model { static init() { return null; } }
export class Mail extends Model {}
const sequelize = new Sequelize('db', 'user', 'pass');
export const Shop = sequelize.define('Shop', { id: DataTypes.INTEGER });
"""
    assert found(tmp_path, {'src/models.js': text}) == [('sequelize', ['Bill', 'Mail', 'Shop'], 2)]


def test_mongoose_model_is_a_domain_model(tmp_path):
    """model('name', schema) on mongoose, and a model brought in by name."""
    text = """import mongoose, { Schema } from 'mongoose';
const billSchema = new Schema({ id: Number });
export const Bill = mongoose.model('Bill', billSchema);
import { model } from 'mongoose';
export const Mail = model('Mail', billSchema);
export const Shop = mongoose.model('Shop', billSchema);
"""
    assert found(tmp_path, {'src/models.js': text}) == [('mongoose', ['Bill', 'Mail', 'Shop'], 3)]


def test_two_classes_or_a_mark_of_another_library_are_no_domain_model(tmp_path):
    """Two instead of three, @Entity of another library, and a plain class prove nothing."""
    two = "import { Entity } from 'typeorm';\n" + ''.join(
        f"@Entity()\nexport class {name} {{ id: number; }}\n" for name in NAMES[:2])
    assert found(tmp_path / 'two', {'src/models.ts': two}) == []
    other = "import { Entity } from 'my-orm';\n" + ''.join(
        f"@Entity()\nexport class {name} {{ id: number; }}\n" for name in NAMES)
    assert found(tmp_path / 'other', {'src/models.ts': other}) == []
    plain = ''.join(f"export class {name} {{ id: number; }}\n" for name in NAMES)
    assert found(tmp_path / 'plain', {'src/models.ts': plain}) == []


def test_a_define_on_an_unknown_object_is_no_domain_model(tmp_path):
    """define() on an object that is no Sequelize instance, and Model of another library."""
    text = """import { Model } from 'my-orm';
export class Bill extends Model {}
export class Mail extends Model {}
const db = {};
export const Shop = db.define('Shop', {});
"""
    assert found(tmp_path, {'src/models.js': text}) == []
