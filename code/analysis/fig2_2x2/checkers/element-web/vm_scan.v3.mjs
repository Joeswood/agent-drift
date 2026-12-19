// vm_scan.v3.mjs = vm_scan.v2.mjs with the typescript folder from env VM_SCAN_TS_ROOT instead of a fixed path.
// usage (VM_SCAN_TS_ROOT=<dir> node vm_scan.v3.mjs ...):
//   node vm_scan.v2.mjs full  <repo.git> <roles.json> <commit>                 > items.json
//   node vm_scan.v2.mjs pairs <repo.git> <roles.json> <out.jsonl>   (stdin: "<tag> <startSha> <endSha>" per line)
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync, spawn} from 'node:child_process';
import {createRequire} from 'node:module';

const depRoot = process.env.VM_SCAN_TS_ROOT;
if (!depRoot) { console.error('VM_SCAN_TS_ROOT (folder whose package.json resolves typescript) is required'); process.exit(2); }
const ts = createRequire(path.join(depRoot, 'package.json'))('typescript');
const [mode, repo, rolesFile, arg] = process.argv.slice(2);
const CFG = JSON.parse(fs.readFileSync(rolesFile, 'utf8'));
const MAX_FILES = 20000, MAX_BYTES = 2_000_000, MAX_PAIRS = 5000;
const RX = s => new RegExp(s);
const inc = RX(CFG.fileFilter.include), exc = RX(CFG.fileFilter.exclude);
const roleRx = CFG.classRoles.map(r => ({...r, rx: RX(r.extendsChain)}));
const globals = new Set(CFG.globalClient.identifiers);
const globalChains = CFG.globalClient.propertyChains.map(RX);
const clientType = RX(CFG.globalClient.clientType);
const clientProp = RX(CFG.globalClient.clientPropName);

class Cat {
  constructor(repo) {
    this.p = spawn('git', ['--git-dir', repo, 'cat-file', '--batch'], {stdio: ['pipe', 'pipe', 'inherit']});
    this.buf = Buffer.alloc(0); this.q = [];
    this.p.stdout.on('data', d => { this.buf = Buffer.concat([this.buf, d]); this.pump(); });
  }
  pump() {
    while (this.q.length) {
      const nl = this.buf.indexOf(10);
      if (nl < 0) return;
      const head = this.buf.subarray(0, nl).toString().split(' ');
      if (head[1] === 'missing') { this.buf = this.buf.subarray(nl + 1); this.q.shift()(null); continue; }
      const size = Number(head[2]);
      if (this.buf.length < nl + 1 + size + 1) return;
      const body = this.buf.subarray(nl + 1, nl + 1 + size).toString('utf8');
      this.buf = this.buf.subarray(nl + 2 + size);
      this.q.shift()(body);
    }
  }
  get(sha) { return new Promise(r => { this.q.push(r); this.p.stdin.write(sha + '\n'); }); }
  close() { this.p.stdin.end(); }
}

const nameOf = n => n && n.name && (ts.isIdentifier(n.name) || ts.isStringLiteral(n.name) || ts.isPrivateIdentifier(n.name)) ? n.name.text : null;
const hasMod = (n, k) => !!(ts.getModifiers?.(n) || n.modifiers || []).find(m => m.kind === k);
const stripGen = s => s.replace(/<[\s\S]*$/, '').trim();

function globalRefs(node, sf) {
  const hits = [];
  const v = n => {
    if (ts.isIdentifier(n) && globals.has(n.text) && !(n.parent && ts.isImportSpecifier(n.parent)) && !(n.parent && ts.isImportClause(n.parent)))
      hits.push({what: n.text, line: sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1});
    if (ts.isPropertyAccessExpression(n)) {
      const t = n.getText(sf).replace(/\s|\?|!/g, '');
      for (const rx of globalChains) if (rx.test(t) && !(n.parent && ts.isPropertyAccessExpression(n.parent) && n.parent.expression === n && rx.test(n.parent.getText(sf).replace(/\s|\?|!/g, ''))))
        hits.push({what: t, line: sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1});
    }
    ts.forEachChild(n, v);
  };
  v(node);
  return hits;
}

