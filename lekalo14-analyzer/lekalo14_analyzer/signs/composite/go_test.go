package composite

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

func TestAStructThatWalksItsChildrenIsAComposite(t *testing.T) {
	src := `package a

type Node interface {
	Walk()
}

type Leaf struct{}

func (l *Leaf) Walk() {}

type Group struct {
	children []Node
}

func (g *Group) Walk() {
	for _, c := range g.children {
		c.Walk()
	}
}
`
	oneSign(t, map[string]string{"a.go": src}, "composite", "a.Node", []string{"a.Group"})
}

func TestACompositeNeedsASliceOfTheContractAndACall(t *testing.T) {
	noCall := `package a

type Node interface {
	Walk()
}

type Group struct {
	children []Node
}

func (g *Group) Walk() {}
`
	noSign(t, map[string]string{"a.go": noCall}, "composite")

	otherMethod := `package a

type Node interface {
	Walk()
}

type Group struct {
	children []Node
}

func (g *Group) Walk() {
	for _, c := range g.children {
		c.Other()
	}
}
`
	noSign(t, map[string]string{"a.go": otherMethod}, "composite")

	concrete := `package a

type Node interface {
	Walk()
}

type Leaf struct{}

func (l *Leaf) Walk() {}

type Group struct {
	children []*Leaf
}

func (g *Group) Walk() {
	for _, c := range g.children {
		c.Walk()
	}
}
`
	noSign(t, map[string]string{"a.go": concrete}, "composite")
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
