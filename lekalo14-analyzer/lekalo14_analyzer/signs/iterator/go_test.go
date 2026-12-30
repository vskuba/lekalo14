package iterator

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

func TestAnIteratorWalksItsItemsInAForLoop(t *testing.T) {
	src := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	if it.i >= len(it.items) {
		return false
	}
	it.i++
	return true
}

func (it *Iter) Value() int {
	return it.items[it.i-1]
}

func use(it *Iter) {
	for it.Next() {
		_ = it.Value()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "iterator", "a.Iter", []string{"a.Iter"})
}

func TestAMethodReturningIterSeqIsAnIterator(t *testing.T) {
	src := `package a

import "iter"

type Store struct{}

func (s *Store) All() iter.Seq[int] {
	return func(yield func(int) bool) {}
}
`
	oneSign(t, map[string]string{"a.go": src}, "iterator", "a.Store", []string{"a.Store"})
}

func TestAnIteratorNeedsNextAValueAndALoop(t *testing.T) {
	noValue := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	it.i++
	return it.i < len(it.items)
}

func use(it *Iter) {
	for it.Next() {
		_ = it
	}
}
`
	noSign(t, map[string]string{"a.go": noValue}, "iterator")

	noLoop := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	it.i++
	return it.i < len(it.items)
}

func (it *Iter) Value() int {
	return it.items[it.i-1]
}
`
	noSign(t, map[string]string{"a.go": noLoop}, "iterator")

	otherValue := `package a

type Iter struct {
	items []int
	i     int
}

func (it *Iter) Next() bool {
	it.i++
	return it.i < len(it.items)
}

func (it *Iter) Value() int {
	return it.items[it.i-1]
}

func use(it *Iter) {
	for it.Next() {
		_ = it.Other()
	}
}
`
	noSign(t, map[string]string{"a.go": otherValue}, "iterator")

	notSeq := `package a

type Store struct{}

func (s *Store) All() []int {
	return nil
}
`
	noSign(t, map[string]string{"a.go": notSeq}, "iterator")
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
