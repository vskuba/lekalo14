package decorator

import (
	"lekalo14/analyzer/golang/reader"
	chain "lekalo14/analyzer/signs/chain_of_responsibility"
	proxy "lekalo14/analyzer/signs/proxy"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

const wrapperSource = `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Auth struct {
	next Handler
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.ServeHTTP(w, r)
}

type Log struct {
	next Handler
}

func (l *Log) ServeHTTP(w int, r string) {
	l.next.ServeHTTP(w, r)
}
`

func TestAWrappersThatAlwaysPassAreDecorators(t *testing.T) {
	oneSign(t, map[string]string{"a.go": wrapperSource}, "decorator", "a.Handler", []string{"a.Auth", "a.Log"})
}

func TestAWrapperNeedsTheWholeContractAndAnInterfaceField(t *testing.T) {
	noField := `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Auth struct {
	next *Auth
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.ServeHTTP(w, r)
}
`
	noSign(t, map[string]string{"a.go": noField}, "decorator")
	noSign(t, map[string]string{"a.go": noField}, "proxy")
	noSign(t, map[string]string{"a.go": noField}, "chain_of_responsibility")

	notWhole := `package a

type Handler interface {
	ServeHTTP(w int, r string)
	Close()
}

type Auth struct {
	next Handler
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.ServeHTTP(w, r)
}
`
	noSign(t, map[string]string{"a.go": notWhole}, "decorator")
	noSign(t, map[string]string{"a.go": notWhole}, "proxy")
	noSign(t, map[string]string{"a.go": notWhole}, "chain_of_responsibility")

	otherMethod := `package a

type Handler interface {
	ServeHTTP(w int, r string)
}

type Auth struct {
	next Handler
}

func (a *Auth) ServeHTTP(w int, r string) {
	a.next.Other(w, r)
}
`
	noSign(t, map[string]string{"a.go": otherMethod}, "decorator")
	noSign(t, map[string]string{"a.go": otherMethod}, "proxy")
	noSign(t, map[string]string{"a.go": otherMethod}, "chain_of_responsibility")
}

func middlewareSource(count int) string {
	body := `package a

import "net/http"

`
	for _, name := range []string{"A", "B", "C"}[:count] {
		body += `func ` + name + `(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next.ServeHTTP(w, r)
	})
}

`
	}
	return body
}

func TestThreeMiddlewareFunctionsAreDecorators(t *testing.T) {
	oneSign(t, map[string]string{"a.go": middlewareSource(3)}, "decorator", "net/http.Handler", []string{"a.A", "a.B", "a.C"})
}

func TestTwoMiddlewareFunctionsAreNotEnough(t *testing.T) {
	noSign(t, map[string]string{"a.go": middlewareSource(2)}, "decorator")
}

func TestMiddlewareMustCallTheNextHandler(t *testing.T) {
	src := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {})
}

func B(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {})
}

func C(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {})
}
`
	noSign(t, map[string]string{"a.go": src}, "decorator")
}

func TestMiddlewareOfDifferentTypesDoNotAddUp(t *testing.T) {
	src := `package a

import "net/http"

type Other func(http.Handler) http.Handler

func A(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func B(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func C(next Other) Other {
	return func(w http.Handler) http.Handler { next(w); return w }
}
`
	noSign(t, map[string]string{"a.go": src}, "decorator")
}

func TestMiddlewareThroughALocalHandlerIsADecorator(t *testing.T) {
	src := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	fn := func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) }
	return http.HandlerFunc(fn)
}

func B(next http.Handler) http.Handler {
	var fn = func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) }
	return http.HandlerFunc(fn)
}

func C(next http.Handler) http.Handler {
	fn := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
	return fn
}
`
	oneSign(t, map[string]string{"a.go": src}, "decorator", "net/http.Handler", []string{"a.A", "a.B", "a.C"})
}

func TestMiddlewareDoesNotCountAShadowedNext(t *testing.T) {
	shadowed := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next := http.NotFoundHandler()
		next.ServeHTTP(w, r)
	})
}

func B(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next := http.NotFoundHandler()
		next.ServeHTTP(w, r)
	})
}

func C(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		next := http.NotFoundHandler()
		next.ServeHTTP(w, r)
	})
}
`
	noSign(t, map[string]string{"a.go": shadowed}, "decorator")

	reassigned := `package a

import "net/http"

func A(next http.Handler) http.Handler {
	next = http.NotFoundHandler()
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func B(next http.Handler) http.Handler {
	next = http.NotFoundHandler()
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}

func C(next http.Handler) http.Handler {
	next = http.NotFoundHandler()
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { next.ServeHTTP(w, r) })
}
`
	noSign(t, map[string]string{"a.go": reassigned}, "decorator")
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

func signList() []reader.Sign { return []reader.Sign{New(), proxy.New(), chain.New()} }
