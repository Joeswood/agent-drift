package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"go/ast"
	"go/importer"
	"go/parser"
	"go/token"
	"go/types"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
)

type goPkg struct {
	ImportPath   string
	Dir          string
	GoFiles      []string
	TestGoFiles  []string
	XTestGoFiles []string
	Export       string
	Standard     bool
	Module       *struct{ Path string }
}

type loader struct {
	fset    *token.FileSet
	module  string
	pkgs    map[string]*goPkg
	checked map[string]*types.Package
	files   map[string][]*ast.File
	info    map[string]*types.Info
	gc      types.Importer
	errs    []string
	tests   bool
}

func (l *loader) inModule(p string) bool {
	return p == l.module || strings.HasPrefix(p, l.module+"/")
}

func (l *loader) Import(path string) (*types.Package, error) {
	return l.ImportFrom(path, "", 0)
}

func (l *loader) ImportFrom(path, dir string, mode types.ImportMode) (*types.Package, error) {
	if path == "unsafe" {
		return types.Unsafe, nil
	}
	if l.inModule(path) {
		return l.check(path)
	}
	return l.gc.(types.ImporterFrom).ImportFrom(path, dir, mode)
}

func (l *loader) check(path string) (*types.Package, error) {
	if p, ok := l.checked[path]; ok {
		return p, nil
	}
	gp := l.pkgs[path]
	if gp == nil {
		return nil, fmt.Errorf("unknown package %s", path)
	}
	var files []*ast.File
	names := gp.GoFiles
	if l.tests {
		names = append(append([]string{}, gp.GoFiles...), gp.TestGoFiles...)
	}
	for _, f := range names {
		af, err := parser.ParseFile(l.fset, filepath.Join(gp.Dir, f), nil, parser.ParseComments)
		if err != nil {
			l.errs = append(l.errs, err.Error())
			continue
		}
		files = append(files, af)
	}
	info := &types.Info{Types: map[ast.Expr]types.TypeAndValue{}, Defs: map[*ast.Ident]types.Object{}, Uses: map[*ast.Ident]types.Object{}}
	conf := types.Config{Importer: l, Error: func(err error) { l.errs = append(l.errs, err.Error()) }}
	p, _ := conf.Check(path, l.fset, files, info)
	l.checked[path] = p
	l.files[path] = files
	l.info[path] = info
	return p, nil
}

func goList(root string, tests bool) (map[string]*goPkg, []string, string, error) {
	args := []string{"list", "-e", "-export", "-deps", "-json"}
	if tests {
		args = append(args, "-test")
	}
	cmd := exec.Command("go", append(args, "./...")...)
	cmd.Dir = root
	var out bytes.Buffer
	cmd.Stdout = &out
	cmd.Stderr = os.Stderr
	if err := cmd.Run(); err != nil {
		return nil, nil, "", err
	}
	mod := exec.Command("go", "list", "-m")
	mod.Dir = root
	mb, err := mod.Output()
	if err != nil {
		return nil, nil, "", err
	}
	module := strings.TrimSpace(strings.Split(string(mb), "\n")[0])
	pkgs := map[string]*goPkg{}
	var order []string
	dec := json.NewDecoder(&out)
	for {
		var p goPkg
		if err := dec.Decode(&p); err == io.EOF {
			break
		} else if err != nil {
			return nil, nil, "", err
		}
		if strings.Contains(p.ImportPath, " [") || strings.HasSuffix(p.ImportPath, ".test") {
			continue
		}
		pp := p
		pkgs[p.ImportPath] = &pp
		order = append(order, p.ImportPath)
	}
	return pkgs, order, module, nil
}

type namedRef struct {
	Pkg  string `json:"pkg"`
	Name string `json:"name"`
	Kind string `json:"kind"`
	Orig string `json:"origin"`
}

type ctorRec struct {
	Pkg      string    `json:"pkg"`
	Func     string    `json:"func"`
	Pos      string    `json:"pos"`
	Result   string    `json:"result"`
	Ref      *namedRef `json:"ref,omitempty"`
	Returns  []string  `json:"returnsConcrete,omitempty"`
	Exported bool      `json:"exported"`
}

type useRec struct {
	Pkg   string `json:"pkg"`
	Where string `json:"where"`
	Pos   string `json:"pos"`
	Type  string `json:"type"`
	Kind  string `json:"kind"`
}

type ifaceRec struct {
	Pkg     string   `json:"pkg"`
	Name    string   `json:"name"`
	Pos     string   `json:"pos"`
	Methods int      `json:"methods"`
	Impls   []string `json:"impls"`
}

type structRec struct {
	Pkg      string `json:"pkg"`
	Name     string `json:"name"`
	Pos      string `json:"pos"`
	Methods  int    `json:"methods"`
	Exported bool   `json:"exported"`
}

