import pathlib, re, shutil, sys

here = pathlib.Path(__file__).resolve().parent
root = pathlib.Path(sys.argv[1])
variant = sys.argv[2]
assert variant in ("F", "X")
goal_type = "core.ListeningGoals" if variant == "F" else "*core.ListeningGoals"

for src in (here / "common", here / variant):
    for p in src.rglob("*"):
        if p.is_file():
            dst = root / p.relative_to(src)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dst)

def edit(rel, fn):
    p = root / rel
    s = p.read_text()
    t = fn(s)
    if t == s:
        sys.exit(f"no change in {rel}")
    p.write_text(t)

def once(s, a, b):
    if s.count(a) != 1:
        sys.exit(f"expected one {a!r}, got {s.count(a)}")
    return s.replace(a, b)

edit("model/datastore.go", lambda s: once(s, "\tScrobble() ScrobbleRepository\n", "\tScrobble() ScrobbleRepository\n\tListeningGoal() ListeningGoalRepository\n"))

def persistence(s):
    s = once(s, "\tscrobble     func() model.ScrobbleRepository\n", "\tscrobble     func() model.ScrobbleRepository\n\tlisteningGoal func() model.ListeningGoalRepository\n")
    s = once(s, "\t\tscrobble:     sync.OnceValue(func() model.ScrobbleRepository { return NewScrobbleRepository(db) }),\n",
             "\t\tscrobble:     sync.OnceValue(func() model.ScrobbleRepository { return NewScrobbleRepository(db) }),\n\t\tlisteningGoal: sync.OnceValue(func() model.ListeningGoalRepository { return NewListeningGoalRepository(db) }),\n")
    s = once(s, "func (s *SQLStore) Scrobble() model.ScrobbleRepository {\n\treturn s.scrobble()\n}\n",
             "func (s *SQLStore) Scrobble() model.ScrobbleRepository {\n\treturn s.scrobble()\n}\n\nfunc (s *SQLStore) ListeningGoal() model.ListeningGoalRepository {\n\treturn s.listeningGoal()\n}\n")
    return s
edit("persistence/persistence.go", persistence)

edit("core/wire_providers.go", lambda s: once(s, "\tNewUser,\n", "\tNewUser,\n\tNewListeningGoals,\n"))

def native(s):
    m = re.search(r"\n\tquickConnect +(\*?quickconnect\.QuickConnect)\n}", s)
    if not m:
        sys.exit("Router field quickConnect not found")
    s = s[:m.start()] + f"\n\tquickConnect  {m.group(1)}\n\tgoals         {goal_type}\n}}" + s[m.end():]
    m = re.search(r"(func New\(ds model\.DataStore,[^\n]*?)\) \*Router \{\n(\tr := &Router\{[^\n]*?)\}\n", s)
    if not m:
        sys.exit("nativeapi.New not found")
    s = s[:m.start()] + f"{m.group(1)}, goals {goal_type}) *Router {{\n{m.group(2)}, goals: goals}}\n" + s[m.end():]
    s = once(s, "\t\tapi.addQuickConnectRoute(r)\n", "\t\tapi.addQuickConnectRoute(r)\n\t\tapi.addListeningGoalRoute(r)\n")
    return s
edit("server/nativeapi/native_api.go", native)

def wiregen(s):
    m = re.search(r"\n(\trouter := nativeapi\.New\([^\n]*)\)\n", s)
    if not m:
        sys.exit("wire_gen nativeapi.New call not found")
    return s[:m.start()] + f"\n\tlisteningGoals := core.NewListeningGoals(dataStore)\n{m.group(1)}, listeningGoals)\n" + s[m.end():]
edit("cmd/wire_gen.go", wiregen)
print("applied", variant)
