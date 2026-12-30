package lazyload

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

func TestALazyLoadedGetter(t *testing.T) {
	src := `package a

type Expensive struct{}

func NewExpensive() *Expensive {
	return &Expensive{}
}

type Service struct {
	expensive *Expensive
}

func (s *Service) Expensive() *Expensive {
	if s.expensive == nil {
		s.expensive = NewExpensive()
	}
	return s.expensive
}
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Service", []string{"a.Service"})
}

func TestALazyLoadedWithEarlyReturn(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) Expensive() *Expensive {
	if s.expensive != nil {
		return s.expensive
	}
	s.expensive = &Expensive{}
	return s.expensive
}
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Service", []string{"a.Service"})
}

func TestASyncOnceLazyLoad(t *testing.T) {
	src := `package a

import "sync"

type Expensive struct{}

type Service struct {
	once      sync.Once
	expensive *Expensive
}

func (s *Service) Expensive() *Expensive {
	s.once.Do(func() {
		s.expensive = &Expensive{}
	})
	return s.expensive
}
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Service", []string{"a.Service"})
}

func TestALazyLoadWithKeyIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) ExpensiveFor(key string) *Expensive {
	if s.expensive == nil {
		s.expensive = &Expensive{}
	}
	return s.expensive
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestAPlainGetterIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) SetExpensive(e *Expensive) {
	s.expensive = e
}

func (s *Service) Expensive() *Expensive {
	return s.expensive
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestAGetterWithErrorIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
}

func (s *Service) Expensive() (*Expensive, error) {
	if s.expensive == nil {
		s.expensive = &Expensive{}
	}
	return s.expensive, nil
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestALazyLoadFromAnotherFieldIsNotLazyLoad(t *testing.T) {
	src := `package a

type Expensive struct{}

type Service struct {
	expensive *Expensive
	backup    *Expensive
}

func (s *Service) Expensive() *Expensive {
	if s.expensive == nil {
		s.expensive = s.backup
	}
	return s.expensive
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestAPositionValueIsNotLazyLoad(t *testing.T) {
	src := `package a

import "sync"

type Position struct {
	Line int
	Col  int
}

func (p Position) String() string { return "" }
func (p Position) IsValid() bool  { return p.Line > 0 }

type Hook struct {
	posInit sync.Once
	pos     Position
}

func (h *Hook) Position() Position {
	h.posInit.Do(func() {
		h.pos = Position{Line: 1}
	})
	return h.pos
}
`
	noSign(t, map[string]string{"a.go": src}, "lazy_load")
}

func TestAOnceInterfaceLazyLoad(t *testing.T) {
	src := `package a

import "sync"

type Converter interface {
	Convert() string
}

type Page struct {
	contentConverterInit sync.Once
	contentConverter     Converter
}

func (ps *Page) getContentConverter() Converter {
	var err error
	ps.contentConverterInit.Do(func() {
		ps.contentConverter, err = newConverter()
	})
	return ps.contentConverter
}

func newConverter() (Converter, error) { return nil, nil }
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Page", []string{"a.Page"})
}

func TestAPromotedFieldLazyLoad(t *testing.T) {
	src := `package a

import "sync"

type Expensive struct{}

type inner struct {
	once      sync.Once
	expensive *Expensive
}

type Service struct {
	inner
}

func (s *Service) Expensive() *Expensive {
	s.once.Do(func() {
		s.expensive = &Expensive{}
	})
	return s.expensive
}
`
	oneSign(t, map[string]string{"a.go": src}, "lazy_load", "a.Service", []string{"a.Service"})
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
