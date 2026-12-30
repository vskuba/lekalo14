"""Proves the page controller sign on small JavaScript and TypeScript sources."""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCAN = HERE.parents[1] / 'js' / 'scan_js.js'


def found(tmp_path, files, kind='page_controller'):
    """The groups of one kind of a small project; the path of a file starts at its root."""
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    out = tmp_path / 'facts.json'
    subprocess.run(['node', str(SCAN), str(tmp_path), str(out), 'src'], check=True, capture_output=True, timeout=30)
    return [(g['name'], [p.split('.')[-1] for p in g['parts']], g['line'])
            for one in json.loads(out.read_text()) for g in one.get('groups', ()) if g['kind'] == kind]


def handlers(*names):
    return ''.join(f'function {name}(req, res) {{ return {name}; }}\n' for name in names)


def registrations(router, *names, way='get'):
    return ''.join(f"{router}.{way}('/{name}', {name});\n" for name in names)


def test_express_registrations_are_page_controllers(tmp_path):
    """A router made by express, three handlers registered on it."""
    text = "import express from 'express';\nconst router = express.Router();\n" + handlers('listShops', 'addShop', 'dropShop') + registrations('router', 'listShops', 'addShop', 'dropShop')
    assert found(tmp_path, {'src/routes.js': text}) == [('express', ['addShop', 'dropShop', 'listShops'], 6)]


def test_fastify_koa_and_hono_are_page_controllers(tmp_path):
    """The other frameworks register the same way: fastify(), Router() of koa-router, new Hono()."""
    fastify = "import fastify from 'fastify';\nconst app = fastify();\n" + handlers('listShops', 'addShop', 'dropShop') + registrations('app', 'listShops', 'addShop', 'dropShop')
    assert found(tmp_path / 'fastify', {'src/app.js': fastify}) == [('fastify', ['addShop', 'dropShop', 'listShops'], 6)]
    koa = "import Router from 'koa-router';\nconst router = new Router();\n" + handlers('listShops', 'addShop', 'dropShop') + registrations('router', 'listShops', 'addShop', 'dropShop')
    assert found(tmp_path / 'koa', {'src/app.js': koa}) == [('koa', ['addShop', 'dropShop', 'listShops'], 6)]
    hono = "import { Hono } from 'hono';\nconst app = new Hono();\n" + handlers('listShops', 'addShop', 'dropShop') + registrations('app', 'listShops', 'addShop', 'dropShop')
    assert found(tmp_path / 'hono', {'src/app.js': hono}) == [('hono', ['addShop', 'dropShop', 'listShops'], 6)]


def test_a_router_imported_from_another_file_counts(tmp_path):
    """The router may be made in another file of the project."""
    files = {
        'src/routes.js': "import express from 'express';\nexport const router = express.Router();\n",
        'src/app.js': "import { router } from './routes';\n" + handlers('listShops', 'addShop', 'dropShop') + registrations('router', 'listShops', 'addShop', 'dropShop'),
    }
    assert found(tmp_path, files) == [('express', ['addShop', 'dropShop', 'listShops'], 5)]


def test_two_handlers_a_foreign_router_or_a_name_alone_are_no_page_controllers(tmp_path):
    """Two instead of three, a router of another library, and a class by name only prove nothing."""
    two = "import express from 'express';\nconst router = express.Router();\n" + handlers('listShops', 'addShop') + registrations('router', 'listShops', 'addShop')
    assert found(tmp_path / 'two', {'src/app.js': two}) == []
    foreign = "import { Router } from 'my-router';\nconst router = Router();\n" + handlers('listShops', 'addShop', 'dropShop') + registrations('router', 'listShops', 'addShop', 'dropShop')
    assert found(tmp_path / 'foreign', {'src/app.js': foreign}) == []
    named = 'class ShopController { list(req, res) { return 1; } }\nclass MailController {}\nclass BillController {}\n'
    assert found(tmp_path / 'named', {'src/controllers.js': named}) == []


def test_inline_handlers_and_a_route_chain_count(tmp_path):
    """A handler written at the registration, and .route().get(handler), are registrations too."""
    text = ("import express from 'express';\nconst router = express.Router();\n"
            "router.get('/one', (req, res) => res.send('one'));\n"
            "router.post('/two', (req, res) => res.send('two'));\n"
            "router.route('/three').delete((req, res) => res.send('three'));\n")
    got = found(tmp_path, {'src/app.js': text})
    assert len(got) == 1 and got[0][0] == 'express' and len(got[0][1]) == 3


def test_nestjs_decorators_are_page_controllers(tmp_path):
    """@Get() and its kin on a class marked @Controller, the import resolved."""
    text = """import { Controller, Get, Post, Delete } from '@nestjs/common';
@Controller('shops')
export class ShopController {
  @Get()
  list() { return []; }
  @Post()
  add() { return {}; }
  @Delete(':id')
  drop() { return null; }
}
"""
    assert found(tmp_path, {'src/shop.ts': text}) == [('nestjs', ['add', 'drop', 'list'], 4)]


def test_nestjs_marks_of_another_library_are_no_page_controllers(tmp_path):
    """The same marks from another library, or without @Controller, prove nothing."""
    other = """import { Controller, Get } from 'my-nest';
@Controller('shops')
export class ShopController {
  @Get()
  list() { return []; }
  @Get('add')
  add() { return {}; }
  @Get('drop')
  drop() { return null; }
}
"""
    assert found(tmp_path / 'other', {'src/shop.ts': other}) == []
    unmarked = """import { Get, Post, Delete } from '@nestjs/common';
export class ShopController {
  @Get()
  list() { return []; }
  @Post()
  add() { return {}; }
  @Delete(':id')
  drop() { return null; }
}
"""
    assert found(tmp_path / 'unmarked', {'src/shop.ts': unmarked}) == []