function typeMentionsClient(t, localTypes, depth = 0) {
  if (!t || depth > 6) return false;
  let hit = false;
  const v = n => {
    if (hit) return;
    if (ts.isTypeReferenceNode(n)) {
      const nm = ts.isIdentifier(n.typeName) ? n.typeName.text : n.typeName.right.text;
      if (clientType.test(nm)) { hit = true; return; }
      if (localTypes.has(nm) && typeMentionsClient(localTypes.get(nm), localTypes, depth + 1)) { hit = true; return; }
    }
    if ((ts.isPropertySignature(n) || ts.isParameter(n)) && n.name && ts.isIdentifier(n.name) && clientProp.test(n.name.text)) { hit = true; return; }
    ts.forEachChild(n, v);
  };
  v(t);
  return hit;
}

function analyzeFile(p, text) {
  const kind = p.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const sf = ts.createSourceFile(p, text, ts.ScriptTarget.Latest, true, kind);
  const line = n => sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
  const localTypes = new Map();
  for (const st of sf.statements) {
    if (ts.isInterfaceDeclaration(st)) localTypes.set(st.name.text, st);
    if (ts.isTypeAliasDeclaration(st)) localTypes.set(st.name.text, st.type);
  }
  const importedFrom = {};
  for (const st of sf.statements) if (ts.isImportDeclaration(st) && st.moduleSpecifier && ts.isStringLiteral(st.moduleSpecifier)) {
    const c = st.importClause;
    if (c && c.name) importedFrom[c.name.text] = st.moduleSpecifier.text;
    if (c && c.namedBindings && ts.isNamedImports(c.namedBindings)) for (const e of c.namedBindings.elements) importedFrom[e.name.text] = st.moduleSpecifier.text;
  }
  const classes = [];
  const classNodes = [];
  const visit = n => {
    if (ts.isClassDeclaration(n) || ts.isClassExpression(n)) {
      const impl = [], ext = [];
      for (const h of n.heritageClauses || []) for (const t of h.types) (h.token === ts.SyntaxKind.ImplementsKeyword ? impl : ext).push(stripGen(t.expression.getText(sf)));
      let ctorClient = false;
      for (const m of n.members) if (ts.isConstructorDeclaration(m)) for (const prm of m.parameters) if (typeMentionsClient(prm.type, localTypes) || (ts.isIdentifier(prm.name) && clientProp.test(prm.name.text))) ctorClient = true;
      for (const h of n.heritageClauses || []) if (h.token === ts.SyntaxKind.ExtendsKeyword) for (const t of h.types) for (const ta of t.typeArguments || []) if (typeMentionsClient(ta, localTypes)) ctorClient = true;
      const inClass = globalRefs(n, sf);
      classes.push({name: nameOf(n) || '<anon>', line: line(n), abstract: hasMod(n, ts.SyntaxKind.AbstractKeyword), implements: impl, extends: ext[0] || null,
        implementsFrom: impl.map(i => importedFrom[i] || (localTypes.has(i) ? '<local>' : null)), ctorClient, globalInClass: inClass});
      classNodes.push(n);
    }
    ts.forEachChild(n, visit);
  };
  visit(sf);
  const all = globalRefs(sf, sf);
  const inClassLines = new Set(classes.flatMap(c => c.globalInClass.map(h => h.line + ':' + h.what)));
  const outside = all.filter(h => !inClassLines.has(h.line + ':' + h.what));
  return {classes, globalOutsideClass: outside};
}

const cache = new Map();
const cat = new Cat(repo);

