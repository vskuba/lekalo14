package datatransferobject

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

func TestRequestTypesWithNoWorkAreADataTransferObject(t *testing.T) {
	gin := `package a

import "github.com/gin-gonic/gin"

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func create(c *gin.Context) {
	var req Add
	c.ShouldBindJSON(&req)
}
func edit(c *gin.Context) {
	var req Edit
	c.ShouldBindJSON(&req)
}
func list(c *gin.Context) {
	var req Row
	c.ShouldBindJSON(&req)
}
`
	oneSign(t, map[string]string{"a.go": gin}, "data_transfer_object", "gin", []string{"a.Add", "a.Edit", "a.Row"})

	echo := `package a

import "github.com/labstack/echo/v4"

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func create(c echo.Context) {
	var req Add
	c.Bind(&req)
}
func edit(c echo.Context) {
	var req Edit
	c.Bind(&req)
}
func list(c echo.Context) {
	var req Row
	c.Bind(&req)
}
`
	oneSign(t, map[string]string{"a.go": echo}, "data_transfer_object", "echo", []string{"a.Add", "a.Edit", "a.Row"})

	fiber := `package a

import "github.com/gofiber/fiber/v2"

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func create(c *fiber.Ctx) {
	var req Add
	c.BodyParser(&req)
}
func edit(c *fiber.Ctx) {
	var req Edit
	c.BodyParser(&req)
}
func list(c *fiber.Ctx) {
	var req Row
	c.BodyParser(&req)
}
`
	oneSign(t, map[string]string{"a.go": fiber}, "data_transfer_object", "fiber", []string{"a.Add", "a.Edit", "a.Row"})

	jsonDirect := `package a

import (
	"encoding/json"
	"net/http"
)

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func decode(r *http.Request) {
	var a Add
	json.NewDecoder(r.Body).Decode(&a)
	var b Edit
	json.NewDecoder(r.Body).Decode(&b)
	var c Row
	json.NewDecoder(r.Body).Decode(&c)
}
`
	oneSign(t, map[string]string{"a.go": jsonDirect}, "data_transfer_object", "encoding/json", []string{"a.Add", "a.Edit", "a.Row"})

	jsonVar := `package a

import (
	"encoding/json"
	"net/http"
)

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func decode(r *http.Request) {
	dec := json.NewDecoder(r.Body)
	var a Add
	dec.Decode(&a)
	var b Edit
	dec.Decode(&b)
	var c Row
	dec.Decode(&c)
}
`
	oneSign(t, map[string]string{"a.go": jsonVar}, "data_transfer_object", "encoding/json", []string{"a.Add", "a.Edit", "a.Row"})
}

func TestADataTransferObjectNeedsAFrameworkNoWorkAndThreeTypes(t *testing.T) {
	fake := `package a

import "example.com/other/gin"

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func create(c *gin.Context) {
	var req Add
	c.ShouldBindJSON(&req)
	var edit Edit
	c.ShouldBindJSON(&edit)
	var row Row
	c.ShouldBindJSON(&row)
}
`
	noSign(t, map[string]string{"a.go": fake}, "data_transfer_object")

	two := `package a

import "github.com/gin-gonic/gin"

type Add struct { Name string }
type Edit struct { Name string }

func create(c *gin.Context) {
	var req Add
	c.ShouldBindJSON(&req)
	var edit Edit
	c.ShouldBindJSON(&edit)
}
`
	noSign(t, map[string]string{"a.go": two}, "data_transfer_object")

	work := `package a

import "github.com/gin-gonic/gin"

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func (a Add) Save() {}

func create(c *gin.Context) {
	var req Add
	c.ShouldBindJSON(&req)
	var edit Edit
	c.ShouldBindJSON(&edit)
	var row Row
	c.ShouldBindJSON(&row)
}
`
	noSign(t, map[string]string{"a.go": work}, "data_transfer_object")

	nameOnly := `package a

import "github.com/gin-gonic/gin"

type AddDTO struct { Name string }
type EditDTO struct { Name string }
type RowDTO struct { Name string }
`
	noSign(t, map[string]string{"a.go": nameOnly}, "data_transfer_object")

	fileDecode := `package a

import (
	"encoding/json"
	"io"
)

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func decode(r io.Reader) {
	var a Add
	json.NewDecoder(r).Decode(&a)
	var b Edit
	json.NewDecoder(r).Decode(&b)
	var c Row
	json.NewDecoder(r).Decode(&c)
}
`
	noSign(t, map[string]string{"a.go": fileDecode}, "data_transfer_object")

	unmarshal := `package a

import "encoding/json"

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func decode(data []byte) {
	var a Add
	json.Unmarshal(data, &a)
	var b Edit
	json.Unmarshal(data, &b)
	var c Row
	json.Unmarshal(data, &c)
}
`
	noSign(t, map[string]string{"a.go": unmarshal}, "data_transfer_object")

	ownBinder := `package a

import "github.com/gin-gonic/gin"

type Binder struct{}
func (Binder) ShouldBindJSON(any) error { return nil }

type Add struct { Name string }
type Edit struct { Name string }
type Row struct { Name string }

func create(b Binder) {
	var add Add
	b.ShouldBindJSON(&add)
	var edit Edit
	b.ShouldBindJSON(&edit)
	var row Row
	b.ShouldBindJSON(&row)
}
`
	noSign(t, map[string]string{"a.go": ownBinder}, "data_transfer_object")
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
