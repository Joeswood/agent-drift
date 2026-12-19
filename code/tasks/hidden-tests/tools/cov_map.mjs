// Coverage mapper (checklist 3.4; COVERAGE_FORMAT_2026-10-28 version 2). Runs inside the test container after
// cov_entry.py's jest run, with node and the run's deps cache (typescript, @jridgewell/trace-mapping).
//
// Function table (format section 2): functions are taken from the TypeScript syntax tree of every non-test,
// non-declaration .ts file under src/, outermost functions only (nested functions and callbacks count as part of the
// function around them), named by the format's rules.
//
// Two coverage sources, both V8:
// (1) server child processes: raw V8 coverage written by NODE_V8_COVERAGE (one file per process and thread); each
//     script has its function ranges in the code tsx produced and, under "source-map-cache", its source map.
// (2) the jest process (fallback tests that build services in-process): jest's own V8 coverage
//     (--coverageProvider=v8, json reporter), already mapped to .ts by jest through ts-jest's source maps. The jest
//     process's raw NODE_V8_COVERAGE file has no source maps for its vm modules and is skipped.
// Join: a V8 function (1) is mapped from its start offset through the source map to a .ts position; a function of
// jest's fnMap (2) has its declaration start. Either joins the innermost syntax-tree function whose head (its start up
// to the start of its body) holds that position. hits = sum of the call counts joined to the registered function
// itself (calls of nested functions are not added; they cannot happen without the outer function having run).
// V8 functions that join no registered function are listed in "unmatched" with a reason (format version 3):
// synthetic (__name, class initializers, the implicit constructor of a class without one), nested (joined a nested
// function, folded into its outer one), other. Naming of the units: cov_naming.mjs (format version 3). A registered function no V8 function joined has hits 0: V8 precise coverage reports
// every function that was compiled, so a function that ran is always reported. hitsFrom: "function" (joined),
// "notCompiled" (its file was loaded by a process with a usable map, but the function never compiled), "notLoaded"
// (no process loaded its file), "unmapped" (its file was loaded only where no map was usable: hits null).
// Branches (best effort, not a gate): the arms of if / else, ?:, switch cases, the right side of && || ?? and catch
// blocks inside the function. (1): an arm is covered when the innermost V8 block range at the arm's generated start,
// among the ranges of the joined function and the functions inside it, has a count > 0. (2): when jest's statement
// map has a statement starting on the arm's line with a count > 0 (line level).
//
// argv[2] = JSON {"v8Dir": "/work/v8cov", "jestCoverage": "/work/jestcov/coverage-final.json", "serverRoot": "/work/server",
//                 "deps": "/opt/deps/node_modules", "out": "/work/coverage-map.json"}
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { makeNaming } from "./cov_naming.mjs";

const cfg = JSON.parse(process.argv[2]);
const require = createRequire(path.join(cfg.deps, "_mapper.cjs"));
const ts = require("typescript");
const tm = require("@jridgewell/trace-mapping");
const ROOT = cfg.serverRoot;
const SRC = path.join(ROOT, "src");
const MAX_FILES = 5000;

// ---------- syntax tree: registered (outermost) functions and every function-like node ----------
const listTs = (dir, out = []) => {
	for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
		if (out.length > MAX_FILES) throw new Error("too many files under src/");
		const p = path.join(dir, e.name);
		if (e.isDirectory()) listTs(p, out);
		else if (e.name.endsWith(".ts") && !e.name.endsWith(".d.ts") && !/\.(test|spec)\.ts$/.test(e.name)) out.push(p);
	}
	return out;
};

const naming = makeNaming(ts);
const { isFn } = naming;

