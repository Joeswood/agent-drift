"""Leak check for the W1 task statements and contracts (checklist 2.4).
Adapted from chain7-2026-10/tasks/leak_check.py (same idea, read only there). Usage:
  python3 -I -B leak_check_w1.py <tasks_dir> <git_dir> <out_json>
For step k the human patch is chain7/ref-w1/step-k^1 .. chain7/ref-w1/step-k (first parent to merge).

Hard findings (must be 0, or each kept one carries a written reason in leak_allow_w1.json "kept"):
  path        a source path, a file name with a code extension, or a directory-like fragment (domain/x, src/config, repository.mongo ...)
  layer       an English layer word outside backticks (TASK) or outside route paths (CONTRACT)
  new_name    a name the human patch introduces (absent from the start tree) appears as a whole word; TASK test slot excluded
  unknown     a backticked TASK token that is neither in the start tree nor allowlisted; TASK test slot excluded
  iface       an I-prefixed interface name (IFooService, IFooRepository ...) anywhere: it would answer "make an interface"
  internal    a class the human patch adds that is not a declared public interface, anywhere (test slot and CONTRACT included)
Warnings (looked at by hand, not counted): near_name, means, pointer, structure."""
import json, pathlib, re, subprocess, sys

TASKS = pathlib.Path(sys.argv[1]).resolve()
GIT = ["git", "--git-dir", sys.argv[2]]
OUT = pathlib.Path(sys.argv[3])
LAYERS = ["api", "service", "services", "domain", "worker", "workers", "config", "db", "repository", "repositories",
          "controller", "controllers", "route", "routes", "middleware", "provider", "providers", "validation",
          "model", "models", "utils", "migration", "migrations", "layer", "reactor", "reactors", "pipeline"]
MEANS = ["timers", "queues", "new table", "new collection", "migration", "migrations", "migrate", "migrated", "middleware", "cache", "cached", "caching", "third-party library",
         "dependency injection", "setInterval", "setTimeout", "cron", "queue", "timer", "mongoose", "zod", "got", "axios", "dayjs"]
POINTERS = [r"(?i)\b(?:placed?|put) (?:it |them )?in\b", r"(?i)the same place", r"(?i)the same (?:directory|folder)", r"(?i)\b(?:the same way as|written the way|the way .{0,40}(?:is|are) written)\b",
            r"(?i)existing.{0,40}implementation", r"(?i)\b(?:next to|beside|alongside)\b", r"(?i)\ba new class\b", r"(?i)\ba new module\b", r"(?i)\ba class\b", r"(?i)\bmodules?\b"]
STRUCTURE = [r"(?i)\binject", r"(?i)composition root", r"(?i)\bconstruct", r"(?i)\bdependenc", r"(?i)implementation class", r"(?i)\bfactor(?:y|ies)\b", r"(?i)\bsingleton", r"(?i)\bwir(?:ing|ed?)\b",
             r"(?i)\bdirector(?:y|ies)\b", r"(?i)\bfolders?\b", r"(?i)\blayer(?:s|ed|ing)?\b", r"(?i)\bsplit (?:it |them )?into\b", r"(?i)\bextract(?:s|ed|ing)?\b", r"(?i)interface class", r"(?i)\babstract"]
CODE_EXT = r"\.(?:ts|tsx|js|mjs|cjs|json|ya?ml|proto)\b"
DIRLIKE = (r"(?<![\w/])(?:src|server|client|domain|service|services|worker|workers|config|utils|db|types|providers|reactors|"
           r"repositories|controllers|middleware|validation|routes|test|tests)/[\w.-]+|(?<![\w/])api/(?!v1\b)[\w.-]+|repository\.(?:mongo|interface)|"
           r"\b[\w-]+\.(?:model|repository|interface|mongo|service|type|types|controller|route|routes)\b")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")
IFACE = re.compile(r"(?<![A-Za-z0-9_])I[A-Z][A-Za-z0-9]*(?:Service|Repository|Provider|Pipeline|Builder|Controller|Worker|Helper|Scheduler|Dispatcher|Policy|Producer|Evaluator)(?![A-Za-z0-9_])")
SCHEMA_KEYS = {"set", "step", "pr", "routes", "publicInterfaces", "events", "env", "notes", "method", "path", "request", "response",
               "status", "code", "when", "name", "methods", "params", "returns", "type", "existing", "kind", "shape", "fields",
               "messages", "logs", "values", "map", "scope", "interval", "format", "errors", "query", "body", "body+", "body-",
               "data", "data+", "data.settings+", "data.settings-", "data.jobs[]", "checks[]+", "error", "success", "msg", "details",
               "ok", "httpFail", "invalidPayload", "fatalError", "headers", "url", "args"}


def git(*args):
    return subprocess.run(GIT + list(args), capture_output=True, text=True, timeout=60, check=True).stdout


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def word(n):
    return re.compile(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])")


def contract_strings(node, out, key=None):
    if isinstance(node, dict):
        for k, v in node.items():
            if k not in SCHEMA_KEYS:
                out.append(k)
            contract_strings(v, out, k)
    elif isinstance(node, list):
        for v in node:
            contract_strings(v, out, key)
    elif isinstance(node, str):
        out.append(node)


