package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

type typeInfo struct{ iface bool }

func main() {
	root := os.Args[1]
	fset := token.NewFileSet()
	models := map[string]map[string]bool{}
	type ctor struct{ Dir, Name, Ret string }
	var ctors []ctor
	type field struct{ File, Name, Type, Kind string }
	var fields []field
	var files []*ast.File
	var paths []string
	filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if d.IsDir() && (d.Name() == "vendor" || d.Name() == ".git") {
			return filepath.SkipDir
		}
		if d.IsDir() || !strings.HasSuffix(p, ".go") || strings.HasSuffix(p, "_test.go") {
			return nil
		}
		f, err := parser.ParseFile(fset, p, nil, parser.SkipObjectResolution)
		if err != nil {
			return nil
		}
		files = append(files, f)
		paths = append(paths, p)
		return nil
	})
	for i, f := range files {
		dir := filepath.Dir(paths[i])
		if !strings.Contains(strings.ToLower(f.Name.Name), "model") {
			continue
		}
		if models[dir] == nil {
			models[dir] = map[string]bool{}
		}
		for _, d := range f.Decls {
			if g, ok := d.(*ast.GenDecl); ok {
				for _, s := range g.Specs {
					if ts, ok := s.(*ast.TypeSpec); ok {
						_, isIface := ts.Type.(*ast.InterfaceType)
						models[dir][ts.Name.Name] = isIface
					}
				}
			}
		}
	}
	for i, f := range files {
		dir := filepath.Dir(paths[i])
		if models[dir] == nil {
			continue
		}
		for _, d := range f.Decls {
			fd, ok := d.(*ast.FuncDecl)
			if !ok || fd.Recv != nil || !strings.HasPrefix(fd.Name.Name, "New") || !strings.HasSuffix(fd.Name.Name, "Model") || fd.Type.Results == nil {
				continue
			}
			r := fd.Type.Results.List[0].Type
			kind := "other"
			switch t := r.(type) {
			case *ast.Ident:
				if isIface, ok := models[dir][t.Name]; ok {
					kind = map[bool]string{true: "iface", false: "concrete"}[isIface]
				}
			case *ast.StarExpr:
				kind = "concrete"
			}
			rel, _ := filepath.Rel(root, dir)
			ctors = append(ctors, ctor{rel, fd.Name.Name, kind})
		}
	}
	lookup := func(name string) string {
		found := ""
		for _, m := range models {
			if v, ok := m[name]; ok {
				if v {
					return "iface"
				}
				found = "concrete"
			}
		}
		return found
	}
	for i, f := range files {
		for _, d := range f.Decls {
			g, ok := d.(*ast.GenDecl)
			if !ok {
				continue
			}
			for _, s := range g.Specs {
				ts, ok := s.(*ast.TypeSpec)
				if !ok || ts.Name.Name != "ServiceContext" {
					continue
				}
				st, ok := ts.Type.(*ast.StructType)
				if !ok {
					continue
				}
				rel, _ := filepath.Rel(root, paths[i])
				for _, fl := range st.Fields.List {
					var name string
					if len(fl.Names) > 0 {
						name = fl.Names[0].Name
					}
					expr := fl.Type
					star := false
					if se, ok := expr.(*ast.StarExpr); ok {
						star, expr = true, se.X
					}
					sel, ok := expr.(*ast.SelectorExpr)
					if !ok {
						continue
					}
					pk := sel.X.(*ast.Ident).Name
					tstr := pk + "." + sel.Sel.Name
					if star {
						tstr = "*" + tstr
					}
					kind := ""
					if k := lookup(sel.Sel.Name); k != "" && strings.Contains(strings.ToLower(pk), "model") {
						kind = "model-" + k
						if star {
							kind = "model-concrete"
						}
					} else if (pk == "gorm" && sel.Sel.Name == "DB") || pk == "sqlx" || (pk == "orm" && sel.Sel.Name == "DB") || pk == "query" || pk == "mongo" {
						kind = "raw-db"
					}
					if kind != "" {
						fields = append(fields, field{rel, name, tstr, kind})
					}
				}
			}
		}
	}
	nIface, nTypes := 0, 0
	for _, m := range models {
		for n, v := range m {
			if strings.HasSuffix(n, "Model") && !strings.HasPrefix(n, "default") && !strings.HasPrefix(n, "custom") {
				nTypes++
				if v {
					nIface++
				}
			}
		}
	}
	b, _ := json.MarshalIndent(map[string]any{"root": root, "modelDirs": len(models), "modelNamedTypes": nTypes, "modelNamedIfaces": nIface, "ctors": ctors, "svcFields": fields}, "", " ")
	os.Stdout.Write(b)
	fmt.Fprintln(os.Stderr)
}
