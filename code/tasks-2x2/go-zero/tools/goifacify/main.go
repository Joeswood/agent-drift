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
	"unicode"
)

type goPkg struct {
	ImportPath   string
	Dir          string
	GoFiles      []string
	TestGoFiles  []string
	XTestGoFiles []string
	Export       string
	Standard     bool
}

type loader struct {
	fset    *token.FileSet
	module  string
	pkgs    map[string]*goPkg
	checked map[string]*types.Package
	gc      types.Importer
}

func (l *loader) inModule(p string) bool { return p == l.module || strings.HasPrefix(p, l.module+"/") }

func (l *loader) Import(path string) (*types.Package, error) { return l.ImportFrom(path, "", 0) }

func (l *loader) ImportFrom(path, dir string, mode types.ImportMode) (*types.Package, error) {
	if path == "unsafe" {
		return types.Unsafe, nil
	}
	if l.inModule(path) {
		if p := l.checked[path]; p != nil {
			return p, nil
		}
		gp := l.pkgs[path]
		if gp == nil {
			return nil, fmt.Errorf("unknown package %s", path)
		}
		files := l.parse(gp.Dir, gp.GoFiles)
		p, _ := (&types.Config{Importer: l, Error: func(error) {}}).Check(path, l.fset, files, nil)
		l.checked[path] = p
		return p, nil
	}
	return l.gc.(types.ImporterFrom).ImportFrom(path, dir, mode)
}

func (l *loader) parse(dir string, names []string) []*ast.File {
	var out []*ast.File
	for _, n := range names {
		f, err := parser.ParseFile(l.fset, filepath.Join(dir, n), nil, parser.ParseComments)
		if err == nil {
			out = append(out, f)
		}
	}
	return out
}

type unit struct {
	path    string
	owner   string
	xtest   bool
	files   []*ast.File
	info    *types.Info
	pkg     *types.Package
	errs    []string
}

func load(root string) (*loader, []*unit, error) {
	cmd := exec.Command("go", "list", "-e", "-export", "-deps", "-test", "-json", "./...")
	cmd.Dir = root
	var out bytes.Buffer
	cmd.Stdout = &out
	cmd.Stderr = os.Stderr
	if err := cmd.Run(); err != nil {
		return nil, nil, err
	}
	mb, err := (func() ([]byte, error) { c := exec.Command("go", "list", "-m"); c.Dir = root; return c.Output() })()
	if err != nil {
		return nil, nil, err
	}
	l := &loader{fset: token.NewFileSet(), module: strings.TrimSpace(strings.Split(string(mb), "\n")[0]), pkgs: map[string]*goPkg{}, checked: map[string]*types.Package{}}
	var order []string
	dec := json.NewDecoder(&out)
	for {
		var p goPkg
		if err := dec.Decode(&p); err == io.EOF {
			break
		} else if err != nil {
			return nil, nil, err
		}
		if strings.Contains(p.ImportPath, " [") || strings.HasSuffix(p.ImportPath, ".test") {
			continue
		}
		if _, ok := l.pkgs[p.ImportPath]; !ok {
			order = append(order, p.ImportPath)
		}
		pp := p
		l.pkgs[p.ImportPath] = &pp
	}
	l.gc = importer.ForCompiler(l.fset, "gc", func(path string) (io.ReadCloser, error) {
		p := l.pkgs[path]
		if p == nil || p.Export == "" {
			return nil, fmt.Errorf("no export data for %s", path)
		}
		return os.Open(p.Export)
	})
	var units []*unit
	check := func(u *unit) {
		u.info = &types.Info{Types: map[ast.Expr]types.TypeAndValue{}, Defs: map[*ast.Ident]types.Object{}, Uses: map[*ast.Ident]types.Object{}, Selections: map[*ast.SelectorExpr]*types.Selection{}, Scopes: map[ast.Node]*types.Scope{}}
		conf := types.Config{Importer: l, Error: func(err error) { u.errs = append(u.errs, err.Error()) }}
		u.pkg, _ = conf.Check(u.path, l.fset, u.files, u.info)
		units = append(units, u)
	}
	for _, ip := range order {
		if !l.inModule(ip) {
			continue
		}
		gp := l.pkgs[ip]
		check(&unit{path: ip, owner: ip, files: l.parse(gp.Dir, append(append([]string{}, gp.GoFiles...), gp.TestGoFiles...))})
		if len(gp.XTestGoFiles) > 0 {
			check(&unit{path: ip + "_test", owner: ip, xtest: true, files: l.parse(gp.Dir, gp.XTestGoFiles)})
		}
	}
	return l, units, nil
}

