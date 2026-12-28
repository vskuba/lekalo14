"""mark_ar: a row that saves itself is an Active Record, one saved from outside is not."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import mark_ar


def _write(tmp_path, rel, text):
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return rel


def test_go_receiver_passed_to_storage(tmp_path):
    rel = _write(tmp_path, 'entity.go', '''package entity

type Album struct {
    UID string `gorm:"primaryKey"`
}

func (m *Album) Create() error { return Db().Create(m).Error }
func (m *Album) Save() error { return Db().Save(m).Error }

type Category struct {
    LabelID uint `gorm:"primaryKey"`
}

func (Category) TableName() string { return "categories" }
''')
    facts = [
        {'name': 'entity.Album', 'kind': 'class', 'file': rel,
         'methods': {'Create': [7, 7], 'Save': [8, 8]}, 'span': {'Album': [3, 5], 'Create': [7, 7], 'Save': [8, 8]}},
        {'name': 'entity.Category', 'kind': 'class', 'file': rel,
         'methods': {'TableName': [14, 14]}, 'span': {'Category': [10, 12], 'TableName': [14, 14]}},
    ]
    found = mark_ar.find_go(facts, mark_ar.Sources(str(tmp_path)))
    assert [record['name'] for record, _, _ in found] == ['entity.Album']


def test_php_eloquent_chain(tmp_path):
    rel = _write(tmp_path, 'User.php', '''<?php
namespace App\\Models;
class User extends Authenticatable {}
''')
    facts = [
        {'name': 'App\\Models\\User', 'kind': 'class', 'file': rel,
         'ext': ['Illuminate\\Foundation\\Auth\\User']},
        {'name': 'App\\Models\\Controller', 'kind': 'class', 'file': rel,
         'ext': ['App\\Http\\Controllers\\Controller']},
    ]
    found = mark_ar.find_php(facts, mark_ar.Sources(str(tmp_path)))
    assert [record['name'] for record, _, _ in found] == ['App\\Models\\User']


def test_python_abstract_base_is_not_a_row(tmp_path):
    rel = _write(tmp_path, 'models.py', '''from django.db import models

class AbstractUser(models.Model):
    class Meta:
        abstract = True

class User(AbstractUser):
    pass
''')
    facts = [
        {'name': 'app.models.AbstractUser', 'kind': 'class', 'file': rel,
         'ext': ['django.db.models.Model']},
        {'name': 'app.models.User', 'kind': 'class', 'file': rel,
         'ext': ['app.models.AbstractUser']},
    ]
    found = mark_ar.find_py(facts, mark_ar.Sources(str(tmp_path)))
    assert [record['name'] for record, _, _ in found] == ['app.models.User']
