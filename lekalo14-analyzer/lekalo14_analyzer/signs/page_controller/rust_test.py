"""Proves the page controller sign on small Rust sources: the shapes it must find and the look-alikes it must pass by."""


def test_axum_router_routes_are_page_controller(tmp_path, seen):
    text = '''use axum::routing::{get, post};
use axum::Router;
fn one() {}
fn two() {}
fn three() {}
fn routes() {
    let app = Router::new();
    let app = app.route("/one", get(one));
    let app = app.route("/two", post(two));
    let app = app.route("/three", get(three));
    app
}
'''
    assert seen(tmp_path, text) == {('axum', ('one', 'three', 'two'))}


def test_actix_attributes_and_method_routes_are_page_controller(tmp_path, seen):
    text = '''use actix_web::{get, post, web};
#[get("/one")]
async fn one() {}
#[post("/two")]
async fn two() {}
async fn three() {}
fn routes(cfg: &mut web::ServiceConfig) {
    cfg.route("/three", web::get().to(three));
}
'''
    assert seen(tmp_path, text) == {('actix-web', ('one', 'three', 'two'))}


def test_rocket_attributes_are_page_controller(tmp_path, seen):
    text = '''use rocket::{get, post};
#[get("/one")]
fn one() {}
#[post("/two")]
fn two() {}
#[get("/three")]
fn three() {}
'''
    assert seen(tmp_path, text) == {('rocket', ('one', 'three', 'two'))}


def test_a_plain_warp_chain_is_page_controller(tmp_path, seen):
    text = '''use warp::Filter;
fn one() {}
fn two() {}
fn three() {}
fn routes() {
    let _ = warp::path("one").and(warp::get()).map(one);
    let _ = warp::path("two").and(warp::post()).map(two);
    let _ = warp::path("three").and(warp::get()).map(three);
}
'''
    assert seen(tmp_path, text) == {('warp', ('one', 'three', 'two'))}


def test_the_framework_must_be_imported(tmp_path, seen):
    fake = '''use other::Router;
use other::routing::get;
fn one() {}
fn two() {}
fn three() {}
fn routes() {
    Router::new().route("/one", get(one)).route("/two", get(two)).route("/three", get(three));
}
'''
    assert not seen(tmp_path, fake)


def test_two_routes_or_names_only_are_no_page_controller(tmp_path, seen):
    two = '''use axum::routing::get;
use axum::Router;
fn one() {}
fn two() {}
fn routes() {
    Router::new().route("/one", get(one)).route("/two", get(two));
}
'''
    assert not seen(tmp_path, two)

    names = '''use axum::Router;
fn oneController() {}
fn twoController() {}
fn threeController() {}
'''
    assert not seen(tmp_path, names)


def test_a_closure_or_a_complex_warp_chain_is_no_page_controller(tmp_path, seen):
    closure = '''use axum::routing::get;
use axum::Router;
fn routes() {
    Router::new().route("/one", get(|x: i32| x)).route("/two", get(|x: i32| x)).route("/three", get(|x: i32| x));
}
'''
    assert not seen(tmp_path, closure)

    combined = '''use warp::Filter;
fn one() {}
fn two() {}
fn three() {}
fn routes() {
    let _ = warp::path("one").and(warp::get()).or(warp::path("x")).map(one);
    let _ = warp::path("two").and(warp::get()).or(warp::path("y")).map(two);
    let _ = warp::path("three").and(warp::get()).or(warp::path("z")).map(three);
}
'''
    assert not seen(tmp_path, combined)


def test_routes_under_cfg_test_are_left_out(tmp_path, seen, seen_src):
    inline = '''use axum::routing::get;
use axum::Router;
#[cfg(test)]
mod tests {
    use super::*;
    fn one() {}
    fn two() {}
    fn three() {}
    fn routes() {
        Router::new().route("/one", get(one)).route("/two", get(two)).route("/three", get(three));
    }
}
'''
    assert not seen(tmp_path, inline)

    separate = {
        'src/lib.rs': '''#[cfg(test)]
mod tests;
''',
        'src/tests.rs': '''use axum::routing::get;
use axum::Router;
fn one() {}
fn two() {}
fn three() {}
fn routes() {
    Router::new().route("/one", get(one)).route("/two", get(two)).route("/three", get(three));
}
''',
    }
    assert not seen_src(tmp_path, separate)


def test_utoipa_marks_and_routes_count_each_handler_once(tmp_path, seen):
    text = '''use axum::Router;
use utoipa_axum::routes;
use utoipa_axum::router::OpenApiRouter;
#[utoipa::path(get, path = "/one")]
fn one() {}
#[utoipa::path(get, path = "/two")]
fn two() {}
#[utoipa::path(get, path = "/three")]
fn three() {}
fn routes() {
    OpenApiRouter::new().routes(routes!(one, two, three));
}
'''
    assert seen(tmp_path, text) == {('axum', ('one', 'three', 'two'))}


def test_utoipa_routes_add_an_unmarked_function_and_a_bare_path_needs_the_import(tmp_path, seen):
    text = '''use axum::Router;
use utoipa::path;
use utoipa_axum::routes;
use utoipa_axum::router::OpenApiRouter;
#[path(get, path = "/one")]
fn one() {}
#[utoipa::path(get, path = "/two")]
fn two() {}
fn three() {}
fn routes() {
    OpenApiRouter::new().routes(routes!(one, two, three));
}
'''
    assert seen(tmp_path, text) == {('axum', ('one', 'three', 'two'))}

    bare = '''use axum::Router;
#[path(get, path = "/one")]
fn one() {}
#[path(get, path = "/two")]
fn two() {}
#[path(get, path = "/three")]
fn three() {}
'''
    assert not seen(tmp_path, bare)


def test_a_nested_utoipa_function_counts_but_routes_without_openapi_do_not_add(tmp_path, seen):
    text = '''use axum::Router;
#[utoipa::path(get, path = "/one")]
fn one() {}
#[utoipa::path(get, path = "/two")]
fn two() {}
fn outer() {
    #[utoipa::path(get, path = "/nested")]
    fn nested() {}
}
fn routes() {
    routes!(one, two);
}
'''
    assert seen(tmp_path, text) == {('axum', ('one', 'two', 'nested'))}


def test_async_graphql_root_impls_are_page_controllers(tmp_path, seen):
    text = '''use async_graphql::Object;
#[Object]
impl QueryRoot {
    async fn one(&self) {}
    async fn two(&self) {}
    async fn three(&self) {}
}
'''
    assert seen(tmp_path, text) == {('async-graphql', ('one', 'three', 'two'))}

    plain = '''#[Object]
impl QueryRoot {
    async fn one(&self) {}
    async fn two(&self) {}
    async fn three(&self) {}
}
'''
    assert not seen(tmp_path, plain)

    unmarked = '''use async_graphql::Object;
impl QueryRoot {
    async fn one(&self) {}
    async fn two(&self) {}
    async fn three(&self) {}
}
'''
    assert not seen(tmp_path, unmarked)
