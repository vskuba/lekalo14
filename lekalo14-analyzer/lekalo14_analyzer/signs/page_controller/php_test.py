"""Proves the page controller sign on small PHP sources: what it finds and what it must not find."""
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


def found(tmp_path, files, kind):
    """The groups of one kind of a small project; the path of a file starts at its root."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    if not (tmp_path / 'vendor').exists():
        (tmp_path / 'vendor').symlink_to(VENDOR)
    out = tmp_path / 'facts.json'
    subprocess.run(['php', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('\\')[-1] for p in g['parts']], g['file'], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


NAMES = ('BillController', 'MailController', 'ShopController')


def pages(use='', mark='', base=''):
    """Three classes, each with one method."""
    return {f'src/{name}.php': f'<?php\nnamespace App;\n{use}\nclass {name} {base} {{\n{mark}\n public function list() {{}} }}\n' for name in NAMES}


@pytest.mark.parametrize('files', [
    pages('use Symfony\\Component\\Routing\\Attribute\\Route;', "#[Route('/shops')]"),
    pages('use Symfony\\Component\\Routing\\Annotation\\Route;', '/** @Route("/shops") */'),
    pages('use FOS\\RestBundle\\Controller\\Annotations as Rest;', '/**\n * @Rest\\Get("/shops")\n */'),
    pages('use Symfony\\Bundle\\FrameworkBundle\\Controller\\AbstractController;', base='extends AbstractController'),
    {**pages(), 'config/routes.yaml': ''.join(f'{n}:\n  controller: App\\{n}::list\n  path: /{n}\n' for n in NAMES)},
    {**pages(), 'src/routes.php': '<?php\nuse Illuminate\\Support\\Facades\\Route;\n' + ''.join(
        f"Route::get('/{n}', [\\App\\{n}::class, 'list']);\n" for n in NAMES)},
], ids=['attribute', 'annotation', 'rest', 'base', 'yaml', 'laravel'])
def test_classes_that_answer_requests_are_page_controllers(tmp_path, files):
    assert [one[:2] for one in found(tmp_path, files, 'page_controller')] == [('Route', list(NAMES))]


def test_a_name_alone_or_a_mark_of_another_library_is_no_page_controller(tmp_path):
    assert found(tmp_path / 'name', pages(), 'page_controller') == []
    assert found(tmp_path / 'docs', pages('use OpenApi\\Annotations as OA;', '/** @OA\\Get(path="/shops") */'), 'page_controller') == []


def test_webonyx_object_types_are_page_controllers(tmp_path):
    files = {f'src/{name}.php': '<?php\nnamespace App;\nuse GraphQL\\Type\\Definition\\ObjectType;\n'
                                   f'class {name} extends ObjectType {{\n'
                                   '  protected function fields(): array { return []; }\n'
                                   '  public function list() {}\n}\n' for name in NAMES}
    assert [one[:2] for one in found(tmp_path, files, 'page_controller')] == [('webonyx', list(NAMES))]


def test_webonyx_needs_the_fields_method(tmp_path):
    files = {f'src/{name}.php': '<?php\nnamespace App;\nuse GraphQL\\Type\\Definition\\ObjectType;\n'
                                   f'class {name} extends ObjectType {{\n'
                                   '  public function list() {}\n}\n' for name in NAMES}
    assert found(tmp_path, files, 'page_controller') == []
