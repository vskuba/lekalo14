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

## Steps 2-5

To be written as the marks are applied and checked by hand.