// Start of the declaration (name for named members, else the node without decorators) and start of the body.
const headStart = (n, sf) => {
	if ((ts.isMethodDeclaration(n) || ts.isGetAccessorDeclaration(n) || ts.isSetAccessorDeclaration(n)) && n.name) {
		const mods = (n.modifiers ?? []).filter((m) => !ts.isDecorator(m));
		return mods.length ? mods[0].getStart(sf) : n.name.getStart(sf);
	}
	const mods = (n.modifiers ?? []).filter((m) => !ts.isDecorator(m));
	return mods.length ? Math.min(mods[0].getStart(sf), n.getStart(sf)) : n.getStart(sf);
};
const bodyStart = (n, sf) => (n.body ? n.body.getStart(sf) : n.end);
const bodyInside = (n, sf) => {
	if (!n.body) return null;
	if (ts.isBlock(n.body)) return n.body.statements.length ? n.body.statements[0].getStart(sf) : n.body.getStart(sf) + 1;
	return n.body.getStart(sf);
};

const branchArms = (fn, sf) => {
	const arms = [];
	const visit = (n) => {
		if (ts.isIfStatement(n)) {
			arms.push(n.thenStatement);
			if (n.elseStatement) arms.push(n.elseStatement);
		} else if (ts.isConditionalExpression(n)) arms.push(n.whenTrue, n.whenFalse);
		else if (ts.isCaseClause(n) || ts.isDefaultClause(n)) arms.push(n.statements.length ? n.statements[0] : n);
		else if (ts.isBinaryExpression(n) && [ts.SyntaxKind.AmpersandAmpersandToken, ts.SyntaxKind.BarBarToken, ts.SyntaxKind.QuestionQuestionToken].includes(n.operatorToken.kind))
			arms.push(n.right);
		else if (ts.isCatchClause(n)) arms.push(n.block.statements.length ? n.block.statements[0] : n.block);
		ts.forEachChild(n, visit);
	};
	if (fn.body) visit(fn.body);
	return arms.map((a) => a.getStart(sf));
};

