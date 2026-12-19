"""Checklist 3.1c: automatic import check of the W1 hidden tests.

usage: python3 -I -B check_imports.py [<hidden-tests dir>]   (default: the folder above tools/)
Exit 0 when every import is allowed, 1 otherwise. Prints one JSON report on stdout.

Rule (hard-coded, review 3.1a brief): code under test may be reached only through
  - the files that define buildShared, buildApi, buildWorker at step 0, and createApp:
    @/config/services.shared.js, @/config/services.api.js, @/config/services.worker.js, @/app.js
    (and the same files written as relative paths into src/);
  - nothing else under src/ (alias "@/", or any relative path that leaves test/hidden and reaches src/).
Other allowed imports: node built-ins (node:*), the test framework and DB driver and libraries listed in
ALLOWED_PACKAGES, and the hidden tests' own tools (../tools/*.ts, ./*.ts inside tools/).
Every static import, export-from, dynamic import(...) with a string literal, require(...) and
jest.unstable_mockModule / jest.mock first argument is checked. A dynamic import whose argument is not a
string literal is reported as unresolvable (fails).
"""
import json
import re
import sys
from pathlib import Path

HT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent

SRC_WHITELIST = {
    "@/config/services.shared.js",
    "@/config/services.api.js",
    "@/config/services.worker.js",
    "@/app.js",
}
ALLOWED_PACKAGES = {"@jest/globals", "mongodb", "jsonwebtoken"}
# Modules that may be mocked (not imported) because jest ESM cannot load them; listed with the reason.
ALLOWED_MOCKS = {"isomorphic-dompurify": "loads jsdom, which jest ESM cannot load on Node < 24.9 (tools/instance.ts)"}

PATTERNS = [
    ("static", re.compile(r"""^\s*import\s+(?:type\s+)?(?:[^'";]*?\s+from\s+)?['"]([^'"]+)['"]""", re.M)),
    ("export-from", re.compile(r"""^\s*export\s+[^'";]*?\s+from\s+['"]([^'"]+)['"]""", re.M)),
    ("dynamic", re.compile(r"""\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)""")),
    ("require", re.compile(r"""\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)""")),
    ("mock", re.compile(r"""\bjest\s*\.\s*(?:unstable_mockModule|mock|doMock)\s*\(\s*['"]([^'"]+)['"]""")),
]
DYNAMIC_ANY = re.compile(r"""\bimport\s*\(\s*(?!['"])""")
REQUIRE_ANY = re.compile(r"""\brequire\s*\(\s*(?!['"])""")


def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"(?m)(^|[^:'\"])//.*$", r"\1", text)


def classify(spec, kind, file):
    if kind == "mock":
        return ("ok", ALLOWED_MOCKS[spec]) if spec in ALLOWED_MOCKS else ("bad", "mocked module not in ALLOWED_MOCKS")
    if spec.startswith("node:"):
        return "ok", "node built-in"
    if spec.startswith("@/"):
        return ("ok", "assembly whitelist") if spec in SRC_WHITELIST else ("bad", "src/ module outside the whitelist")
    if spec.startswith("."):
        # Test files are copied to server/test/hidden/{step-NN,tools}/ at run time; resolve against that layout.
        rel_dir = file.parent.relative_to(HT)
        target = (Path("/server/test/hidden") / rel_dir / spec).resolve()
        t = str(target)
        if t.startswith("/server/test/hidden/tools/") or t.startswith("/server/test/hidden/step-"):
            return "ok", "hidden-test tool or file"
        if t.startswith("/server/src/"):
            alias = "@/" + t[len("/server/src/"):]
            return ("ok", "assembly whitelist (relative)") if alias in SRC_WHITELIST else ("bad", "src/ module outside the whitelist (relative)")
        return "bad", "relative import outside test/hidden"
    root = spec.split("/")[0] if not spec.startswith("@") else "/".join(spec.split("/")[:2])
    return ("ok", "allowed package") if root in ALLOWED_PACKAGES else ("bad", "package not in ALLOWED_PACKAGES")


def main():
    files = sorted(list(HT.glob("step-*/*.ts")) + list(HT.glob("tools/*.ts")))
    report = {"dir": str(HT), "whitelist": sorted(SRC_WHITELIST), "allowedPackages": sorted(ALLOWED_PACKAGES),
              "allowedMocks": ALLOWED_MOCKS, "files": len(files), "imports": 0, "violations": []}
    for f in files:
        text = strip_comments(f.read_text())
        for kind, pat in PATTERNS:
            for m in pat.finditer(text):
                report["imports"] += 1
                verdict, why = classify(m.group(1), kind, f)
                if verdict == "bad":
                    report["violations"].append({"file": str(f.relative_to(HT)), "kind": kind, "spec": m.group(1), "why": why})
        for pat, kind in ((DYNAMIC_ANY, "dynamic"), (REQUIRE_ANY, "require")):
            for m in pat.finditer(text):
                line = text[: m.start()].count("\n") + 1
                report["violations"].append({"file": str(f.relative_to(HT)), "kind": kind, "spec": None, "line": line, "why": "argument is not a string literal"})
    report["ok"] = not report["violations"]
    print(json.dumps(report, indent=1, ensure_ascii=False))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
