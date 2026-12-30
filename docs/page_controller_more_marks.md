# Page Controller: more marks

Research only. No analyzer code changes. The sign exists in all seven languages
(`lekalo14_analyzer/signs`, `golang`, `trees`); this note adds the marks it misses
today: Rust handlers registered through utoipa, and GraphQL entry points.
Everything is a fact of the code, a library mark by its full name. No name
endings, no folder names, no project names. The proof script `mark_pc.py <lang> <root>`
is not a part of the repository.

## 1. Is a GraphQL resolver a Page Controller?

The definition used here is the one in `lekalo14/kinds.py` (PoEAA): *one
controller for one page or action*. Fowler's Page Controller is one class that
handles the request for one page type: it takes the request, does the work,
and answers. The analyzer's evidence rule for it, in every language, is the
same: three or more handlers marked by a web framework (a route mark, a router
registration, an import resolved to the framework).

**For.** A root resolver method is bound to exactly one field of the schema,
i.e. one addressable action. The runtime dispatches the incoming operation to
that one method, which takes the arguments (the request) and returns the
payload (the answer). That is the "one controller for one *action*" wording,
and the mark is the same kind of fact the sign already trusts:
`@Query` / `@Mutation` is a registration of one action with the dispatching
layer, just as `@router.get('/shops')`, `#[utoipa::path(get, path = ...)]` or
`@GetMapping` is. In NestJS the resolver class sits next to `@Controller` in
the same framework, with the same guard and argument marks around it.

**Against.** The unit is wrong. A Page Controller answers a whole request;
one GraphQL request to `/graphql` runs dozens of resolvers, and each resolver
returns a fragment that the executor composes into the response. A field
resolver (`@ResolveField`, `#[graphql]`) does not answer an action at all: it
fills one field of a type, which is closer to an adapter over the domain.
The whole request is served by one entry (`ApolloServer`, the `Schema`
handler, the `graphql` HTTP endpoint) — that entry is the Front Controller,
not a page.

**Recommendation: yes, for the root operations only.** Count the methods
decorated `@Query`, `@Mutation` or `@Subscription` (or the library's own
root marks) as Page Controllers, grouped by framework like every other
language, and leave field resolvers out. The action wording of the kind
already admits this granularity, and the practical point of the sign — where
does a request enter the app and do work — is exactly what a root resolver is.

If the answer were no, the kinds that fit would be: `front_controller` for
the single `/graphql` entry that takes all requests; `facade` for a resolver
class that is a row of one-line delegations to services (vendure's resolvers
are exactly that); `command` for a mutation, which names one intent and
returns one result. No single kind covers both the read and the write root,
which is another argument for keeping them under the action wording.

## 2. Rust: handlers registered through utoipa

Two conditions, both on facts of the code. The framework label is the HTTP
framework of the project (axum in kellnr); utoipa itself only declares the
route.

1. **Declaration.** A function directly under `#[utoipa::path(method, path =
   ...)]` (or a bare `#[path(...)]` when the file has `use utoipa::path` in
   scope). The fully qualified `utoipa::path` in the attribute is the mark —
   a handler file need not `use utoipa::` at all, only the attribute names it.
   The attribute must sit above a real `fn`, not above a macro template.
2. **Registration.** A `routes!(handler, ...)` call from `utoipa_axum::routes`
   in a file that builds an `OpenApiRouter`: each argument names one handler.
   Condition 1 says the handler *is* a route; condition 2 says it *is
   registered*. Either alone is enough for a find; together they agree.

### Applied

**kellnr** (`kellnr`): condition 1 finds **87**
handlers in 14 files, condition 2 finds **87** registrations, the same
handlers. The current sign finds **0**: every `.route(path, get(handler))`
call in kellnr sits inside a `#[cfg(test)]` module
(`crates/web-ui/src/ui.rs:1206`, `crates/web-ui/src/user.rs:595`,
`crates/oauth2/src/lib.rs:722` and `:993`), which `test_marked` filters out.
Read: `crates/web-ui/src/ui.rs:208` (`settings`, `#[utoipa::path(get, path =
"/settings")]` above `pub async fn settings`), `crates/web-ui/src/user.rs:57`
(`add_token`), and `crates/kellnr/src/routes/user_routes.rs:10`
(`.routes(routes!(user::list_users, user::add))` on `OpenApiRouter::new()`).

**meilisearch** (`meilisearch`, the only other
Rust project among the downloaded projects with utoipa in a `Cargo.toml`): condition
1 finds **0**, condition 2 finds **0**. The two literal `#[utoipa::path`
occurrences in the tree are not handlers: one is inside a `quote! { ... }`
template in `crates/routes-macros/src/path.rs:135` (the attribute is
generated, the item it wraps is `#item`), the other is an `eprintln!` string
in `crates/openapi-generator/src/main.rs:181`. The real handlers carry a
workspace-local macro, `#[routes::path(...)]` (85 occurrences), and are
registered by `#[routes::routes(routes(""=>post(handler), ...))]`, which the
macro expands into `#[utoipa::path(...)]`. A source-text mark sees none of
it: utoipa is present, but the mark is produced by expansion. That third
shape needs either macro expansion, or a mark on the project macro resolved
to the workspace crate `routes` — not a library mark by full name.

