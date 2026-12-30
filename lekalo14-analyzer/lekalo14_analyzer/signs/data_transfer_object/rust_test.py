"""Proves the data transfer object sign on small Rust sources: request types it must find and look-alikes."""


def test_axum_json_request_types_are_a_data_transfer_object(tmp_path, seen):
    text = '''use axum::Json;
struct Add { name: String }
struct Edit { name: String }
struct Row { name: String }
async fn create(req: Json<Add>) {}
async fn change(req: Json<Edit>) {}
async fn list(req: Json<Row>) {}
'''
    assert seen(tmp_path, text) == {('axum', ('Add', 'Edit', 'Row'))}


def test_actix_json_request_types_are_a_data_transfer_object(tmp_path, seen):
    text = '''use actix_web::web::Json;
struct Add { name: String }
struct Edit { name: String }
struct Row { name: String }
async fn create(req: Json<Add>) {}
async fn change(req: Json<Edit>) {}
async fn list(req: Json<Row>) {}
'''
    assert seen(tmp_path, text) == {('actix-web', ('Add', 'Edit', 'Row'))}


def test_work_methods_exclude_a_type(tmp_path, seen):
    text = '''use axum::Json;
struct Add { name: String }
struct Edit { name: String }
struct Row { name: String }
impl Add { fn save(&self) {} }
async fn create(req: Json<Add>) {}
async fn change(req: Json<Edit>) {}
async fn list(req: Json<Row>) {}
'''
    assert not seen(tmp_path, text)


def test_return_types_and_other_libraries_are_no_proof(tmp_path, seen):
    returns = '''use axum::Json;
struct Add { name: String }
struct Edit { name: String }
struct Row { name: String }
async fn create() -> Json<Add> { todo!() }
async fn change() -> Json<Edit> { todo!() }
async fn list() -> Json<Row> { todo!() }
'''
    assert not seen(tmp_path, returns)

    fake = '''use other::Json;
struct Add { name: String }
struct Edit { name: String }
struct Row { name: String }
async fn create(req: Json<Add>) {}
async fn change(req: Json<Edit>) {}
async fn list(req: Json<Row>) {}
'''
    assert not seen(tmp_path, fake)


def test_three_types_are_needed_and_names_alone_prove_nothing(tmp_path, seen):
    two = '''use axum::Json;
struct Add { name: String }
struct Edit { name: String }
async fn create(req: Json<Add>) {}
async fn change(req: Json<Edit>) {}
'''
    assert not seen(tmp_path, two)

    names = '''use axum::Json;
struct AddDTO { name: String }
struct EditDTO { name: String }
struct RowDTO { name: String }
'''
    assert not seen(tmp_path, names)


def test_a_work_method_under_cfg_test_is_left_out(tmp_path, seen):
    text = '''use axum::Json;
struct Add { name: String }
struct Edit { name: String }
struct Row { name: String }
#[cfg(test)]
impl Add { fn save(&self) {} }
async fn create(req: Json<Add>) {}
async fn change(req: Json<Edit>) {}
async fn list(req: Json<Row>) {}
'''
    assert seen(tmp_path, text) == {('axum', ('Add', 'Edit', 'Row'))}