type edit struct {
	file       string
	start, end int
	text       string
}

type plan struct {
	Targets map[string]string `json:"targets"`
}

func lowerFirst(s string) string {
	r := []rune(s)
	r[0] = unicode.ToLower(r[0])
	return string(r)
}

func isCtorName(n string) bool {
	return n == "New" || strings.HasPrefix(n, "New") && len(n) > 3 && unicode.IsUpper(rune(n[3]))
}

func baseIdent(e ast.Expr) *ast.Ident {
	switch x := e.(type) {
	case *ast.Ident:
		return x
	case *ast.SelectorExpr:
		return x.Sel
	case *ast.IndexExpr:
		return baseIdent(x.X)
	case *ast.IndexListExpr:
		return baseIdent(x.X)
	case *ast.ParenExpr:
		return baseIdent(x.X)
	}
	return nil
}

func main() {
	root := flag.String("root", ".", "module root, rewritten in place")
	targetsFlag := flag.String("targets", "", "comma separated pkgpath.Type (pkgpath relative to module)")
	mode := flag.String("mode", "rewrite", "rewrite | fix")
	planFile := flag.String("plan", "", "plan json written by rewrite and read by fix")
	flag.Parse()
	l, units, err := load(*root)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
	src := map[string][]byte{}
	read := func(fn string) []byte {
		if b, ok := src[fn]; ok {
			return b
		}
		b, _ := os.ReadFile(fn)
		src[fn] = b
		return b
	}
	pos := func(p token.Pos) (string, int) {
		pp := l.fset.Position(p)
		return pp.Filename, pp.Offset
	}
	text := func(a, b token.Pos) string {
		fn, s := pos(a)
		_, e := pos(b)
		return string(read(fn)[s:e])
	}
	var edits []edit
	add := func(a, b token.Pos, t string) {
		fn, s := pos(a)
		_, e := pos(b)
		edits = append(edits, edit{fn, s, e, t})
	}
	if *mode == "errors" {
		for _, u := range units {
			for _, e := range u.errs {
				fmt.Println(e)
			}
		}
		return
	}
	if *mode == "fix" {
		var pl plan
		b, err := os.ReadFile(*planFile)
		if err != nil || json.Unmarshal(b, &pl) != nil {
			fmt.Fprintln(os.Stderr, "bad plan")
			os.Exit(2)
		}
		for _, u := range units {
			if u.xtest {
				continue
			}
			for _, f := range u.files {
				ast.Inspect(f, func(n ast.Node) bool {
					se, ok := n.(*ast.SelectorExpr)
					if !ok || u.info.Selections[se] != nil {
						return true
					}
					if _, isPkg := u.info.Uses[baseIdent(se.X)].(*types.PkgName); isPkg {
						return true
					}
					tv, ok := u.info.Types[se.X]
					if !ok {
						return true
					}
					t := tv.Type
					if p, ok := t.(*types.Pointer); ok {
						t = p.Elem()
					}
					nt, ok := types.Unalias(t).(*types.Named)
					if !ok || nt.Obj().Pkg() == nil || nt.Obj().Pkg().Path() != u.owner {
						return true
					}
					impl, ok := pl.Targets[nt.Obj().Pkg().Path()+"."+nt.Obj().Name()]
					if !ok {
						return true
					}
					targs := ""
					if ta := nt.TypeArgs(); ta != nil && ta.Len() > 0 {
						var parts []string
						for i := 0; i < ta.Len(); i++ {
							parts = append(parts, types.TypeString(ta.At(i), func(p *types.Package) string {
								if p == u.pkg {
									return ""
								}
								return p.Name()
							}))
						}
						targs = "[" + strings.Join(parts, ", ") + "]"
					}
					x := text(se.X.Pos(), se.X.End())
					switch se.X.(type) {
					case *ast.Ident, *ast.SelectorExpr, *ast.CallExpr, *ast.IndexExpr:
					default:
						x = "(" + x + ")"
					}
					add(se.X.Pos(), se.X.End(), x+".(*"+impl+targs+")")
					return true
				})
			}
		}
		apply(edits, read)
		fmt.Fprintf(os.Stderr, "fix: %d edits\n", len(dedupe(edits)))
		return
	}

	targets := map[string]bool{}
	for _, t := range strings.Split(*targetsFlag, ",") {
		if t = strings.TrimSpace(t); t != "" {
			targets[l.module+"/"+t] = true
		}
	}
	isTarget := func(obj types.Object) (string, bool) {
		tn, ok := obj.(*types.TypeName)
		if !ok || tn.Pkg() == nil || tn.Parent() != tn.Pkg().Scope() {
			return "", false
		}
		k := tn.Pkg().Path() + "." + tn.Name()
		return k, targets[k]
	}
	ownerUnit := map[string]*unit{}
	for _, u := range units {
		if !u.xtest {
			ownerUnit[u.owner] = u
		}
	}
	impl := map[string]string{}
	for k := range targets {
		i := strings.LastIndex(k, ".")
		pkgPath, name := k[:i], k[i+1:]
		u := ownerUnit[pkgPath]
		if u == nil || u.pkg == nil || u.pkg.Scope().Lookup(name) == nil {
			fmt.Fprintf(os.Stderr, "target not found: %s\n", k)
			os.Exit(2)
		}
		var uses []token.Pos
		for id, obj := range u.info.Uses {
			if kk, ok := isTarget(obj); ok && kk == k {
				uses = append(uses, id.Pos())
			}
		}
		for _, cand := range []string{lowerFirst(name), lowerFirst(name) + "Impl", "default" + name} {
			clash := u.pkg.Scope().Lookup(cand) != nil
			for _, p := range uses {
				if clash {
					break
				}
				for s := u.pkg.Scope().Innermost(p); s != nil; s = s.Parent() {
					if s.Lookup(cand) != nil {
						clash = true
					}
				}
			}
			for _, sc := range u.info.Scopes {
				if sc.Lookup(cand) != nil {
					clash = true
				}
			}
			for _, v := range impl {
				if v == cand {
					clash = true
				}
			}
			if !clash {
				impl[k] = cand
				break
			}
		}
		if impl[k] == "" {
			fmt.Fprintf(os.Stderr, "no free name for %s\n", k)
			os.Exit(2)
		}
	}
	var renameEdits []edit
	keep := map[*ast.Ident]bool{}
	for _, u := range units {
		for _, f := range u.files {
			ctorStars := map[*ast.StarExpr]bool{}
			var bare []ast.Expr
			for _, d := range f.Decls {
				fd, ok := d.(*ast.FuncDecl)
				if !ok || fd.Recv != nil || !isCtorName(fd.Name.Name) || fd.Type.Results == nil || len(fd.Type.Results.List) == 0 {
					continue
				}
				if s, ok := fd.Type.Results.List[0].Type.(*ast.StarExpr); ok {
					ctorStars[s] = true
				} else {
					bare = append(bare, fd.Type.Results.List[0].Type)
				}
			}
			isTest := strings.HasSuffix(l.fset.Position(f.Pos()).Filename, "_test.go")
			ast.Inspect(f, func(n ast.Node) bool {
				if st, ok := n.(*ast.StructType); ok {
					for _, fl := range st.Fields.List {
						if s, ok := fl.Type.(*ast.StarExpr); ok {
							ctorStars[s] = true
						} else {
							bare = append(bare, fl.Type)
						}
					}
				}
				return true
			})
			for _, e := range bare {
				if id := baseIdent(e); id != nil {
					if k, ok := isTarget(u.info.Uses[id]); ok && !u.xtest && k[:strings.LastIndex(k, ".")] == u.owner {
						keep[id] = true
					}
				}
			}
			ast.Inspect(f, func(n ast.Node) bool {
				s, ok := n.(*ast.StarExpr)
				if !ok {
					return true
				}
				id := baseIdent(s.X)
				if id == nil {
					return true
				}
				k, ok := isTarget(u.info.Uses[id])
				if !ok {
					return true
				}
				own := !u.xtest && k[:strings.LastIndex(k, ".")] == u.owner
				if !own || ctorStars[s] || isTest {
					add(s.Star, s.Star+1, "")
					if own {
						keep[id] = true
					}
				}
				return true
			})
		}
	}
	for _, u := range units {
		if u.xtest {
			continue
		}
		for _, m := range []map[*ast.Ident]types.Object{u.info.Uses, u.info.Defs} {
			for id, obj := range m {
				k, ok := isTarget(obj)
				if !ok || obj.Pkg().Path() != u.owner || keep[id] {
					continue
				}
				fn, s := pos(id.Pos())
				e := edit{fn, s, s + len(id.Name), impl[k]}
				edits = append(edits, e)
				renameEdits = append(renameEdits, e)
			}
		}
	}
	withRenames := func(a, b token.Pos) string {
		fn, s := pos(a)
		_, e := pos(b)
		var in []edit
		for _, r := range dedupe(renameEdits) {
			if r.file == fn && r.start >= s && r.end <= e {
				in = append(in, r)
			}
		}
		sort.Slice(in, func(i, j int) bool { return in[i].start > in[j].start })
		b2 := append([]byte{}, read(fn)[s:e]...)
		for _, r := range in {
			b2 = append(b2[:r.start-s], append([]byte(r.text), b2[r.end-s:]...)...)
		}
		return string(b2)
	}
	report := map[string]any{}
	for k := range targets {
		i := strings.LastIndex(k, ".")
		pkgPath, name := k[:i], k[i+1:]
		u := ownerUnit[pkgPath]
		var methods []string
		var spec *ast.TypeSpec
		var gd *ast.GenDecl
		for _, f := range u.files {
			if strings.HasSuffix(l.fset.Position(f.Pos()).Filename, "_test.go") {
				continue
			}
			for _, d := range f.Decls {
				switch d := d.(type) {
				case *ast.GenDecl:
					for _, sp := range d.Specs {
						if ts, ok := sp.(*ast.TypeSpec); ok && ts.Name.Name == name {
							spec, gd = ts, d
						}
					}
				case *ast.FuncDecl:
					if d.Recv == nil || len(d.Recv.List) == 0 || !d.Name.IsExported() {
						continue
					}
					rt := d.Recv.List[0].Type
					if s, ok := rt.(*ast.StarExpr); ok {
						rt = s.X
					}
					id := baseIdent(rt)
					if id == nil {
						continue
					}
					if kk, ok := isTarget(u.info.Uses[id]); !ok || kk != k {
						continue
					}
					m := ""
					if d.Doc != nil {
						for _, c := range d.Doc.List {
							m += "\t" + c.Text + "\n"
						}
					}
					fn, off := pos(d.Pos())
					methods = append(methods, fmt.Sprintf("%s\x00%08d%s\t%s\n", fn, off, m, withRenames(d.Name.Pos(), d.Type.End())))
				}
			}
		}
		sort.Strings(methods)
		var body strings.Builder
		for _, m := range methods {
			body.WriteString(m[strings.Index(m, "\x00")+9:])
		}
		tparams := ""
		if spec.TypeParams != nil {
			tparams = withRenames(spec.TypeParams.Opening, spec.TypeParams.Closing+1)
		}
		doc := spec.Doc
		lead := ""
		at := spec.Pos()
		if !gd.Lparen.IsValid() {
			doc = gd.Doc
			lead = "type "
			at = gd.Pos()
		}
		var sb strings.Builder
		if doc != nil {
			for _, c := range doc.List {
				sb.WriteString(c.Text + "\n")
			}
			add(doc.Pos(), doc.End()+1, "")
			at = doc.Pos()
		}
		sb.WriteString(lead + name + tparams + " interface {\n" + body.String() + "}\n\n")
		decl := sb.String()
		add(at, at, decl)
		report[k] = map[string]any{"impl": impl[k], "methods": len(methods)}
	}
	if *planFile != "" {
		b, _ := json.MarshalIndent(plan{Targets: impl}, "", " ")
		os.WriteFile(*planFile, b, 0o644)
	}
	n := apply(edits, read)
	b, _ := json.MarshalIndent(report, "", " ")
	fmt.Println(string(b))
	fmt.Fprintf(os.Stderr, "rewrite: %d targets, %d edits\n", len(targets), n)
}

func dedupe(es []edit) []edit {
	seen := map[edit]bool{}
	var out []edit
	for _, e := range es {
		if !seen[e] {
			seen[e] = true
			out = append(out, e)
		}
	}
	return out
}

func apply(es []edit, read func(string) []byte) int {
	es = dedupe(es)
	byFile := map[string][]edit{}
	for _, e := range es {
		byFile[e.file] = append(byFile[e.file], e)
	}
	for fn, list := range byFile {
		sort.SliceStable(list, func(i, j int) bool {
			if list[i].start != list[j].start {
				return list[i].start > list[j].start
			}
			return list[i].end > list[j].end
		})
		b := append([]byte{}, read(fn)...)
		for i, e := range list {
			if i > 0 && e.end > list[i-1].start && !(e.start == e.end && e.start == list[i-1].start) {
				fmt.Fprintf(os.Stderr, "overlap %s %d-%d\n", fn, e.start, e.end)
				continue
			}
			b = append(b[:e.start], append([]byte(e.text), b[e.end:]...)...)
		}
		os.WriteFile(fn, b, 0o644)
	}
	return len(es)
}