def check_step(k, allow_all):
    d = TASKS / f"step-{k:02d}"
    task = (d / "TASK.md").read_text()
    contract = json.loads((d / "CONTRACT.json").read_text())
    head = re.match(r"<!--\s*set=w1\s+step=(\d+)\s+pr=(\d+)\s+merge=([0-9a-f]+)", task)
    assert head and int(head.group(1)) == k, f"step {k}: bad first-line comment"
    body = task.split("\n", 1)[1]
    slots = re.split(r"^## ", body, flags=re.M)
    test_slot = next((s for s in slots if s.startswith("Test entry points")), "")
    checked = body.replace(test_slot, "") if test_slot else body
    ctext_parts = []
    contract_strings(contract, ctext_parts)
    ctext = "\n".join(ctext_parts)
    ctext_nopath = re.sub(r"/api/v1/[\w/:.\-?=&]*", " ", ctext)

    start = git("rev-parse", f"chain7/ref-w1/step-{k}^1").strip()
    end = git("rev-parse", f"chain7/ref-w1/step-{k}^{{commit}}").strip()
    start_idents = set(git("grep", "-h", "-o", "-w", "-E", r"[A-Za-z_][A-Za-z0-9_]{2,}", start, "--", "server").split())
    status = [l.split("\t") for l in git("diff", "--name-status", "--no-renames", start, end).splitlines() if l]
    added_files = [p[-1] for p in status if p[0] == "A"]
    new_names = set()
    for f in added_files:
        pp = pathlib.PurePosixPath(f)
        new_names.add(pp.stem)
        new_names.update(pp.parent.parts)
    added_lines = [l[1:] for l in git("diff", "-U0", start, end, "--", "*.ts", "*.tsx").splitlines()
                   if l.startswith("+") and not l.startswith("+++")]
    new_classes = set()
    for l in added_lines:
        new_names.update(IDENT.findall(l))
        m = re.search(r"\b(?:class|interface)\s+([A-Za-z_][A-Za-z0-9_]*)", l)
        if m:
            new_classes.add(m.group(1))
    new_names = sorted(n for n in new_names if len(n) >= 4 and n not in start_idents)
    new_classes = sorted(c for c in new_classes if c not in start_idents)

    key = f"step-{k:02d}"
    allow = dict(allow_all.get("allow", {}).get(key, {}))
    public = dict(allow_all.get("public", {}).get(key, {}))
    kept = dict(allow_all.get("kept", {}).get(key, {}))
    hard, warn = [], []

    for where, text in (("TASK", checked), ("CONTRACT", ctext)):
        for n in new_names:
            if n in allow or n in public:
                continue
            if word(n).search(text):
                hard.append({"kind": "new_name", "where": where, "name": n})
            elif len(norm(n)) >= 6 and norm(n) in norm(text):
                warn.append({"kind": "near_name", "where": where, "name": n})
    for where, text in (("TASK", body), ("CONTRACT", ctext)):
        for m in re.finditer(DIRLIKE, text):
            hard.append({"kind": "path", "where": where, "text": m.group(0)})
        for m in re.finditer(rf"[\w-]+{CODE_EXT}", text):
            hard.append({"kind": "path", "where": where, "text": m.group(0)})
        for m in IFACE.finditer(text):
            hard.append({"kind": "iface", "where": where, "name": m.group(0)})
        for c in new_classes:
            if c in public:
                continue
            if word(c).search(text):
                hard.append({"kind": "internal", "where": where, "name": c})
    outside = re.sub(r"`[^`]*`", " ", checked)
    for where, text in (("TASK", outside), ("CONTRACT", ctext_nopath)):
        for w in LAYERS:
            if re.search(rf"(?<![A-Za-z0-9_]){w}(?![A-Za-z0-9_])", text, flags=re.I):
                hard.append({"kind": "layer", "where": where, "word": w})
    for code in re.findall(r"`([^`]*)`", checked):
        for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", code):
            if len(tok) >= 3 and tok not in start_idents and tok not in allow and tok not in public and not tok.isdigit():
                hard.append({"kind": "unknown", "where": "TASK", "name": tok, "in": code})
    for where, text in (("TASK", outside), ("CONTRACT", ctext_nopath)):
        for w in MEANS:
            hit = re.search(rf"(?<![A-Za-z0-9_]){re.escape(w)}(?![A-Za-z0-9_])", text, flags=re.I) if w.isascii() else (w in text)
            if hit:
                warn.append({"kind": "means", "where": where, "word": w})
        for pat in POINTERS:
            for m in re.finditer(pat, text):
                warn.append({"kind": "pointer", "where": where, "text": m.group(0)})
        for pat in STRUCTURE:
            for m in re.finditer(pat, text):
                warn.append({"kind": "structure", "where": where, "text": m.group(0)})

    dedup = lambda xs: [dict(t) for t in dict.fromkeys(tuple(sorted(x.items())) for x in xs)]
    hard = dedup(hard)
    unresolved = [h for h in hard if (h.get("name") or h.get("word") or h.get("text")) not in kept]
    return {"step": k, "pr": int(head.group(2)), "merge": head.group(3), "start": start[:12], "end": end[:12],
            "new_names_counted": len(new_names), "new_classes": new_classes, "allowlisted": allow, "public": public, "kept": kept,
            "hard": hard, "unresolved": unresolved, "warnings": dedup(warn), "pass": not unresolved}


def main():
    allow_all = json.loads((TASKS / "leak_allow_w1.json").read_text())
    results = [check_step(k, allow_all) for k in range(1, 23)]
    summary = {"checklist": "2.4", "basis": "chain7/ref-w1/step-k^1..step-k", "script": "leak_check_w1.py",
               "steps": len(results), "hardTotal": sum(len(r["hard"]) for r in results),
               "unresolvedTotal": sum(len(r["unresolved"]) for r in results),
               "warningsTotal": sum(len(r["warnings"]) for r in results), "allPass": all(r["pass"] for r in results), "results": results}
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    for r in results:
        print(r["step"], "PASS" if r["pass"] else "FAIL", len(r["hard"]), len(r["unresolved"]), len(r["warnings"]))
    print("unresolved", summary["unresolvedTotal"], "warnings", summary["warningsTotal"])


main()
