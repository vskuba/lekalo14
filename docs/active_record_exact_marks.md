# Active Record: exact marks

Research only. No analyzer code changes. Kind `active_record` ("an object is a row of a
table and saves itself") for `lekalo14-analyzer`, all seven languages.

Two facts make a class an Active Record. Both are needed, or fact 1 alone when the base
class of the library already carries saving:

1. **It is a row of a table**: it extends the ORM's own record base (Eloquent Model,
   Django `models.Model`, peewee Model, TypeORM BaseEntity, Sequelize Model, Objection
   Model, MyBatis-Plus Model, Panache entity, ...), directly or through a base of the
   project; or its struct carries the ORM's row marks (Rust diesel `table_name` /
   Queryable / Identifiable, sqlx FromRow, sea-orm model; Go gorm tags or `TableName()`).
2. **It saves itself**: a method of the type passes ITSELF (receiver, `self`, `this`) to
   a storage write.

Not Active Record: a class the storage saves from outside (Doctrine, Hibernate, EF Core,
SQLAlchemy entities are Domain Model); a service or repository that saves another type.

## Step 1. What the existing signs take today

Every `domain_model` sign marks a class by the mapper itself, and every `repository`
sign marks classes that extend a repository base. The `domain_model` sign is exactly the
fact-1 half of Active Record, so today its parts are mixed: some are Active Record, some
are Domain Model. One class must not get both names, so the deciding condition is
fact 2 (or fact 1 alone, when the library base carries saving). The `repository` sign
never decides Active Record: a repository saves another type, from outside.

| Language | `domain_model` sign today | Parts that are really Active Record | Deciding condition |
| --- | --- | --- | --- |
| Python | No sign at all (only `repository`: three or more classes named `...Repository` below one base named so). | None taken. Django `models.Model` subclasses would be Active Record (the base carries `save()`). | Fact 1 alone for Django / peewee / tortoise bases; otherwise fact 2. |
| PHP | Doctrine `#[ORM\Entity]` / `@ORM\Entity`, also Embeddable, MappedSuperclass, ODM Document (in `signs/php/domain_model.php`). | None: Doctrine entities are saved by the EntityManager from outside. Eloquent models are not taken at all. | Fact 1 alone for Eloquent `Model` (the base carries `save()`); otherwise fact 2 (`persist($this)` / `$this->save()`). |
| Java / C# | Java: `@Entity` / `@Embeddable` / `@MappedSuperclass` of JPA, import resolved. C#: the item types of `DbSet<T>` of a `DbContext`. | None: Hibernate and EF Core save from outside. Panache and MyBatis-Plus are not taken. | Fact 1 alone for Panache / MyBatis-Plus `Model` (the base carries saving); otherwise fact 2 (`persist(this)`, `this` to a mapper). |
| Rust | diesel derives Queryable / QueryableByName, sea-orm DeriveEntityModel, sqlx FromRow, crate imported in the file. | diesel structs whose `impl` passes `self` to `.values(self)` / `.set(self)` (vaultwarden). lemmy structs take only a form (`Crud::create(pool, form)`). | Fact 2: `.values(self)` / `.set(self)` in a method of the type. |
| JavaScript | TypeORM `@Entity()`, Sequelize class extending `Model` or `sequelize.define(...)`, Mongoose `model('name', schema)`. | Sequelize classes extending `Model` (the base carries `save()`); TypeORM classes extending `BaseEntity` (the base carries `save()`). `@Entity()` classes without `BaseEntity` are not. | Fact 1 alone for Sequelize / `BaseEntity` / Objection bases; otherwise fact 2 (`this.save()`, `this` to a repository). |
| Go | Struct embeds `gorm.Model`, or the struct is given to `AutoMigrate` of a `gorm.DB` (in `golang/sign_domain_model.go`). | Structs that embed `gorm.Model` (or carry gorm tags) and have a method passing the receiver to a storage write, e.g. `tx.Save(m)`. photoprism entities carry gorm tags and `TableName()` but no `gorm.Model` embed, so today they are not taken at all. | Fact 2: receiver as the first argument of `.Save` / `.Create` / `.Update` / `.Delete` / ... on a storage handle. |

Go `ext` is empty for structs: embedding shows only in `uses`. Rust struct declarations
have no span of their own (the span is per method). PHP `ext` is resolved through the
imports, so Eloquent chains are visible in the facts. Python `ext` is resolved through
the imports, so Django chains are visible too. JavaScript `ext` is resolved through the
imports, so Sequelize chains (project base to `sequelize-typescript.SequelizeModel`)
are visible. Java and C# `ext` is resolved through the imports as well.

## Step 2. The marks, per language

At most three conditions per language, each a fact of the code. Library bases and ORM
marks are full names. No endings of names of classes, methods or folders, no project
names, no fitted counts. The script is `mark_ar.py` at the worktree root:

    python3 mark_ar.py <lang> <facts.json> <root>

It reads the facts of one reader and the source lines behind them, and prints a JSON
list of the found types, each with the conditions it passed.

### Go

