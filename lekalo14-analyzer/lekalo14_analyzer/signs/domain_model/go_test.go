package domainmodel

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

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

func same(t *testing.T, got, want any) {
	t.Helper()
	if !reflect.DeepEqual(got, want) {
		t.Errorf("got %v, want %v", got, want)
	}
}

func readProject(t *testing.T, files map[string]string) *reader.Project {
	t.Helper()
	root := t.TempDir()
	files["go.mod"] = "module example.com/shop\n"
	for name, text := range files {
		full := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(full), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(full, []byte(text), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return reader.Read(root, []string{"."})
}

func signsOf(t *testing.T, files map[string]string, kind string) []reader.Group {
	t.Helper()
	p := readProject(t, files)
	p.Run(signList())
	same(t, len(p.Bad), 0)
	var out []reader.Group
	for _, rec := range p.Records {
		for _, one := range reader.GroupsByRecord[rec.Name] {
			if one.Kind == kind {
				out = append(out, one)
			}
		}
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].Name != out[j].Name {
			return out[i].Name < out[j].Name
		}
		return strings.Join(out[i].Parts, ",") < strings.Join(out[j].Parts, ",")
	})
	return out
}

func oneSign(t *testing.T, files map[string]string, kind, name string, parts []string) {
	t.Helper()
	got := signsOf(t, files, kind)
	same(t, len(got), 1)
	same(t, got[0].Name, name)
	same(t, got[0].Parts, parts)
}

func noSign(t *testing.T, files map[string]string, kind string) {
	t.Helper()
	same(t, len(signsOf(t, files, kind)), 0)
}

func signList() []reader.Sign { return []reader.Sign{New()} }
