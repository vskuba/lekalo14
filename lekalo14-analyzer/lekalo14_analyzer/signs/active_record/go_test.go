package activerecord

import (
	"lekalo14/analyzer/golang/reader"
	"lekalo14/analyzer/signs/domain_model"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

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

func signList() []reader.Sign { return []reader.Sign{New(), domainmodel.New()} }
