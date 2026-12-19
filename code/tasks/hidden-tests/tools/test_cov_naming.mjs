// Runs the shared naming cases (checker-v7/naming_cases_v3.json, COVERAGE_FORMAT version 3) against cov_naming.mjs.
// usage: node test_cov_naming.mjs <naming_cases_v3.json> <node_modules dir with typescript> [<out json>]
// A case passes when the list of {name, startLine} of the outermost function units equals "expected" exactly.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { makeNaming } from "./cov_naming.mjs";

const [casesPath, deps, outPath] = process.argv.slice(2);
const ts = createRequire(path.join(deps, "_t.cjs"))("typescript");
const { listFunctions } = makeNaming(ts);
const doc = JSON.parse(fs.readFileSync(casesPath, "utf8"));
const rows = doc.cases.map((c) => {
	const sf = ts.createSourceFile(c.file, c.lines.join("\n") + "\n", ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
	const got = listFunctions(sf, c.file).registered.map((e) => ({ name: e.name, startLine: e.startLine }));
	const ok = JSON.stringify(got) === JSON.stringify(c.expected.map((e) => ({ name: e.name, startLine: e.startLine })));
	return { id: c.id, ok, ...(ok ? {} : { got, expected: c.expected }) };
});
const res = { cases: casesPath, typescript: ts.version, total: rows.length, passed: rows.filter((r) => r.ok).length, failed: rows.filter((r) => !r.ok), ok: rows.every((r) => r.ok) };
if (outPath) fs.writeFileSync(outPath, JSON.stringify(res, null, 1) + "\n");
console.log(JSON.stringify(res, null, 1));
process.exit(res.ok ? 0 : 1);
