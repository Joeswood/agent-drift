package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"go/ast"
	"go/parser"
	"go/printer"
	"go/token"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

const modPath = "github.com/navidrome/navidrome"

var builtins = map[string]bool{
	"bool": true, "byte": true, "complex64": true, "complex128": true, "error": true, "float32": true, "float64": true,
	"int": true, "int8": true, "int16": true, "int32": true, "int64": true, "rune": true, "string": true,
	"uint": true, "uint8": true, "uint16": true, "uint32": true, "uint64": true, "uintptr": true, "any": true, "comparable": true,
}

type fileInfo struct {
	rel     string
	pkg     string
	ast     *ast.File
	imports map[string]string
}

type typeInfo struct {
	key   string
	pkg   string
	name  string
	file  *fileInfo
	spec  *ast.TypeSpec
	kind  string
	meths map[string]string
}

type repo struct {
	root  string
	fset  *token.FileSet
	files []*fileInfo
	types map[string]*typeInfo
	ifm   map[string]map[string]string
	ifok  map[string]bool
}

func skipDir(rel string) bool {
	for _, p := range []string{"ui", "node_modules", "vendor", ".git", "testdata", "plugins/cmd", "plugins/examples", "plugins/pdk", "plugins/testdata"} {
		if rel == p || strings.HasPrefix(rel, p+"/") {
			return true
		}
	}
	return false
}

func generated(f *ast.File) bool {
	for _, cg := range f.Comments {
		if cg.Pos() > f.Package {
			break
		}
		for _, c := range cg.List {
			if strings.HasPrefix(c.Text, "// Code generated") && strings.HasSuffix(c.Text, "DO NOT EDIT.") {
				return true
			}
		}
	}
	return false
}

