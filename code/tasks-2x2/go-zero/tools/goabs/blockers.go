package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"go/types"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

type blockRec struct {
	Type    string         `json:"type"`
	Methods int            `json:"methods"`
	Ctor    string         `json:"ctorResult"`
	Counts  map[string]int `json:"counts"`
	Samples []string       `json:"samples,omitempty"`
	PtrUses int            `json:"concreteTypeRefs"`
	Generic bool           `json:"generic"`
}

func runBlockers(l *loader, targets []string, inScope func(string) bool, root, out string) {
	fset := l.fset
	type unit struct {
		path  string
		files []*ast.File
		info  *types.Info
	}
	var units []unit
	for _, ip := range targets {
		if l.checked[ip] != nil {
			units = append(units, unit{ip, l.files[ip], l.info[ip]})
		}
		gp := l.pkgs[ip]
		if gp == nil || len(gp.XTestGoFiles) == 0 {
			continue
		}
		var files []*ast.File
		for _, f := range gp.XTestGoFiles {
			af, err := parser.ParseFile(fset, filepath.Join(gp.Dir, f), nil, 0)
			if err == nil {
				files = append(files, af)
			}
		}
		info := &types.Info{Types: map[ast.Expr]types.TypeAndValue{}, Defs: map[*ast.Ident]types.Object{}, Uses: map[*ast.Ident]types.Object{}, Selections: map[*ast.SelectorExpr]*types.Selection{}}
		conf := types.Config{Importer: l, Error: func(err error) { l.errs = append(l.errs, err.Error()) }}
		conf.Check(ip+"_test", fset, files, info)
		units = append(units, unit{ip + "_test", files, info})
	}
	for i := range units {
		if units[i].info.Selections == nil {
			units[i].info.Selections = map[*ast.SelectorExpr]*types.Selection{}
			conf := types.Config{Importer: l, Error: func(error) {}}
			conf.Check(units[i].path, fset, units[i].files, units[i].info)
		}
	}
	recs := map[*types.TypeName]*blockRec{}
	key := func(t types.Type) *types.TypeName {
		if p, ok := t.(*types.Pointer); ok {
			t = p.Elem()
		}
		n, ok := types.Unalias(t).(*types.Named)
		if !ok || n.Obj().Pkg() == nil || !inScope(n.Obj().Pkg().Path()) {
			return nil
		}
		if _, ok := n.Underlying().(*types.Struct); !ok {
			return nil
		}
		return n.Origin().Obj()
	}
	get := func(tn *types.TypeName) *blockRec {
		r := recs[tn]
		if r == nil {
			r = &blockRec{Type: tn.Pkg().Path() + "." + tn.Name(), Counts: map[string]int{}}
			n := tn.Type().(*types.Named)
			r.Generic = n.TypeParams().Len() > 0
			ms := types.NewMethodSet(types.NewPointer(n))
			for i := 0; i < ms.Len(); i++ {
				if len(ms.At(i).Index()) == 1 {
					r.Methods++
				}
			}
			recs[tn] = r
		}
		return r
	}
	add := func(tn *types.TypeName, kind string, pos token.Pos) {
		r := get(tn)
		r.Counts[kind]++
		if len(r.Samples) < 6 {
			pp := fset.Position(pos)
			rel, _ := filepath.Rel(root, pp.Filename)
			r.Samples = append(r.Samples, fmt.Sprintf("%s %s:%d", kind, rel, pp.Line))
		}
	}
	for _, u := range units {
		for _, f := range u.files {
			isTest := strings.HasSuffix(fset.Position(f.Pos()).Filename, "_test.go")
			sfx := ""
			if isTest {
				sfx = "@test"
			}
			var methodOf *types.TypeName
			for _, d := range f.Decls {
				methodOf = nil
				if fd, ok := d.(*ast.FuncDecl); ok && fd.Recv != nil && len(fd.Recv.List) > 0 {
					if tv, ok := u.info.Types[fd.Recv.List[0].Type]; ok {
						methodOf = key(tv.Type)
					}
				}
				ast.Inspect(d, func(n ast.Node) bool {
					switch n := n.(type) {
					case *ast.SelectorExpr:
						sel := u.info.Selections[n]
						if sel == nil || sel.Kind() != types.FieldVal {
							return true
						}
						tn := key(sel.Recv())
						if tn != nil && tn != methodOf {
							add(tn, "fieldAccess"+sfx, n.Pos())
						}
					case *ast.CompositeLit:
						if tv, ok := u.info.Types[n]; ok {
							if tn := key(tv.Type); tn != nil && tn != methodOf {
								add(tn, "compositeLit"+sfx, n.Pos())
							}
						}
					case *ast.TypeAssertExpr:
						if n.Type != nil {
							if tv, ok := u.info.Types[n.Type]; ok {
								if tn := key(tv.Type); tn != nil {
									add(tn, "typeAssert"+sfx, n.Pos())
								}
							}
						}
					case *ast.StructType:
						for _, fl := range n.Fields.List {
							if len(fl.Names) != 0 {
								continue
							}
							if tv, ok := u.info.Types[fl.Type]; ok {
								if tn := key(tv.Type); tn != nil {
									add(tn, "embedded"+sfx, fl.Pos())
								}
							}
						}
					case *ast.Ident:
						if obj, ok := u.info.Uses[n].(*types.TypeName); ok {
							if tn := key(obj.Type()); tn != nil && tn == obj {
								get(tn).PtrUses++
							}
						}
					}
					return true
				})
			}
		}
	}
	for _, ip := range targets {
		if !inScope(ip) || l.checked[ip] == nil {
			continue
		}
		for _, f := range l.files[ip] {
			if strings.HasSuffix(fset.Position(f.Pos()).Filename, "_test.go") {
				continue
			}
			for _, d := range f.Decls {
				fd, ok := d.(*ast.FuncDecl)
				if !ok || fd.Recv != nil || !isCtorName(fd.Name.Name) {
					continue
				}
				fn, _ := l.info[ip].Defs[fd.Name].(*types.Func)
				if fn == nil || fn.Type().(*types.Signature).Results().Len() == 0 {
					continue
				}
				rt := fn.Type().(*types.Signature).Results().At(0).Type()
				if tn := key(rt); tn != nil {
					r := get(tn)
					if r.Ctor == "" {
						r.Ctor = fd.Name.Name
					}
				}
			}
		}
	}
	var list []*blockRec
	for tn, r := range recs {
		if r.Methods == 0 {
			continue
		}
		_ = tn
		list = append(list, r)
	}
	sort.Slice(list, func(i, j int) bool { return list[i].Type < list[j].Type })
	b, _ := json.MarshalIndent(map[string]any{"typeErrors": len(l.errs), "types": list}, "", " ")
	os.WriteFile(out, b, 0o644)
	fmt.Fprintf(os.Stderr, "blockers: types=%d typeErrors=%d\n", len(list), len(l.errs))
}