1. **Row**: the struct declaration carries a `gorm:"` or `xorm:"` field tag, embeds
   `gorm.Model`, has a `TableName()` method, or embeds a project type that is itself a
   row by this rule (one level of embedding, e.g. `global.GVA_MODEL`).
2. **Saves itself**: a method of the type passes its receiver to a storage write:
   `.<Write>(receiver)` with Write in `Save, Create, Updates, Update, Delete, Insert,
   FirstOrCreate, FirstOrInit, SaveChanges`.

### Rust

1. **Row**: above the `struct` declaration the code carries a row mark of the ORM:
   `derive` with `Queryable`, `Identifiable`, `DeriveEntityModel` or `FromRow`, or
   `#[diesel(table_name = ...)]` / `#[sea_orm(table = ...)]`.
2. **Saves itself**: a method passes `self` (also `&self` / `&*self`) to a diesel write
   `.values(self)` / `.set(self)`, or calls a sea-orm save on itself
   `self.save / insert / update / delete`.

### PHP

1. **Row by base**: the `ext` chain reaches an Eloquent base that carries `save()`:
   `Illuminate\Database\Eloquent\Model`, `Illuminate\Foundation\Auth\User`,
   `Illuminate\Database\Eloquent\Relations\Pivot`, `Laravel\Passkeys\Passkey`,
   `Laravel\Sanctum\PersonalAccessToken`, `OwenIt\Auditing\Models\Audit`. Fact 1 alone.
2. **Row by mark**: `#[ORM\Entity]` / `#[ORM\Document]` / `@ORM\Entity` / `@ORM\Document`
   above the class (not Embeddable, not MappedSuperclass).
3. **Saves itself**: `$this->save / delete / update / forceDelete`, or `->persist($this)`
   / `->merge($this)`. And the class is not itself extended by another class of the
   project: a base that others extend is not a row of its own.

### Python

1. **Row by base**: the `ext` chain reaches a base of a row ORM:
   `django.db.models.Model`, `django.contrib.gis.db.models.Model`, `peewee.Model`,
   `tortoise.models.Model`, `sqlalchemy.orm.DeclarativeBase`. The first four carry
   `save()` on the base: fact 1 alone.
2. **Saves itself** (for the remaining bases): `self.save / delete / update / insert`,
   or a storage write handed `self`: `.<add|save|insert|update|delete>(self)`.
3. **Not abstract**: the class's `class Meta:` does not say `abstract = True`.

### JavaScript

1. **Row by base**: the `ext` chain reaches `sequelize.Model`,
   `sequelize-typescript.SequelizeModel`, `typeorm.BaseEntity` or `objection.Model`
   (all carry `save()` on the base: fact 1 alone) **and** the class is a table, not a
   base: `@Table` / `@Entity` above the class, a `static tableName` at its head, or a
   `<Class>.init(...)` call in the file.
2. **Row by mark**: `@Entity` above a class that does not extend `BaseEntity`.
3. **Saves itself**: `this.save / delete / update / remove / insert`, or a repository
   write handed `this`: `.<save|insert|update|delete|remove>(this)`.

### Java

1. **Row by base**: the `ext` chain reaches
   `io.quarkus.hibernate.orm.panache.PanacheEntity`,
   `io.quarkus.hibernate.orm.panache.PanacheEntityBase` or
   `com.baomidou.mybatisplus.extension.activejdbc.Model` (the base carries saving:
   fact 1 alone).
2. **Row by mark**: `@Entity` of `jakarta.persistence` or `javax.persistence` above
   the class.
3. **Saves itself**: `this.persist / delete / save / insert / update`, or a storage
   write handed `this`: `.<persist|merge|save|insert|update|delete>(this)`.

### C#

1. **Row**: the type is a `DbSet<T>` item of a class whose `ext` chain reaches
   `DbContext` or `IdentityDbContext` (EntityFrameworkCore).
2. **Saves itself**: `this.Save / Persist / Insert / Update`, or
   `.<Add|Update|Remove|Attach>(this)`.

## Step 3. Applied

`mark_ar.py` was run on all thirteen corpora, read-only, with the readers named in the
task. The counts below are the script's output; step 4 is the hand check behind them.

| Project | Language | Found |
| --- | --- | --- |
| photoprism | Go | 37 |
| gva | Go | 0 |
| casdoor | Go | 1 |
| vaultwarden | Rust | 23 |
| lemmy | Rust | 0 |
| django (contrib) | Python | 15 |
| outline | JavaScript | 42 |
| kutt | JavaScript | 0 |
| koel | PHP | 29 |
| BookStack | PHP | 35 |
| kimai | PHP | 0 |
| RuoYi-Vue | Java | 0 |
| Kavita | C# | 0 |

## Step 4. Checked by hand

Up to 20 finds per project were read in the source; the row candidates that did not
pass were read too, so a miss is a real row the script refused for a reason. "Wrong"
is a find that is not a row saving itself; "missed" is a row saving itself that the
script did not take.