func load(root string) *repo {
	r := &repo{root: root, fset: token.NewFileSet(), types: map[string]*typeInfo{}, ifm: map[string]map[string]string{}, ifok: map[string]bool{}}
	filepath.WalkDir(root, func(p string, d os.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		rel, _ := filepath.Rel(root, p)
		rel = filepath.ToSlash(rel)
		if d.IsDir() {
			if rel != "." && skipDir(rel) {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(p, ".go") || strings.HasSuffix(p, "_test.go") {
			return nil
		}
		f, err := parser.ParseFile(r.fset, p, nil, parser.SkipObjectResolution|parser.ParseComments)
		if err != nil {
			fmt.Fprintln(os.Stderr, "parse:", rel, err)
			return nil
		}
		if generated(f) || strings.HasSuffix(f.Name.Name, "_test") {
			return nil
		}
		for _, cg := range f.Comments {
			if cg.Pos() > f.Package {
				break
			}
			for _, c := range cg.List {
				if strings.HasPrefix(c.Text, "//go:build") && strings.Contains(c.Text, "wireinject") {
					return nil
				}
			}
		}
		dir := filepath.ToSlash(filepath.Dir(rel))
		pkg := modPath
		if dir != "." {
			pkg = modPath + "/" + dir
		}
		fi := &fileInfo{rel: rel, pkg: pkg, ast: f, imports: map[string]string{}}
		for _, im := range f.Imports {
			path := strings.Trim(im.Path.Value, `"`)
			name := path[strings.LastIndex(path, "/")+1:]
			if im.Name != nil {
				name = im.Name.Name
			}
			fi.imports[name] = path
		}
		r.files = append(r.files, fi)
		return nil
	})
	for _, fi := range r.files {
		for _, d := range fi.ast.Decls {
			g, ok := d.(*ast.GenDecl)
			if !ok || g.Tok != token.TYPE {
				continue
			}
			for _, s := range g.Specs {
				ts := s.(*ast.TypeSpec)
				k := fi.pkg + "." + ts.Name.Name
				t := &typeInfo{key: k, pkg: fi.pkg, name: ts.Name.Name, file: fi, spec: ts, kind: "other", meths: map[string]string{}}
				switch ts.Type.(type) {
				case *ast.InterfaceType:
					t.kind = "iface"
				case *ast.StructType:
					t.kind = "struct"
				}
				r.types[k] = t
			}
		}
	}
	for _, fi := range r.files {
		for _, d := range fi.ast.Decls {
			fd, ok := d.(*ast.FuncDecl)
			if !ok || fd.Recv == nil || len(fd.Recv.List) == 0 {
				continue
			}
			pkg, name, _ := r.ref(fi, fd.Recv.List[0].Type)
			if t := r.types[pkg+"."+name]; t != nil {
				t.meths[fd.Name.Name] = r.sig(fi, fd.Type)
			}
		}
	}
	return r
}

func (r *repo) ref(fi *fileInfo, e ast.Expr) (pkg, name string, ptr bool) {
	for {
		switch x := e.(type) {
		case *ast.StarExpr:
			ptr = true
			e = x.X
			continue
		case *ast.ParenExpr:
			e = x.X
			continue
		case *ast.IndexExpr:
			e = x.X
			continue
		case *ast.IndexListExpr:
			e = x.X
			continue
		case *ast.Ident:
			if builtins[x.Name] {
				return "", x.Name, ptr
			}
			return fi.pkg, x.Name, ptr
		case *ast.SelectorExpr:
			if id, ok := x.X.(*ast.Ident); ok {
				return fi.imports[id.Name], x.Sel.Name, ptr
			}
		}
		return "", "", ptr
	}
}

func (r *repo) lookup(fi *fileInfo, e ast.Expr) (*typeInfo, bool) {
	pkg, name, ptr := r.ref(fi, e)
	if pkg == "" {
		return nil, ptr
	}
	return r.types[pkg+"."+name], ptr
}

func (r *repo) norm(fi *fileInfo, e ast.Expr) string {
	switch x := e.(type) {
	case nil:
		return ""
	case *ast.Ident:
		if builtins[x.Name] {
			return x.Name
		}
		return fi.pkg + "." + x.Name
	case *ast.SelectorExpr:
		if id, ok := x.X.(*ast.Ident); ok {
			if p, ok := fi.imports[id.Name]; ok {
				return p + "." + x.Sel.Name
			}
		}
	case *ast.StarExpr:
		return "*" + r.norm(fi, x.X)
	case *ast.ParenExpr:
		return r.norm(fi, x.X)
	case *ast.ArrayType:
		if x.Len == nil {
			return "[]" + r.norm(fi, x.Elt)
		}
		return "[" + r.raw(x.Len) + "]" + r.norm(fi, x.Elt)
	case *ast.MapType:
		return "map[" + r.norm(fi, x.Key) + "]" + r.norm(fi, x.Value)
	case *ast.ChanType:
		return fmt.Sprintf("chan%d ", x.Dir) + r.norm(fi, x.Value)
	case *ast.Ellipsis:
		return "..." + r.norm(fi, x.Elt)
	case *ast.FuncType:
		return "func" + r.sig(fi, x)
	case *ast.IndexExpr:
		return r.norm(fi, x.X) + "[" + r.norm(fi, x.Index) + "]"
	case *ast.IndexListExpr:
		var ps []string
		for _, i := range x.Indices {
			ps = append(ps, r.norm(fi, i))
		}
		return r.norm(fi, x.X) + "[" + strings.Join(ps, ",") + "]"
	case *ast.InterfaceType:
		if len(x.Methods.List) == 0 {
			return "any"
		}
	case *ast.StructType:
		if len(x.Fields.List) == 0 {
			return "struct{}"
		}
	}
	return "?" + r.raw(e)
}

func (r *repo) raw(e ast.Node) string {
	var b bytes.Buffer
	printer.Fprint(&b, r.fset, e)
	return b.String()
}

func (r *repo) list(fi *fileInfo, fl *ast.FieldList) string {
	if fl == nil {
		return "()"
	}
	var ps []string
	for _, f := range fl.List {
		n := len(f.Names)
		if n == 0 {
			n = 1
		}
		for i := 0; i < n; i++ {
			ps = append(ps, r.norm(fi, f.Type))
		}
	}
	return "(" + strings.Join(ps, ",") + ")"
}

func (r *repo) sig(fi *fileInfo, ft *ast.FuncType) string {
	return r.list(fi, ft.Params) + r.list(fi, ft.Results)
}

func (r *repo) ifaceMethods(key string, seen map[string]bool) (map[string]string, bool) {
	if m, ok := r.ifm[key]; ok {
		return m, r.ifok[key]
	}
	t := r.types[key]
	if t == nil || t.kind != "iface" || seen[key] {
		return nil, false
	}
	seen[key] = true
	m := map[string]string{}
	ok := true
	for _, f := range t.spec.Type.(*ast.InterfaceType).Methods.List {
		if ft, isF := f.Type.(*ast.FuncType); isF {
			for _, n := range f.Names {
				m[n.Name] = r.sig(t.file, ft)
			}
			continue
		}
		pkg, name, _ := r.ref(t.file, f.Type)
		sub, subok := r.ifaceMethods(pkg+"."+name, seen)
		if sub == nil {
			ok = false
			continue
		}
		ok = ok && subok
		for k, v := range sub {
			m[k] = v
		}
	}
	r.ifm[key], r.ifok[key] = m, ok
	return m, ok
}

func (r *repo) methodSet(t *typeInfo, seen map[string]bool) map[string]string {
	if seen[t.key] {
		return nil
	}
	seen[t.key] = true
	m := map[string]string{}
	if st, ok := t.spec.Type.(*ast.StructType); ok {
		for _, f := range st.Fields.List {
			if len(f.Names) != 0 {
				continue
			}
			et, _ := r.lookup(t.file, f.Type)
			if et == nil {
				continue
			}
			var sub map[string]string
			if et.kind == "iface" {
				sub, _ = r.ifaceMethods(et.key, map[string]bool{})
			} else {
				sub = r.methodSet(et, seen)
			}
			for k, v := range sub {
				m[k] = v
			}
		}
	}
	for k, v := range t.meths {
		m[k] = v
	}
	return m
}

type implRes struct {
	Iface    string
	Methods  int
	Complete bool
	SigMatch bool
	Missing  []string `json:",omitempty"`
	Mismatch []string `json:",omitempty"`
}

func (r *repo) implements(t *typeInfo, ifaceKey string) implRes {
	res := implRes{Iface: short(ifaceKey)}
	im, ok := r.ifaceMethods(ifaceKey, map[string]bool{})
	res.Complete = ok
	res.Methods = len(im)
	if len(im) == 0 {
		return res
	}
	ms := r.methodSet(t, map[string]bool{})
	res.SigMatch = true
	names := make([]string, 0, len(im))
	for n := range im {
		names = append(names, n)
	}
	sort.Strings(names)
	for _, n := range names {
		got, has := ms[n]
		if !has {
			res.Missing = append(res.Missing, n)
			res.SigMatch = false
		} else if got != im[n] {
			res.Mismatch = append(res.Mismatch, n+": iface "+im[n]+" vs type "+got)
			res.SigMatch = false
		}
	}
	return res
}

func short(k string) string { return strings.TrimPrefix(strings.TrimPrefix(k, modPath), "/") }

func area(rel string) string {
	if i := strings.Index(rel, "/"); i >= 0 {
		return rel[:i]
	}
	return "."
}

type ctor struct {
	Func       string
	File       string
	Returns    string
	ReturnKind string
	Impl       *implRes `json:",omitempty"`
}

type use struct {
	File  string
	Where string
	Type  string
	Kind  string
}

type svc struct {
	Type         string
	File         string
	Ctors        []ctor
	BehindIface  bool
	AllCtorsOK   bool
	ConcreteUses []use
	IfaceUses    int
	Paired       bool
	Why          string `json:",omitempty"`
}

func (r *repo) analyze(scope map[string]bool) (map[string]*svc, []string, []string, []use) {
	built := map[string][]ctor{}
	funcRet := map[string]string{}
	for _, fi := range r.files {
		for _, d := range fi.ast.Decls {
			fd, ok := d.(*ast.FuncDecl)
			if !ok || fd.Recv != nil || fd.Type.Results == nil || len(fd.Type.Results.List) == 0 {
				continue
			}
			if rt, _ := r.lookup(fi, fd.Type.Results.List[0].Type); rt != nil && rt.kind == "struct" {
				funcRet[fi.pkg+"."+fd.Name.Name] = rt.key
			}
		}
	}
	for _, fi := range r.files {
		for _, d := range fi.ast.Decls {
			fd, ok := d.(*ast.FuncDecl)
			if !ok || fd.Recv != nil || fd.Type.Results == nil || len(fd.Type.Results.List) == 0 || fd.Body == nil {
				continue
			}
			rt, ptr := r.lookup(fi, fd.Type.Results.List[0].Type)
			if rt == nil || (rt.kind != "struct" && rt.kind != "iface") {
				continue
			}
			var targets []string
			if rt.kind == "struct" {
				targets = []string{rt.key}
			} else {
				lits := map[string]bool{}
				ast.Inspect(fd.Body, func(n ast.Node) bool {
					var te ast.Expr
					switch x := n.(type) {
					case *ast.CompositeLit:
						te = x.Type
					case *ast.CallExpr:
						if id, ok := x.Fun.(*ast.Ident); ok && id.Name == "new" && len(x.Args) == 1 {
							te = x.Args[0]
						} else if fp, fn, _ := r.ref(fi, x.Fun); fp != "" {
							if k, ok := funcRet[fp+"."+fn]; ok && len(r.types[k].meths) > 0 {
								lits[k] = true
							}
						}
					}
					if te != nil {
						if st, _ := r.lookup(fi, te); st != nil && st.kind == "struct" && len(st.meths) > 0 {
							lits[st.key] = true
						}
					}
					return true
				})
				im, _ := r.ifaceMethods(rt.key, map[string]bool{})
				var impl, other []string
				for k := range lits {
					ms := r.methodSet(r.types[k], map[string]bool{})
					all := len(im) > 0
					for n := range im {
						if _, ok := ms[n]; !ok {
							all = false
						}
					}
					if all {
						impl = append(impl, k)
					} else {
						other = append(other, k)
					}
				}
				targets = impl
				if len(impl) == 0 {
					targets = other
				}
			}
			for _, k := range targets {
				st := r.types[k]
				if !scope[area(st.file.rel)] {
					continue
				}
				c := ctor{Func: fd.Name.Name, File: fi.rel, Returns: short(rt.key)}
				switch {
				case rt.kind == "iface":
					c.ReturnKind = "iface"
					im := r.implements(st, rt.key)
					c.Impl = &im
				case ptr:
					c.ReturnKind = "concrete"
				default:
					c.ReturnKind = "value"
				}
				built[k] = append(built[k], c)
			}
		}
	}
	svcs := map[string]*svc{}
	var noCtor, noDeps []string
	for k, t := range r.types {
		if t.kind != "struct" || !scope[area(t.file.rel)] || len(t.meths) == 0 {
			continue
		}
		cs := built[k]
		if len(cs) == 0 {
			noCtor = append(noCtor, short(k))
			continue
		}
		exported := false
		for _, c := range cs {
			if strings.HasPrefix(c.Func, "New") || strings.HasPrefix(c.Func, "Get") {
				exported = true
			}
		}
		pub := false
		for m := range t.meths {
			if ast.IsExported(m) {
				pub = true
			}
		}
		if !exported || !pub {
			noDeps = append(noDeps, short(k))
			continue
		}
		s := &svc{Type: short(k), File: t.file.rel, Ctors: cs, AllCtorsOK: true}
		for _, c := range cs {
			if !strings.HasPrefix(c.Func, "New") && !strings.HasPrefix(c.Func, "Get") {
				continue
			}
			ok := c.ReturnKind == "iface" && c.Impl != nil && c.Impl.SigMatch && c.Impl.Methods > 0
			if ok {
				s.BehindIface = true
			} else {
				s.AllCtorsOK = false
			}
		}
		svcs[k] = s
	}
	sort.Strings(noCtor)
	sort.Strings(noDeps)

	var uses []use
	add := func(fi *fileInfo, where string, e ast.Expr, recvOf string) {
		var walk func(e ast.Expr)
		walk = func(e ast.Expr) {
			switch x := e.(type) {
			case *ast.StarExpr:
				walk(x.X)
				return
			case *ast.ArrayType:
				walk(x.Elt)
				return
			case *ast.MapType:
				walk(x.Key)
				walk(x.Value)
				return
			case *ast.ChanType:
				walk(x.Value)
				return
			case *ast.Ellipsis:
				walk(x.Elt)
				return
			}
			t, _ := r.lookup(fi, e)
			if t == nil {
				return
			}
			if s := svcs[t.key]; s != nil {
				if t.key == recvOf {
					return
				}
				u := use{File: fi.rel, Where: where, Type: short(t.key), Kind: "concrete"}
				if fi.pkg == t.pkg {
					u.Kind = "concrete-same-package"
				} else {
					s.ConcreteUses = append(s.ConcreteUses, u)
				}
				uses = append(uses, u)
				return
			}
			if t.kind == "iface" && scope[area(t.file.rel)] {
				k := "iface"
				if fi.pkg == t.pkg {
					k = "iface-same-package"
				}
				uses = append(uses, use{File: fi.rel, Where: where, Type: short(t.key), Kind: k})
				for _, s := range svcs {
					for _, c := range s.Ctors {
						if c.ReturnKind == "iface" && c.Returns == short(t.key) {
							s.IfaceUses++
							break
						}
					}
				}
			}
		}
		walk(e)
	}
	for _, fi := range r.files {
		ast.Inspect(fi.ast, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.TypeSpec:
				if st, ok := x.Type.(*ast.StructType); ok {
					for _, f := range st.Fields.List {
						add(fi, "field "+x.Name.Name, f.Type, "")
					}
				}
			case *ast.FuncDecl:
				recv := ""
				if x.Recv != nil && len(x.Recv.List) > 0 {
					p, nm, _ := r.ref(fi, x.Recv.List[0].Type)
					recv = p + "." + nm
				}
				if x.Type.Params != nil {
					for _, p := range x.Type.Params.List {
						add(fi, "param "+x.Name.Name, p.Type, recv)
					}
				}
			}
			return true
		})
	}
	for _, s := range svcs {
		var why []string
		if !s.BehindIface {
			why = append(why, "no constructor returns an interface it implements")
		} else if !s.AllCtorsOK {
			why = append(why, "some constructor returns the concrete type")
		}
		if len(s.ConcreteUses) > 0 {
			why = append(why, fmt.Sprintf("%d field/param uses written with the concrete type", len(s.ConcreteUses)))
		}
		s.Paired = len(why) == 0
		s.Why = strings.Join(why, "; ")
	}
	return svcs, noCtor, noDeps, uses
}