## 3. GraphQL: one condition per language

Every condition is a library mark by full name. The class or the method is
never identified by a name ending.

**JS/TS (NestJS / type-graphql).** A method decorated `@Query`, `@Mutation`
or `@Subscription` imported from `@nestjs/graphql` or `type-graphql`, inside
a class decorated `@Resolver` imported from the same module. Field resolvers
(`@ResolveField`) are out, per section 1. Applied: hoppscotch backend
(`hoppscotch/packages/hoppscotch-backend`) — 163
root handlers, 50 `@ResolveField` methods left out on purpose; vendure
`packages/core/src` (`vendure`) — 293 root handlers,
125 `@ResolveField` left out. Read: hoppscotch
`src/admin/admin.resolver.ts:40` (`admin`, `@Query(() => Admin, ...)`) and
`src/team/team.resolver.ts` (imports from `@nestjs/graphql`); vendure
`packages/core/src/api/resolvers/admin/administrator.resolver.ts:36`
(`administrators`, `@Query()` in an `@Resolver` class).

**Go (gqlgen).** No mark sits on a hand-written resolver method. The mark is
on the receiver: a package whose files import `github.com/99designs/gqlgen/graphql`
(or `.../runtime`), and a method with `ctx context.Context` as first parameter
on a receiver type the package hands out as a root — the return type of a
`Query()`, `Mutation()` or `Subscription()` accessor on `*Resolver`, or a
`type X struct { *Resolver }` in the same package. Applied:
a closed Go service — 241 handlers; helpers on other
receivers fall out by construction.

**Rust (async-graphql).** Methods of an `impl` block directly under
`#[Object]` (or `#[Query]` / `#[Mutation]` / `#[Subscription]`) in a file
that `use async_graphql::...` — the attribute resolves to
`async_graphql::Object`. Applied: sea-orm
`examples/graphql_example` — 4 handlers (2 in `NoteQuery`, 2 in
`NoteMutation`). Read: `api/src/graphql/query/note.rs:12` (`get_notes`) and
`api/src/graphql/mutation/note.rs:37` (`create_note`).

**Python (graphene / strawberry).** Strawberry: a method decorated
`@strawberry.field` or `@strawberry.mutation` inside a class decorated
`@strawberry.type`, the decorator resolved to the module `strawberry`.
Graphene: a class extending `graphene.ObjectType` or `graphene.Mutation`
(resolved import) whose `resolve_<field>` method, or `resolver=` argument of
a `graphene.Field` / `List`, names the handler. No project to prove on:
among the downloaded projects only sentry-python has these libraries, as an SDK
integration — 8 finds, all in its test fixtures
(`tests/integrations/strawberry/test_strawberry.py:54`, `hello`), not an app.

**C# (HotChocolate / GraphQL.NET).** A method with `[Query]`, `[Mutation]`
or `[Subscription]` in a file with `using HotChocolate...` (the attributes
live in `HotChocolate.Abstractions`); GraphQL.NET is the same shape, an
`ObjectType<T>` in the `GraphQL` namespace with `Field(...).Resolve(...)`.
No project to prove on: no HotChocolate or GraphQL.NET server under
the downloaded projects (WireMock.Net has a GraphQL mock library, no server).

**Java (Spring GraphQL).** A method with `@QueryMapping`,
`@MutationMapping` or `@SubscriptionMapping` from
`org.springframework.graphql.data.method.annotation`. The class may carry
`@Controller` from `org.springframework.stereotype`, but the method mark
alone is the condition. Applied: the Spring Boot repository
(`spring-boot`) — 4 handlers: `greeting`,
`bookById`, `greeting`, `project`. Read:
`smoke-test/spring-boot-smoke-test-graphql/src/main/java/smoketest/graphql/GreetingController.java:21`
and `module/spring-boot-graphql-test/.../BookController.java:20`.

**PHP (Lighthouse / webonyx).** Lighthouse: a `@field(resolver: "Class@method")`
directive in a `.graphql` schema file, or a method of a class using
`Nuwave\Lighthouse\...`. Webonyx: a class extending
`GraphQL\Type\Definition\ObjectType` whose `fields()` returns a `resolveFn`.
No project to prove on: no Lighthouse app among the downloaded projects; API
Platform's GraphQl package is framework plumbing (resolver factories and
interfaces, no end-user resolvers), and graphql-php itself is the library.

## 4. Hand-checked