def test_nextjs_route_files_are_page_controllers(tmp_path):
    """Exported GET, POST and kin in app/**/route.ts."""
    files = {
        'src/app/api/shops/route.ts': "export function GET() { return new Response('[]'); }\nexport function POST() { return new Response('{}'); }\n",
        'src/app/api/bills/route.ts': "export const DELETE = async () => new Response(null);\n",
        'src/app/api/mail/route.ts': "export async function PATCH() { return new Response('{}'); }\n",
    }
    assert found(tmp_path, files) == [('next', ['DELETE', 'PATCH', 'GET', 'POST'], 1)]


def test_a_route_file_outside_app_and_two_methods_are_no_page_controllers(tmp_path):
    """The same file outside app/, or two methods instead of three, prove nothing."""
    outside = {'src/api/shops/route.ts': "export function GET() { return new Response('[]'); }\nexport function POST() { return new Response('{}'); }\nexport function DELETE() { return new Response(null); }\n"}
    assert found(tmp_path / 'outside', outside) == []
    two = {'src/app/api/shops/route.ts': "export function GET() { return new Response('[]'); }\nexport function POST() { return new Response('{}'); }\n"}
    assert found(tmp_path / 'two', two) == []


def test_the_handler_is_the_last_argument_also_in_a_wrapper(tmp_path):
    """The functions before it only check the request; a handler of a library or mere options are no part."""
    files = {
        'src/shops.js': handlers('listShops', 'addShop', 'dropShop', 'checkShop') + 'module.exports = { listShops, addShop, dropShop, checkShop };\n',
        'src/routes.js': "const express = require('express');\nconst docs = require('swagger-ui');\nconst passport = require('passport');\n"
                         "const shops = require('./shops');\nconst router = express.Router();\nconst options = {};\n"
                         "router.get('/a', shops.checkShop, wrap(shops.listShops));\n"
                         "router.get('/b', shops.checkShop, wrap(shops.addShop));\n"
                         "router.get('/c', shops.checkShop, shops.dropShop);\n"
                         "router.get('/d', shops.checkShop, docs.show);\n"
                         "router.get('/e', shops.checkShop, passport.authenticate('local', options));\n"
                         "router.get('/f', wrap(function countShops(req, res, next) { next(); }), docs.show);\n",
    }
    [(name, parts, line)] = found(tmp_path, files)
    assert (name, sorted(parts), line) == ('express', ['addShop', 'countShops', 'dropShop', 'listShops'], 7)


def test_graphql_resolver_root_operations_are_page_controllers(tmp_path):
    """@Query and its kin on a class marked @Resolver, the marks from the same module."""
    text = """import { Resolver, Query, Mutation, Subscription } from '@nestjs/graphql';
@Resolver()
export class ShopResolver {
  @Query()
  list() { return []; }
  @Mutation()
  add() { return {}; }
  @Subscription()
  watch() { return {}; }
}
"""
    assert found(tmp_path, {'src/shop.ts': text}) == [('nestjs-graphql', ['add', 'list', 'watch'], 4)]
    type_graphql = """import { Resolver, Query } from 'type-graphql';
@Resolver()
export class ShopResolver {
  @Query()
  list() { return []; }
  @Query()
  get() { return {}; }
  @Query()
  search() { return []; }
}
"""
    assert found(tmp_path / 'tg', {'src/shop.ts': type_graphql}) == [('type-graphql', ['get', 'list', 'search'], 4)]


def test_graphql_field_resolvers_and_foreign_marks_are_no_page_controllers(tmp_path):
    """A @ResolveField is a field of another type, and @Query of another library proves nothing."""
    text = """import { Resolver, Query, ResolveField } from '@nestjs/graphql';
@Resolver()
export class ShopResolver {
  @Query()
  list() { return []; }
  @ResolveField()
  owner() { return null; }
  @ResolveField()
  price() { return 0; }
}
"""
    assert found(tmp_path, {'src/shop.ts': text}) == []
    foreign = """import { Resolver, Query } from 'my-graphql';
@Resolver()
export class ShopResolver {
  @Query()
  list() { return []; }
  @Query()
  get() { return {}; }
  @Query()
  search() { return []; }
}
"""
    assert found(tmp_path / 'foreign', {'src/shop.ts': foreign}) == []
    unmarked = """import { Query, Mutation, Subscription } from '@nestjs/graphql';
export class ShopResolver {
  @Query()
  list() { return []; }
  @Mutation()
  add() { return {}; }
  @Subscription()
  watch() { return {}; }
}
"""
    assert found(tmp_path / 'unmarked', {'src/shop.ts': unmarked}) == []
    mixed = """import { Resolver, Query } from '@nestjs/graphql';
import { Mutation } from 'type-graphql';
@Resolver()
export class ShopResolver {
  @Query()
  list() { return []; }
  @Mutation()
  add() { return {}; }
  @Query()
  search() { return []; }
  @Query()
  get() { return {}; }
}
"""
    assert found(tmp_path / 'mixed', {'src/shop.ts': mixed}) == [('nestjs-graphql', ['get', 'list', 'search'], 5)]