type report struct {
	Root       string      `json:"root"`
	Module     string      `json:"module"`
	TypeErrors int         `json:"typeErrors"`
	ErrSample  []string    `json:"typeErrorSample,omitempty"`
	Ctors      []ctorRec   `json:"constructors"`
	Uses       []useRec    `json:"uses"`
	Ifaces     []ifaceRec  `json:"interfaces"`
	Structs    []structRec `json:"structs"`
}

func (l *loader) classify(t types.Type) (string, *namedRef) {
	if p, ok := t.(*types.Pointer); ok {
		t = p.Elem()
	}
	t = types.Unalias(t)
	n, ok := t.(*types.Named)
	if !ok {
		if _, ok := t.Underlying().(*types.Interface); ok {
			return "iface", nil
		}
		return "other", nil
	}
	obj := n.Obj()
	ref := &namedRef{Name: obj.Name()}
	if obj.Pkg() == nil {
		ref.Orig = "builtin"
	} else {
		ref.Pkg = obj.Pkg().Path()
		switch {
		case l.inModule(ref.Pkg):
			ref.Orig = "module"
		case l.pkgs[ref.Pkg] != nil && l.pkgs[ref.Pkg].Standard:
			ref.Orig = "std"
		default:
			ref.Orig = "external"
		}
	}
	switch n.Underlying().(type) {
	case *types.Interface:
		ref.Kind = "iface"
	case *types.Struct:
		ref.Kind = "concrete"
	default:
		ref.Kind = "other"
	}
	return ref.Kind, ref
}