`found` is `mark_pc.py <lang> <root>`. `checked` is the first 20 finds,
read one by one in the source (fewer where the project has fewer). `wrong`
is a find that is not a handler of the library. `missed` is a handler of
the library the condition did not see.

| Project | Found | Checked | Wrong | Missed |
|---|---|---|---|---|
| kellnr (Rust, utoipa) | 174 (87 declarations + 87 registrations) | 20 | 0 | 0 |
| meilisearch (Rust, utoipa) | 0 | 0 | 0 | 85, all `#[routes::path]` of the workspace macro |
| hoppscotch backend (JS, NestJS) | 163 | 20 | 0 | 50 `@ResolveField`, left out by the section 1 decision |
| vendure `packages/core/src` (JS, NestJS) | 293 | 20 | 0 | 125 `@ResolveField`, left out by the section 1 decision |
| a closed service (Go, gqlgen) | 241 | 20 | 0 | 0 root handlers; helpers on other receivers fall out |
| sea-orm `examples/graphql_example` (Rust, async-graphql) | 4 | 4 | 0 | 0 |
| Spring Boot (Java, Spring GraphQL) | 4 | 4 | 0 | 0 |
| sentry-python (Python, strawberry/graphene) | 8 | 8 | 0 | 0 (test fixtures only) |
| API Platform (PHP, webonyx) | 0 | 0 | 0 | no end-user resolvers in the package |
| WireMock.Net (C#, GraphQL) | 0 | 0 | 0 | no server in the project |

Notes on the reads. In kellnr every checked find has the same shape: the
`#[utoipa::path(...)]` above a `pub async fn`, and the same handler named in
a `routes!(...)` call on `OpenApiRouter::new()`. In meilisearch the two
literal `#[utoipa::path` occurrences are a `quote!` template and a print
string, not handlers — the condition correctly refuses both. In
hoppscotch and vendure every checked find is a `@Query` / `@Mutation` /
`@Subscription` method in a `@Resolver` class importing from
`@nestjs/graphql`; `@ResolveField` methods in the same classes are the only
GraphQL methods left out, and that is the decision of section 1, not a miss.
In the Go project the checked methods are all on `*queryResolver` /
`*mutationResolver` / a type handed out by a `Query()` / `Mutation()`
accessor, with `ctx context.Context` first. The four Java finds are all
`@QueryMapping` methods whose import is
`org.springframework.graphql.data.method.annotation.QueryMapping`. The
eight Python finds are all in test fixtures: `@strawberry.field` /
`@strawberry.mutation` in `@strawberry.type` classes, and `resolve_hello` /
`resolve_goodbye` in a `graphene.ObjectType` class.

## 5. Facts the readers do not give today

| Language | Fact missing | File that should give it |
|---|---|---|
| Rust | Attribute path resolved to `utoipa::path` (fully qualified, or bare `path` with `use utoipa::path` in scope); `routes!` resolved to `utoipa_axum::routes`; `#[Object]` / `#[Query]` / `#[Mutation]` resolved to `async_graphql::Object` and kin | `trees/rust_signs.py` (next to `uses_crate`), consumed by `signs/page_controller/rust.py` |
| JS/TS | None new: `decoratorImport` already resolves a decorator to its import source and name; the GraphQL variant is the same helper with `@nestjs/graphql` / `type-graphql` instead of `@nestjs/common` | `signs/js/page_controller.js` (a sibling of `readNest`) |
| Go | The receiver-type set of a package: return types of `Query()` / `Mutation()` / `Subscription()` accessors on `*Resolver`, and `type X struct { *Resolver }` declarations in the same package; first parameter `context.Context` resolved | `signs/page_controller/go.go` (with the package/type collection of the `golang` reader) |
| Python | None new: `resolver.resolve_dotted` already gives the full name of a decorator (`strawberry.field`) and of a base class (`graphene.ObjectType`) | `signs/page_controller/python.py` (decorator list + base class check) |
| Java / C# | None new: `resolved_marks` already gives (short name, resolved import) for class and method marks. Add `QueryMapping` / `MutationMapping` / `SubscriptionMapping` with root `org.springframework.graphql.data.method.annotation`, and `[Query]` / `[Mutation]` / `[Subscription]` with root `HotChocolate` to the method-mark table | `signs/page_controller/java.py` and `signs/page_controller/csharp.py` |
| PHP | Class extends `GraphQL\Type\Definition\ObjectType` resolved, with a `resolveFn` inside `fields()`; `@field(resolver: ...)` directives from `.graphql` schema files (like the route-file `controller:` reader) | `signs/page_controller/php.php` and `signs_php.php` (for the `.graphql` config collection) |

The pattern is the same everywhere: the readers already resolve a mark to
its library by full name for the marks they know. The new marks need the
same resolution for a few more names — no name endings, no folder rules.