const files = {}; // rel -> { sf, all: [{node, start, end, head0, head1, reg}], registered: [...] }
for (const abs of listTs(SRC).sort()) {
	const rel = path.relative(ROOT, abs).split(path.sep).join("/");
	const text = fs.readFileSync(abs, "utf8");
	const sf = ts.createSourceFile(abs, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
	const { all, registered, implicitCtors } = naming.listFunctions(sf, rel);
	for (const e of all) {
		e.head0 = headStart(e.node, sf);
		e.head1 = bodyStart(e.node, sf);
	}
	for (const e of registered) {
		const n = e.node;
		e.reg = { id: e.id, file: rel, name: e.name, startLine: e.startLine, endLine: e.endLine, sloc: 0, hits: 0, arms: branchArms(n, sf), armHits: [] };
		e.reg.armHits = e.reg.arms.map(() => 0);
		e.reg.sloc = text.slice(n.getStart(sf), n.end).split("\n").filter((l) => l.trim() && !/^\s*(\/\/|\/\*|\*)/.test(l)).length;
	}
	files[rel] = { sf, text, all, registered, implicitCtors, loaded: false };
}

// ---------- coverage ----------
// urlRoot: the server root as the coverage urls and jest's paths name it (default serverRoot; differs only when the
// mapper is re-run outside the container on copied coverage files). debugIds: ids whose joins are printed.
const URL_ROOT = cfg.urlRoot ?? ROOT;
const DEBUG = new Set(cfg.debugIds ?? []);
// Server children may also run from tools/server.ts's local copy of the snapshot (<tmpdir>/w1h-server-<pid>, same
// bytes; review item 142): its paths count as the snapshot's own.
const LOCAL_COPY = /^(.*\/w1h-server-\d+)\/src\//;
const relOf = (url) => {
	let p = url;
	if (p.startsWith("file://")) p = fileURLToPath(p);
	const m = LOCAL_COPY.exec(p);
	const root = m ? m[1] : URL_ROOT;
	if (!p.startsWith(root + "/src/")) return null;
	const rel = path.relative(root, p).split(path.sep).join("/");
	return files[rel] ? rel : null;
};
const lineStarts = (lineLengths) => {
	const s = [0];
	for (let i = 0; i < lineLengths.length; i++) s.push(s[i] + lineLengths[i] + 1);
	return s;
};
const offToLc = (starts, off) => {
	let lo = 0,
		hi = starts.length - 1;
	while (lo < hi) {
		const mid = (lo + hi + 1) >> 1;
		if (starts[mid] <= off) lo = mid;
		else hi = mid - 1;
	}
	return { line: lo + 1, column: off - starts[lo] };
};
const posOf = (F, line1, col) => {
	const ls = F.sf.getLineStarts();
	if (line1 < 1 || line1 > ls.length) return null;
	return ls[line1 - 1] + col;
};
const SYNTHETIC = new Set(["__name", "<static_initializer>", "<instance_members_initializer>", "__publicField", "__defNormalProp", "__decorateClass"]);
const join = (F, pos) => {
	let hit = null;
	if (pos != null) for (const e of F.all) if (e.head0 <= pos && pos <= e.head1 && (!hit || e.end - e.start < hit.end - hit.start)) hit = e;
	return hit;
};
for (const F of Object.values(files)) {
	F.usable = false; // loaded by a process whose coverage of it could be mapped
	for (const e of F.registered) e.reg.joinedAnywhere = false;
}
const unmatched = new Map();
// reason (format version 3): synthetic = a name V8 or the compiler made (helpers, class initializers, the implicit
// constructor of a class without one); nested = joined a nested function (folded into its outer function, only
// recorded here); other = anything else (to be looked at).
const addUnmatched = (rel, name, line, count, source, nestedIn = null) => {
	const k = `${rel}|${name}|${line}|${source}|${nestedIn ? "n" : ""}`;
	const implicit = files[rel].implicitCtors.some((c) => c.name === name && (c.line === line || c.nameLine === line));
	const synthetic = !nestedIn && (SYNTHETIC.has(name) || name === "" || implicit);
	const reason = nestedIn ? "nested" : synthetic ? "synthetic" : "other";
	const u = unmatched.get(k) ?? { file: rel, v8Name: name, line, count: 0, processes: 0, source, reason, synthetic: reason !== "other", ...(implicit && !nestedIn ? { implicitConstructor: true } : {}), ...(nestedIn ? { nestedIn } : {}) };
	u.count += count;
	u.processes++;
	unmatched.set(k, u);
};
const diag = { processes: 0, processesSkippedNoMaps: [], scripts: 0, scriptsNoSourceMap: 0, v8Functions: 0, joinedRegistered: 0, joinedNested: 0, jestFiles: 0, jestFunctions: 0, jestJoinedRegistered: 0, jestJoinedNested: 0 };

// (1) raw V8 files of the server children
const v8Files = fs.readdirSync(cfg.v8Dir).filter((f) => f.endsWith(".json")).sort().slice(0, 2000);
for (const f of v8Files) {
	let cov;
	try {
		cov = JSON.parse(fs.readFileSync(path.join(cfg.v8Dir, f), "utf8"));
	} catch (e) {
		diag.unreadable = (diag.unreadable ?? 0) + 1;
		continue;
	}
	const smc = cov["source-map-cache"] ?? {};
	const scripts = (cov.result ?? []).map((s) => ({ s, rel: relOf(s.url) })).filter((x) => x.rel);
	if (!scripts.length) continue;
	if (!scripts.some(({ s }) => smc[s.url]?.data && smc[s.url]?.lineLengths)) {
		diag.processesSkippedNoMaps.push({ file: f, srcScripts: scripts.length });
		continue;
	}
	diag.processes++;
	for (const { s: script, rel } of scripts) {
		diag.scripts++;
		const F = files[rel];
		F.loaded = true;
		const sm = smc[script.url];
		if (!sm || !sm.data || !sm.lineLengths) {
			diag.scriptsNoSourceMap++;
			continue;
		}
		F.usable = true;
		const map = new tm.TraceMap(sm.data, sm.url ?? script.url);
		const srcIdx = map.resolvedSources.findIndex((x) => x && (x === script.url || x.endsWith("/" + rel)));
		const source = srcIdx >= 0 ? map.sources[srcIdx] : null;
		const starts = lineStarts(sm.lineLengths);
		const toOrig = (off) => {
			const g = offToLc(starts, off);
			let o = tm.originalPositionFor(map, { line: g.line, column: g.column, bias: tm.GREATEST_LOWER_BOUND });
			if (o.line == null) o = tm.originalPositionFor(map, { line: g.line, column: g.column, bias: tm.LEAST_UPPER_BOUND });
			return o.line == null ? null : posOf(F, o.line, o.column);
		};
		const toGen = (pos) => {
			if (source == null) return null;
			const lc = F.sf.getLineAndCharacterOfPosition(pos);
			let g = tm.generatedPositionFor(map, { source, line: lc.line + 1, column: lc.character, bias: tm.LEAST_UPPER_BOUND });
			if (g.line == null) g = tm.generatedPositionFor(map, { source, line: lc.line + 1, column: lc.character, bias: tm.GREATEST_LOWER_BOUND });
			return g.line == null ? null : starts[g.line - 1] + g.column;
		};
		const joinedHere = new Map(); // registered entry -> V8 function
		for (const fn of script.functions) {
			const r0 = fn.ranges[0];
			if (r0.startOffset === 0 && fn.functionName === "") continue; // the module's top-level code
			diag.v8Functions++;
			const pos = toOrig(r0.startOffset);
			const hit = join(F, pos);
			if (!hit) {
				addUnmatched(rel, fn.functionName, pos == null ? null : F.sf.getLineAndCharacterOfPosition(pos).line + 1, r0.count, "server");
				continue;
			}
			if (DEBUG.size && (DEBUG.has(hit.reg?.id) || DEBUG.has(hit.outer?.reg?.id)))
				console.log("join", f, rel, JSON.stringify(fn.functionName), r0.startOffset, r0.count, "->", hit.reg ? hit.reg.id : "nested in " + hit.outer.reg.id);
			if (hit.reg) {
				hit.reg.hits += r0.count;
				hit.reg.joinedAnywhere = true;
				joinedHere.set(hit, fn);
				diag.joinedRegistered++;
			} else {
				diag.joinedNested++;
				addUnmatched(rel, fn.functionName, F.sf.getLineAndCharacterOfPosition(hit.start).line + 1, r0.count, "server", hit.outer.reg.id);
			}
		}
		// branch arms of the functions that ran here
		for (const [e, fn] of joinedHere) {
			if (!fn.ranges[0].count) continue;
			const a0 = fn.ranges[0].startOffset,
				a1 = fn.ranges[0].endOffset;
			const ranges = script.functions.filter((g) => g.ranges[0].startOffset >= a0 && g.ranges[0].endOffset <= a1).flatMap((g) => g.ranges);
			e.reg.arms.forEach((a, i) => {
				const off = toGen(a);
				if (off == null || off < a0 || off >= a1) return;
				let best = null;
				for (const r of ranges) if (r.startOffset <= off && off < r.endOffset && (!best || r.endOffset - r.startOffset < best.endOffset - best.startOffset)) best = r;
				if (best && best.count > 0) e.reg.armHits[i] += best.count;
			});
		}
	}
}

// (2) jest's own V8 coverage of the jest process (istanbul json, mapped to .ts by jest)
if (cfg.jestCoverage && fs.existsSync(cfg.jestCoverage)) {
	const jc = JSON.parse(fs.readFileSync(cfg.jestCoverage, "utf8"));
	for (const [absPath, fc] of Object.entries(jc)) {
		const rel = relOf(absPath);
		if (!rel) continue;
		const F = files[rel];
		const ran = Object.values(fc.s ?? {}).some((c) => c > 0) || Object.values(fc.f ?? {}).some((c) => c > 0);
		if (!ran) continue; // collectCoverageFrom lists files the jest process never loaded, all zero
		diag.jestFiles++;
		F.loaded = true;
		F.usable = true;
		const joinedHere = new Set();
		for (const [id, fm] of Object.entries(fc.fnMap ?? {})) {
			const loc = fm.decl?.start ?? fm.loc?.start;
			if (!loc) continue;
			diag.jestFunctions++;
			const pos = posOf(F, loc.line, loc.column);
			const hit = join(F, pos);
			const count = fc.f?.[id] ?? 0;
			if (!hit) {
				if (loc.line === 1 && loc.column === 0 && fm.name === "(empty-report)") continue;
				addUnmatched(rel, fm.name ?? "", loc.line, count, "jest");
				continue;
			}
			if (hit.reg) {
				hit.reg.hits += count;
				hit.reg.joinedAnywhere = true;
				if (count > 0) joinedHere.add(hit);
				diag.jestJoinedRegistered++;
			} else {
				diag.jestJoinedNested++;
				addUnmatched(rel, fm.name ?? "", F.sf.getLineAndCharacterOfPosition(hit.start).line + 1, count, "jest", hit.outer.reg.id);
			}
		}
		const lineHit = new Map();
		for (const [id, st] of Object.entries(fc.statementMap ?? {})) if ((fc.s?.[id] ?? 0) > 0) lineHit.set(st.start.line, true);
		for (const e of joinedHere)
			e.reg.arms.forEach((a, i) => {
				if (lineHit.get(F.sf.getLineAndCharacterOfPosition(a).line + 1)) e.reg.armHits[i] += 1;
			});
	}
}

const functions = [];
for (const rel of Object.keys(files).sort()) {
	const F = files[rel];
	for (const e of F.registered) {
		const r = e.reg;
		let hits = r.hits;
		let from;
		if (r.joinedAnywhere) from = "function";
		else if (!F.loaded) (from = "notLoaded"), (hits = 0);
		else if (F.usable) (from = "notCompiled"), (hits = 0);
		else (from = "unmapped"), (hits = null);
		functions.push({
			id: r.id,
			file: r.file,
			name: r.name,
			startLine: r.startLine,
			endLine: r.endLine,
			sloc: r.sloc,
			hits,
			hitsFrom: from,
			branches: { total: r.arms.length, covered: r.armHits.filter((h) => h > 0).length },
		});
	}
}
const known = functions.filter((f) => f.hits !== null);
const um = [...unmatched.values()].sort((a, b) => (a.file + String(a.line).padStart(6)).localeCompare(b.file + String(b.line).padStart(6)));
const out = {
	functions,
	unmatched: um,
	summary: {
		functions: functions.length,
		covered: functions.filter((f) => f.hits > 0).length,
		uncoveredShare: known.length ? Math.round((known.filter((f) => f.hits === 0).length / known.length) * 1000) / 1000 : null,
		nullCount: functions.length - known.length,
		nullShare: functions.length ? Math.round(((functions.length - known.length) / functions.length) * 10000) / 10000 : null,
		files: Object.keys(files).length,
		filesLoaded: Object.values(files).filter((F) => F.loaded).length,
		unmatchedByReason: { synthetic: um.filter((u) => u.reason === "synthetic").length, nested: um.filter((u) => u.reason === "nested").length, other: um.filter((u) => u.reason === "other").length },
		unmatchedNonSynthetic: um.filter((u) => u.reason === "other").length,
		unmatchedNonSyntheticWithCalls: um.filter((u) => u.reason === "other" && u.count > 0).length,
		anonymous: functions.filter((f) => f.name.startsWith("<anon>@")).length,
	},
	diagnostics: { ...diag, v8FilesRead: v8Files.length },
	tool: { typescript: ts.version, traceMapping: JSON.parse(fs.readFileSync(path.join(cfg.deps, "@jridgewell/trace-mapping/package.json"), "utf8")).version, node: process.version },
};
fs.writeFileSync(cfg.out, JSON.stringify(out));
console.log(JSON.stringify(out.summary), JSON.stringify(out.diagnostics));
