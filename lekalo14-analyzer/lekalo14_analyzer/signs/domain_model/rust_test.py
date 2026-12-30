"""Proves the domain model sign on small Rust sources: mapper marks it must find and look-alikes it must pass by."""
from lekalo14_analyzer.trees import scan_tree


def seen(tmp_path, text, kind='domain_model'):
    (tmp_path / 'a.rs').write_text(text, encoding='utf8')
    rows, _, bad = scan_tree.scan('rust', str(tmp_path), ['.'])
    assert not bad
    return {(g['name'], tuple(p.split('.')[-1] for p in g['parts']))
            for one in rows for g in one.get('groups', ()) if g['kind'] == kind}


def test_diesel_queryable_types_are_a_domain_model(tmp_path):
    text = '''use diesel::prelude::*;
#[derive(Queryable)]
struct Bill { id: i32 }
#[derive(Queryable, Selectable)]
struct Item { id: i32 }
#[derive(QueryableByName)]
struct Shop { id: i32 }
'''
    assert seen(tmp_path, text) == {('diesel.Queryable', ('Bill', 'Item', 'Shop'))}


def test_sea_orm_and_sqlx_marks_are_a_domain_model(tmp_path):
    sea = '''use sea_orm::entity::prelude::*;
#[derive(DeriveEntityModel)]
struct Bill { id: i32 }
#[derive(DeriveEntityModel)]
struct Item { id: i32 }
#[derive(DeriveEntityModel)]
struct Shop { id: i32 }
'''
    assert seen(tmp_path, sea) == {('sea_orm.DeriveEntityModel', ('Bill', 'Item', 'Shop'))}

    sqlx = '''use sqlx::FromRow;
#[derive(FromRow)]
struct Bill { id: i32 }
#[derive(FromRow)]
struct Item { id: i32 }
#[derive(FromRow)]
struct Shop { id: i32 }
'''
    assert seen(tmp_path, sqlx) == {('sqlx.FromRow', ('Bill', 'Item', 'Shop'))}


def test_the_mapper_must_be_imported_and_three_types_are_needed(tmp_path):
    fake = '''use other::prelude::*;
#[derive(Queryable)]
struct Bill { id: i32 }
#[derive(Queryable)]
struct Item { id: i32 }
#[derive(Queryable)]
struct Shop { id: i32 }
'''
    assert not seen(tmp_path, fake)

    two = '''use diesel::prelude::*;
#[derive(Queryable)]
struct Bill { id: i32 }
#[derive(Queryable)]
struct Item { id: i32 }
'''
    assert not seen(tmp_path, two)

    names = '''use diesel::prelude::*;
struct Bill { id: i32 }
struct Item { id: i32 }
struct Shop { id: i32 }
'''
    assert not seen(tmp_path, names)


def test_types_under_cfg_test_are_left_out(tmp_path):
    text = '''use diesel::prelude::*;
#[derive(Queryable)]
struct Bill { id: i32 }
#[cfg(test)]
mod tests {
    use super::*;
    #[derive(Queryable)]
    struct Item { id: i32 }
    #[derive(Queryable)]
    struct Shop { id: i32 }
}
'''
    assert not seen(tmp_path, text)