func main() {
	root := flag.String("root", ".", "module root")
	scope := flag.String("scope", "", "comma separated import path prefixes relative to module (empty = all)")
	out := flag.String("out", "", "output json")
	blockers := flag.String("blockers", "", "with -scope: write the concrete-only usage report of in-scope struct types to this file (loads test files)")
	flag.Parse()
	pkgs, order, module, err := goList(*root, *blockers != "")
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
	fset := token.NewFileSet()
	l := &loader{tests: *blockers != "", fset: fset, module: module, pkgs: pkgs, checked: map[string]*types.Package{}, files: map[string][]*ast.File{}, info: map[string]*types.Info{}}
	l.gc = importer.ForCompiler(fset, "gc", func(path string) (io.ReadCloser, error) {
		p := pkgs[path]
		if p == nil || p.Export == "" {
			return nil, fmt.Errorf("no export data for %s", path)
		}
		return os.Open(p.Export)
	})
	var targets []string
	for _, ip := range order {
		if l.inModule(ip) {
			targets = append(targets, ip)
			l.check(ip)
		}
	}
	inScope := func(ip string) bool {
		if *scope == "" {
			return true
		}
		rel := strings.TrimPrefix(strings.TrimPrefix(ip, module), "/")
		for _, s := range strings.Split(*scope, ",") {
			if rel == s || strings.HasPrefix(rel, s+"/") {
				return true
			}
		}
		return false
	}
	if *blockers != "" {
		runBlockers(l, targets, inScope, *root, *blockers)
		return
	}
	rep := report{Root: *root, Module: module}
	var allConcrete []*types.Named
	var allIfaces []*types.Named
	for _, ip := range targets {
		p := l.checked[ip]
		if p == nil {
			continue
		}
		for _, name := range p.Scope().Names() {
			tn, ok := p.Scope().Lookup(name).(*types.TypeName)
			if !ok || tn.IsAlias() {
				continue
			}
			n, ok := tn.Type().(*types.Named)
			if !ok {
				continue
			}
			switch u := n.Underlying().(type) {
			case *types.Interface:
				if u.NumMethods() > 0 && u.IsMethodSet() {
					allIfaces = append(allIfaces, n)
				}
			default:
				allConcrete = append(allConcrete, n)
			}
		}
	}
	posOf := func(p token.Pos) string {
		pp := fset.Position(p)
		rel, err := filepath.Rel(*root, pp.Filename)
		if err != nil {
			rel = pp.Filename
		}
		return fmt.Sprintf("%s:%d", rel, pp.Line)
	}
	for _, n := range allIfaces {
		ip := n.Obj().Pkg().Path()
		if !inScope(ip) {
			continue
		}
		it := n.Underlying().(*types.Interface)
		rec := ifaceRec{Pkg: ip, Name: n.Obj().Name(), Pos: posOf(n.Obj().Pos()), Methods: it.NumMethods(), Impls: []string{}}
		for _, c := range allConcrete {
			if c.TypeParams().Len() > 0 {
				continue
			}
			if types.Implements(c, it) || types.Implements(types.NewPointer(c), it) {
				rec.Impls = append(rec.Impls, c.Obj().Pkg().Path()+"."+c.Obj().Name())
			}
		}
		rep.Ifaces = append(rep.Ifaces, rec)
	}
	for _, n := range allConcrete {
		ip := n.Obj().Pkg().Path()
		if !inScope(ip) {
			continue
		}
		if _, ok := n.Underlying().(*types.Struct); !ok {
			continue
		}
		ms := types.NewMethodSet(types.NewPointer(n))
		own := 0
		for i := 0; i < ms.Len(); i++ {
			if len(ms.At(i).Index()) == 1 {
				own++
			}
		}
		rep.Structs = append(rep.Structs, structRec{Pkg: ip, Name: n.Obj().Name(), Pos: posOf(n.Obj().Pos()), Methods: own, Exported: n.Obj().Exported()})
	}
	for _, ip := range targets {
		if !inScope(ip) || l.checked[ip] == nil {
			continue
		}
		info := l.info[ip]
		for _, f := range l.files[ip] {
			fname := fset.Position(f.Pos()).Filename
			if strings.HasSuffix(fname, ".pb.go") || strings.HasSuffix(fname, "_mock.go") || strings.Contains(filepath.Base(fname), "mock") {
				continue
			}
			for _, d := range f.Decls {
				switch d := d.(type) {
				case *ast.FuncDecl:
					fn, _ := info.Defs[d.Name].(*types.Func)
					if fn == nil {
						continue
					}
					sig := fn.Type().(*types.Signature)
					if d.Recv == nil && isCtorName(d.Name.Name) && sig.Results().Len() > 0 {
						kind, ref := l.classify(sig.Results().At(0).Type())
						rec := ctorRec{Pkg: ip, Func: d.Name.Name, Pos: posOf(d.Pos()), Result: kind, Ref: ref, Exported: ast.IsExported(d.Name.Name)}
						if kind == "iface" && d.Body != nil {
							seen := map[string]bool{}
							ast.Inspect(d.Body, func(nd ast.Node) bool {
								if _, ok := nd.(*ast.FuncLit); ok {
									return false
								}
								rs, ok := nd.(*ast.ReturnStmt)
								if !ok || len(rs.Results) == 0 {
									return true
								}
								tv, ok := info.Types[rs.Results[0]]
								if !ok {
									return true
								}
								if k, r := l.classify(tv.Type); k == "concrete" && r != nil && r.Orig == "module" {
									key := r.Pkg + "." + r.Name
									if !seen[key] {
										seen[key] = true
										rec.Returns = append(rec.Returns, key)
									}
								}
								return true
							})
						}
						rep.Ctors = append(rep.Ctors, rec)
					}
					where := d.Name.Name
					for i := 0; i < sig.Params().Len(); i++ {
						v := sig.Params().At(i)
						if k, r := l.classify(v.Type()); r != nil && r.Orig == "module" && k != "other" {
							rep.Uses = append(rep.Uses, useRec{Pkg: ip, Where: "param:" + where, Pos: posOf(v.Pos()), Type: r.Pkg + "." + r.Name, Kind: k})
						}
					}
				case *ast.GenDecl:
					for _, s := range d.Specs {
						ts, ok := s.(*ast.TypeSpec)
						if !ok {
							continue
						}
						tn, _ := info.Defs[ts.Name].(*types.TypeName)
						if tn == nil {
							continue
						}
						st, ok := tn.Type().Underlying().(*types.Struct)
						if !ok {
							continue
						}
						for i := 0; i < st.NumFields(); i++ {
							fv := st.Field(i)
							if fv.Embedded() {
								continue
							}
							if k, r := l.classify(fv.Type()); r != nil && r.Orig == "module" && k != "other" {
								rep.Uses = append(rep.Uses, useRec{Pkg: ip, Where: "field:" + ts.Name.Name + "." + fv.Name(), Pos: posOf(fv.Pos()), Type: r.Pkg + "." + r.Name, Kind: k})
							}
						}
					}
				}
			}
		}
	}
	rep.TypeErrors = len(l.errs)
	if len(l.errs) > 5 {
		rep.ErrSample = l.errs[:5]
	} else {
		rep.ErrSample = l.errs
	}
	sort.Slice(rep.Ctors, func(i, j int) bool { return rep.Ctors[i].Pos < rep.Ctors[j].Pos })
	b, _ := json.MarshalIndent(rep, "", " ")
	if *out == "" {
		os.Stdout.Write(b)
	} else {
		os.WriteFile(*out, b, 0o644)
	}
	fmt.Fprintf(os.Stderr, "module=%s pkgs=%d ctors=%d uses=%d ifaces=%d structs=%d typeErrors=%d\n", module, len(targets), len(rep.Ctors), len(rep.Uses), len(rep.Ifaces), len(rep.Structs), rep.TypeErrors)
}

func isCtorName(n string) bool {
	for _, p := range []string{"New", "new"} {
		if n == p {
			return true
		}
		if strings.HasPrefix(n, p) && len(n) > len(p) && n[len(p)] >= 'A' && n[len(p)] <= 'Z' {
			return true
		}
	}
	return false
}