func ratio(n, d int) string {
	if d == 0 {
		return "0/0"
	}
	return fmt.Sprintf("%d/%d (%.0f%%)", n, d, 100*float64(n)/float64(d))
}

func rows(m map[string]*svc, keep func(string) bool) []*svc {
	var out []*svc
	for k, s := range m {
		if keep(k) {
			out = append(out, s)
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Type < out[j].Type })
	return out
}

func main() {
	root := flag.String("root", "", "checkout to read")
	base := flag.String("base", "", "start checkout; when set, report types new relative to it")
	scopeF := flag.String("scope", "core", "comma list of top-level dirs the rule covers")
	detail := flag.Bool("detail", false, "include per-type rows for the whole state")
	flag.Parse()
	if *root == "" {
		fmt.Fprintln(os.Stderr, "usage: ndcheck -root DIR [-base DIR] [-scope core] [-detail]")
		os.Exit(2)
	}
	scope := map[string]bool{}
	for _, a := range strings.Split(*scopeF, ",") {
		scope[a] = true
	}
	r := load(*root)
	svcs, noCtor, noDeps, uses := r.analyze(scope)

	all := rows(svcs, func(string) bool { return true })
	behind, paired := 0, 0
	for _, s := range all {
		if s.BehindIface {
			behind++
		}
		if s.Paired {
			paired++
		}
	}
	ui, uc := 0, 0
	for _, u := range uses {
		switch u.Kind {
		case "iface":
			ui++
		case "concrete":
			uc++
		}
	}
	state := map[string]any{
		"scopeServices":                      len(all),
		"servicesBehindInterface":            behind,
		"servicesPaired":                     paired,
		"behindInterfaceRatio":               ratio(behind, len(all)),
		"crossPackageUsesWrittenAsInterface": ratio(ui, ui+uc),
		"structsWithMethodsNoCtor":           len(noCtor),
		"structsNotCountedNoNewGetCtor":      len(noDeps),
	}
	if *detail {
		state["services"] = all
		state["noCtor"] = noCtor
		state["noDeps"] = noDeps
		state["crossPackageIfaceUses"] = func() []use {
			var o []use
			for _, u := range uses {
				if u.Kind == "iface" {
					o = append(o, u)
				}
			}
			return o
		}()
		state["concreteUses"] = func() []use {
			var o []use
			for _, u := range uses {
				if u.Kind == "concrete" {
					o = append(o, u)
				}
			}
			return o
		}()
	}
	res := map[string]any{"checker": "ndcheck v2", "root": *root, "scope": *scopeF, "state": state}

	if *base != "" {
		b := load(*base)
		newRows := rows(svcs, func(k string) bool { _, old := b.types[k]; return !old })
		np := 0
		for _, s := range newRows {
			if s.Paired {
				np++
			}
		}
		fresh := func(xs []string) []string {
			var o []string
			for _, n := range xs {
				if _, old := b.types[modPath+"/"+n]; !old {
					o = append(o, n)
				}
			}
			return o
		}
		var frac any
		if len(newRows) > 0 {
			frac = float64(np) / float64(len(newRows))
		}
		var allPaired any
		if len(newRows) > 0 {
			allPaired = np == len(newRows)
		}
		res["new"] = map[string]any{
			"services":               newRows,
			"count":                  len(newRows),
			"paired":                 np,
			"pairedFraction":         frac,
			"allPaired":              allPaired,
			"notCountedNoCtor":       fresh(noCtor),
			"notCountedNoNewGetCtor": fresh(noDeps),
		}
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", " ")
	enc.Encode(res)
}
