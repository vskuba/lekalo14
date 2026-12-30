"""Proves the active record sign on small Rust sources."""


def test_diesel_rows_that_write_themselves_are_an_active_record(tmp_path, seen):
    text = '''use diesel::prelude::*;
#[derive(Queryable)]
struct Bill { id: i32 }
#[derive(Queryable)]
struct Item { id: i32 }
#[derive(Queryable)]
struct Shop { id: i32 }
impl Bill { fn close(&self) { self.save(); } }
impl Item { fn close(&self) { self.insert(); } }
impl Shop { fn close(&self) { diesel::update(shop::table).values(self); } }
'''
    assert seen(tmp_path, text) == {('diesel.Queryable', ('Bill', 'Item', 'Shop'))}


def test_a_row_without_a_self_write_is_not_an_active_record(tmp_path, seen):
    text = '''use diesel::prelude::*;
#[derive(Queryable)]
struct Bill { id: i32 }
#[derive(Queryable)]
struct Item { id: i32 }
#[derive(Queryable)]
struct Shop { id: i32 }
impl Bill { fn close(&self, other: &Bill) { self.save(); } }
impl Item { fn close(&self) { diesel::update(item::table).values(&other); } }
'''
    assert seen(tmp_path, text) == set()


def test_sea_orm_table_mark_makes_a_row(tmp_path, seen):
    text = '''use sea_orm::entity::prelude::*;
#[sea_orm(table = "bills")]
struct Bill { id: i32 }
#[sea_orm(table = "items")]
struct Item { id: i32 }
#[sea_orm(table = "shops")]
struct Shop { id: i32 }
impl Bill { fn close(&self) { self.save(); } }
impl Item { fn close(&self) { self.delete(); } }
impl Shop { fn close(&self) { self.update(); } }
'''
    assert seen(tmp_path, text) == {('sea_orm.DeriveEntityModel', ('Bill', 'Item', 'Shop'))}


def test_the_mapper_must_be_imported(tmp_path, seen):
    text = '''#[derive(Queryable)]
struct Bill { id: i32 }
#[derive(Queryable)]
struct Item { id: i32 }
#[derive(Queryable)]
struct Shop { id: i32 }
impl Bill { fn close(&self) { self.save(); } }
impl Item { fn close(&self) { self.save(); } }
impl Shop { fn close(&self) { self.save(); } }
'''
    assert seen(tmp_path, text) == set()


def test_an_active_record_is_no_domain_model(tmp_path, seen):
    text = '''use diesel::prelude::*;
#[derive(Queryable)]
struct Bill { id: i32 }
#[derive(Queryable)]
struct Item { id: i32 }
#[derive(Queryable)]
struct Shop { id: i32 }
impl Bill { fn close(&self) { self.save(); } }
impl Item { fn close(&self) { self.save(); } }
impl Shop { fn close(&self) { self.save(); } }
'''
    assert seen(tmp_path, text, 'domain_model') == set()
