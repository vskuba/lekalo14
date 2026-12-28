"""Tests for page_controller.py: functions that answer the requests of a web framework."""
from .template_method_test import groups_of

ROUTER = '    from fastapi import APIRouter\n    router = APIRouter(prefix="/shops")\n'
THREE = ''.join(f'    @router.{way}("/{name}")\n    async def shop_{name}(key): return key\n'
                for way, name in (('get', 'one'), ('post', 'add'), ('delete', 'drop')))
FOUND = [('page_controller', 'APIRouter', ['shop.shop_add', 'shop.shop_drop', 'shop.shop_one'])]


def test_three_functions_of_a_router_are_page_controllers(tmp_path):
    assert groups_of(tmp_path / 'fastapi', ROUTER + THREE) == FOUND
    flask = '    import flask\n    router = flask.Flask(__name__)\n' + THREE.replace('router.get', 'router.route')
    assert groups_of(tmp_path / 'flask', flask) == [('page_controller', 'Flask', FOUND[0][2])]


def test_a_router_of_another_file_counts(tmp_path):
    (tmp_path / 'web.py').write_text('from fastapi import FastAPI\napp = FastAPI()\n')
    assert groups_of(tmp_path, '    from web import app as router\n' + THREE) == [('page_controller', 'FastAPI', FOUND[0][2])]


def test_two_functions_or_no_web_framework_are_no_page_controllers(tmp_path):
    assert groups_of(tmp_path / 'two', ROUTER + THREE.split('    @router.delete')[0]) == []
    assert groups_of(tmp_path / 'cache', '    from store import Cache\n    router = Cache()\n' + THREE) == []
    assert groups_of(tmp_path / 'own', '    class APIRouterLike: pass\n    router = APIRouterLike()\n' + THREE) == []
