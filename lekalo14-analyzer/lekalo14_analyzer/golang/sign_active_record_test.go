package main

import "testing"

func TestGormStructsThatWriteThemselvesAreAnActiveRecord(t *testing.T) {
	src := `package a

import "gorm.io/gorm"

type Bill struct {
	ID   uint   ` + "`gorm:\"primaryKey\"`" + `
	db   *gorm.DB
}

type Item struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}

type Shop struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}

func (b *Bill) Close() error { return b.db.Save(b).Error }
func (i *Item) Close() error { return i.db.Create(&i).Error }
func (s *Shop) Close() error { return s.db.Update(s).Error }
`
	oneSign(t, map[string]string{"a.go": src}, "active_record", "gorm.Model", []string{"a.Bill", "a.Item", "a.Shop"})
}

func TestARowWithoutASelfWriteIsNotAnActiveRecord(t *testing.T) {
	src := `package a

import "gorm.io/gorm"

type Bill struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}

type Item struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}

type Shop struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}

func (b *Bill) Close(other *Bill) error { return b.db.Save(other).Error }
func (i *Item) Close() error { return i.db.First(&i).Error }
func (s *Shop) Close() error { return s.db.Where("id = ?", 1).Find(&Shop{}).Error }
`
	noSign(t, map[string]string{"a.go": src}, "active_record")
}

func TestAProjectBaseCarriesTheRowMark(t *testing.T) {
	src := `package a

type Owned struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db interface{ Save(any) error }
}

type Bill struct {
	Owned
}

type Item struct {
	Owned
}

type Shop struct {
	Owned
}

func (b *Bill) Close() error { return b.db.Save(b) }
func (i *Item) Close() error { return i.db.Save(i) }
func (s *Shop) Close() error { return s.db.Save(s) }
`
	oneSign(t, map[string]string{"a.go": src}, "active_record", "gorm.Model", []string{"a.Bill", "a.Item", "a.Shop"})
}

func TestATableNameMethodMakesARow(t *testing.T) {
	src := `package a

type Bill struct{ db interface{ Save(any) error } }
type Item struct{ db interface{ Save(any) error } }
type Shop struct{ db interface{ Save(any) error } }

func (Bill) TableName() string { return "bills" }
func (Item) TableName() string { return "items" }
func (Shop) TableName() string { return "shops" }

func (b *Bill) Close() error { return b.db.Save(b) }
func (i *Item) Close() error { return i.db.Save(i) }
func (s *Shop) Close() error { return s.db.Save(s) }
`
	oneSign(t, map[string]string{"a.go": src}, "active_record", "gorm.Model", []string{"a.Bill", "a.Item", "a.Shop"})
}

func TestAnActiveRecordIsNoDomainModel(t *testing.T) {
	src := `package a

import "gorm.io/gorm"

type Bill struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}
type Item struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}
type Shop struct {
	ID uint ` + "`gorm:\"primaryKey\"`" + `
	db *gorm.DB
}
func (b *Bill) Close() error { return b.db.Save(b).Error }
func (i *Item) Close() error { return i.db.Save(i).Error }
func (s *Shop) Close() error { return s.db.Save(s).Error }
`
	oneSign(t, map[string]string{"a.go": src}, "active_record", "gorm.Model", []string{"a.Bill", "a.Item", "a.Shop"})
	noSign(t, map[string]string{"a.go": src}, "domain_model")
}