async function loadCommit(commit) {
  const F = new Map();
  for (const root of CFG.sourceRoots) {
    const ls = execFileSync('git', ['--git-dir', repo, 'ls-tree', '-r', '-l', commit, root], {maxBuffer: 256 << 20}).toString().split('\n').filter(Boolean);
    for (const ln of ls) {
      const m = ln.match(/^\d+ blob ([0-9a-f]{40})\s+(\d+|-)\t(.+)$/);
      if (!m) continue;
      const p = m[3];
      if (!inc.test(p) || exc.test(p) || Number(m[2]) > MAX_BYTES) continue;
      const k = p + '@' + m[1];
      if (!cache.has(k)) { const text = await cat.get(m[1]); cache.set(k, text == null ? null : analyzeFile(p, text)); }
      if (cache.get(k)) F.set(p, cache.get(k));
      if (F.size >= MAX_FILES) break;
    }
  }
  return F;
}

function itemsOf(F) {
  const extendsOf = new Map(), info = new Map();
  for (const [, r] of F) for (const c of r.classes) { if (!extendsOf.has(c.name)) extendsOf.set(c.name, c.extends); info.set(c.name, c); }
  const chainOf = c => { const out = []; let e = c.extends, g = 0; while (e && g++ < 10) { out.push(e); e = extendsOf.get(e) || null; } return out; };
  const viaBase = c => { let e = c.extends, g = 0; while (e && g++ < 10) { const b = info.get(e); if (!b) return null; if (b.implements.some(i => !RX(CFG.baseImplementsIgnore).test(i))) return e; e = b.extends; } return null; };
  const out = [];
  const push = (rule, key, role, ok, file, line, detail) => out.push([rule, 'el', key, role, ok ? 1 : 0, file, line, detail || null]);
  for (const [p, r] of F) for (const c of r.classes) {
    const chain = chainOf(c);
    const role = (roleRx.find(x => chain.some(e => x.rx.test(e))) || {}).role;
    if (!role || c.abstract) continue;
    const key = p + '|' + c.name;
    const own = c.implements.filter(i => !(CFG.ownImplementsIgnore && RX(CFG.ownImplementsIgnore).test(i)));
    const base = own.length ? null : viaBase(c);
    push('vm.implements', key, role, own.length > 0 || !!base, p, c.line, own.length ? own.map((i, j) => i + '@' + (c.implementsFrom[c.implements.indexOf(i)] || '?')).join(',') : (base ? 'via ' + base : ''));
    const g = c.globalInClass, fileG = r.globalOutsideClass;
    push('vm.noGlobalClient', key, role, g.length === 0 && fileG.length === 0, p, (g[0] || fileG[0] || c).line,
      JSON.stringify({inClass: g.map(h => h.what + ':' + h.line), sameFileOutside: fileG.map(h => h.what + ':' + h.line), ctorClient: c.ctorClient}));
  }
  return out;
}

if (mode === 'full') {
  const F = await loadCommit(arg);
  process.stdout.write(JSON.stringify({commit: arg, nFiles: F.size, items: itemsOf(F)}));
} else if (mode === 'pairs') {
  const out = fs.createWriteStream(arg, {flags: 'a'});
  const lines = fs.readFileSync(0, 'utf8').split('\n').map(s => s.trim()).filter(Boolean).slice(0, MAX_PAIRS);
  for (const ln of lines) {
    const [tag, a, b] = ln.split(/\s+/);
    if (!/^[0-9a-f]{40}$/.test(a) || !/^[0-9a-f]{40}$/.test(b)) continue;
    const S = itemsOf(await loadCommit(a)), E = itemsOf(await loadCommit(b));
    const startKeys = new Set(S.map(x => x[0] + '\u0000' + x[2]));
    const fresh = E.filter(x => !startKeys.has(x[0] + '\u0000' + x[2]));
    out.write(JSON.stringify({tag, start: a, end: b, fresh}) + '\n');
  }
  out.end();
}
cat.close();
