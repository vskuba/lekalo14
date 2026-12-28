package main

import "testing"

func TestGormModelsAreADomainModel(t *testing.T) {
	embedded := `package a

import "gorm.io/gorm"

type Bill struct { gorm.Model }
type Item struct { gorm.Model }
type Shop struct { gorm.Model }
`
	oneSign(t, map[string]string{"a.go": embedded}, "domain_model", "gorm.Model", []string{"a.Bill", "a.Item", "a.Shop"})

	migrated := `package a

import "gorm.io/gorm"

var db *gorm.DB

func wire() {
	db.AutoMigrate(&Bill{}, &Item{}, new(Shop))
}

type Bill struct{}
type Item struct{}
type Shop struct{}
`
	oneSign(t, map[string]string{"a.go": migrated}, "domain_model", "gorm.Model", []string{"a.Bill", "a.Item", "a.Shop"})
}

func TestADomainModelNeedsGormAndThreeTypes(t *testing.T) {
	fake := `package a

import "example.com/other/gorm"

type Bill struct { gorm.Model }
type Item struct { gorm.Model }
type Shop struct { gorm.Model }
`
	noSign(t, map[string]string{"a.go": fake}, "domain_model")

	two := `package a

import "gorm.io/gorm"

type Bill struct { gorm.Model }
type Item struct { gorm.Model }
`
	noSign(t, map[string]string{"a.go": two}, "domain_model")

	plain := `package a

import "gorm.io/gorm"

type Bill struct{}
type Item struct{}
type Shop struct{}
`
	noSign(t, map[string]string{"a.go": plain}, "domain_model")
}