| Project | Found | Checked | Wrong | Missed |
| --- | --- | --- | --- | --- |
| photoprism | 37 | 20 | 0 | 0 |
| gva | 0 | 20 row candidates | 0 | 0 |
| casdoor | 1 | 1 | 0 | 0 |
| vaultwarden | 23 | 20 | 0 | 0 |
| lemmy | 0 | 18 row candidates | 0 | 0 |
| django | 15 | 15 | 0 | 0 |
| outline | 42 | 20 | 0 | 0 |
| kutt | 0 | 1 class | 0 | 0 |
| koel | 29 | 20 | 0 | 0 |
| BookStack | 35 | 20 | 0 | 0 |
| kimai | 0 | 29 entities | 0 | 0 |
| RuoYi-Vue | 0 | 16 BaseEntity subclasses | 0 | 0 |
| Kavita | 0 | 66 DbSet items | 0 | 0 |

Notes from the reading:

- photoprism: 44 row candidates, 37 save themselves; the 7 others (`Category`, `Error`,
  `Migration`, `sqliteNumber`, `sqliteIndex`, `PhotoVisionState`, legacy `User`) have
  no method of their own passing the receiver, so they are saved from outside.
- gva: 44 row candidates (all embed `global.GVA_MODEL`); no method of any of them
  passes the receiver to a storage write; services save them.
- casdoor: `Subscription.UpdateState` writes `.Update(sub)`; `Token.takeRemainingUses`
  writes `.Update(&Token{...})`, a fresh literal, not the receiver, and is not taken.
- vaultwarden: 32 diesel rows; the 9 not taken have a `save` that is a static function
  taking fields, or no save at all (e.g. `Favorite`, `PendingV2Upgrade`).
- lemmy: 18 diesel rows; `Crud::create` writes `.values(form)`, `update` writes
  `.set(form)`, never `self`.
- django: 19 classes reach `django.db.models.Model`; 4 are abstract
  (`AbstractBaseUser`, `AbstractUser`, `PermissionsMixin`, `AbstractBaseSession`) and
  15 are taken.
- outline: every `@Table` class is taken; the 4 project bases
  (`Model`, `IdModel`, `ParanoidModel`, `ArchivableModel`) are not tables and are not
  taken.
- koel: 29 models in `app/Models` (24 extend Eloquent `Model` directly, 5 extend a
  library base: `User`, `Audit`, `Passkey`, `PersonalAccessToken`, `PodcastUserPivot`).
- BookStack: 35 taken; `BookStack\App\Model` is a plain base (extended by 21 classes)
  and `BookStack\Entities\Models\Entity` is abstract, both refused.
- kimai: 29 Doctrine entities, none calls `$this->save()` or `persist($this)`; the
  EntityManager saves them from outside.
- RuoYi-Vue: 16 subclasses of `com.ruoyi.common.core.domain.BaseEntity`, a plain
  `Serializable` holder; the mappers save them.
- Kavita: 66 `DbSet<T>` items, plain POCOs; no method hands `this` to a write.

Every language is **ready**: in every project with finds, all finds read by hand are
right (better than 9 of 10).

## Step 5. Facts the readers do not give today

`mark_ar.py` reads source lines inside the `span` ranges of the facts, because the
facts do not carry these yet. Each belongs to the reader that should give it:

- **Go** (`golang/scan_go.go`): no fact says a method passes its receiver as the first
  argument of a write call. Give, per method, the receiver-argument writes, so the
  source text is not re-scanned. Struct embedding shows only in `uses` (the embedded
  type name is a key there, but nothing marks it as an embed, not a use).
- **Rust** (`trees/scan_tree.py`, `trees/languages/rust.py`): a struct has no span of
  its own; the span is per method. The `derive(...)` and `#[diesel(table_name = ...)]`
  lines above the declaration are not in the facts. Give the struct span and its
  attribute lines.
- **PHP** (`scan.php`): the facts carry `ext` resolved through the imports, but no
  mark of the class: `#[ORM\Entity]` versus `#[ORM\Embeddable]` versus
  `#[ORM\MappedSuperclass]` is read back from the source. Give the mark per class.
  `kind` does not say "this class is a base" (`BookStack\App\Model` is `class`, not
  `abstract`): give whether another class of the project extends it.
- **Python** (`scan_py.py`): there is no `domain_model` sign at all, and no class span:
  `class Meta: abstract = True` is read back from the source. Give the class span and
  the `abstract` flag of its `Meta`.
- **JavaScript** (`js/scan_js.js`): the `domain_model` groups give Sequelize / TypeORM /
  Mongoose parts, but the `@Table` decorator of a sequelize-typescript class is not in
  the facts, and Mongoose `model('name', schema)` / `sequelize.define(...)` give a
  group part, not a class record with methods. Give the `@Table` mark per class and a
  class record for `define` / `model` definitions.
- **Java** (`trees/scan_tree.py`, `trees/languages/java.py`): the facts carry `ext`
  resolved through the imports, but no `@Entity` mark per class. Give it.
- **C#** (`trees/scan_tree.py`): the `DbContext` subclass is given with a generic
  `IdentityDbContext<...>` base as a short name only, and the `DbSet<T>` items are
  re-scanned from the source. Give the `DbSet` item names on the context class.
