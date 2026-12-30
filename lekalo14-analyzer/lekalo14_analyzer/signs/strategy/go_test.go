package strategy

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

func TestATableOfConstructorsTakenByKeyIsAStrategy(t *testing.T) {
	src := `package a

type Shape interface {
	Area() int
}

type Circle struct{}

func (c *Circle) Area() int { return 1 }

type Square struct{}

func (s *Square) Area() int { return 2 }

type Tri struct{}

func (t *Tri) Area() int { return 3 }

func NewCircle() Shape { return &Circle{} }
func NewSquare() Shape { return &Square{} }
func NewTri() Shape    { return &Tri{} }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
	"tri":    NewTri,
}

func Make(kind string) Shape {
	return makers[kind]()
}
`
	oneSign(t, map[string]string{"a.go": src}, "strategy", "a.makers", []string{"a.NewCircle", "a.NewSquare", "a.NewTri"})
}

func TestAStrategyNeedsAKeyAndThreeKnownFunctions(t *testing.T) {
	fixed := `package a

type Shape interface{ Area() int }

type Circle struct{}
func (c *Circle) Area() int { return 1 }
type Square struct{}
func (s *Square) Area() int { return 2 }
type Tri struct{}
func (t *Tri) Area() int { return 3 }

func NewCircle() Shape { return &Circle{} }
func NewSquare() Shape { return &Square{} }
func NewTri() Shape    { return &Tri{} }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
	"tri":    NewTri,
}

func Make() Shape {
	return makers["circle"]()
}
`
	noSign(t, map[string]string{"a.go": fixed}, "strategy")

	two := `package a

type Shape interface{ Area() int }

func NewCircle() Shape { return nil }
func NewSquare() Shape { return nil }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
}

func Make(kind string) Shape {
	return makers[kind]()
}
`
	noSign(t, map[string]string{"a.go": two}, "strategy")

	notCalled := `package a

type Shape interface{ Area() int }

func NewCircle() Shape { return nil }
func NewSquare() Shape { return nil }
func NewTri() Shape    { return nil }

var makers = map[string]func() Shape{
	"circle": NewCircle,
	"square": NewSquare,
	"tri":    NewTri,
}
`
	noSign(t, map[string]string{"a.go": notCalled}, "strategy")

	notFunctions := `package a

var makers = map[string]int{
	"circle": 1,
	"square": 2,
	"tri":    3,
}

func Make(kind string) int {
	return makers[kind]
}
`
	noSign(t, map[string]string{"a.go": notFunctions}, "strategy")

	bySwitch := `package a

type Shape interface{ Area() int }

func NewCircle() Shape { return nil }
func NewSquare() Shape { return nil }
func NewTri() Shape    { return nil }

func Make(kind string) Shape {
	switch kind {
	case "circle":
		return NewCircle()
	case "square":
		return NewSquare()
	default:
		return NewTri()
	}
}
`
	noSign(t, map[string]string{"a.go": bySwitch}, "strategy")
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
