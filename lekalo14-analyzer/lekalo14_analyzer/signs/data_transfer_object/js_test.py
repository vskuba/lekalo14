"""Proves the data transfer object sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='data_transfer_object'):
    """The groups of one kind of a small project; the path of a file starts at its root."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def test_classes_with_class_validator_marks_are_data_transfer_objects(tmp_path):
    """Three classes whose fields are marked by class-validator, holding no work."""
    text = """import { IsString, IsNumber } from 'class-validator';
export class ShopAdd {
  @IsString()
  name: string;
  @IsNumber()
  price: number;
}
export class ShopEdit {
  @IsString()
  name: string;
}
export class ShopRow {
  @IsNumber()
  price: number;
}
"""
    assert found(tmp_path, {'src/dtos.ts': text}) == [('class-validator', ['ShopAdd', 'ShopEdit', 'ShopRow'], 2)]


def test_types_of_a_nestjs_body_are_data_transfer_objects(tmp_path):
    """Three plain classes used as a @Body() type in a controller; no marks on them."""
    text = """import { Controller, Post, Body } from '@nestjs/common';
@Controller('shops')
export class ShopController {
  @Post()
  add(@Body() dto: ShopAdd) { return dto; }
  @Post('edit')
  edit(@Body() dto: ShopEdit) { return dto; }
  @Post('row')
  row(@Body() dto: ShopRow) { return dto; }
}
export class ShopAdd { name: string; }
export class ShopEdit { name: string; }
export class ShopRow { name: string; }
"""
    assert found(tmp_path, {'src/controller.ts': text}) == [('nestjs', ['ShopAdd', 'ShopEdit', 'ShopRow'], 11)]


def test_a_class_with_work_of_its_own_is_no_data_transfer_object(tmp_path):
    """A method of its own makes a carrier into a class with work."""
    text = """import { IsString } from 'class-validator';
export class ShopAdd {
  @IsString()
  name: string;
  save() { return this.name; }
}
export class ShopEdit {
  @IsString()
  name: string;
}
export class ShopRow {
  @IsString()
  name: string;
}
"""
    assert found(tmp_path, {'src/dtos.ts': text}) == []


def test_two_classes_a_mark_of_another_library_or_a_name_alone_are_no_data_transfer_objects(tmp_path):
    """Two instead of three, a mark of another library, and a name alone prove nothing."""
    two = """import { IsString } from 'class-validator';
export class ShopAdd { @IsString() name: string; }
export class ShopEdit { @IsString() name: string; }
"""
    assert found(tmp_path / 'two', {'src/dtos.ts': two}) == []
    other = """import { IsString } from 'my-validator';
export class ShopAdd { @IsString() name: string; }
export class ShopEdit { @IsString() name: string; }
export class ShopRow { @IsString() name: string; }
"""
    assert found(tmp_path / 'other', {'src/dtos.ts': other}) == []
    named = 'export class ShopAddDto { name: string; }\nexport class ShopEditDto { name: string; }\nexport class ShopRowDto { name: string; }\n'
    assert found(tmp_path / 'named', {'src/dtos.ts': named}) == []


def test_classes_with_a_serialiser_mark_are_data_transfer_objects(tmp_path):
    """@Expose() of class-transformer marks a carrier the same way."""
    text = """import { Expose } from 'class-transformer';
export class ShopAdd { @Expose() name: string; }
export class ShopEdit { @Expose() name: string; }
export class ShopRow { @Expose() name: string; }
"""
    assert found(tmp_path, {'src/dtos.ts': text}) == [('class-transformer', ['ShopAdd', 'ShopEdit', 'ShopRow'], 2)]


def test_a_class_with_a_working_parent_is_no_carrier(tmp_path):
    """Marked fields on top of a parent with work, or of one nobody can read, are settings and not data."""
    text = """import {{ IsString }} from 'class-validator';
import {{ Unknown }} from 'store';
class Base {{ {work} }}
export class ShopAdd extends {parent} {{ @IsString() name: string; }}
export class ShopEdit extends {parent} {{ @IsString() name: string; }}
export class ShopRow extends {parent} {{ @IsString() name: string; }}
"""
    assert found(tmp_path / 'work', {'src/a.ts': text.format(work='read() { return 1; }', parent='Base')}) == []
    assert found(tmp_path / 'unknown', {'src/a.ts': text.format(work='', parent='Unknown')}) == []
    data = found(tmp_path / 'data', {'src/a.ts': text.format(work='id: string;', parent='Base')})
    assert data == [('class-validator', ['ShopAdd', 'ShopEdit', 'ShopRow'], 4)]
