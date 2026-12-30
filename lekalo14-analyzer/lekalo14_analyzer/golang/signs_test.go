package main

import (
	"go/parser"
	"go/token"
	"path/filepath"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"testing"
)

func TestEverySignPackageIsRegistered(t *testing.T) {
	files, err := filepath.Glob("../signs/*/go.go")
	if err != nil {
		t.Fatal(err)
	}
	if len(files) == 0 {
		t.Fatal("no sign packages found")
	}
	want := map[string]bool{}
	for _, name := range files {
		dir := filepath.Base(filepath.Dir(name))
		want["lekalo14/analyzer/signs/"+dir] = true
	}

	parsed, err := parser.ParseFile(token.NewFileSet(), "signs.go", nil, parser.ImportsOnly)
	if err != nil {
		t.Fatal(err)
	}
	imported := map[string]bool{}
	for _, spec := range parsed.Imports {
		path, err := strconv.Unquote(spec.Path.Value)
		if err != nil {
			t.Fatal(err)
		}
		if strings.HasPrefix(path, "lekalo14/analyzer/signs/") {
			imported[path] = true
		}
	}

	running := map[string]bool{}
	for _, one := range allSigns() {
		typ := reflect.TypeOf(one)
		if typ.Kind() == reflect.Ptr {
			typ = typ.Elem()
		}
		running[typ.PkgPath()] = true
	}

	var names []string
	for path := range want {
		names = append(names, path)
	}
	sort.Strings(names)
	for _, path := range names {
		if !imported[path] {
			t.Errorf("signs.go does not import %s", path)
		}
		if !running[path] {
			t.Errorf("allSigns does not run %s", path)
		}
	}
	for path := range imported {
		if !want[path] {
			t.Errorf("signs.go imports %s with no signs/*/go.go", path)
		}
	}
	for path := range running {
		if !want[path] {
			t.Errorf("allSigns runs %s with no signs/*/go.go", path)
		}
	}

}
