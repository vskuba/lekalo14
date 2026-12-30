package state

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

func TestAContextThatMovesBetweenStatesIsAState(t *testing.T) {
	src := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}

func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}

func (b *B) Handle(c *Context) {
	c.state = &C{}
}

type C struct{}

func (c *C) Handle(c *Context) {
	c.state = &A{}
}

type Context struct {
	state State
}
`
	oneSign(t, map[string]string{"a.go": src}, "state", "a.State", []string{"a.A", "a.B", "a.C"})
}

func TestAStateNeedsThreeStatesThatMoveTheContext(t *testing.T) {
	twoStates := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}

func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}

func (b *B) Handle(c *Context) {
	c.state = &A{}
}

type Context struct {
	state State
}
`
	noSign(t, map[string]string{"a.go": twoStates}, "state")

	noMoves := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}
func (a *A) Handle(c *Context) {}

type B struct{}
func (b *B) Handle(c *Context) {}

type C struct{}
func (c *C) Handle(c *Context) {}

type Context struct {
	state State
}
`
	noSign(t, map[string]string{"a.go": noMoves}, "state")

	onlyTwoMove := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}
func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}
func (b *B) Handle(c *Context) {
	c.state = &A{}
}

type C struct{}
func (c *C) Handle(c *Context) {}

type Context struct {
	state State
}
`
	noSign(t, map[string]string{"a.go": onlyTwoMove}, "state")

	concreteField := `package a

type State interface {
	Handle(c *Context)
}

type A struct{}
func (a *A) Handle(c *Context) {
	c.state = &B{}
}

type B struct{}
func (b *B) Handle(c *Context) {
	c.state = &A{}
}

type C struct{}
func (c *C) Handle(c *Context) {
	c.state = &A{}
}

type Context struct {
	state *A
}
`
	noSign(t, map[string]string{"a.go": concreteField}, "state")
}

func TestAStateFunctionMachineIsAState(t *testing.T) {
	src := `package a

type stateFn func(*machine) stateFn

type machine struct{}

func start(m *machine) stateFn { return middle }
func middle(m *machine) stateFn { return end }
func end(m *machine) stateFn { return nil }
`
	oneSign(t, map[string]string{"a.go": src}, "state", "a.stateFn", []string{"a.end", "a.middle", "a.start"})
}

func TestAStateFunctionMachineNeedsTheShapeAndThreeFunctions(t *testing.T) {
	two := `package a

type stateFn func(*machine) stateFn

type machine struct{}

func start(m *machine) stateFn { return middle }
func middle(m *machine) stateFn { return nil }
`
	noSign(t, map[string]string{"a.go": two}, "state")

	notSelf := `package a

type stateFn func(*machine) *machine

type machine struct{}

func start(m *machine) *machine { return m }
func middle(m *machine) *machine { return m }
func end(m *machine) *machine { return m }
`
	noSign(t, map[string]string{"a.go": notSelf}, "state")

	notPointer := `package a

type stateFn func(machine) stateFn

type machine struct{}

func start(m machine) stateFn { return middle }
func middle(m machine) stateFn { return end }
func end(m machine) stateFn { return nil }
`
	noSign(t, map[string]string{"a.go": notPointer}, "state")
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
