package pagecontroller

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

const pageHandlers = `
func one(c any) {}
func two(c any) {}
func three(c any) {}
`

func pageSource(path, setup, verb string) string {
	return "package a\n\nimport \"" + path + "\"\n\nfunc routes() {\n\t" + setup + "\n\t" + verb + "\n}\n" + pageHandlers
}

func TestThePageControllersOfEveryFramework(t *testing.T) {
	cases := []struct {
		name   string
		source string
	}{
		{"gin", pageSource("github.com/gin-gonic/gin", "r := gin.New()", "r.GET(\"/one\", one)\n\tr.POST(\"/two\", two)\n\tr.DELETE(\"/three\", three)")},
		{"echo", pageSource("github.com/labstack/echo/v4", "r := echo.New()", "r.GET(\"/one\", one)\n\tr.POST(\"/two\", two)\n\tr.DELETE(\"/three\", three)")},
		{"chi", pageSource("github.com/go-chi/chi/v5", "r := chi.NewRouter()", "r.Get(\"/one\", one)\n\tr.Post(\"/two\", two)\n\tr.Delete(\"/three\", three)")},
		{"fiber", pageSource("github.com/gofiber/fiber/v2", "r := fiber.New()", "r.Get(\"/one\", one)\n\tr.Post(\"/two\", two)\n\tr.Delete(\"/three\", three)")},
		{"gorilla/mux", pageSource("github.com/gorilla/mux", "r := mux.NewRouter()", "r.HandleFunc(\"/one\", one).Methods(\"GET\")\n\tr.HandleFunc(\"/two\", two).Methods(\"POST\")\n\tr.HandleFunc(\"/three\", three).Methods(\"DELETE\")")},
		{"net/http", `package a

import "net/http"

func routes() {
	http.HandleFunc("/one", one)
	http.Handle("/two", http.HandlerFunc(two))
	http.HandleFunc("/three", three)
}
` + pageHandlers},
	}
	for _, one := range cases {
		t.Run(one.name, func(t *testing.T) {
			oneSign(t, map[string]string{"a.go": one.source}, "page_controller", one.name, []string{"a.one", "a.three", "a.two"})
		})
	}
}

func TestAPageControllerNeedsTheResolvedFrameworkAndThreeHandlers(t *testing.T) {
	fake := `package a

import "example.com/other/gin"

func routes() {
	r := gin.New()
	r.GET("/one", one)
	r.POST("/two", two)
	r.DELETE("/three", three)
}
` + pageHandlers
	noSign(t, map[string]string{"a.go": fake}, "page_controller")

	two := `package a

import "github.com/gin-gonic/gin"

func routes() {
	r := gin.New()
	r.GET("/one", one)
	r.POST("/two", two)
}
` + pageHandlers
	noSign(t, map[string]string{"a.go": two}, "page_controller")

	namesOnly := `package a

import "github.com/gin-gonic/gin"

func oneController(c *gin.Context) {}
func twoController(c *gin.Context) {}
func threeController(c *gin.Context) {}
`
	noSign(t, map[string]string{"a.go": namesOnly}, "page_controller")

	notMade := `package a

import "github.com/gin-gonic/gin"

func routes() {
	r.GET("/one", one)
	r.POST("/two", two)
	r.DELETE("/three", three)
}
` + pageHandlers
	noSign(t, map[string]string{"a.go": notMade}, "page_controller")
}

func TestTheHandlersOfALibraryAreNoPageControllers(t *testing.T) {
	noSign(t, map[string]string{"a.go": `package a

import (
	"net/http"
	"net/http/pprof"
)

func routes() {
	http.HandleFunc("/index", pprof.Index)
	http.HandleFunc("/profile", pprof.Profile)
	http.HandleFunc("/trace", pprof.Trace)
}
`}, "page_controller")
}

const gqlgenResolver = `package a

import (
	"context"
	"github.com/99designs/gqlgen/graphql"
)

type Resolver struct{}

type QueryResolver interface{}
type MutationResolver interface{}

func (r *Resolver) Query() QueryResolver { return &queryResolver{r} }
func (r *Resolver) Mutation() MutationResolver { return &mutationResolver{r} }

type queryResolver struct{ *Resolver }
type mutationResolver struct{ *Resolver }
type shopResolver struct{ *Resolver }
`

const gqlgenMethods = `package a

import "context"

func (r *queryResolver) List(ctx context.Context) {}
func (r *queryResolver) Get(ctx context.Context, id string) {}
func (r *mutationResolver) Add(ctx context.Context) {}
func (r *shopResolver) Fingerprint(ctx context.Context) {}
func (r *shopResolver) Parent(ctx context.Context) {}
func (r *shopResolver) Images(ctx context.Context) {}
func (r *queryResolver) helper(ctx context.Context) {}
`

func TestGQLGenRootResolversArePageControllers(t *testing.T) {
	oneSign(t, map[string]string{"resolver.go": gqlgenResolver, "query.go": gqlgenMethods}, "page_controller", "gqlgen",
		[]string{"query.mutationResolver.Add", "query.queryResolver.Get", "query.queryResolver.List"})
}

func TestGQLGenNeedsTheAccessorAndThreeRootMethods(t *testing.T) {
	noImport := `package a

import "context"

type Resolver struct{}
type queryResolver struct{ *Resolver }

func (r *Resolver) Query() any { return &queryResolver{r} }
func (r *queryResolver) List(ctx context.Context) {}
func (r *queryResolver) Get(ctx context.Context) {}
func (r *queryResolver) Search(ctx context.Context) {}
`
	noSign(t, map[string]string{"resolver.go": noImport}, "page_controller")

	two := `package a

import (
	"context"
	"github.com/99designs/gqlgen/graphql"
)

type Resolver struct{}
type QueryResolver interface{}

func (r *Resolver) Query() QueryResolver { return &queryResolver{r} }

type queryResolver struct{ *Resolver }

func (r *queryResolver) List(ctx context.Context) {}
func (r *queryResolver) Get(ctx context.Context) {}
`
	noSign(t, map[string]string{"resolver.go": two}, "page_controller")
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
