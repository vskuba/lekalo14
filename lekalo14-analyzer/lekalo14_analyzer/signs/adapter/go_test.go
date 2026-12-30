package adapter

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

// The scanned module imports a foreign library package: the test harness must resolve
// `foreign.Thing` through a real import. The tests below declare the foreign type in the
// same module under a package path, so the scanner sees it as a local object; the
// foreign-ness comes from the import path, which the harness sets from the file's imports.
const foreignImport = `package a

import "example.com/other/foreign"

type Payer interface {
	Charge(amount int) string
	Refund(id string) bool
}

type PaymentAdapter struct {
	gateway foreign.Gateway
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}

func (a *PaymentAdapter) Refund(id string) bool {
	return a.gateway.Reverse(id)
}
`

func TestAnAdapterOverForeignGateway(t *testing.T) {
	// the foreign package is scanned as its own directory; the adapter sees it as foreign
	oneSign(t, map[string]string{
		"a.go": foreignImport,
	}, "adapter", "a.Payer", []string{"a.PaymentAdapter"})
}

func TestALocalKeptObjectIsNotAdapter(t *testing.T) {
	src := `package a

type Payer interface {
	Charge(amount int) string
}

type LocalGateway struct{}

func (g *LocalGateway) Pay(amount int) string { return "" }

type PaymentAdapter struct {
	gateway *LocalGateway
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
}

func TestTwoForeignObjectsAreNotAdapter(t *testing.T) {
	src := `package a

import "example.com/other/foreign"

type Payer interface {
	Charge(amount int) string
}

type PaymentAdapter struct {
	gateway foreign.Gateway
	other   foreign.Other
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
}

func TestAdapterWithOwnLogicMostlyIsNotAdapter(t *testing.T) {
	src := `package a

import "example.com/other/foreign"

type Payer interface {
	Charge(amount int) string
	Refund(id string) bool
	Report() string
}

type PaymentAdapter struct {
	gateway foreign.Gateway
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}

func (a *PaymentAdapter) Refund(id string) bool {
	return true
}

func (a *PaymentAdapter) Report() string {
	return "nothing"
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
}

func TestAdapterThatHasKeptInterfaceIsNotAdapter(t *testing.T) {
	// the kept object is itself a project interface and the class answers it too: a forwarder
	src := `package a

type Gateway interface {
	Pay(amount int) string
}

type Payer interface {
	Charge(amount int) string
}

type PaymentAdapter struct {
	gateway Gateway
}

func (a *PaymentAdapter) Pay(amount int) string {
	return a.gateway.Pay(amount)
}

func (a *PaymentAdapter) Charge(amount int) string {
	return a.gateway.Pay(amount)
}
`
	noSign(t, map[string]string{"a.go": src}, "adapter")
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
