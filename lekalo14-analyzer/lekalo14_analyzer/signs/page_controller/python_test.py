"""Tests for page_controller.py: functions that answer the requests of a web framework."""

ROUTER = '    from fastapi import APIRouter\n    router = APIRouter(prefix="/shops")\n'
THREE = ''.join(f'    @router.{way}("/{name}")\n    async def shop_{name}(key): return key\n'
                for way, name in (('get', 'one'), ('post', 'add'), ('delete', 'drop')))
FOUND = [('page_controller', 'APIRouter', ['shop.shop_add', 'shop.shop_drop', 'shop.shop_one'])]


def test_three_functions_of_a_router_are_page_controllers(tmp_path, groups_of):
    assert groups_of(tmp_path / 'fastapi', ROUTER + THREE) == FOUND
    flask = '    import flask\n    router = flask.Flask(__name__)\n' + THREE.replace('router.get', 'router.route')
    assert groups_of(tmp_path / 'flask', flask) == [('page_controller', 'Flask', FOUND[0][2])]


def test_a_router_of_another_file_counts(tmp_path, groups_of):
    (tmp_path / 'web.py').write_text('from fastapi import FastAPI\napp = FastAPI()\n')
    assert groups_of(tmp_path, '    from web import app as router\n' + THREE) == [('page_controller', 'FastAPI', FOUND[0][2])]


def test_two_functions_or_no_web_framework_are_no_page_controllers(tmp_path, groups_of):
    assert groups_of(tmp_path / 'two', ROUTER + THREE.split('    @router.delete')[0]) == []
    assert groups_of(tmp_path / 'cache', '    from store import Cache\n    router = Cache()\n' + THREE) == []
    assert groups_of(tmp_path / 'own', '    class APIRouterLike: pass\n    router = APIRouterLike()\n' + THREE) == []


def test_strawberry_root_operations_are_page_controllers(tmp_path, groups_of):
    """@strawberry.field and @strawberry.mutation on a class marked @strawberry.type."""
    text = '''
        import strawberry

        @strawberry.type
        class Query:
            @strawberry.field
            def list_shops(self, info):
                return []

            @strawberry.field
            def get_shop(self, info, shop_id):
                return None

            @strawberry.mutation
            def add_shop(self, info):
                return None
    '''
    assert [one for one in groups_of(tmp_path, text) if one[0] == 'page_controller'] == [
        ('page_controller', 'strawberry', ['shop.Query.add_shop', 'shop.Query.get_shop', 'shop.Query.list_shops'])]


def test_strawberry_needs_the_resolved_mark_and_three_fields(tmp_path, groups_of):
    """A field mark from another module, or without @strawberry.type, proves nothing."""
    other = '''
        from my_strawberry import field, type

        @type
        class Query:
            @field
            def list_shops(self, info):
                return []

            @field
            def get_shop(self, info, shop_id):
                return None

            @field
            def add_shop(self, info):
                return None
    '''
    assert [one for one in groups_of(tmp_path, other) if one[0] == 'page_controller'] == []
    unmarked = '''
        import strawberry

        class Query:
            @strawberry.field
            def list_shops(self, info):
                return []

            @strawberry.field
            def get_shop(self, info, shop_id):
                return None

            @strawberry.field
            def add_shop(self, info):
                return None
    '''
    assert [one for one in groups_of(tmp_path, unmarked) if one[0] == 'page_controller'] == []


def test_graphene_root_operations_are_page_controllers(tmp_path, groups_of):
    """resolve_ methods and resolver= fields of a graphene.ObjectType or graphene.Mutation."""
    text = '''
        from graphene import Field, List, ObjectType, String

        def resolve_hello(root, info, first_name):
            return "hello"

        class Query(ObjectType):
            hello = Field(String, resolver=resolve_hello)

            def resolve_goodbye(root, info):
                return "goodbye"

            def resolve_search(root, info, term):
                return []
    '''
    assert [one for one in groups_of(tmp_path, text) if one[0] == 'page_controller'] == [
        ('page_controller', 'graphene', ['shop.Query.resolve_goodbye', 'shop.Query.resolve_search', 'shop.resolve_hello'])]


def test_graphene_needs_the_resolved_base(tmp_path, groups_of):
    """A resolve_ method of a class extending another library's ObjectType proves nothing."""
    text = '''
        class ObjectType:
            pass

        class Query(ObjectType):
            def resolve_hello(root, info):
                return "hello"

            def resolve_goodbye(root, info):
                return "goodbye"

            def resolve_search(root, info, term):
                return []
    '''
    assert [one for one in groups_of(tmp_path, text) if one[0] == 'page_controller'] == []
