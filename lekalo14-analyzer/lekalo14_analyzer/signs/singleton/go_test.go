package singleton

import (
	"lekalo14/analyzer/golang/reader"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
)

func TestAPackageVariableMadeOnceIsASingleton(t *testing.T) {
	src := `package a

import "sync"

type Config struct{}

var instance *Config
var once sync.Once

func Get() *Config {
	once.Do(func() {
		instance = &Config{}
	})
	return instance
}
`
	oneSign(t, map[string]string{"a.go": src}, "singleton", "a.Config", []string{"a.Config"})
}

func TestASingletonNeedsOneMakerAndOneGiver(t *testing.T) {
	noOnce := `package a

type Config struct{}

var instance *Config

func Get() *Config {
	if instance == nil {
		instance = &Config{}
	}
	return instance
}
`
	noSign(t, map[string]string{"a.go": noOnce}, "singleton")

	twoGivers := `package a

import "sync"

type Config struct{}

var instance *Config
var once sync.Once

func Get() *Config {
	once.Do(func() { instance = &Config{} })
	return instance
}

func Peek() *Config {
	return instance
}
`
	noSign(t, map[string]string{"a.go": twoGivers}, "singleton")

	madeOutside := `package a

import "sync"

type Config struct{}

var instance *Config
var once sync.Once

func Get() *Config {
	instance = &Config{}
	return instance
}
`
	noSign(t, map[string]string{"a.go": madeOutside}, "singleton")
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
